"""Report (AC-35, AC-39, AC-40, AC-41) and clean argument handling (AC-12)."""
import copy
import json
import shutil

import pytest

from chaos.cli import main
from chaos.report import render_runs

BASE_RUN = {
    "schema_version": 1, "run_id": "20261031-000000-external-api-api-slow-naive-aaaaaa", "problem": "external-api", "scenario": "api-slow",
    "impl": "naive", "impl_description": "waits long", "impl_extra_dependencies": [], "exit_code": 0, "error": None,
    "repeats": [{"n": i, "completion": "complete", "validity": "valid", "correctness": "pass", "slo": "missed", "exclusion": []} for i in range(1, 6)],
    "aggregate": {"planned": 5, "executed": 5, "complete": 5, "valid": 5, "not_full_five": False, "excluded": [],
                  "metrics": {"p99_201_ms": {"label": "median of per-repeat 201 p99 (ms)", "median": 812.0, "cv": 0.2, "n": 5, "investigate": True}}},
    "identity": {"engine": {"product": "OrbStack", "server_version": "29", "os_type": "linux", "architecture": "aarch64", "cpus": 10, "memory_bytes": 8 << 30},
                 "comparison": {"scenario_sha256": "s", "problem_sha256": "p", "workload": {"rate": 50}, "seed": 42, "contract": {"version": 1, "sha256": "c"}},
                 "harness": {"commit": "abc", "dirty": True}},
    "live_status": "ok", "live_reasons": [], "cleanup": {"ok": True, "left": []}, "predict": None,
}


def make_run(root, run_id=None, impl="naive", **changes):
    run = copy.deepcopy(BASE_RUN)
    run.update(changes)
    run["impl"] = impl
    run["run_id"] = run_id or run["run_id"].replace("naive", impl)
    d = root / "results" / run["run_id"]
    (d / "repeats/1").mkdir(parents=True)
    (d / "run.json").write_text(json.dumps(run))
    (d / "repeats/1/repeat.json").write_text(json.dumps({"schema_version": 1, "n": 1, "phases": [], "verdicts": {
        k: {"value": v, "reasons": []} for k, v in (("completion", "complete"), ("validity", "valid"), ("correctness", "pass"), ("slo", "missed"))},
        "recovery": {"applicable": True, "time_to_recovery_ms": 994}, "observability_usage": {"alloy": {"cpu_mean_pct": 3.0}}}))
    return d


def test_report_reproduces_run_report_and_leaves_results_alone(repo, capsys):
    d = make_run(repo)
    (d / "report.html").write_text(render_runs([d]), encoding="utf-8")
    before = {p: p.read_bytes() for p in d.rglob("*") if p.is_file()}
    assert main(["report", str(d.relative_to(repo))]) == 0
    out = capsys.readouterr().out.strip()
    assert out.startswith("reports/") and out.endswith(".html")
    assert (repo / out).read_bytes() == (d / "report.html").read_bytes()
    assert {p: p.read_bytes() for p in d.rglob("*") if p.is_file()} == before
    assert main(["report", str(d)]) == 0
    assert len(list((repo / "reports").iterdir())) == 2  # never overwritten


def test_report_contents(repo):
    d = make_run(repo, aggregate=dict(BASE_RUN["aggregate"], valid=3, not_full_five=True,
                                      excluded=[{"n": 4, "reasons": ["dropped_iterations=3"]}]),
                 impl_extra_dependencies=[{"name": "cache", "budget": {"cpus": 0.5, "memory_mib": 256}}])
    (d / "inputs/predict").mkdir(parents=True)
    (d / "inputs/predict/p.md").write_text("threads will run out")
    run = json.loads((d / "run.json").read_text())
    run["predict"] = "inputs/predict/p.md"
    (d / "run.json").write_text(json.dumps(run))
    html = render_runs([d])
    for s in ("완전한 5회 결과 아님", "조사 신호", "threads will run out", "waits long", "cache (0.5 CPU / 256 MiB)",
              "observability stack stays up", "uv run chaos run external-api/api-slow --impl naive", "(dirty)", "not applicable"):
        assert s in html, s
    assert "/Users/" not in html and str(repo) not in html


