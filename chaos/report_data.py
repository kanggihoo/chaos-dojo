"""Deterministic data transformation layer: results/ -> report-data.json (+ analysis.json validation).

Reads stored result files only (D-5, D-9). Produces schema-validated JSON suitable for both
the self-contained HTML renderer (`compact=False`) and low-token LLM analysis (`compact=True`).
"""
import json
import math
import re
import statistics
from pathlib import Path

from . import verdict, yamlload
from .validate import schema_errors

SUPPORTED_SCHEMA_VERSIONS = {1}
RENDERER_VERSION = 2
BUCKET_S = 2
SECRET_KEY_RE = re.compile(r"PASS|SECRET|TOKEN|AUTH|KEY", re.I)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")

METRIC_META = [
    ("in_budget_ratio", "in-budget 201 ratio", "ratio", False),
    ("p99_201_ms", "201 p99 (ms)", "ms", True),
    ("p50_201_ms", "201 p50 (ms)", "ms", True),
    ("time_to_recovery_ms", "time-to-recovery (ms)", "ms", True),
    ("ambiguous", "ambiguous orders", "count", True),
    ("violations", "confirmed violations", "count", True),
]


class ReportError(Exception):
    pass


def _r(v, digits=2):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(float(v), digits)


def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _parse_mem_mib(mem_str):
    """Parse docker stats memory string like '218.2MiB / 2GiB' -> (used_mib, limit_mib)."""
    if not isinstance(mem_str, str) or "/" not in mem_str:
        return None, None
    parts = [p.strip() for p in mem_str.split("/", 1)]
    out = []
    for p in parts:
        m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*([KMGTP]?i?B)$", p, re.I)
        if not m:
            out.append(None)
            continue
        val, unit = float(m.group(1)), m.group(2).lower()
        mult = {
            "b": 1 / (1024 * 1024),
            "kb": 1000 / (1024 * 1024),
            "kib": 1 / 1024,
            "mb": 1000 * 1000 / (1024 * 1024),
            "mib": 1.0,
            "gb": 1000**3 / (1024 * 1024),
            "gib": 1024.0,
            "tb": 1000**4 / (1024 * 1024),
            "tib": 1024.0 * 1024.0,
        }.get(unit)
        out.append(val * mult if mult is not None else None)
    return out[0], out[1]


def _container_role(name):
    """Map docker container name like 'chaos-89c7ee-r1-app-1' or 'chaos-89c7ee-obs-lgtm-1' to role."""
    m = re.match(r"^chaos-[a-z0-9]+-obs-([a-z0-9-]+)-\d+$", name)
    if m:
        return m.group(1)
    m = re.match(r"^chaos-[a-z0-9]+-r\d+-k6-run-[a-z0-9]+$", name)
    if m:
        return "k6"
    m = re.match(r"^chaos-[a-z0-9]+-r\d+-([a-z0-9-]+)-\d+$", name)
    if m:
        return m.group(1)
    return name


def _clean_md(text, max_chars=900):
    if not text:
        return None
    lines = [line.rstrip() for line in text.strip().splitlines()]
    cleaned = "\n".join(lines).strip()
    cleaned = MD_LINK_RE.sub(r"\1", cleaned)
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "..."
    return cleaned or None


def _md_title(path):
    """Extract first '# ...' heading from a Markdown file, stripping '<id>: ' prefix if present."""
    if not path.is_file():
        return None
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^#\s+(.+?)\s*$", line)
            if m:
                t = m.group(1).strip()
                if ": " in t:
                    t = t.split(": ", 1)[1].strip()
                return t or None
    except OSError:
        return None
    return None


