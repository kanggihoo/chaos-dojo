"""Report facade: transforms stored results into report-data.json and self-contained HTML (D-1..D-9).

Nothing outside the result files (and optional validated analysis.json) goes into the output
(no generation time, no randomness, no repo state), so rendering is byte-for-byte deterministic.
"""
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from .report_data import (
    RENDERER_VERSION,
    SUPPORTED_SCHEMA_VERSIONS,
    ReportError,
    build_report_data,
    check_comparable,
    env_of,
    load_analysis,
    load_run_dir,
)
from .report_html import render_html

__all__ = [
    "RENDERER_VERSION",
    "SUPPORTED_SCHEMA_VERSIONS",
    "ReportError",
    "build_report_data",
    "env_of",
    "load",
    "load_analysis",
    "render",
    "render_html",
    "render_runs",
    "report_cmd",
]

load = load_run_dir


def render(runs, cross_env=False, analysis=None):
    """Render loaded runs (from load()) into deterministic self-contained HTML."""
    data = build_report_data(runs, cross_env=cross_env, compact=False)
    return render_html(data, analysis=analysis)


def render_runs(dirs, cross_env=False, analysis_path=None):
    """Load run directories and render deterministic self-contained HTML."""
    loaded = [load_run_dir(d) for d in dirs]
    analysis = load_analysis(analysis_path, [d["run"]["run_id"] for d in loaded]) if analysis_path else None
    return render(loaded, cross_env=cross_env, analysis=analysis)


def _write_exclusive(root, content, ext, out_path=None):
    root = Path(root)
    if out_path is not None:
        p = Path(out_path)
        if not p.is_absolute():
            p = root / p
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            with p.open("x", encoding="utf-8") as f:
                f.write(content)
        except FileExistsError:
            raise ReportError(f"{p.as_posix()}: output file already exists (refusing to overwrite)") from None
        try:
            return p.relative_to(root).as_posix()
        except ValueError:
            return p.as_posix()

    out_dir = root / "reports"
    out_dir.mkdir(exist_ok=True)
    while True:
        p = out_dir / f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}.{ext}"
        try:
            with p.open("x", encoding="utf-8") as f:
                f.write(content)
            return p.relative_to(root).as_posix()
        except FileExistsError:
            continue


def report_cmd(root, dirs, allow_cross_env, *, emit_json=False, compact=False, analysis_path=None, out_path=None):
    try:
        if compact and not emit_json:
            raise ReportError("--compact requires --json")
        if emit_json and analysis_path:
            raise ReportError("--analysis cannot be combined with --json (analysis merges into HTML only)")
        loaded = [load_run_dir(d) for d in dirs]
        cross = check_comparable(loaded, allow_cross_env=allow_cross_env)
        if emit_json:
            data = build_report_data(loaded, cross_env=cross, compact=compact)
            if compact:
                content = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
            else:
                content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            ext = "json"
        else:
            data = build_report_data(loaded, cross_env=cross, compact=False)
            analysis = load_analysis(analysis_path, data["target_run_ids"]) if analysis_path else None
            content = render_html(data, analysis=analysis)
            ext = "html"
        rel = _write_exclusive(root, content, ext, out_path=out_path)
    except ReportError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 3
    print(rel)
    return 0