def test_same_layout_for_partial_runs(repo):
    d = make_run(repo, exit_code=3, error="interrupted",
                 repeats=[{"n": 1, "completion": "incomplete", "validity": "unknown", "exclusion": ["run stopped"]}] +
                         [{"n": i, "completion": "not-run", "validity": "unknown", "exclusion": ["not run"]} for i in range(2, 6)])
    html = render_runs([d])
    assert "not-run" in html and "interrupted" in html


def test_compare_same_identity(repo, capsys):
    a, b = make_run(repo), make_run(repo, impl="timeout")
    assert main(["report", str(a), str(b)]) == 0
    html = (repo / capsys.readouterr().out.strip()).read_text()
    assert "Comparison" in html and html.count("<h2>") >= 3


def test_compare_refuses_different_identity(repo, capsys):
    a = make_run(repo)
    ident = copy.deepcopy(BASE_RUN["identity"])
    ident["comparison"]["seed"] = 7
    b = make_run(repo, impl="timeout", identity=ident)
    assert main(["report", str(a), str(b)]) == 2
    assert "comparison identity" in capsys.readouterr().err
    assert main(["report", str(a), str(b), "--allow-cross-env"]) == 2


def test_cross_env_only_with_flag_and_never_ranked(repo, capsys):
    a = make_run(repo)
    ident = copy.deepcopy(BASE_RUN["identity"])
    ident["engine"]["product"] = "Docker Desktop"
    b = make_run(repo, impl="timeout", identity=ident)
    assert main(["report", str(a), str(b)]) == 2
    capsys.readouterr()
    assert main(["report", str(a), str(b), "--allow-cross-env"]) == 0
    html = (repo / capsys.readouterr().out.strip()).read_text()
    assert "No winner or ranking" in html and "<h2>Comparison</h2>" not in html


def test_report_errors(repo):
    assert main(["report", "results/nope"]) == 2
    d = make_run(repo)
    bad = json.loads((d / "run.json").read_text())
    bad["schema_version"] = 99
    (d / "run.json").write_text(json.dumps(bad))
    assert main(["report", str(d)]) == 2
    bad["schema_version"] = 1
    bad["exit_code"] = "zero"
    (d / "run.json").write_text(json.dumps(bad))
    assert main(["report", str(d)]) == 2


def test_clean_rejects_malformed_run_id(repo, capsys):
    assert main(["clean", "--run", "../../etc"]) == 2
    assert "malformed run id" in capsys.readouterr().err


def _valid_analysis(run_ids):
    return {
        "schema_version": 1,
        "target_run_ids": list(run_ids),
        "executive_summary": "timeout cuts lookup wait at 300ms and prevents thread exhaustion.",
        "key_findings": [
            {"title": "Thread pool protected", "evidence": "busy <= 15/50", "explanation": "300ms deadline caps concurrency."},
        ],
        "impl_tradeoffs": [
            {"impl": "naive", "strength": "simple", "weakness": "exhausts threads", "when_to_use": "baseline only"},
        ],
        "follow_up_answers": [
            {"question": "Does deadline protect after-fault?", "status": "answered", "answer": "Yes, ratio > 0.99."},
        ],
        "limitations_and_next": ["Test 300-500ms boundary latency."],
    }