def _parse_md_sections(path):
    """Return {heading_text: section_body} from a Markdown file; empty dict if missing."""
    if not path.is_file():
        return {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    sections = {}
    cur = None
    buf = []
    for line in text.splitlines():
        m = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
        if m:
            if cur is not None:
                sections[cur] = "\n".join(buf).strip()
            cur = m.group(2).strip()
            buf = []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        sections[cur] = "\n".join(buf).strip()
    return sections


def _safe_yaml(path):
    if not path.is_file():
        return None
    try:
        return yamlload.load(path)
    except Exception:  # noqa: BLE001 - fallback cleanly on incomplete/legacy snapshots
        return None


def load_run_dir(run_dir):
    """Load and validate run.json and existing repeat.json files from a stored result directory."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise ReportError(f"{run_dir.as_posix()}: no such directory")
    if not (run_dir / "run.json").is_file():
        raise ReportError(f"{run_dir.as_posix()}: no run.json (not a run directory)")
    try:
        run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    except ValueError as e:
        raise ReportError(f"{run_dir.as_posix()}/run.json: invalid JSON: {e}") from None
    if run.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
        raise ReportError(f"{run_dir.as_posix()}: unsupported result schema version {run.get('schema_version')}")
    errs = schema_errors("run", run)
    if errs:
        raise ReportError(f"{run_dir.as_posix()}/run.json: schema violation: {'; '.join(errs)}")
    repeats = {}
    for r in run["repeats"]:
        p = run_dir / "repeats" / str(r["n"]) / "repeat.json"
        if p.is_file():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except ValueError as e:
                raise ReportError(f"{p.as_posix()}: invalid JSON: {e}") from None
            errs = schema_errors("repeat", doc)
            if errs:
                raise ReportError(f"{p.as_posix()}: schema violation: {'; '.join(errs)}")
            repeats[r["n"]] = doc
    predict = None
    if run.get("predict") and (run_dir / run["predict"]).is_file():
        predict = (run_dir / run["predict"]).read_text(encoding="utf-8", errors="replace")
    return {"dir": run_dir, "run": run, "repeats": repeats, "predict": predict}


def env_of(run):
    return run["identity"].get("engine")


def check_comparable(loaded, allow_cross_env=False):
    """Verify runs share scenario and comparison identity. Returns cross_env bool."""
    cross = False
    base = loaded[0]["run"]
    for d in loaded[1:]:
        r = d["run"]
        if (r["problem"], r["scenario"]) != (base["problem"], base["scenario"]):
            raise ReportError(f"{r['run_id']} is a different scenario; only runs of one scenario are compared")
        if r["identity"].get("comparison") != base["identity"].get("comparison"):
            raise ReportError(f"{r['run_id']} differs in comparison identity (scenario, problem, workload, seed or contract)")
        if env_of(r) != env_of(base):
            if not allow_cross_env:
                raise ReportError(f"{r['run_id']} ran on a different environment; pass --allow-cross-env to show them side by side")
            cross = True
    return cross


def load_analysis(path, target_run_ids):
    """Load, schema-validate, and verify target_run_ids set match for an analysis.json file."""
    p = Path(path)
    if not p.is_file():
        raise ReportError(f"{p.as_posix()}: analysis file not found")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ReportError(f"{p.as_posix()}: invalid JSON: {e}") from None
    errs = schema_errors("report-analysis", doc)
    if errs:
        raise ReportError(f"{p.as_posix()}: analysis schema violation: {'; '.join(errs)}")
    want = sorted(set(target_run_ids))
    got = sorted(set(doc["target_run_ids"]))
    if want != got:
        raise ReportError(f"{p.as_posix()}: target_run_ids {got} do not match report runs {want}")
    return doc


def _extract_k6_timeseries(rd, rep, duration_s, bucket_s):
    """Bucket measured k6 requests into fixed seconds bins and collect overall summary."""
    k6_path = rd / "k6" / "measured.jsonl"
    t0 = rep.get("t0_ms")
    if not k6_path.is_file() or t0 is None:
        return None, {}
    offset = (rep.get("clock_start") or {}).get("offset_ms") or 0.0
    budget_ms = ((rep.get("verdicts") or {}).get("slo") or {}).get("budget_ms") or 500
    records = []
    try:
        for line in k6_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip():
                records.append(json.loads(line))
    except (OSError, ValueError):
        return None, {}
    reqs = verdict.requests_from_records(records, offset)
    measured = [q for q in reqs.values() if q["cohort"] == "measured"]
    if not measured:
        return None, {}

    n_bins = max(1, int(math.ceil(duration_s / bucket_s)))
    bins = [{"total": 0, "ok": 0, "ok_fast": 0, "ok_slow": 0, "e4": 0, "e5": 0, "to": 0, "lat_ok": [], "lat_all": []} for _ in range(n_bins)]
    status_counts = {}
    all_lat = []

    for q in measured:
        rel_s = (q["issued"] - t0) / 1000.0
        idx = int(rel_s // bucket_s)
        if idx < 0:
            idx = 0
        elif idx >= n_bins:
            idx = n_bins - 1
        b = bins[idx]
        b["total"] += 1
        st = q["status"]
        done = q["done"]
        if done is None:
            key = "cut_off"
            b["to"] += 1
        elif q["error_code"] == verdict.K6_TIMEOUT:
            key = "k6_timeout"
            b["to"] += 1
        elif st == 0:
            key = "client_error"
            b["to"] += 1
        else:
            key = str(st)
            lat = done - q["issued"]
            all_lat.append(lat)
            b["lat_all"].append(lat)
            if st == 201:
                b["ok"] += 1
                if lat <= budget_ms:
                    b["ok_fast"] += 1
                else:
                    b["ok_slow"] += 1
                b["lat_ok"].append(lat)
            elif 400 <= st < 500:
                b["e4"] += 1
            elif st >= 500:
                b["e5"] += 1
            else:
                b["to"] += 1
        status_counts[key] = status_counts.get(key, 0) + 1

    series = {
        "total_rps": [_r(b["total"] / bucket_s, 2) for b in bins],
        "ok_201_rps": [_r(b["ok"] / bucket_s, 2) for b in bins],
        "ok_in_budget_rps": [_r(b["ok_fast"] / bucket_s, 2) for b in bins],
        "ok_slow_rps": [_r(b["ok_slow"] / bucket_s, 2) for b in bins],
        "err_4xx_rps": [_r(b["e4"] / bucket_s, 2) for b in bins],
        "err_5xx_rps": [_r(b["e5"] / bucket_s, 2) for b in bins],
        "timeout_rps": [_r(b["to"] / bucket_s, 2) for b in bins],
        "p50_201_ms": [_r(verdict.nearest_rank(b["lat_ok"], 50), 1) if b["lat_ok"] else None for b in bins],
        "p99_201_ms": [_r(verdict.nearest_rank(b["lat_ok"], 99), 1) if b["lat_ok"] else None for b in bins],
        "p50_all_ms": [_r(verdict.nearest_rank(b["lat_all"], 50), 1) if b["lat_all"] else None for b in bins],
        "p99_all_ms": [_r(verdict.nearest_rank(b["lat_all"], 99), 1) if b["lat_all"] else None for b in bins],
    }
    lat_summary = {
        "p50": _r(verdict.nearest_rank(all_lat, 50), 1) if all_lat else None,
        "p95": _r(verdict.nearest_rank(all_lat, 95), 1) if all_lat else None,
        "p99": _r(verdict.nearest_rank(all_lat, 99), 1) if all_lat else None,
        "max": _r(max(all_lat), 1) if all_lat else None,
    }
    summary = {
        "status_counts": dict(sorted(status_counts.items())),
        "latency_all_ms": lat_summary,
    }
    return series, summary


def _extract_prom_metrics(rd, rep, duration_s, bucket_s):
    """Extract dynamic gauge/counter series from repeats/<n>/metrics/*.json aligned to t0."""
    mdir = rd / "metrics"
    t0 = rep.get("t0_ms")
    if not mdir.is_dir() or t0 is None:
        return {}, {}
    offset = (rep.get("clock_start") or {}).get("offset_ms") or 0.0
    n_bins = max(1, int(math.ceil(duration_s / bucket_s)))
    resolved = (rep.get("app") or {}).get("resolved") or {}

    # Detect cap values from config_max metrics and resolved settings.
    caps = {}
    max_threads_file = mdir / "tomcat_threads_config_max_threads.json"
    if max_threads_file.is_file():
        try:
            pts = [v for _, ps in verdict.series_points(json.loads(max_threads_file.read_text(encoding="utf-8"))) for _, v in ps]
            if pts:
                caps["tomcat_threads_busy_threads"] = max(pts)
        except (OSError, ValueError):
            pass
    if "spring.datasource.hikari.maximum-pool-size" in resolved:
        try:
            caps["hikaricp_connections_active"] = float(resolved["spring.datasource.hikari.maximum-pool-size"])
        except (TypeError, ValueError):
            pass

    skip = {"up", "tomcat_threads_config_max_threads"}
    metrics_series = {}
    metrics_peaks = {}

    for p in sorted(mdir.glob("*.json")):
        name = p.stem
        if name in skip:
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        series_list = verdict.series_points(raw)
        if not series_list:
            continue
        is_counter = name.endswith("_count") or name.endswith("_total")

        # Aggregate across label sets per timestamp (sum gauges/rates per scrape tick).
        by_tick = {}
        for _, pts in series_list:
            pts_sorted = sorted(pts, key=lambda x: x[0])
            if is_counter:
                prev_t, prev_v = None, None
                for t_eng, val in pts_sorted:
                    if prev_t is not None and t_eng > prev_t:
                        dt = (t_eng - prev_t) / 1000.0
                        dv = max(0.0, val - prev_v)
                        t_host = t_eng - offset
                        tick = round((t_host - t0) / 1000.0)
                        by_tick[tick] = by_tick.get(tick, 0.0) + (dv / dt)
                    prev_t, prev_v = t_eng, val
            else:
                for t_eng, val in pts_sorted:
                    t_host = t_eng - offset
                    tick = round((t_host - t0) / 1000.0)
                    by_tick[tick] = by_tick.get(tick, 0.0) + val

        bin_vals = [[] for _ in range(n_bins)]
        in_window_pts = []
        for tick, val in sorted(by_tick.items()):
            if 0 <= tick < duration_s:
                in_window_pts.append((tick, val))
                idx = min(n_bins - 1, max(0, int(tick // bucket_s)))
                bin_vals[idx].append(val)

        if not in_window_pts:
            continue

        values = [_r(max(vs), 2) if vs else None for vs in bin_vals]
        cap = caps.get(name)
        only_vals = [v for _, v in in_window_pts]
        sat_ticks = [t for t, v in in_window_pts if cap is not None and cap > 0 and v >= cap * 0.98]

        label = name.replace("_", " ")
        unit = "req/s" if is_counter else "count"
        metrics_series[name] = {
            "label": label,
            "unit": unit,
            "cap": _r(cap, 2) if cap is not None else None,
            "values": values,
        }
        metrics_peaks[name] = {
            "min": _r(min(only_vals), 2),
            "mean": _r(statistics.fmean(only_vals), 2),
            "max": _r(max(only_vals), 2),
            "cap": _r(cap, 2) if cap is not None else None,
            "saturated_s": len(sat_ticks) if cap is not None else None,
            "first_saturated_s": sat_ticks[0] if sat_ticks else None,
            "last_saturated_s": sat_ticks[-1] if sat_ticks else None,
        }

    return metrics_series, metrics_peaks


def _extract_container_stats(rd, rep, duration_s, bucket_s, budgets):
    """Extract per-role CPU% and Memory MiB time-series from repeats/<n>/metrics/docker-stats.jsonl."""
    path = rd / "metrics" / "docker-stats.jsonl"
    t0 = rep.get("t0_ms")
    if not path.is_file() or t0 is None:
        return {}, {}
    n_bins = max(1, int(math.ceil(duration_s / bucket_s)))
    by_role = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            s = json.loads(line)
            rel_s = (s["t"] - t0) / 1000.0
            if rel_s < 0 or rel_s >= duration_s:
                continue
            role = _container_role(s["name"])
            idx = min(n_bins - 1, max(0, int(rel_s // bucket_s)))
            used_mib, _ = _parse_mem_mib(s.get("mem"))
            entry = by_role.setdefault(role, {"cpu": [[] for _ in range(n_bins)], "mem": [[] for _ in range(n_bins)],
                                              "all_cpu": [], "all_mem": []})
            cpu = s.get("cpu")
            if isinstance(cpu, (int, float)):
                entry["cpu"][idx].append(float(cpu))
                entry["all_cpu"].append(float(cpu))
            if used_mib is not None:
                entry["mem"][idx].append(used_mib)
                entry["all_mem"].append(used_mib)
    except (OSError, ValueError):
        return {}, {}

    containers = {}
    peaks = {}
    for role in sorted(by_role):
        e = by_role[role]
        b = budgets.get(role) or {}
        cpu_budget = b.get("cpus") * 100 if b.get("cpus") is not None else None
        mem_budget = b.get("memory_mib")
        containers[role] = {
            "cpu_budget_pct": _r(cpu_budget, 1) if cpu_budget is not None else None,
            "mem_budget_mib": _r(mem_budget, 1) if mem_budget is not None else None,
            "cpu_pct": [_r(statistics.fmean(vs), 2) if vs else None for vs in e["cpu"]],
            "mem_mib": [_r(max(vs), 1) if vs else None for vs in e["mem"]],
        }
        peaks[role] = {
            "cpu_mean_pct": _r(statistics.fmean(e["all_cpu"]), 2) if e["all_cpu"] else None,
            "cpu_max_pct": _r(max(e["all_cpu"]), 2) if e["all_cpu"] else None,
            "mem_max_mib": _r(max(e["all_mem"]), 1) if e["all_mem"] else None,
        }
    return containers, peaks


def _extract_repeat(run_dir, r_summary, rep_doc, duration_s, budgets, compact):
    n = r_summary["n"]
    rd = run_dir / "repeats" / str(n)
    rep = rep_doc or {}
    t0 = rep.get("t0_ms")

    slo_raw = (rep.get("verdicts") or {}).get("slo")
    slo_detail = None
    if slo_raw:
        slo_detail = {
            "budget_ms": slo_raw.get("budget_ms"),
            "threshold": slo_raw.get("threshold"),
            "issued": slo_raw.get("issued"),
            "status_201": slo_raw.get("status_201"),
            "in_budget_201": slo_raw.get("in_budget_201"),
            "in_budget_ratio": _r(slo_raw.get("in_budget_ratio"), 4),
            "p50_201_ms": _r(slo_raw.get("p50_201_ms"), 1),
            "p99_201_ms": _r(slo_raw.get("p99_201_ms"), 1),
            "k6_timeouts": slo_raw.get("k6_timeouts"),
            "client_errors": slo_raw.get("client_errors"),
            "cut_off": slo_raw.get("cut_off"),
            "segments": slo_raw.get("segments") or {},
        }

    # Actual fault windows relative to t0
    faults_actual = []
    for f in rep.get("faults") or []:
        if f.get("kind") == "fault-apply":
            faults_actual.append({
                "target": f.get("target"),
                "action": f.get("action"),
                "value_ms": f.get("value_ms"),
                "apply_rel_s": _r((f["confirmed_ms"] - t0) / 1000.0, 2) if t0 is not None and f.get("confirmed_ms") else None,
                "remove_rel_s": None,
                "apply_drift_ms": _r(f["confirmed_ms"] - f["planned_ms"], 1) if f.get("confirmed_ms") and f.get("planned_ms") else None,
                "remove_drift_ms": None,
            })
        elif f.get("kind") == "fault-remove" and faults_actual:
            for item in reversed(faults_actual):
                if item["target"] == f.get("target") and item["remove_rel_s"] is None:
                    item["remove_rel_s"] = _r((f["confirmed_ms"] - t0) / 1000.0, 2) if t0 is not None and f.get("confirmed_ms") else None
                    item["remove_drift_ms"] = _r(f["confirmed_ms"] - f["planned_ms"], 1) if f.get("confirmed_ms") and f.get("planned_ms") else None
                    break

    k6_series, k6_summary = _extract_k6_timeseries(rd, rep, duration_s, BUCKET_S)
    prom_series, prom_peaks = _extract_prom_metrics(rd, rep, duration_s, BUCKET_S)
    cont_series, cont_peaks = _extract_container_stats(rd, rep, duration_s, BUCKET_S, budgets)

    has_ts = bool(k6_series or prom_series or cont_series)
    ts_summary = {
        "available": has_ts,
        **k6_summary,
        "metrics_peaks": prom_peaks,
        "containers_peaks": cont_peaks,
    }
    ts_full = None
    if has_ts and not compact:
        n_bins = max(1, int(math.ceil(duration_s / BUCKET_S)))
        ts_full = {
            "bucket_s": BUCKET_S,
            "duration_s": duration_s,
            "t": [i * BUCKET_S for i in range(n_bins)],
            "requests": k6_series,
            "metrics": prom_series,
            "containers": cont_series,
        }

    return {
        "n": n,
        "completion": r_summary["completion"],
        "validity": r_summary["validity"],
        "correctness": r_summary.get("correctness"),
        "slo": r_summary.get("slo"),
        "exclusion": list(r_summary.get("exclusion") or []),
        "values": dict(rep.get("values") or {}),
        "slo_detail": slo_detail,
        "recovery": rep.get("recovery"),
        "faults_actual": faults_actual,
        "observability_usage": rep.get("observability_usage") or {},
        "timeseries_summary": ts_summary,
        "timeseries": ts_full,
    }


def _segment_medians(repeats_data):
    """Compute median per-segment metrics across complete & valid repeats."""
    valid_reps = [r for r in repeats_data if r["completion"] == "complete" and r["validity"] == "valid"]
    out = {}
    for seg_name in ("before", "during", "after"):
        segs = [((r.get("slo_detail") or {}).get("segments") or {}).get(seg_name) for r in valid_reps]
        segs = [s for s in segs if s]
        if not segs:
            continue
        out[seg_name] = {
            "in_budget_ratio": _r(_median([s.get("in_budget_ratio") for s in segs]), 4),
            "p99_201_ms": _r(_median([s.get("p99_201_ms") for s in segs]), 1),
            "p50_201_ms": _r(_median([s.get("p50_201_ms") for s in segs]), 1),
            "k6_timeouts": _r(_median([s.get("k6_timeouts") for s in segs]), 1),
            "issued": _r(_median([s.get("issued") for s in segs]), 0),
            "n": len(segs),
        }
    return out


def _choose_representative_repeat(repeats_data, agg_p99):
    """Pick the complete & valid repeat whose 201 p99 is closest to the run median."""
    valid = [r for r in repeats_data if r["completion"] == "complete" and r["validity"] == "valid"]
    pool = valid or [r for r in repeats_data if r["completion"] == "complete"] or repeats_data
    if not pool:
        return None
    if agg_p99 is None:
        return pool[0]["n"]
    with_p99 = [r for r in pool if (r.get("values") or {}).get("p99_201_ms") is not None]
    if not with_p99:
        return pool[0]["n"]
    return min(with_p99, key=lambda r: (abs(r["values"]["p99_201_ms"] - agg_p99), r["n"]))["n"]


def _config_map_for_run(d):
    """Return safe sorted config dict for one run from resolved settings or inputs/impl.yaml."""
    run = d["run"]
    for n in sorted(d["repeats"]):
        res = ((d["repeats"][n].get("app") or {}).get("resolved")) or {}
        if res:
            return {k: str(v) for k, v in sorted(res.items()) if not SECRET_KEY_RE.search(k)}
    impl_yaml = _safe_yaml(d["dir"] / "inputs" / "problems" / run["problem"] / "impls" / run["impl"] / "impl.yaml")
    if impl_yaml and isinstance(impl_yaml.get("env"), dict):
        skip_env = {"CHAOS_RUN_ID", "CHAOS_REPEAT", "OTLP_ENDPOINT", "DB_URL", "DB_USER", "DB_PASSWORD", "LOOKUP_BASE_URL"}
        return {k: str(v) for k, v in sorted(impl_yaml["env"].items()) if k not in skip_env and not SECRET_KEY_RE.search(k)}
    return {}


def _build_config_diff(loaded):
    """Split configuration keys into varying (highlighted) and common (collapsible)."""
    maps = []
    for i, d in enumerate(loaded):
        label = d["run"]["impl"]
        if any(m[0] == label for m in maps):
            label = f'{label} ({d["run"]["run_id"][-6:]})'
        maps.append((label, _config_map_for_run(d)))

    all_keys = sorted({k for _, m in maps for k in m})
    varying, common = [], []
    if len(maps) == 1:
        label, m = maps[0]
        for k in all_keys:
            if k.startswith("chaos.") or "LOOKUP" in k or "IMPL" in k:
                varying.append({"key": k, "values": {label: m[k]}})
            else:
                common.append({"key": k, "value": m[k]})
    else:
        for k in all_keys:
            vals = {label: m.get(k) for label, m in maps}
            if len(set(vals.values())) > 1:
                varying.append({"key": k, "values": vals})
            else:
                common.append({"key": k, "value": next(iter(vals.values()))})
    return {"varying": varying, "common": common}


def _extract_background(loaded):
    """Extract problem/scenario context, workload, faults, SLO, budgets, and config diff from inputs/."""
    first = loaded[0]
    run = first["run"]
    pdir = first["dir"] / "inputs" / "problems" / run["problem"]
    sdir = pdir / "scenarios" / run["scenario"]

    prob_yaml = _safe_yaml(pdir / "problem.yaml")
    scen_yaml = _safe_yaml(sdir / "scenario.yaml")
    source_available = bool(prob_yaml or scen_yaml)

    prob_secs = _parse_md_sections(pdir / "README.md")
    scen_secs = _parse_md_sections(sdir / "README.md")

    scenario_brief = {}
    scen_title = _md_title(sdir / "README.md")
    if scen_title:
        scenario_brief["scenario_title"] = scen_title
    for key, src, heading in (
        ("problem_context", prob_secs, "업무 상황"),
        ("scenario_situation", scen_secs, "상황"),
        ("scenario_clear_criteria", scen_secs, "클리어 조건"),
        ("scenario_sub_goals", scen_secs, "보조 목표"),
        ("scenario_blind_spots", scen_secs, "보여 주지 못하는 것"),
    ):
        val = _clean_md(src.get(heading))
        if val:
            scenario_brief[key] = val

    workload = dict((scen_yaml or {}).get("workload") or (run["identity"].get("comparison") or {}).get("workload") or {})
    workload.pop("script", None)

    faults = list((scen_yaml or {}).get("faults") or [])
    slo = (prob_yaml or {}).get("slo")
    if slo is None:
        for rep in first["repeats"].values():
            s = (rep.get("verdicts") or {}).get("slo") or {}
            if "budget_ms" in s and "threshold" in s:
                slo = {"budget_ms": s["budget_ms"], "success_ratio": s["threshold"]}
                break
    recovery = (prob_yaml or {}).get("recovery")
    budgets = dict(((run["identity"].get("conditions") or {}).get("budgets")) or {})

    return {
        "source_available": source_available,
        "problem_description": (prob_yaml or {}).get("description"),
        "scenario_brief": scenario_brief,
        "workload": workload,
        "faults": faults,
        "slo": slo,
        "recovery": recovery,
        "budgets": budgets,
        "config_diff": _build_config_diff(loaded),
    }


def _extract_impl_readme(d):
    run = d["run"]
    p = d["dir"] / "inputs" / "problems" / run["problem"] / "impls" / run["impl"] / "README.md"
    secs = _parse_md_sections(p)
    if not secs:
        return None
    out = {}
    for key, heading in (
        ("goal", "겨냥하는 요구사항"),
        ("why", "왜 이 방식인가"),
        ("mechanism", "작동 원리"),
        ("limits", "해결하는 것과 해결하지 못하는 것"),
    ):
        val = _clean_md(secs.get(heading), max_chars=700)
        if val:
            out[key] = val
    return out or None


def _build_comparison(runs_data, cross_env):
    """Build comparison table + deltas for same-env multi-run reports. Returns None for single or cross-env."""
    if len(runs_data) < 2 or cross_env:
        return None
    base = runs_data[0]
    metrics_rows = []
    for key, label, unit, lower_is_better in METRIC_META:
        base_m = (base["aggregate"].get("metrics") or {}).get(key) or {}
        base_val = base_m.get("median")
        rows = []
        for idx, r in enumerate(runs_data):
            m = (r["aggregate"].get("metrics") or {}).get(key) or {}
            val = m.get("median")
            delta = None
            delta_pct = None
            if idx > 0 and base_val is not None and val is not None:
                delta = _r(val - base_val, 4 if unit == "ratio" else 2)
                if base_val != 0:
                    delta_pct = _r((val - base_val) / abs(base_val) * 100.0, 1)
            rows.append({
                "run_id": r["run_id"],
                "impl": r["impl"],
                "median": _r(val, 4 if unit == "ratio" else 2),
                "cv": _r(m.get("cv"), 3),
                "n": m.get("n"),
                "investigate": bool(m.get("investigate")),
                "delta": delta,
                "delta_pct": delta_pct,
            })
        metrics_rows.append({
            "key": key,
            "label": label,
            "unit": unit,
            "lower_is_better": lower_is_better,
            "rows": rows,
        })

    # Segments comparison (before / during / after, or measured when no fault segments exist)
    has_segs = any(bool(r["segment_medians"]) for r in runs_data)
    segments_out = []
    if has_segs:
        for seg in ("before", "during", "after"):
            srows = []
            for r in runs_data:
                sm = r["segment_medians"].get(seg) or {}
                srows.append({
                    "run_id": r["run_id"],
                    "impl": r["impl"],
                    "in_budget_ratio_median": sm.get("in_budget_ratio"),
                    "p99_201_ms_median": sm.get("p99_201_ms"),
                    "p50_201_ms_median": sm.get("p50_201_ms"),
                    "k6_timeouts_median": sm.get("k6_timeouts"),
                })
            segments_out.append({"segment": seg, "rows": srows})
    else:
        srows = []
        for r in runs_data:
            agg_m = r["aggregate"].get("metrics") or {}
            valid_reps = [x for x in r["repeats"] if x["completion"] == "complete" and x["validity"] == "valid"]
            to_vals = [(x.get("slo_detail") or {}).get("k6_timeouts") for x in valid_reps]
            srows.append({
                "run_id": r["run_id"],
                "impl": r["impl"],
                "in_budget_ratio_median": _r((agg_m.get("in_budget_ratio") or {}).get("median"), 4),
                "p99_201_ms_median": _r((agg_m.get("p99_201_ms") or {}).get("median"), 1),
                "p50_201_ms_median": _r((agg_m.get("p50_201_ms") or {}).get("median"), 1),
                "k6_timeouts_median": _r(_median(to_vals), 1),
            })
        segments_out.append({"segment": "measured", "rows": srows})

    return {
        "baseline_run_id": base["run_id"],
        "baseline_impl": base["impl"],
        "metrics": metrics_rows,
        "segments": segments_out,
    }


def build_report_data(loaded, cross_env=False, compact=False):
    """Transform loaded runs into schema-validated report-data dict (deterministic)."""
    first = loaded[0]["run"]
    background = _extract_background(loaded)
    duration_s = float(background["workload"].get("measured_s") or 120)
    budgets = background["budgets"]

    runs_out = []
    for d in loaded:
        run = d["run"]
        ident = run["identity"]
        app_img = (ident.get("images") or {}).get("app") or {}
        repeats_out = [
            _extract_repeat(d["dir"], r_sum, d["repeats"].get(r_sum["n"]), duration_s, budgets, compact)
            for r_sum in run["repeats"]
        ]
        agg = run["aggregate"]
        agg_p99 = ((agg.get("metrics") or {}).get("p99_201_ms") or {}).get("median")
        rep_n = _choose_representative_repeat(repeats_out, agg_p99)
        seg_meds = _segment_medians(repeats_out)
        if compact:
            # Keep detailed timeseries_summary on the representative repeat only to minimize LLM tokens.
            for rep_item in repeats_out:
                rep_item["slo_detail"] = None
                if rep_item["n"] != rep_n:
                    rep_item["timeseries_summary"] = {"available": rep_item["timeseries_summary"]["available"], "omitted_in_compact": True}
        runs_out.append({
            "run_id": run["run_id"],
            "impl": run["impl"],
            "impl_description": run.get("impl_description") or "",
            "impl_extra_dependencies": list(run.get("impl_extra_dependencies") or []),
            "impl_readme_summary": _extract_impl_readme(d),
            "exit_code": run["exit_code"],
            "error": run.get("error"),
            "live_status": run["live_status"],
            "live_reasons": list(run.get("live_reasons") or []),
            "reproduce_cmd": f'uv run chaos run {run["problem"]}/{run["scenario"]} --impl {run["impl"]}',
            "identity": {
                "engine": ident.get("engine") or {},
                "harness": ident.get("harness") or {},
                "app_image_id": app_img.get("image_id"),
                "app_dirty": bool(app_img.get("dirty")),
                "comparison": ident.get("comparison") or {},
            },
            "aggregate": agg,
            "segment_medians": seg_meds,
            "representative_repeat": rep_n,
            "predict": d["predict"],
            "observability_note": run.get("observability_note") or (
                "The observability stack stays up for the whole run, so its backend state carries over between repeats "
                "and repeat order is not fully neutral."
            ),
            "repeats": repeats_out,
        })

    doc = {
        "schema_version": 1,
        "renderer_version": RENDERER_VERSION,
        "compact": bool(compact),
        "problem": first["problem"],
        "scenario": first["scenario"],
        "cross_env": bool(cross_env),
        "target_run_ids": [r["run_id"] for r in runs_out],
        "background": background,
        "comparison": _build_comparison(runs_out, cross_env),
        "runs": runs_out,
    }
    errs = schema_errors("report-data", doc)
    if errs:
        raise ReportError(f"internal report-data schema violation: {'; '.join(errs)}")
    return doc