def _populate_rich_run(d, impl="naive", deadline=None, latency_ms=2000):
    """Add inputs/, k6/measured.jsonl, metrics/*.json, and docker-stats.jsonl to a run fixture."""
    pdir = d / "inputs/problems/external-api"
    (pdir / "scenarios/api-slow").mkdir(parents=True, exist_ok=True)
    (pdir / f"impls/{impl}").mkdir(parents=True, exist_ok=True)
    (pdir / "problem.yaml").write_text(
        "contract_version: 1\nid: external-api\ndescription: 주문 API가 외부 상품 API를 호출한다.\n"
        "slo: {budget_ms: 500, success_ratio: 0.99}\nrecovery: {interval_s: 1, max_s: 60, consecutive: 5}\n",
        encoding="utf-8",
    )
    (pdir / "README.md").write_text("# external-api\n\n## 업무 상황\n\n외부 lookup 호출 후 주문을 저장한다.\n", encoding="utf-8")
    (pdir / "scenarios/api-slow/scenario.yaml").write_text(
        "contract_version: 1\nid: api-slow\nproblem: external-api\n"
        "workload: {script: ../../k6/orders.js, rate: 50, warmup_s: 30, measured_s: 120, graceful_stop_s: 20, timeout_s: 15, seed: 42}\n"
        f"faults: [{{target: lookup, action: latency, value_ms: {latency_ms}, apply_at_s: 40, remove_at_s: 80}}]\n",
        encoding="utf-8",
    )
    (pdir / "scenarios/api-slow/README.md").write_text(
        "# api-slow\n\n### 상황\n\n40초 동안 lookup이 느려진다.\n\n### 보조 목표\n\n장애 전후 정상.\n",
        encoding="utf-8",
    )
    (pdir / f"impls/{impl}/README.md").write_text(
        f"# {impl}\n\n## 작동 원리\n\n{impl} 정책으로 lookup을 호출한다.\n",
        encoding="utf-8",
    )

    rep_p = d / "repeats/1/repeat.json"
    rep = json.loads(rep_p.read_text(encoding="utf-8"))
    t0 = 1_700_000_000_000.0
    rep["t0_ms"] = t0
    rep["clock_start"] = {"offset_ms": 0.0, "rtt_ms": 1.0}
    rep["app"] = {
        "image_id": "sha256:abc",
        "resolved": {
            "chaos.impl": impl,
            "chaos.lookup.response-timeout-ms": "300" if deadline else "10000",
            "chaos.lookup.deadline-ms": str(deadline) if deadline else "none",
            "server.tomcat.threads.max": "50",
            "spring.datasource.hikari.maximum-pool-size": "10",
        },
    }
    rep["faults"] = [
        {"kind": "fault-apply", "target": "lookup", "action": "latency", "value_ms": latency_ms,
         "planned_ms": t0 + 40_000, "confirmed_ms": t0 + 40_050},
        {"kind": "fault-remove", "target": "lookup", "action": "latency", "value_ms": latency_ms,
         "planned_ms": t0 + 80_000, "confirmed_ms": t0 + 80_050},
    ]
    rep["verdicts"]["slo"].update(
        budget_ms=500, threshold=0.99, issued=6, status_201=4, in_budget_201=4, in_budget_ratio=0.6667,
        p50_201_ms=5.0, p99_201_ms=100.0 if deadline else 9000.0, k6_timeouts=0 if deadline else 2,
        client_errors=0, cut_off=0,
        segments={
            "before": {"issued": 2, "status_201": 2, "in_budget_201": 2, "in_budget_ratio": 1.0, "p50_201_ms": 4.0, "p99_201_ms": 10.0, "k6_timeouts": 0},
            "during": {"issued": 2, "status_201": 0, "in_budget_201": 0, "in_budget_ratio": 0.0, "p50_201_ms": None, "p99_201_ms": None, "k6_timeouts": 0 if deadline else 2},
            "after": {"issued": 2, "status_201": 2, "in_budget_201": 2, "in_budget_ratio": 1.0, "p50_201_ms": 5.0, "p99_201_ms": 12.0, "k6_timeouts": 0},
        },
    )
    rep["values"] = {"in_budget_ratio": 0.6667, "p99_201_ms": 100.0 if deadline else 9000.0, "p50_201_ms": 5.0,
                     "time_to_recovery_ms": 900.0, "ambiguous": 0, "violations": 0}
    rep_p.write_text(json.dumps(rep), encoding="utf-8")

    # k6 measured.jsonl
    (d / "repeats/1/k6").mkdir(parents=True, exist_ok=True)
    k6_lines = [
        {"k": "issue", "id": "r1", "cohort": "measured", "n": 0, "issued": t0 + 5_000, "req": {}},
        {"k": "done", "id": "r1", "cohort": "measured", "done": t0 + 5_010, "status": 201, "error_code": 0},
        {"k": "issue", "id": "r2", "cohort": "measured", "n": 1, "issued": t0 + 50_000, "req": {}},
        {"k": "done", "id": "r2", "cohort": "measured", "done": t0 + 50_305, "status": 504 if deadline else 0,
         "error_code": 0 if deadline else 1050},
        {"k": "issue", "id": "r3", "cohort": "measured", "n": 2, "issued": t0 + 95_000, "req": {}},
        {"k": "done", "id": "r3", "cohort": "measured", "done": t0 + 95_012, "status": 201, "error_code": 0},
    ]
    (d / "repeats/1/k6/measured.jsonl").write_text("\n".join(json.dumps(x) for x in k6_lines) + "\n", encoding="utf-8")

    # metrics/*.json and docker-stats.jsonl
    mdir = d / "repeats/1/metrics"
    mdir.mkdir(parents=True, exist_ok=True)
    busy_val = "15" if deadline else "50"
    (mdir / "tomcat_threads_config_max_threads.json").write_text(
        json.dumps([{"metric": {}, "values": [[t0 / 1000 + 50, "50"]]}]), encoding="utf-8"
    )
    (mdir / "tomcat_threads_busy_threads.json").write_text(
        json.dumps([{"metric": {}, "values": [[t0 / 1000 + 10, "2"], [t0 / 1000 + 50, busy_val], [t0 / 1000 + 95, "2"]]}]),
        encoding="utf-8",
    )
    (mdir / "docker-stats.jsonl").write_text(
        json.dumps({"t": t0 + 50_000, "name": "chaos-aaaaaa-r1-app-1", "cpu": 42.5, "mem": "180MiB / 512MiB"}) + "\n",
        encoding="utf-8",
    )


def test_json_and_compact_modes_and_out_no_overwrite(repo, capsys):
    a, b = make_run(repo), make_run(repo, impl="timeout")
    _populate_rich_run(a, impl="naive", deadline=None)
    _populate_rich_run(b, impl="timeout", deadline=300)

    # Full JSON
    assert main(["report", str(a), str(b), "--json"]) == 0
    full_path = repo / capsys.readouterr().out.strip()
    assert full_path.suffix == ".json"
    full_doc = json.loads(full_path.read_text(encoding="utf-8"))
    assert full_doc["compact"] is False
    assert full_doc["runs"][0]["repeats"][0]["timeseries"] is not None
    assert full_doc["runs"][0]["repeats"][0]["timeseries"]["bucket_s"] == 2
    assert any(x["key"] == "chaos.lookup.deadline-ms" for x in full_doc["background"]["config_diff"]["varying"])
    assert any(x["key"] == "server.tomcat.threads.max" for x in full_doc["background"]["config_diff"]["common"])
    # naive hit saturation (50/50) while timeout did not
    assert full_doc["runs"][0]["repeats"][0]["timeseries_summary"]["metrics_peaks"]["tomcat_threads_busy_threads"]["saturated_s"] == 1
    assert full_doc["runs"][1]["repeats"][0]["timeseries_summary"]["metrics_peaks"]["tomcat_threads_busy_threads"]["saturated_s"] == 0

    # Compact JSON omits raw timeseries arrays but keeps summaries
    out_file = repo / "docs/reports/compact.json"
    assert main(["report", str(a), str(b), "--json", "--compact", "--out", str(out_file)]) == 0
    assert capsys.readouterr().out.strip() == "docs/reports/compact.json"
    compact_doc = json.loads(out_file.read_text(encoding="utf-8"))
    assert compact_doc["compact"] is True
    assert compact_doc["runs"][0]["repeats"][0]["timeseries"] is None
    assert compact_doc["runs"][0]["repeats"][0]["timeseries_summary"]["available"] is True
    assert len(out_file.read_bytes()) < len(full_path.read_bytes())

    # Refuses to overwrite existing --out
    assert main(["report", str(a), str(b), "--json", "--out", str(out_file)]) == 2
    assert "already exists" in capsys.readouterr().err

    # Invalid flag combinations rejected with exit 2
    assert main(["report", str(a), "--compact"]) == 2
    assert "--compact requires --json" in capsys.readouterr().err


def test_analysis_merge_validation_and_determinism(repo, capsys):
    a, b = make_run(repo), make_run(repo, impl="timeout")
    run_ids = [a.name, b.name]
    ap = repo / "analysis.json"
    ap.write_text(json.dumps(_valid_analysis(run_ids)), encoding="utf-8")

    # Valid merge is deterministic and includes AI narrative without external URLs
    assert main(["report", str(a), str(b), "--analysis", str(ap)]) == 0
    p1 = repo / capsys.readouterr().out.strip()
    assert main(["report", str(a), str(b), "--analysis", str(ap)]) == 0
    p2 = repo / capsys.readouterr().out.strip()
    html = p1.read_text(encoding="utf-8")
    assert p1.read_bytes() == p2.read_bytes()
    assert "timeout cuts lookup wait at 300ms" in html
    assert "Thread pool protected" in html
    html_no_svg_ns = html.replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in html_no_svg_ns and "http://" not in html_no_svg_ns

    # Order-independent target_run_ids accepted; mismatched set rejected
    ap_rev = repo / "analysis-rev.json"
    ap_rev.write_text(json.dumps(_valid_analysis(list(reversed(run_ids)))), encoding="utf-8")
    assert main(["report", str(a), str(b), "--analysis", str(ap_rev)]) == 0
    capsys.readouterr()

    ap_wrong = repo / "analysis-wrong.json"
    ap_wrong.write_text(json.dumps(_valid_analysis([a.name])), encoding="utf-8")
    assert main(["report", str(a), str(b), "--analysis", str(ap_wrong)]) == 2
    assert "do not match" in capsys.readouterr().err

    # Extra numeric override field rejected by schema (D-9 #1)
    bad = _valid_analysis(run_ids)
    bad["override_p99_ms"] = 1
    ap_bad = repo / "analysis-bad.json"
    ap_bad.write_text(json.dumps(bad), encoding="utf-8")
    assert main(["report", str(a), str(b), "--analysis", str(ap_bad)]) == 2
    assert "schema violation" in capsys.readouterr().err

    # --analysis with --json rejected
    assert main(["report", str(a), str(b), "--json", "--analysis", str(ap)]) == 2
    capsys.readouterr()


def test_cross_env_suppresses_comparison_and_deltas(repo, capsys):
    a = make_run(repo)
    ident = copy.deepcopy(BASE_RUN["identity"])
    ident["engine"]["product"] = "Docker Desktop"
    b = make_run(repo, impl="timeout", identity=ident)
    assert main(["report", str(a), str(b), "--allow-cross-env", "--json", "--compact"]) == 0
    doc = json.loads((repo / capsys.readouterr().out.strip()).read_text(encoding="utf-8"))
    assert doc["cross_env"] is True
    assert doc["comparison"] is None
    assert main(["report", str(a), str(b), "--allow-cross-env"]) == 0
    html = (repo / capsys.readouterr().out.strip()).read_text(encoding="utf-8")
    assert "No winner or ranking" in html
    assert 'class="delta ' not in html

