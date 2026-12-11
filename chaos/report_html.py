"""Self-contained HTML + inline SVG + minimal vanilla JS report renderer (D-2, D-5, D-6, D-9).

Pure function of (report_data, analysis): zero network/CDN references, zero host paths,
zero timestamps or randomness, 100% deterministic byte-for-byte output.
"""
import json
import math
from html import escape

IMPL_COLORS = ["#2563eb", "#0d9488", "#7c3aed", "#ea580c", "#db2777", "#4f46e5"]
VERDICT_CLASS = {
    "pass": "ok",
    "met": "ok",
    "complete": "ok",
    "valid": "ok",
    "fail": "bad",
    "missed": "bad",
    "incomplete": "bad",
    "invalid": "bad",
    "not-run": "na",
    "unknown": "warn",
}

CSS = """
:root{
  --bg:#f8fafc;--surface:#ffffff;--surface-2:#f1f5f9;--border:#e2e8f0;--border-strong:#cbd5e1;
  --text:#0f172a;--muted:#475569;--subtle:#64748b;--code-bg:#f1f5f9;
  --ok:#059669;--ok-bg:#ecfdf5;--warn:#d97706;--warn-bg:#fffbeb;--bad:#dc2626;--bad-bg:#fef2f2;
  --ai:#4f46e5;--ai-bg:#eef2ff;--ai-border:#c7d2fe;--fault-fill:rgba(220,38,38,.10);
  --grid:#e2e8f0;--shadow:0 1px 2px rgba(15,23,42,.05);
}
@media(prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#0b1120;--surface:#111827;--surface-2:#1e293b;--border:#1f2937;--border-strong:#334155;
    --text:#f1f5f9;--muted:#94a3b8;--subtle:#64748b;--code-bg:#1e293b;
    --ok:#34d399;--ok-bg:rgba(5,150,105,.15);--warn:#fbbf24;--warn-bg:rgba(217,119,6,.15);
    --bad:#f87171;--bad-bg:rgba(220,38,38,.16);
    --ai:#818cf8;--ai-bg:rgba(79,70,229,.16);--ai-border:#3730a3;--fault-fill:rgba(248,113,113,.14);
    --grid:#1f2937;--shadow:none;
  }
}
:root[data-theme="dark"]{
  --bg:#0b1120;--surface:#111827;--surface-2:#1e293b;--border:#1f2937;--border-strong:#334155;
  --text:#f1f5f9;--muted:#94a3b8;--subtle:#64748b;--code-bg:#1e293b;
  --ok:#34d399;--ok-bg:rgba(5,150,105,.15);--warn:#fbbf24;--warn-bg:rgba(217,119,6,.15);
  --bad:#f87171;--bad-bg:rgba(220,38,38,.16);
  --ai:#818cf8;--ai-bg:rgba(79,70,229,.16);--ai-border:#3730a3;--fault-fill:rgba(248,113,113,.14);
  --grid:#1f2937;--shadow:none;
}
*{box-sizing:border-box}
body{
  margin:0;background:var(--bg);color:var(--text);
  font:14px/1.55 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  font-variant-numeric:tabular-nums;
}
.wrap{max-width:1200px;margin:0 auto;padding:22px 20px 64px}
header.hero{
  background:var(--surface);border:1px solid var(--border);border-radius:14px;
  padding:18px 22px;box-shadow:var(--shadow);margin-bottom:16px;
}
.hero-top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:12px}
h1{margin:0;font-size:21px;letter-spacing:-0.01em}
h2{font-size:16px;margin:26px 0 10px;letter-spacing:-0.01em;display:flex;align-items:center;gap:8px}
h3{font-size:13.5px;margin:14px 0 6px;color:var(--text);font-weight:700}
.subtitle{margin:4px 0 0;color:var(--muted);font-size:13.5px}
.chart-desc{margin:0 0 10px;color:var(--muted);font-size:12.5px}
.meta-line{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:8px;font-size:12.5px;color:var(--muted)}
.status-txt{font-size:12px;font-weight:600;white-space:nowrap}
.status-txt.ok{color:var(--ok)}
.status-txt.warn{color:var(--warn)}
.status-txt.bad{color:var(--bad)}
.status-txt.ai{color:var(--ai)}
.banner{
  border-radius:10px;padding:12px 16px;margin:12px 0;border:1px solid var(--border);
  background:var(--surface);font-size:13px;
}
.banner.bad{background:var(--bad-bg);border-color:var(--bad);color:var(--bad);font-weight:600}
.banner.ai{background:var(--surface);border-left:3px solid var(--ai)}
.banner.ai h3{margin:0 0 6px;color:var(--ai)}
.banner.ai p{margin:0;color:var(--text);font-size:14px}
.card{
  background:var(--surface);border:1px solid var(--border);border-radius:12px;
  padding:15px 18px;box-shadow:var(--shadow);margin-bottom:14px;
}
.grid-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
.grid-3{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(195px,1fr));gap:10px;margin:8px 0 14px}
.kpi{
  background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:12px 14px;
  box-shadow:var(--shadow);
}
.kpi-label{font-size:12px;color:var(--muted);margin-bottom:4px;display:flex;justify-content:space-between;align-items:center;gap:6px}
.kpi-title{display:inline-flex;align-items:center;gap:4px}
.help-dot{
  display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;padding:0;
  border-radius:50%;font-size:10px;font-weight:700;background:var(--surface-2);
  border:1px solid var(--border-strong);color:var(--subtle);cursor:pointer;flex:none;font-family:inherit;
}
.help-dot:hover,.help-dot:focus{border-color:var(--text);color:var(--text);outline:none}
.spec-strip{
  display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;
  margin-top:12px;padding-top:12px;border-top:1px solid var(--border);
}
.spec-item{background:var(--surface-2);border:1px solid var(--border);border-radius:8px;padding:8px 10px}
.spec-k{font-size:11px;color:var(--subtle);margin-bottom:2px}
.spec-v{font-size:12.5px;font-weight:700;color:var(--text)}
.kpi-val{font-size:21px;font-weight:700;letter-spacing:-0.02em;line-height:1.2}
.kpi-sub{font-size:11.5px;color:var(--subtle);margin-top:5px;display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.delta{font-size:11.5px;font-weight:600;white-space:nowrap}
.delta.good{color:var(--ok)}
.delta.worse{color:var(--bad)}
.delta.neutral{color:var(--subtle)}
.impl-dot{display:inline-block;width:10px;height:10px;border-radius:50%;flex:none}
.impl-header{display:flex;align-items:center;gap:8px;margin-bottom:6px;flex-wrap:wrap}
.impl-name{font-weight:700;font-size:15px}
.toolbar{
  display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;
  padding:10px 14px;background:var(--surface);border:1px solid var(--border);border-radius:10px;margin:12px 0;
  position:sticky;top:8px;z-index:20;box-shadow:var(--shadow);
}
.btn-group{display:inline-flex;gap:4px;flex-wrap:wrap;align-items:center}
button.btn{
  border:1px solid var(--border-strong);background:var(--surface-2);color:var(--text);
  padding:5px 10px;border-radius:7px;font-size:12px;cursor:pointer;font-family:inherit;
}
button.btn:hover{border-color:var(--muted)}
button.btn.active{background:var(--text);color:var(--bg);border-color:var(--text);font-weight:600}
table{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0}
th,td{border-bottom:1px solid var(--border);padding:7px 10px;text-align:left;vertical-align:top}
th{background:var(--surface-2);color:var(--muted);font-weight:600;font-size:12px;white-space:nowrap}
tr:last-child td{border-bottom:none}
.table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:10px;background:var(--surface)}
.ok{color:var(--ok);font-weight:600}
.bad{color:var(--bad);font-weight:600}
.warn{color:var(--warn);font-weight:600}
.na{color:var(--subtle)}
.note{color:var(--muted);font-size:12px}
code{
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;
  background:var(--code-bg);padding:2px 5px;border-radius:5px;
}
pre{
  font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;
  background:var(--surface-2);padding:12px;border-radius:8px;overflow-x:auto;white-space:pre-wrap;
  border:1px solid var(--border);margin:6px 0;
}
details{border:1px solid var(--border);border-radius:10px;background:var(--surface);margin:8px 0}
details>summary{
  cursor:pointer;padding:10px 14px;font-weight:600;font-size:13px;color:var(--text);
  list-style:none;display:flex;justify-content:space-between;align-items:center;
}
details>summary::-webkit-details-marker{display:none}
details>summary::after{content:"▸";color:var(--subtle);font-size:12px}
details[open]>summary::after{content:"▾"}
details>.details-body{padding:8px 14px 14px;border-top:1px solid var(--border)}
.chart-box{position:relative;width:100%}
.chart-svg{width:100%;height:auto;display:block}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--muted);margin:4px 0 8px}
.legend-item{display:inline-flex;align-items:center;gap:5px}
.swatch{width:12px;height:3px;border-radius:2px;display:inline-block}
.swatch.sq{width:10px;height:10px;border-radius:2px}
.tooltip{
  position:fixed;pointer-events:none;z-index:100;display:none;
  background:var(--surface);color:var(--text);border:1px solid var(--border-strong);
  border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 6px 20px rgba(0,0,0,.18);
  max-width:300px;
}
.tooltip .tt-head{font-weight:700;margin-bottom:4px;border-bottom:1px solid var(--border);padding-bottom:3px}
.tooltip .tt-row{display:flex;justify-content:space-between;gap:12px;line-height:1.45}
.diff-row td{background:rgba(37,99,235,.06)}
.finding-card{border-left:3px solid var(--ai);padding:10px 14px;background:var(--surface-2);border-radius:0 8px 8px 0;margin-bottom:10px}
.finding-title{font-weight:700;font-size:14px;margin-bottom:4px}
.finding-ev{font-size:12px;color:var(--muted);background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:5px 8px;margin:4px 0 6px}
.empty-box{padding:18px;text-align:center;color:var(--subtle);background:var(--surface-2);border-radius:8px;font-size:13px}
.brief-text{white-space:pre-line;font-size:13px;color:var(--text);margin:4px 0 0}
.repro-bar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;background:var(--surface-2);padding:8px 12px;border-radius:8px;border:1px solid var(--border);margin:8px 0}
.cmp-row{margin-bottom:12px}
.cmp-label{font-size:12.5px;font-weight:600;margin-bottom:5px;display:flex;justify-content:space-between;color:var(--text)}
.cmp-bar-row{display:grid;grid-template-columns:88px 1fr 125px;align-items:center;gap:8px;margin:4px 0}
.cmp-impl{font-size:12px;font-weight:600;display:flex;align-items:center;gap:5px;overflow:hidden;text-overflow:ellipsis}
.cmp-track{height:14px;background:var(--surface-2);border-radius:7px;overflow:hidden;border:1px solid var(--border)}
.cmp-fill{height:100%;border-radius:6px}
.cmp-val{font-size:12px;font-weight:700;text-align:right;white-space:nowrap}
"""

KPI_HELP = {
    "in_budget_ratio": "전체 측정 요청 중 목표 응답 시간(예: 500ms) 안에 HTTP 201로 성공한 비율",
    "p99_201_ms": "성공(201) 응답 중 가장 느린 상위 1%의 응답 시간 (꼬리 지연). 아래 p50은 평소 절반 수준 응답 시간",
    "time_to_recovery_ms": "장애를 해제한 뒤 연속 5회 정상 응답(목표 시간 이내 201)이 돌아올 때까지 걸린 시간",
    "ambiguous": "클라이언트는 타임아웃·연결 끊김으로 실패 처리됐지만 서버 DB에는 주문이 저장된 건수 (ambiguous)",
    "violations": "실패 응답인데 주문이 저장되거나 가격·수량이 어긋난 데이터 정합성 오류 건수 (불변식 위반)",
}

SEG_KO = {
    "before": "장애 전",
    "during": "장애 중",
    "after": "장애 후",
    "measured": "전체 측정",
}


def _safe_json_script(obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def _fmt(v, digits=1):
    if v is None:
        return '<span class="na">n/a</span>'
    if isinstance(v, float):
        return f"{v:,.{digits}f}" if abs(v) >= 1 or v == 0 else f"{v:.4f}"
    if isinstance(v, int):
        return f"{v:,}"
    return escape(str(v))


def _fmt_plain(v, unit="ms"):
    if v is None:
        return "해당 없음"
    if unit == "ratio":
        return f"{v * 100:.2f}%"
    if unit == "count":
        return f"{v:.0f}건" if float(v).is_integer() else f"{v:.1f}건"
    if abs(v) >= 100:
        return f"{v:,.0f} ms"
    return f"{v:.1f} ms"


def _verdict_td(v):
    if v is None:
        return '<td class="na">n/a</td>'
    cls = VERDICT_CLASS.get(v, "")
    return f'<td class="{cls}">{escape(str(v))}</td>'


def _table(head, rows):
    th = "".join(f"<th>{escape(x)}</th>" for x in head)
    body = "".join("<tr>" + "".join(r) + "</tr>" for r in rows)
    return f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def _impl_color(idx):
    return IMPL_COLORS[idx % len(IMPL_COLORS)]


def _fault_label_ko(f):
    target = f.get("target", "외부 API")
    action = f.get("action", "")
    if action == "down":
        return f"{target} 연결 차단 (다운)"
    if action == "latency":
        ms = f.get("value_ms")
        return f"{target} 응답 지연 (+{ms}ms)" if ms else f"{target} 응답 지연"
    return f"{target}: {action}"


def _strip_svg(values, median_val, color):
    """Mini horizontal SVG strip showing per-repeat spread and median marker."""
    pts = [v for v in values if v is not None]
    if not pts:
        return ""
    lo, hi = min(pts), max(pts)
    w, h, pad = 136, 16, 8
    span = hi - lo

    def x_of(v):
        if span <= 1e-12:
            return w / 2
        return pad + (v - lo) / span * (w - 2 * pad)

    parts = [
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">',
        f'<line x1="{pad}" y1="{h/2}" x2="{w-pad}" y2="{h/2}" stroke="var(--border-strong)" stroke-width="1.5"/>',
    ]
    for v in pts:
        parts.append(f'<circle cx="{x_of(v):.1f}" cy="{h/2}" r="3" fill="{color}" fill-opacity="0.72"/>')
    if median_val is not None:
        mx = x_of(median_val)
        parts.append(f'<line x1="{mx:.1f}" y1="2.5" x2="{mx:.1f}" y2="{h-2.5}" stroke="var(--text)" stroke-width="2"/>')
    parts.append("</svg>")
    return "".join(parts)


def _phase_timeline_svg(bg):
    """Clean Korean phase & fault timeline SVG with non-overlapping time ruler."""
    wl = bg.get("workload") or {}
    warm = wl.get("warmup_s")
    meas = wl.get("measured_s")
    faults = bg.get("faults") or []
    rec = bg.get("recovery") or {}
    if warm is None and meas is None:
        return '<div class="empty-box">타임라인 설정 정보 없음</div>'
    warm = warm or 0
    meas = meas or 120

    w, h = 940, 108
    x0, y0, bh = 16, 26, 36
    total_w = w - 32
    gap = 6
    has_f = bool(faults)
    # Allocate generous spacing so labels never collide
    w_warm = 104
    w_reset = 78
    w_rec = 104 if has_f else 0
    w_col = 84
    gaps_total = gap * (4 if has_f else 3)
    w_meas = total_w - w_warm - w_reset - w_rec - w_col - gaps_total

    parts = [f'<svg class="chart-svg" viewBox="0 0 {w} {h}" role="img" aria-label="실험 진행 타임라인">']
    cur = x0

    def step_box(bw, fill, stroke, line1, line2, txt_color="var(--text)"):
        nonlocal cur
        parts.append(f'<rect x="{cur:.1f}" y="{y0}" width="{bw:.1f}" height="{bh}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"/>')
        cx = cur + bw / 2
        parts.append(f'<text x="{cx:.1f}" y="{y0 + 16}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{txt_color}">{escape(line1)}</text>')
        if line2:
            parts.append(f'<text x="{cx:.1f}" y="{y0 + 30}" text-anchor="middle" font-size="10" fill="var(--muted)">{escape(line2)}</text>')
        cur += bw + gap

    step_box(w_warm, "var(--surface-2)", "var(--border-strong)", "워밍업", f"{warm}초 예열")
    step_box(w_reset, "var(--warn-bg)", "var(--warn)", "초기화", "DB 비움")

    mx = cur
    rate = wl.get("rate", "?")
    parts.append(
        f'<text x="{mx + w_meas/2:.1f}" y="16" text-anchor="middle" font-size="11.5" font-weight="600" fill="var(--muted)">'
        f'본 측정 구간 (초당 {escape(str(rate))}건 · 총 {meas}초)</text>'
    )
    parts.append(f'<rect x="{mx:.1f}" y="{y0}" width="{w_meas:.1f}" height="{bh}" rx="6" fill="var(--ok-bg)" stroke="var(--ok)" stroke-width="1.2"/>')

    if not has_f:
        parts.append(f'<text x="{mx + w_meas/2:.1f}" y="{y0 + 22}" text-anchor="middle" font-size="12" font-weight="700" fill="var(--ok)">정상 부하 유지 (장애 없음)</text>')
        ticks = [(0, mx), (int(meas), mx + w_meas)]
    else:
        f0 = faults[0]
        a, b = float(f0.get("apply_at_s", 0)), float(f0.get("remove_at_s", meas))
        fx1 = mx + (a / meas) * w_meas
        fx2 = mx + (b / meas) * w_meas
        parts.append(f'<rect x="{fx1:.1f}" y="{y0}" width="{max(4, fx2 - fx1):.1f}" height="{bh}" fill="var(--bad-bg)" stroke="var(--bad)" stroke-width="1.5"/>')
        parts.append(f'<text x="{(mx + fx1)/2:.1f}" y="{y0 + 16}" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--ok)">장애 전</text>')
        parts.append(f'<text x="{(mx + fx1)/2:.1f}" y="{y0 + 30}" text-anchor="middle" font-size="10" fill="var(--muted)">정상 구간</text>')
        parts.append(f'<text x="{(fx1 + fx2)/2:.1f}" y="{y0 + 16}" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--bad)">장애 중</text>')
        parts.append(f'<text x="{(fx1 + fx2)/2:.1f}" y="{y0 + 30}" text-anchor="middle" font-size="10" fill="var(--bad)">{escape(_fault_label_ko(f0))}</text>')
        parts.append(f'<text x="{(fx2 + mx + w_meas)/2:.1f}" y="{y0 + 16}" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--ok)">장애 후</text>')
        parts.append(f'<text x="{(fx2 + mx + w_meas)/2:.1f}" y="{y0 + 30}" text-anchor="middle" font-size="10" fill="var(--muted)">정상화 구간</text>')
        ticks = [(0, mx), (int(a), fx1), (int(b), fx2), (int(meas), mx + w_meas)]

    # Dedicated clean time ruler below measured section (zero collision with neighbors)
    ry = y0 + bh + 14
    parts.append(f'<line x1="{mx:.1f}" y1="{ry}" x2="{mx + w_meas:.1f}" y2="{ry}" stroke="var(--border-strong)" stroke-width="1"/>')
    for sec, tx in ticks:
        parts.append(f'<line x1="{tx:.1f}" y1="{ry - 4}" x2="{tx:.1f}" y2="{ry + 4}" stroke="var(--muted)" stroke-width="1"/>')
        anchor = "start" if sec == 0 else ("end" if sec == int(meas) else "middle")
        parts.append(f'<text x="{tx:.1f}" y="{ry + 16}" text-anchor="{anchor}" font-size="10.5" font-weight="600" fill="var(--muted)">{sec}초</text>')

    cur += w_meas + gap
    if has_f:
        step_box(w_rec, "var(--ai-bg)", "var(--ai)", "복구 확인", f'최대 {rec.get("max_s", 60)}초', "var(--ai)")
    step_box(w_col, "var(--surface-2)", "var(--border-strong)", "결과 수집", "DB·지표 검증")
    parts.append("</svg>")
    return "".join(parts)


def _segment_bars_svg(data):
    """Chart 1: Grouped bar chart comparing 장애 전 / 장애 중 / 장애 후 across impls."""
    runs = data["runs"]
    bg = data["background"]
    faults = bg.get("faults") or []
    meas_s = int((bg.get("workload") or {}).get("measured_s") or 120)
    has_segs = any(bool(r["segment_medians"]) for r in runs)
    segs = ["before", "during", "after"] if has_segs else ["measured"]

    seg_sub = {"measured": f"0~{meas_s}초"}
    if faults:
        a, b = int(faults[0].get("apply_at_s", 40)), int(faults[0].get("remove_at_s", 80))
        seg_sub.update(before=f"0~{a}초", during=f"{a}~{b}초", after=f"{b}~{meas_s}초")

    def get_val(r, seg, key):
        if seg == "measured":
            if key == "k6_timeouts":
                valid = [x for x in r["repeats"] if x["completion"] == "complete" and x["validity"] == "valid"]
                vs = [(x.get("slo_detail") or {}).get("k6_timeouts") for x in valid]
                vs = [v for v in vs if v is not None]
                return sorted(vs)[len(vs) // 2] if vs else None
            return ((r["aggregate"].get("metrics") or {}).get(key) or {}).get("median")
        return (r["segment_medians"].get(seg) or {}).get(key)

    slo_ms = (bg.get("slo") or {}).get("budget_ms") or 500
    panels = [
        ("in_budget_ratio", f"정상 응답률 ({slo_ms}ms 이내)", "높을수록 좋음", "ratio", False),
        ("p99_201_ms", "p99 응답 시간 (ms)", "낮을수록 좋음", "ms", True),
        ("k6_timeouts", "클라이언트 타임아웃 (k6)", "0건이 이상적", "count", False),
    ]
    out = ['<div class="grid-3">']
    for key, title, hint, unit, allow_log in panels:
        vals = [get_val(r, s, key) for s in segs for r in runs]
        num_vals = [v for v in vals if v is not None]
        if not num_vals:
            out.append(f'<div class="card"><h3>{escape(title)}</h3><div class="empty-box">데이터 없음</div></div>')
            continue
        vmax = max(num_vals)
        vmin_pos = min((v for v in num_vals if v > 0), default=1)
        use_log = allow_log and vmax > 0 and (vmax / max(1.0, vmin_pos) > 15)
        if unit == "ratio":
            vmax = 1.0
        elif vmax == 0:
            vmax = 1.0

        w, h = 340, 212
        pl, pr, pt, pb = 38, 12, 22, 42
        pw, ph = w - pl - pr, h - pt - pb
        g_w = pw / len(segs)
        b_gap = 6
        bar_w = min(34, (g_w - 20 - b_gap * (len(runs) - 1)) / max(1, len(runs)))

        def bh_of(v):
            if v is None or v <= 0:
                return 0.0
            if use_log:
                return (math.log10(v + 1) / math.log10(vmax + 1)) * ph
            return min(1.0, v / vmax) * ph

        svg = [f'<svg class="chart-svg" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">']
        for frac in (0, 0.5, 1.0):
            gy = pt + ph * (1 - frac)
            svg.append(f'<line x1="{pl}" y1="{gy:.1f}" x2="{w-pr}" y2="{gy:.1f}" stroke="var(--grid)" stroke-width="1"/>')
            if frac > 0:
                tick_val = (10 ** (frac * math.log10(vmax + 1)) - 1) if use_log else vmax * frac
                lbl = f"{tick_val*100:.0f}%" if unit == "ratio" else (f"{tick_val:,.0f}" if tick_val >= 10 else f"{tick_val:.1f}")
                svg.append(f'<text x="{pl-5}" y="{gy+3:.1f}" text-anchor="end" font-size="9.5" fill="var(--subtle)">{lbl}</text>')
        for gi, seg in enumerate(segs):
            gx = pl + gi * g_w
            if seg == "during":
                svg.append(f'<rect x="{gx+3:.1f}" y="{pt}" width="{g_w-6:.1f}" height="{ph}" rx="4" fill="var(--fault-fill)"/>')
            total_bw = len(runs) * bar_w + (len(runs) - 1) * b_gap
            sx = gx + (g_w - total_bw) / 2
            for ri, r in enumerate(runs):
                v = get_val(r, seg, key)
                bh = bh_of(v)
                bx = sx + ri * (bar_w + b_gap)
                by = pt + ph - bh
                col = _impl_color(ri)
                if v is not None:
                    svg.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(1.5, bh) if v > 0 else 0:.1f}" rx="3" fill="{col}" fill-opacity="0.88"/>')
                    lbl = f"{v*100:.1f}%" if unit == "ratio" else (f"{v:,.0f}" if v >= 10 else f"{v:.1f}")
                    svg.append(f'<text x="{bx + bar_w/2:.1f}" y="{max(pt+10, by - 4):.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="var(--text)">{lbl}</text>')
                else:
                    svg.append(f'<text x="{bx + bar_w/2:.1f}" y="{pt + ph - 4:.1f}" text-anchor="middle" font-size="9" fill="var(--subtle)">없음</text>')
            svg.append(f'<text x="{gx + g_w/2:.1f}" y="{h - 22}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text)">{escape(SEG_KO.get(seg, seg))}</text>')
            if seg in seg_sub:
                svg.append(f'<text x="{gx + g_w/2:.1f}" y="{h - 8}" text-anchor="middle" font-size="9.5" fill="var(--subtle)">{escape(seg_sub[seg])}</text>')
        if use_log:
            svg.append(f'<text x="{w-pr}" y="12" text-anchor="end" font-size="9.5" fill="var(--subtle)">로그 축</text>')
        svg.append("</svg>")
        out.append(f'<div class="card"><h3>{escape(title)} <span class="note" style="font-weight:400">· {escape(hint)}</span></h3>{"".join(svg)}</div>')
    out.append("</div>")
    return "".join(out)


def _render_comparison_chart(data):
    """Visual horizontal comparison bar chart under <h2>Comparison</h2> (same-env multi-run only)."""
    comp = data["comparison"]
    runs = data["runs"]
    if not comp or data["cross_env"]:
        return ""
    slo_ms = (data["background"].get("slo") or {}).get("budget_ms") or 500
    labels_ko = {
        "in_budget_ratio": (f"정상 응답률 ({slo_ms}ms 이내)", "높을수록 좋음"),
        "p99_201_ms": ("p99 응답 시간 (상위 1%)", "낮을수록 좋음"),
        "time_to_recovery_ms": ("장애 복구 시간", "낮을수록 좋음"),
        "ambiguous": ("응답 유실 주문 (DB만 저장)", "0건이 이상적"),
        "violations": ("데이터 정합성 오류", "0건이 이상적"),
    }
    by_key = {m["key"]: m for m in comp["metrics"]}
    cards = []
    for key, (title, hint) in labels_ko.items():
        m = by_key.get(key)
        if not m:
            continue
        vals = [r["median"] for r in m["rows"] if r["median"] is not None]
        if not vals:
            continue
        unit = m["unit"]
        vmax = 1.0 if unit == "ratio" else max(vals)
        vmin_pos = min((v for v in vals if v > 0), default=1)
        use_log = unit == "ms" and vmax > 0 and (vmax / max(1.0, vmin_pos) > 15)

        rows_html = []
        for idx, row in enumerate(m["rows"]):
            v = row["median"]
            col = _impl_color(idx)
            if v is None or vmax == 0:
                pct = 0.0
            elif use_log:
                pct = (math.log10(v + 1) / math.log10(vmax + 1)) * 100.0 if v > 0 else 0.0
            else:
                pct = min(100.0, (v / vmax) * 100.0)
            delta_html = ""
            if row["delta"] is not None and row["delta"] != 0:
                improved = (row["delta"] < 0) if m["lower_is_better"] else (row["delta"] > 0)
                d_cls = "good" if improved else "worse"
                sign = "+" if row["delta"] > 0 else ""
                d_txt = f"{sign}{row['delta_pct']:.1f}%" if row["delta_pct"] is not None else (
                    f"{sign}{row['delta']*100:.1f}pp" if unit == "ratio" else f"{sign}{row['delta']:.0f}"
                )
                delta_html = f' <span class="delta {d_cls}">{d_txt}</span>'
            rows_html.append(
                '<div class="cmp-bar-row">'
                f'<div class="cmp-impl"><span class="impl-dot" style="background:{col}"></span>{escape(row["impl"])}</div>'
                f'<div class="cmp-track"><div class="cmp-fill" style="width:{pct:.1f}%;background:{col}"></div></div>'
                f'<div class="cmp-val">{escape(_fmt_plain(v, unit))}{delta_html}</div>'
                "</div>"
            )
        log_note = " · 로그 스케일" if use_log else ""
        cards.append(
            f'<div class="cmp-row"><div class="cmp-label"><span>{escape(title)}</span>'
            f'<span class="note">{escape(hint + log_note)}</span></div>{"".join(rows_html)}</div>'
        )

    return (
        "<h2>Comparison</h2>"
        '<div class="card">'
        f'<p class="chart-desc">5회 반복 중앙값 기준 구현별 비교입니다 (기준 구현: <b>{escape(comp["baseline_impl"])}</b>).</p>'
        + "".join(cards)
        + "</div>"
    )


def _render_kpi_section(data, analysis):
    runs = data["runs"]
    cross_env = data["cross_env"]
    comp = data["comparison"]
    slo_ms = (data["background"].get("slo") or {}).get("budget_ms") or 500
    out = []

    if cross_env:
        out.append('<div class="banner bad">Different environments: shown side by side only. No winner or ranking. (서로 다른 환경에서 측정돼 우열을 매기지 않습니다)</div>')

    if analysis:
        out.append(
            '<div class="banner ai">'
            '<h3>핵심 결론</h3>'
            f'<p>{escape(analysis["executive_summary"])}</p>'
            "</div>"
        )

    # Global View Mode Toolbar: 5회 중앙값 vs 1~5회차 클릭 전환 (KPI 카드 + 아래 시계열 차트 동시 연동!)
    max_n = max((rep["n"] for r in runs for rep in r["repeats"]), default=5)
    view_btns = ['<button type="button" class="btn view-btn active" data-view="median">5회 중앙값 (요약)</button>']
    for n in range(1, max_n + 1):
        view_btns.append(f'<button type="button" class="btn view-btn" data-view="{n}">{n}회차</button>')

    out.append(
        '<div class="toolbar">'
        f'<div class="btn-group"><span class="note" style="margin-right:4px">조회 기준:</span>{"".join(view_btns)}</div>'
        '<span id="view-status-note" class="note">현재: 5회 반복 중앙값 표시 중 (개별 회차를 누르면 해당 회차의 수치와 차트가 함께 바뀝니다)</span>'
        "</div>"
    )

    delta_map = {}
    if comp and not cross_env:
        for m in comp["metrics"]:
            for row in m["rows"]:
                delta_map[(m["key"], row["run_id"])] = (row["delta"], row["delta_pct"], m["lower_is_better"], m["unit"])

    kpi_defs = [
        ("in_budget_ratio", f"정상 응답률 ({slo_ms}ms 이내)", "ratio"),
        ("p99_201_ms", "p99 응답 시간", "ms"),
        ("time_to_recovery_ms", "장애 복구 시간", "ms"),
        ("ambiguous", "응답 유실 주문", "count"),
        ("violations", "데이터 정합성 오류", "count"),
    ]

    for idx, r in enumerate(runs):
        col = _impl_color(idx)
        agg = r["aggregate"]
        meta_bits = []
        if agg.get("not_full_five"):
            meta_bits.append('<span class="status-txt bad">완전한 5회 결과 아님</span>')
        if r["exit_code"] != 0:
            meta_bits.append(f'<span class="status-txt bad">비정상 종료 (exit {r["exit_code"]})</span>')
        else:
            meta_bits.append(f'<span class="status-txt ok">{agg.get("valid", 0)}/{agg.get("planned", 5)}회 유효</span>')
        if r["identity"].get("harness", {}).get("dirty"):
            meta_bits.append(
                '<span class="status-txt warn" data-help="실험 실행 당시 git에 커밋되지 않은 수정 파일이 작업 폴더에 남아 있었습니다" '
                'style="cursor:help;text-decoration:underline dotted">미커밋 변경 (dirty)</span>'
            )
        if r["identity"].get("app_dirty"):
            meta_bits.append('<span class="status-txt warn">app build dirty</span>')

        out.append(
            f'<div class="impl-header">'
            f'<span class="impl-dot" style="background:{col}"></span>'
            f'<span class="impl-name">{escape(r["impl"])}</span>'
            f'<span class="note">{escape(r["impl_description"])}</span>'
            f'<span class="note">·</span>'
            f'{" · ".join(meta_bits)}'
            f"</div>"
        )
        out.append(f'<div class="kpi-grid" data-run-idx="{idx}">')
        valid_reps = [x for x in r["repeats"] if x["completion"] == "complete" and x["validity"] == "valid"]
        p50_med = ((agg.get("metrics") or {}).get("p50_201_ms") or {}).get("median")

        for key, title, unit in kpi_defs:
            m = (agg.get("metrics") or {}).get(key) or {}
            med = m.get("median")
            cv = m.get("cv")
            inv = bool(m.get("investigate"))
            rep_vals = [(x.get("values") or {}).get(key) for x in valid_reps]
            strip = _strip_svg(rep_vals, med, col)
            help_txt = KPI_HELP.get(key, "")

            delta_html = ""
            if (key, r["run_id"]) in delta_map:
                d_val, d_pct, lower_better, _ = delta_map[(key, r["run_id"])]
                if d_val is not None and d_val != 0:
                    improved = (d_val < 0) if lower_better else (d_val > 0)
                    d_cls = "good" if improved else "worse"
                    sign = "+" if d_val > 0 else ""
                    if d_pct is not None:
                        d_txt = f"{sign}{d_pct:.1f}%"
                    elif unit == "ratio":
                        d_txt = f"{sign}{d_val*100:.1f}pp"
                    else:
                        d_txt = f"{sign}{d_val:.0f}"
                    delta_html = f'<span class="delta {d_cls} kpi-delta">{escape(comp["baseline_impl"])} 대비 {d_txt}</span>'
                elif d_val == 0:
                    delta_html = '<span class="delta neutral kpi-delta">차이 없음</span>'

            sub_bits = []
            if key == "p99_201_ms" and p50_med is not None:
                sub_bits.append(f"평소(p50) {_fmt_plain(p50_med, 'ms')}")
            if cv is not None:
                if inv:
                    sub_bits.append(
                        f'<span class="warn" data-help="5회 반복 결과의 편차(변동계수 CV)가 10%를 넘어 원인 확인이 필요합니다" style="cursor:help;text-decoration:underline dotted">'
                        f'편차 큼 (CV {cv*100:.1f}% · 조사 신호)</span>'
                    )
                else:
                    sub_bits.append(f'<span data-help="5회 반복 측정값 간의 편차(변동계수 CV, 10% 이하면 안정)" style="cursor:help;text-decoration:underline dotted">편차 {cv*100:.1f}%</span>')
            elif m.get("n") is not None:
                sub_bits.append(f'{m["n"]}회 측정')

            out.append(
                f'<div class="kpi" data-kpi-key="{escape(key)}" data-kpi-unit="{escape(unit)}">'
                f'<div class="kpi-label">'
                f'<span class="kpi-title">{escape(title)}'
                f'<button type="button" class="help-dot" data-help="{escape(help_txt)}" aria-label="{escape(title)} 설명">?</button></span>'
                f'{delta_html}'
                f"</div>"
                f'<div class="kpi-val">{escape(_fmt_plain(med, unit))}</div>'
                f'<div class="kpi-strip">{strip}</div>'
                f'<div class="kpi-sub">{" · ".join(sub_bits) or "—"}</div>'
                f"</div>"
            )
        out.append("</div>")

    out.append(_render_comparison_chart(data))
    return "\n".join(out)


def _render_background_section(data):
    bg = data["background"]
    runs = data["runs"]
    out = ["<h2>1. 실험 타임라인 및 구현별 설정 차이</h2>"]

    if not bg.get("source_available") and not bg.get("workload"):
        out.append('<div class="card"><div class="empty-box">입력 스냅샷(`inputs/`)이 포함되지 않은 결과입니다.</div></div>')
        return "\n".join(out)

    out.append('<div class="card">')
    out.append(_phase_timeline_svg(bg))

    # Impl config diff (only differing params shown directly; identical params collapsed)
    diff = bg.get("config_diff") or {"varying": [], "common": []}
    if diff["varying"]:
        cols = list(diff["varying"][0]["values"].keys())
        rows = [[f'<td><code>{escape(item["key"])}</code></td>'] + [f'<td><b>{escape(str(item["values"].get(c)))}</b></td>' for c in cols] for item in diff["varying"]]
        th = "".join(f"<th>{escape(x)}</th>" for x in ["구현별 차이 설정 (이 값만 다름)", *cols])
        tb = "".join('<tr class="diff-row">' + "".join(r) + "</tr>" for r in rows)
        out.append(f'<div class="table-wrap" style="margin-top:12px"><table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table></div>')
    out.append("</div>")

    # Detailed context (README prose, shared 18 configs, container budgets) collapsed by default
    brief = bg.get("scenario_brief") or {}
    budgets = bg.get("budgets") or {}
    detail_blocks = []
    if brief:
        sub = []
        if brief.get("problem_context"):
            sub.append(f'<div class="card" style="margin:0"><h3>업무 흐름</h3><div class="brief-text">{escape(brief["problem_context"])}</div></div>')
        if brief.get("scenario_situation"):
            sub.append(f'<div class="card" style="margin:0"><h3>장애 시나리오 설명</h3><div class="brief-text">{escape(brief["scenario_situation"])}</div></div>')
        if sub:
            detail_blocks.append('<div class="grid-2">' + "".join(sub) + "</div>")
        if brief.get("scenario_sub_goals") or brief.get("scenario_blind_spots"):
            extra_txt = "\n\n".join(x for x in (brief.get("scenario_sub_goals"), brief.get("scenario_blind_spots")) if x)
            detail_blocks.append(f'<div class="card" style="margin-top:10px"><h3>보조 목표 및 시나리오 한계</h3><div class="brief-text">{escape(extra_txt)}</div></div>')

    with_readme = [r for r in runs if r.get("impl_readme_summary")]
    if with_readme:
        impl_cards = []
        for idx, r in enumerate(runs):
            s = r.get("impl_readme_summary")
            if not s:
                continue
            txt = s.get("mechanism") or s.get("goal") or ""
            impl_cards.append(
                f'<div class="card" style="margin:0"><div class="impl-header"><span class="impl-dot" style="background:{_impl_color(idx)}"></span>'
                f'<b>{escape(r["impl"])}</b></div><div class="brief-text">{escape(txt)}</div></div>'
            )
        detail_blocks.append('<div class="grid-2" style="margin-top:10px">' + "".join(impl_cards) + "</div>")

    if budgets:
        brows = [[f'<td><code>{escape(k)}</code></td>', f'<td>{v.get("cpus")} CPU</td>', f'<td>{v.get("memory_mib")} MiB</td>'] for k, v in sorted(budgets.items())]
        detail_blocks.append('<h3>컨테이너 자원 제한</h3>' + _table(["컨테이너", "CPU 제한", "메모리 제한"], brows))

    if diff["common"]:
        crows = [[f'<td><code>{escape(x["key"])}</code></td>', f'<td>{escape(str(x["value"]))}</td>'] for x in diff["common"]]
        detail_blocks.append(f'<h3>공통 고정 설정 ({len(diff["common"])}개 — 모든 구현 동일)</h3>{_table(["설정 항목", "값"], crows)}')

    if detail_blocks:
        out.append(
            '<details><summary>배경 설명 · 구현 작동 원리 · 공통 설정 상세 보기</summary>'
            f'<div class="details-body">{"".join(detail_blocks)}</div></details>'
        )
    return "\n".join(out)


def _render_charts_section(data):
    runs = data["runs"]
    has_any_ts = any(rep.get("timeseries") is not None for r in runs for rep in r["repeats"])
    out = ["<h2>2. 성능 및 서버 자원 차트</h2>"]

    leg = "".join(
        f'<span class="legend-item"><span class="swatch sq" style="background:{_impl_color(i)}"></span><b>{escape(r["impl"])}</b></span>'
        for i, r in enumerate(runs)
    )
    out.append(f'<div class="legend">{leg}</div>')

    # Chart 1: Segment comparison grouped bars
    out.append('<p class="chart-desc"><b>구간별 비교</b>: 전체 평균만 보면 가려지는 차이를 <b>장애 전 / 장애 중 / 장애 후</b> 3구간으로 나눠 비교합니다 (5회 중앙값).</p>')
    out.append(_segment_bars_svg(data))

    if not has_any_ts:
        out.append('<div class="card"><div class="empty-box">시계열 데이터 없음 (부분 실행 또는 원본 k6/metrics 파일 미포함)</div></div>')
        return "\n".join(out)

    # Chart display toggles (Log/Linear + 201/All). Repeat selection is synced with top toolbar!
    out.append(
        '<div class="card">'
        '<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px">'
        '<div><h3 style="margin:0">시간대별 응답 지연 (p99 실선 / p50 점선)</h3>'
        '<p class="chart-desc" style="margin:3px 0 0">붉은 음영이 장애 주입 구간입니다. 주황 점선은 목표 응답 시간(SLO) 기준선이며, 마우스를 올리면 정확한 수치를 볼 수 있습니다.</p></div>'
        '<div class="btn-group">'
        '<span class="note" style="margin-right:3px">Y축:</span>'
        '<button type="button" class="btn scale-btn" data-scale="log">로그(Log)</button>'
        '<button type="button" class="btn scale-btn" data-scale="linear">선형(Linear)</button>'
        '<span class="note" style="margin:0 3px 0 8px">대상:</span>'
        '<button type="button" class="btn latmode-btn active" data-latmode="201">성공(201)</button>'
        '<button type="button" class="btn latmode-btn" data-latmode="all">전체 응답</button>'
        "</div></div>"
        '<div id="chart-latency" class="chart-box" style="margin-top:8px"></div>'
        "</div>"
    )
    slo_ms = (data["background"].get("slo") or {}).get("budget_ms") or 500
    out.append(
        '<div class="card">'
        '<h3 style="margin:0 0 3px">시간대별 요청 결과 분포 (초당 50건 요청의 최종 결과)</h3>'
        f'<p class="chart-desc">X축 막대 하나(2초 구간)는 해당 시점에 발행된 초당 요청이 어떤 결과로 끝났는지 쌓아 올린 분포입니다. 초록은 {slo_ms}ms 이내 정상 성공, 주황은 {slo_ms}ms를 넘긴 느린 201 응답입니다.</p>'
        '<div class="legend">'
        f'<span class="legend-item"><span class="swatch sq" style="background:#059669"></span>201 정상 ({slo_ms}ms 이내)</span>'
        f'<span class="legend-item"><span class="swatch sq" style="background:#f59e0b"></span>201 지연 초과 (&gt;{slo_ms}ms)</span>'
        '<span class="legend-item"><span class="swatch sq" style="background:#ea580c"></span>4xx 오류</span>'
        '<span class="legend-item"><span class="swatch sq" style="background:#e11d48"></span>5xx 실패 (503/504)</span>'
        '<span class="legend-item"><span class="swatch sq" style="background:#7f1d1d"></span>클라이언트 타임아웃</span>'
        '<span class="legend-item"><span class="swatch sq" style="background:rgba(220,38,38,.22)"></span>장애 구간</span>'
        "</div>"
        '<div id="chart-throughput" class="grid-2"></div>'
        "</div>"
    )
    out.append(
        '<div class="card">'
        '<h3 style="margin:0 0 3px">서버 내부 스레드 · DB 커넥션 풀 · 컨테이너 CPU</h3>'
        '<p class="chart-desc">장애 시 Tomcat 업무 스레드가 상한(빨간 점선)까지 고갈되는지, DB 커넥션 풀이 밀리는지, 앱/부하발생기 CPU 사용률을 확인합니다.</p>'
        '<div id="chart-internals" class="grid-2"></div>'
        "</div>"
    )
    return "\n".join(out)


def _render_analysis_section(data, analysis):
    """Only show full AI Analysis section when --analysis was merged; otherwise hide as small appendix note."""
    if not analysis:
        return ""
    out = ["<h2>3. 상세 분석</h2>"]
    out.append('<div class="card">')

    out.append('<h3 style="margin-top:0">핵심 발견</h3>')
    for f in analysis["key_findings"]:
        out.append(
            '<div class="finding-card">'
            f'<div class="finding-title">{escape(f["title"])}</div>'
            f'<div class="finding-ev"><b>측정 근거:</b> {escape(f["evidence"])}</div>'
            f'<div style="font-size:13px">{escape(f["explanation"])}</div>'
            "</div>"
        )

    out.append("<h3>구현별 장단점 (트레이드오프)</h3>")
    out.append('<div class="grid-2">')
    for t in analysis["impl_tradeoffs"]:
        out.append(
            '<div class="card" style="margin:0;background:var(--surface-2)">'
            f'<div class="impl-name" style="margin-bottom:6px">{escape(t["impl"])}</div>'
            f'<p style="margin:4px 0;font-size:13px"><b class="ok">장점:</b> {escape(t["strength"])}</p>'
            f'<p style="margin:4px 0;font-size:13px"><b class="bad">단점:</b> {escape(t["weakness"])}</p>'
            f'<p style="margin:4px 0;font-size:13px"><b>언제 쓰나:</b> {escape(t["when_to_use"])}</p>'
            "</div>"
        )
    out.append("</div>")

    if analysis.get("follow_up_answers"):
        out.append("<h3>후속 질문 정리</h3>")
        rows = []
        for q in analysis["follow_up_answers"]:
            status_cell = '<span class="status-txt ok">확인됨</span>' if q["status"] == "answered" else '<span class="status-txt warn">후속 실험</span>'
            rows.append([f'<td style="white-space:nowrap">{status_cell}</td>', f'<td><b>{escape(q["question"])}</b></td>', f'<td>{escape(q["answer"])}</td>'])
        out.append(_table(["상태", "질문", "결론 / 후보"], rows))

    out.append("<h3>한계 및 다음 실험 제안</h3><ul>")
    for item in analysis["limitations_and_next"]:
        out.append(f"<li>{escape(item)}</li>")
    out.append("</ul></div>")
    return "\n".join(out)


def _render_run_appendix(r, idx):
    ident = r["identity"]
    eng = ident.get("engine") or {}
    h = ident.get("harness") or {}
    agg = r["aggregate"]
    extra = r.get("impl_extra_dependencies") or []
    extra_txt = ", ".join(f'{escape(x["name"])} ({x["budget"]["cpus"]} CPU / {x["budget"]["memory_mib"]} MiB)' for x in extra) or "none"

    r_rows = []
    for rep in r["repeats"]:
        slo = rep.get("slo_detail") or {}
        rec = rep.get("recovery") or {}
        vals = rep.get("values") or {}
        r_rows.append([
            f'<td>{rep["n"]}회차</td>',
            _verdict_td(rep["completion"]),
            _verdict_td(rep["validity"]),
            _verdict_td(rep.get("correctness")),
            _verdict_td(rep.get("slo")),
            f'<td>{_fmt(slo.get("in_budget_ratio"), 4)}</td>',
            f'<td>{_fmt(slo.get("p99_201_ms"))}</td>',
            f'<td>{_fmt(rec.get("time_to_recovery_ms"))}</td>' if rec.get("applicable") else '<td class="na">not applicable</td>',
            f'<td>{_fmt(vals.get("violations"))}</td>',
            f'<td>{_fmt(vals.get("ambiguous"))}</td>',
            f'<td>{_fmt(slo.get("k6_timeouts"))}</td>',
            f'<td>{_fmt(slo.get("cut_off"))}</td>',
            f'<td>{escape("; ".join(rep["exclusion"]))}</td>',
        ])

    flags = ["완전한 5회 결과 아님"] if agg.get("not_full_five") else []
    agg_summary = (
        f'<p class="note">계획 {agg.get("planned")}회 · 실행 {agg.get("executed")}회 · 완료 {agg.get("complete")}회 · 유효 {agg.get("valid")}회'
        + (f' — <span class="bad">{escape(", ".join(flags))}</span>' if flags else "")
        + "</p>"
    )
    a_rows = [
        [
            f'<td>{escape(m["label"])}</td>',
            f'<td>{_fmt(m.get("median"))}</td>',
            f'<td>{_fmt(m.get("cv"), 3)}</td>',
            f'<td>{_fmt(m.get("n"))}</td>',
            '<td class="bad">조사 신호 (CV&gt;10%)</td>' if m.get("investigate") else "<td></td>",
        ]
        for m in (agg.get("metrics") or {}).values()
    ]

    s_rows = []
    for rep in r["repeats"]:
        seg = (rep.get("slo_detail") or {}).get("segments") or {}
        if not seg:
            s_rows.append([f'<td>{rep["n"]}회차</td>', '<td class="na" colspan="3">not applicable</td>'])
        else:
            s_rows.append([f'<td>{rep["n"]}회차</td>'] + [
                f'<td>{_fmt(seg[k].get("in_budget_ratio"), 4)} / p99 {_fmt(seg[k].get("p99_201_ms"))} ms (n={seg[k].get("issued")})</td>'
                for k in ("before", "during", "after")
            ])

    o_rows = [
        [
            f'<td>{rep["n"]}회차</td>',
            f'<td>{_fmt((rep.get("observability_usage") or {}).get("alloy", {}).get("cpu_mean_pct"))}</td>',
            f'<td>{_fmt((rep.get("observability_usage") or {}).get("lgtm", {}).get("cpu_mean_pct"))}</td>',
        ]
        for rep in r["repeats"]
        if rep.get("observability_usage")
    ]
    pred_html = f'<pre>{escape(r["predict"])}</pre>' if r.get("predict") is not None else '<p class="na">none recorded</p>'

    meta_block = (
        f'<p class="note" style="margin:0 0 6px">{escape(r["impl_description"])} · 추가 의존성: {extra_txt}</p>'
        f'<p style="margin:0 0 6px">종료 코드 <b>{r["exit_code"]}</b>'
        + (f' — <span class="bad">{escape(r["error"])}</span>' if r.get("error") else "")
        + f' · 실시간 관측: {escape(r["live_status"])}'
        + (f' ({escape("; ".join(r.get("live_reasons") or []))})' if r.get("live_reasons") else "")
        + "</p>"
        f'<p class="note" style="margin:0 0 8px">Engine: {escape(str(eng.get("product")))} {escape(str(eng.get("server_version")))}, '
        f'{escape(str(eng.get("os_type")))}/{escape(str(eng.get("architecture")))}, {eng.get("cpus")} CPU, '
        f'{(eng.get("memory_bytes") or 0) // 2**20} MiB · Harness <code>{escape(str(h.get("commit")))}</code>'
        + (' <span class="bad">(dirty)</span>' if h.get("dirty") else "")
        + (' · app build <span class="bad">dirty</span>' if ident.get("app_dirty") else "")
        + "</p>"
        '<div class="repro-bar">'
        f'<span>재현 명령: <code>{escape(r["reproduce_cmd"])}</code></span>'
        f'<button type="button" class="btn copy-btn" data-copy="{escape(r["reproduce_cmd"])}">복사</button>'
        "</div>"
    )

    return (
        f'<details><summary><span><span class="impl-dot" style="background:{_impl_color(idx)};margin-right:6px"></span>'
        f'{escape(r["impl"])} 원시 판정표 · 집계 · 실행 정보 (<code>{escape(r["run_id"])}</code>)</span></summary>'
        '<div class="details-body">'
        f'<h2 style="margin-top:8px">{escape(r["impl"])} — run <code>{escape(r["run_id"])}</code></h2>'
        + meta_block
        + "<h3>회차별 판정표 (Repeats)</h3>"
        + _table(
            ["회차", "완료", "측정 유효", "정합성", "SLO", "정상 응답률", "p99 (ms)",
             "복구 시간 (ms)", "정합성 오류", "응답 유실", "k6 timeout", "중단 요청", "제외 사유"],
            r_rows,
        )
        + "<h3>집계 통계 (Run values)</h3>"
        + agg_summary
        + _table(["지표", "중앙값", "편차(CV)", "n", "신호"], a_rows)
        + "<h3>구간별 상세 수치 (장애 전 / 중 / 후)</h3>"
        + _table(["회차", "장애 전 (before)", "장애 중 (during)", "장애 후 (after)"], s_rows)
        + "<h3>관측 스택 CPU 사용량</h3>"
        + (_table(["회차", "alloy CPU %", "lgtm CPU %"], o_rows) if o_rows else '<p class="na">not recorded</p>')
        + f'<p class="note" style="margin-top:6px">주의: {escape(r["observability_note"])}</p>'
        + f"<h3>사전 예측 (Prediction)</h3>{pred_html}"
        + "</div></details>"
    )


JS = r"""
(function(){
  const rawEl = document.getElementById("chaos-report-data");
  if (!rawEl) return;
  const DATA = JSON.parse(rawEl.textContent);
  const COLORS = ["#2563eb","#0d9488","#7c3aed","#ea580c","#db2777","#4f46e5"];
  const NS = "http://www.w3.org/2000/svg";
  const tip = document.getElementById("chaos-tooltip");

  document.querySelectorAll(".copy-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      if (navigator.clipboard) navigator.clipboard.writeText(btn.dataset.copy || "");
      const old = btn.textContent;
      btn.textContent = "복사됨";
      setTimeout(() => { btn.textContent = old; }, 1200);
    });
  });
  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const root = document.documentElement;
      const cur = root.getAttribute("data-theme");
      const darkPref = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
      const next = cur ? (cur === "dark" ? "light" : "dark") : (darkPref ? "light" : "dark");
      root.setAttribute("data-theme", next);
    });
  }

  function el(tag, attrs, text) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, String(v));
    if (text !== undefined) n.textContent = String(text);
    return n;
  }

  function fmtPlain(v, unit) {
    if (v == null) return "해당 없음";
    if (unit === "ratio") return (v * 100).toFixed(2) + "%";
    if (unit === "count") return (Number.isInteger(v) ? v : v.toFixed(1)) + "건";
    return Math.abs(v) >= 100 ? Math.round(v).toLocaleString() + " ms" : v.toFixed(1) + " ms";
  }

  function showTip(ev, head, rows) {
    tip.textContent = "";
    const h = document.createElement("div");
    h.className = "tt-head";
    h.textContent = head;
    tip.appendChild(h);
    for (const [k, v, c] of rows) {
      const r = document.createElement("div");
      r.className = "tt-row";
      const s1 = document.createElement("span");
      s1.textContent = k;
      if (c) s1.style.color = c;
      const s2 = document.createElement("b");
      s2.textContent = v;
      r.appendChild(s1);
      r.appendChild(s2);
      tip.appendChild(r);
    }
    tip.style.display = "block";
    const x = Math.min(window.innerWidth - tip.offsetWidth - 14, ev.clientX + 14);
    const y = Math.min(window.innerHeight - tip.offsetHeight - 14, ev.clientY + 14);
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  function hideTip() { tip.style.display = "none"; }

  // Instant hover / click tooltips for `?` help icons and dotted explanations
  function showHelpTip(elNode, ev) {
    const msg = elNode.dataset.help;
    if (!msg) return;
    tip.textContent = "";
    const p = document.createElement("div");
    p.style.lineHeight = "1.5";
    p.textContent = msg;
    tip.appendChild(p);
    tip.style.display = "block";
    const r = elNode.getBoundingClientRect();
    const cx = ev && ev.clientX ? ev.clientX + 10 : r.left;
    const cy = ev && ev.clientY ? ev.clientY + 12 : r.bottom + 6;
    const x = Math.min(window.innerWidth - tip.offsetWidth - 12, cx);
    const y = Math.min(window.innerHeight - tip.offsetHeight - 12, cy);
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  document.addEventListener("mouseover", ev => {
    const h = ev.target && ev.target.closest && ev.target.closest("[data-help]");
    if (h) showHelpTip(h, ev);
  });
  document.addEventListener("mouseout", ev => {
    const h = ev.target && ev.target.closest && ev.target.closest("[data-help]");
    if (h) hideTip();
  });
  document.addEventListener("click", ev => {
    const h = ev.target && ev.target.closest && ev.target.closest("[data-help]");
    if (h) { ev.stopPropagation(); showHelpTip(h, ev); }
    else if (!tip.contains(ev.target)) { hideTip(); }
  });

  const state = {
    view: "median", // "median" or repeat number 1..5
    rep: DATA.runs[0].representative_repeat || 1,
    scale: "linear",
    latmode: "201",
  };

  // Preserve original server-rendered median KPI HTML so toggling back is instant and exact
  const savedKpis = {};
  document.querySelectorAll(".kpi-grid").forEach(grid => {
    const rIdx = Number(grid.dataset.runIdx);
    savedKpis[rIdx] = {};
    grid.querySelectorAll(".kpi").forEach(card => {
      const key = card.dataset.kpiKey;
      savedKpis[rIdx][key] = {
        val: card.querySelector(".kpi-val").textContent,
        sub: card.querySelector(".kpi-sub").innerHTML,
      };
    });
  });

  function detectDefaultScale() {
    let lo = Infinity, hi = 0;
    for (const r of DATA.runs) {
      const rep = r.repeats.find(x => x.n === state.rep) || r.repeats[0];
      const req = rep && rep.timeseries && rep.timeseries.requests;
      if (!req) continue;
      for (const v of (req.p99_201_ms || [])) {
        if (v != null && v > 0) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
      }
    }
    return (hi > 0 && hi / Math.max(1, lo) > 15) ? "log" : "linear";
  }
  state.scale = detectDefaultScale();

  function syncButtons() {
    document.querySelectorAll(".view-btn").forEach(b => b.classList.toggle("active", b.dataset.view === String(state.view)));
    document.querySelectorAll(".scale-btn").forEach(b => b.classList.toggle("active", b.dataset.scale === state.scale));
    document.querySelectorAll(".latmode-btn").forEach(b => b.classList.toggle("active", b.dataset.latmode === state.latmode));
    const note = document.getElementById("view-status-note");
    if (note) {
      note.textContent = state.view === "median"
        ? `현재: 5회 반복 중앙값 표시 중 · 아래 시계열 차트는 대표 회차(${state.rep}회차) 기준`
        : `현재: ${state.view}회차 단일 실행 결과와 시계열 차트를 표시 중`;
    }
  }

  function updateKpis() {
    const isMed = state.view === "median";
    document.querySelectorAll(".kpi-grid").forEach(grid => {
      const rIdx = Number(grid.dataset.runIdx);
      const run = DATA.runs[rIdx];
      const rep = !isMed ? run.repeats.find(x => x.n === Number(state.view)) : null;
      grid.querySelectorAll(".kpi").forEach(card => {
        const key = card.dataset.kpiKey;
        const unit = card.dataset.kpiUnit;
        const valEl = card.querySelector(".kpi-val");
        const subEl = card.querySelector(".kpi-sub");
        const stripEl = card.querySelector(".kpi-strip");
        const deltaEl = card.querySelector(".kpi-delta");
        if (isMed) {
          valEl.textContent = savedKpis[rIdx][key].val;
          subEl.innerHTML = savedKpis[rIdx][key].sub;
          if (stripEl) stripEl.style.display = "";
          if (deltaEl) deltaEl.style.display = "";
        } else if (rep) {
          const vals = rep.values || {};
          const v = vals[key];
          valEl.textContent = fmtPlain(v, unit);
          if (stripEl) stripEl.style.display = "none";
          if (deltaEl) deltaEl.style.display = "none";
          if (key === "p99_201_ms" && vals.p50_201_ms != null) {
            subEl.textContent = `${rep.n}회차 · 평소(p50) ${fmtPlain(vals.p50_201_ms, "ms")}`;
          } else {
            subEl.textContent = `${rep.n}회차 · ${rep.completion} / ${rep.validity}` + (rep.slo ? ` / SLO ${rep.slo}` : "");
          }
        }
      });
    });
  }

  function repOf(run) {
    const targetN = state.view === "median" ? (run.representative_repeat || state.rep) : Number(state.view);
    return run.repeats.find(x => x.n === targetN) || null;
  }

  function faultWindows(rep) {
    if (rep && rep.faults_actual && rep.faults_actual.length) {
      return rep.faults_actual.filter(f => f.apply_rel_s != null && f.remove_rel_s != null)
        .map(f => [f.apply_rel_s, f.remove_rel_s]);
    }
    return (DATA.background.faults || []).map(f => [f.apply_at_s, f.remove_at_s]);
  }

  function drawFaults(svg, wins, xOf, pt, ph) {
    for (const [a, b] of wins) {
      const x1 = xOf(a), x2 = xOf(b);
      svg.appendChild(el("rect", {x: x1, y: pt, width: Math.max(2, x2 - x1), height: ph, fill: "var(--fault-fill)"}));
      svg.appendChild(el("line", {x1: x1, y1: pt, x2: x1, y2: pt + ph, stroke: "var(--bad)", "stroke-width": 1, "stroke-dasharray": "3 3"}));
      svg.appendChild(el("line", {x1: x2, y1: pt, x2: x2, y2: pt + ph, stroke: "var(--bad)", "stroke-width": 1, "stroke-dasharray": "3 3"}));
    }
  }

  function renderLatency() {
    const box = document.getElementById("chart-latency");
    if (!box) return;
    box.textContent = "";
    const w = 960, h = 240, pl = 56, pr = 18, pt = 18, pb = 28;
    const pw = w - pl - pr, ph = h - pt - pb;

    const p99Key = state.latmode === "201" ? "p99_201_ms" : "p99_all_ms";
    const p50Key = state.latmode === "201" ? "p50_201_ms" : "p50_all_ms";
    const items = [];
    let dur = 120, vmax = 0;
    const sloBudget = DATA.background.slo && DATA.background.slo.budget_ms;
    if (sloBudget) vmax = Math.max(vmax, sloBudget * 1.15);

    DATA.runs.forEach((run, idx) => {
      const rep = repOf(run);
      const ts = rep && rep.timeseries;
      if (!ts || !ts.requests) return;
      dur = Math.max(dur, ts.duration_s || 120);
      const p99 = ts.requests[p99Key] || [];
      const p50 = ts.requests[p50Key] || [];
      for (const v of p99) if (v != null) vmax = Math.max(vmax, v);
      for (const v of p50) if (v != null) vmax = Math.max(vmax, v);
      items.push({run, rep, ts, p99, p50, color: COLORS[idx % COLORS.length]});
    });

    if (!items.length) {
      const d = document.createElement("div");
      d.className = "empty-box";
      d.textContent = "선택한 회차에 응답 지연 시계열 데이터가 없습니다.";
      box.appendChild(d);
      return;
    }
    if (vmax <= 0) vmax = 100;
    const useLog = state.scale === "log";
    const xOf = t => pl + (Math.max(0, Math.min(dur, t)) / dur) * pw;
    const yOf = v => {
      if (useLog) {
        const lv = Math.log10(Math.max(1, v));
        const lm = Math.log10(Math.max(10, vmax * 1.15));
        return pt + ph - (lv / lm) * ph;
      }
      return pt + ph - (Math.max(0, v) / (vmax * 1.08)) * ph;
    };

    const svg = el("svg", {class: "chart-svg", viewBox: `0 0 ${w} ${h}`});
    drawFaults(svg, faultWindows(items[0].rep), xOf, pt, ph);

    const yTicks = useLog
      ? [1, 10, 50, 100, 500, 1000, 5000, 10000, 20000].filter(v => v <= vmax * 1.15)
      : [0, 0.25, 0.5, 0.75, 1.0].map(f => vmax * 1.08 * f);
    for (const v of yTicks) {
      const y = yOf(v);
      svg.appendChild(el("line", {x1: pl, y1: y, x2: w - pr, y2: y, stroke: "var(--grid)", "stroke-width": 1}));
      svg.appendChild(el("text", {x: pl - 6, y: y + 3, "text-anchor": "end", "font-size": 10, fill: "var(--subtle)"}, v >= 1000 ? (v/1000).toFixed(v%1000?1:0)+"초" : Math.round(v)+"ms"));
    }
    for (let t = 0; t <= dur; t += 20) {
      svg.appendChild(el("text", {x: xOf(t), y: h - 8, "text-anchor": "middle", "font-size": 10, fill: "var(--subtle)"}, t + "초"));
    }
    if (sloBudget) {
      const sy = yOf(sloBudget);
      svg.appendChild(el("line", {x1: pl, y1: sy, x2: w - pr, y2: sy, stroke: "var(--warn)", "stroke-width": 1.4, "stroke-dasharray": "5 4"}));
      svg.appendChild(el("text", {x: w - pr - 4, y: sy - 4, "text-anchor": "end", "font-size": 10, "font-weight": 600, fill: "var(--warn)"}, `목표 기준 ${sloBudget}ms`));
    }

    function polyPath(tsArr, vals) {
      let d = "", pen = false;
      for (let i = 0; i < tsArr.length; i++) {
        const v = vals[i];
        if (v == null) { pen = false; continue; }
        d += (pen ? "L" : "M") + xOf(tsArr[i] + 1).toFixed(1) + "," + yOf(v).toFixed(1) + " ";
        pen = true;
      }
      return d;
    }

    for (const it of items) {
      const p50d = polyPath(it.ts.t, it.p50);
      if (p50d) svg.appendChild(el("path", {d: p50d, fill: "none", stroke: it.color, "stroke-width": 1.2, "stroke-dasharray": "4 3", opacity: 0.55}));
      const p99d = polyPath(it.ts.t, it.p99);
      if (p99d) svg.appendChild(el("path", {d: p99d, fill: "none", stroke: it.color, "stroke-width": 2.2}));
    }

    const cross = el("line", {x1: 0, y1: pt, x2: 0, y2: pt + ph, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"});
    svg.appendChild(cross);
    const hit = el("rect", {x: pl, y: pt, width: pw, height: ph, fill: "transparent", style: "cursor:crosshair"});
    hit.addEventListener("mousemove", ev => {
      const rect = svg.getBoundingClientRect();
      const mx = (ev.clientX - rect.left) / rect.width * w;
      const sec = Math.max(0, Math.min(dur - 1, (mx - pl) / pw * dur));
      const bS = items[0].ts.bucket_s || 2;
      const idx = Math.floor(sec / bS);
      const cx = xOf(idx * bS + 1);
      cross.setAttribute("x1", cx); cross.setAttribute("x2", cx); cross.setAttribute("visibility", "visible");
      const rows = [];
      for (const it of items) {
        const v99 = it.p99[idx], v50 = it.p50[idx];
        rows.push([`${it.run.impl} (${it.rep.n}회차) p99`, v99 != null ? `${v99.toLocaleString()} ms` : "없음", it.color]);
        rows.push([`${it.run.impl} (${it.rep.n}회차) p50`, v50 != null ? `${v50.toLocaleString()} ms` : "없음", it.color]);
      }
      showTip(ev, `${idx * bS}초 ~ ${(idx + 1) * bS}초`, rows);
    });
    hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
    svg.appendChild(hit);
    box.appendChild(svg);
  }

  function renderThroughput() {
    const box = document.getElementById("chart-throughput");
    if (!box) return;
    box.textContent = "";
    const w = 460, h = 185, pl = 40, pr = 12, pt = 14, pb = 26;
    const pw = w - pl - pr, ph = h - pt - pb;

    DATA.runs.forEach((run, rIdx) => {
      const rep = repOf(run);
      const card = document.createElement("div");
      card.style.border = "1px solid var(--border)";
      card.style.borderRadius = "10px";
      card.style.padding = "10px 12px";
      const hd = document.createElement("div");
      hd.className = "impl-header";
      const dot = document.createElement("span");
      dot.className = "impl-dot"; dot.style.background = COLORS[rIdx % COLORS.length];
      hd.appendChild(dot);
      const nm = document.createElement("b");
      nm.textContent = `${run.impl}` + (rep ? ` (${rep.n}회차)` : "");
      hd.appendChild(nm);
      card.appendChild(hd);

      const ts = rep && rep.timeseries;
      if (!ts || !ts.requests) {
        const em = document.createElement("div"); em.className = "empty-box"; em.textContent = "시계열 없음";
        card.appendChild(em); box.appendChild(card); return;
      }
      const req = ts.requests;
      const dur = ts.duration_s || 120;
      const n = ts.t.length;
      const vmax = Math.max(10, ...req.total_rps.map(v => v || 0)) * 1.1;
      const xOf = t => pl + (Math.max(0, Math.min(dur, t)) / dur) * pw;
      const yOf = v => pt + ph - (Math.max(0, v) / vmax) * ph;
      const bw = Math.max(2, pw / n - 0.8);

      const svg = el("svg", {class: "chart-svg", viewBox: `0 0 ${w} ${h}`});
      drawFaults(svg, faultWindows(rep), xOf, pt, ph);

      for (const frac of [0, 0.5, 1]) {
        const gy = pt + ph * (1 - frac);
        svg.appendChild(el("line", {x1: pl, y1: gy, x2: w - pr, y2: gy, stroke: "var(--grid)", "stroke-width": 1}));
        svg.appendChild(el("text", {x: pl - 5, y: gy + 3, "text-anchor": "end", "font-size": 9.5, fill: "var(--subtle)"}, Math.round(vmax * frac)));
      }
      for (let t = 0; t <= dur; t += 20) {
        svg.appendChild(el("text", {x: xOf(t), y: h - 7, "text-anchor": "middle", "font-size": 9.5, fill: "var(--subtle)"}, t + "초"));
      }

      const hasSplit = Boolean(req.ok_in_budget_rps);
      const stacks = hasSplit
        ? [
            ["ok_in_budget_rps", "#059669", "201 정상 (기준 이내)"],
            ["ok_slow_rps", "#f59e0b", "201 지연 초과"],
            ["err_4xx_rps", "#ea580c", "4xx 오류"],
            ["err_5xx_rps", "#e11d48", "5xx 실패"],
            ["timeout_rps", "#7f1d1d", "타임아웃"],
          ]
        : [
            ["ok_201_rps", "#059669", "201 성공"],
            ["err_4xx_rps", "#ea580c", "4xx 오류"],
            ["err_5xx_rps", "#e11d48", "5xx 실패"],
            ["timeout_rps", "#7f1d1d", "타임아웃"],
          ];
      for (let i = 0; i < n; i++) {
        let base = 0;
        const bx = pl + (i / n) * pw;
        for (const [k, col] of stacks) {
          const v = (req[k] && req[k][i]) || 0;
          if (v <= 0) continue;
          const yTop = yOf(base + v), yBot = yOf(base);
          svg.appendChild(el("rect", {x: bx, y: yTop, width: bw, height: Math.max(0.5, yBot - yTop), fill: col}));
          base += v;
        }
      }

      const cross = el("line", {x1: 0, y1: pt, x2: 0, y2: pt + ph, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"});
      svg.appendChild(cross);
      const hit = el("rect", {x: pl, y: pt, width: pw, height: ph, fill: "transparent", style: "cursor:crosshair"});
      hit.addEventListener("mousemove", ev => {
        const rect = svg.getBoundingClientRect();
        const mx = (ev.clientX - rect.left) / rect.width * w;
        const idx = Math.max(0, Math.min(n - 1, Math.floor((mx - pl) / pw * n)));
        const cx = pl + ((idx + 0.5) / n) * pw;
        cross.setAttribute("x1", cx); cross.setAttribute("x2", cx); cross.setAttribute("visibility", "visible");
        const rows = stacks.map(([k, col, lbl]) => [lbl, `${((req[k] && req[k][idx]) || 0).toFixed(1)} req/s`, col]);
        showTip(ev, `${run.impl} (${rep.n}회차) · ${ts.t[idx]}초`, rows);
      });
      hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
      svg.appendChild(hit);
      card.appendChild(svg);
      box.appendChild(card);
    });
  }

  function renderInternals() {
    const box = document.getElementById("chart-internals");
    if (!box) return;
    box.textContent = "";
    const w = 460, h = 175, pl = 42, pr = 12, pt = 14, pb = 24;
    const pw = w - pl - pr, ph = h - pt - pb;

    const preferredOrder = [
      "tomcat_threads_busy_threads",
      "chaos_business_inflight",
      "hikaricp_connections_active",
      "hikaricp_connections_pending",
    ];
    const metricLabels = {
      tomcat_threads_busy_threads: "Tomcat 사용 스레드",
      chaos_business_inflight: "처리 중 요청 수",
      hikaricp_connections_active: "DB 활성 커넥션",
      hikaricp_connections_pending: "DB 대기 커넥션",
    };
    const metricColors = {
      tomcat_threads_busy_threads: "#2563eb",
      chaos_business_inflight: "#7c3aed",
      hikaricp_connections_active: "#0d9488",
      hikaricp_connections_pending: "#ea580c",
    };

    DATA.runs.forEach((run, rIdx) => {
      const rep = repOf(run);
      const card = document.createElement("div");
      card.style.border = "1px solid var(--border)";
      card.style.borderRadius = "10px";
      card.style.padding = "10px 12px";
      const hd = document.createElement("div");
      hd.className = "impl-header";
      const dot = document.createElement("span");
      dot.className = "impl-dot"; dot.style.background = COLORS[rIdx % COLORS.length];
      hd.appendChild(dot);
      const nm = document.createElement("b");
      nm.textContent = `${run.impl}` + (rep ? ` (${rep.n}회차)` : "") + " — 스레드 · DB 풀 · CPU";
      hd.appendChild(nm);
      card.appendChild(hd);

      const ts = rep && rep.timeseries;
      if (!ts || (!ts.metrics && !ts.containers)) {
        const em = document.createElement("div"); em.className = "empty-box"; em.textContent = "내부 지표 없음";
        card.appendChild(em); box.appendChild(card); return;
      }

      const dur = ts.duration_s || 120;
      const xOf = t => pl + (Math.max(0, Math.min(dur, t)) / dur) * pw;

      const mKeys = Object.keys(ts.metrics || {}).filter(k => !k.endsWith("_count") && !k.endsWith("_total") && k !== "jvm_threads_live_threads");
      mKeys.sort((a, b) => {
        const ia = preferredOrder.indexOf(a), ib = preferredOrder.indexOf(b);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
      });
      const shown = mKeys.slice(0, 4);
      if (shown.length) {
        let vmax = 10, capVal = null, capName = "";
        for (const k of shown) {
          const m = ts.metrics[k];
          for (const v of m.values) if (v != null) vmax = Math.max(vmax, v);
          if (k === "tomcat_threads_busy_threads" && m.cap) { capVal = m.cap; capName = `스레드 상한 ${m.cap}`; vmax = Math.max(vmax, m.cap); }
        }
        vmax *= 1.1;
        const yOf = v => pt + ph - (Math.max(0, v) / vmax) * ph;
        const svg = el("svg", {class: "chart-svg", viewBox: `0 0 ${w} ${h}`});
        drawFaults(svg, faultWindows(rep), xOf, pt, ph);
        for (const frac of [0, 0.5, 1]) {
          const gy = pt + ph * (1 - frac);
          svg.appendChild(el("line", {x1: pl, y1: gy, x2: w - pr, y2: gy, stroke: "var(--grid)", "stroke-width": 1}));
          svg.appendChild(el("text", {x: pl - 5, y: gy + 3, "text-anchor": "end", "font-size": 9.5, fill: "var(--subtle)"}, Math.round(vmax * frac)));
        }
        for (let t = 0; t <= dur; t += 20) {
          svg.appendChild(el("text", {x: xOf(t), y: h - 6, "text-anchor": "middle", "font-size": 9.5, fill: "var(--subtle)"}, t + "초"));
        }
        if (capVal != null) {
          const cy = yOf(capVal);
          svg.appendChild(el("line", {x1: pl, y1: cy, x2: w - pr, y2: cy, stroke: "var(--bad)", "stroke-width": 1.2, "stroke-dasharray": "4 3"}));
          svg.appendChild(el("text", {x: w - pr - 2, y: cy - 3, "text-anchor": "end", "font-size": 9.5, fill: "var(--bad)"}, capName));
        }
        for (let mi = 0; mi < shown.length; mi++) {
          const k = shown[mi], m = ts.metrics[k];
          const col = metricColors[k] || COLORS[mi % COLORS.length];
          let d = "", pen = false;
          for (let i = 0; i < ts.t.length; i++) {
            const v = m.values[i];
            if (v == null) { pen = false; continue; }
            d += (pen ? "L" : "M") + xOf(ts.t[i] + 1).toFixed(1) + "," + yOf(v).toFixed(1) + " ";
            pen = true;
          }
          if (d) svg.appendChild(el("path", {d: d, fill: "none", stroke: col, "stroke-width": 1.8}));
        }
        const cross = el("line", {x1: 0, y1: pt, x2: 0, y2: pt + ph, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"});
        svg.appendChild(cross);
        const hit = el("rect", {x: pl, y: pt, width: pw, height: ph, fill: "transparent", style: "cursor:crosshair"});
        hit.addEventListener("mousemove", ev => {
          const rect = svg.getBoundingClientRect();
          const mx = (ev.clientX - rect.left) / rect.width * w;
          const idx = Math.max(0, Math.min(ts.t.length - 1, Math.floor((mx - pl) / pw * ts.t.length)));
          const cx = xOf(ts.t[idx] + 1);
          cross.setAttribute("x1", cx); cross.setAttribute("x2", cx); cross.setAttribute("visibility", "visible");
          const rows = shown.map((k, mi) => {
            const v = ts.metrics[k].values[idx];
            return [metricLabels[k] || k, v != null ? String(v) : "없음", metricColors[k] || COLORS[mi % COLORS.length]];
          });
          showTip(ev, `${run.impl} (${rep.n}회차) · ${ts.t[idx]}초`, rows);
        });
        hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); hideTip(); });
        svg.appendChild(hit);

        const leg = document.createElement("div"); leg.className = "legend";
        shown.forEach((k, mi) => {
          const it = document.createElement("span"); it.className = "legend-item";
          const sw = document.createElement("span"); sw.className = "swatch"; sw.style.background = metricColors[k] || COLORS[mi % COLORS.length];
          it.appendChild(sw); it.appendChild(document.createTextNode(metricLabels[k] || k));
          leg.appendChild(it);
        });
        card.appendChild(leg);
        card.appendChild(svg);
      }

      const roles = ["app", "k6", "db", "lookup"].filter(ro => ts.containers && ts.containers[ro]);
      if (roles.length) {
        const roleCol = {app: "#2563eb", k6: "#ea580c", db: "#0d9488", lookup: "#7c3aed"};
        let cmax = 20;
        for (const ro of roles) for (const v of ts.containers[ro].cpu_pct) if (v != null) cmax = Math.max(cmax, v);
        cmax *= 1.1;
        const ch = 126, cph = ch - pt - pb;
        const yOf = v => pt + cph - (Math.max(0, v) / cmax) * cph;
        const svg2 = el("svg", {class: "chart-svg", viewBox: `0 0 ${w} ${ch}`});
        drawFaults(svg2, faultWindows(rep), xOf, pt, cph);
        for (const frac of [0, 0.5, 1]) {
          const gy = pt + cph * (1 - frac);
          svg2.appendChild(el("line", {x1: pl, y1: gy, x2: w - pr, y2: gy, stroke: "var(--grid)", "stroke-width": 1}));
          svg2.appendChild(el("text", {x: pl - 5, y: gy + 3, "text-anchor": "end", "font-size": 9.5, fill: "var(--subtle)"}, Math.round(cmax * frac) + "%"));
        }
        for (let t = 0; t <= dur; t += 20) {
          svg2.appendChild(el("text", {x: xOf(t), y: ch - 6, "text-anchor": "middle", "font-size": 9.5, fill: "var(--subtle)"}, t + "초"));
        }
        for (const ro of roles) {
          const vals = ts.containers[ro].cpu_pct;
          let d = "", pen = false;
          for (let i = 0; i < ts.t.length; i++) {
            const v = vals[i];
            if (v == null) { pen = false; continue; }
            d += (pen ? "L" : "M") + xOf(ts.t[i] + 1).toFixed(1) + "," + yOf(v).toFixed(1) + " ";
            pen = true;
          }
          if (d) svg2.appendChild(el("path", {d: d, fill: "none", stroke: roleCol[ro] || "#64748b", "stroke-width": 1.6}));
        }
        const cross2 = el("line", {x1: 0, y1: pt, x2: 0, y2: pt + cph, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden"});
        svg2.appendChild(cross2);
        const hit2 = el("rect", {x: pl, y: pt, width: pw, height: cph, fill: "transparent", style: "cursor:crosshair"});
        hit2.addEventListener("mousemove", ev => {
          const rect = svg2.getBoundingClientRect();
          const mx = (ev.clientX - rect.left) / rect.width * w;
          const idx = Math.max(0, Math.min(ts.t.length - 1, Math.floor((mx - pl) / pw * ts.t.length)));
          const cx = xOf(ts.t[idx] + 1);
          cross2.setAttribute("x1", cx); cross2.setAttribute("x2", cx); cross2.setAttribute("visibility", "visible");
          const rows = roles.map(ro => {
            const v = ts.containers[ro].cpu_pct[idx];
            return [`${ro} CPU`, v != null ? `${v.toFixed(1)}%` : "없음", roleCol[ro]];
          });
          showTip(ev, `${run.impl} 컨테이너 CPU · ${ts.t[idx]}초`, rows);
        });
        hit2.addEventListener("mouseleave", () => { cross2.setAttribute("visibility", "hidden"); hideTip(); });
        svg2.appendChild(hit2);

        const leg2 = document.createElement("div"); leg2.className = "legend";
        leg2.style.marginTop = "8px";
        roles.forEach(ro => {
          const it = document.createElement("span"); it.className = "legend-item";
          const sw = document.createElement("span"); sw.className = "swatch"; sw.style.background = roleCol[ro];
          it.appendChild(sw); it.appendChild(document.createTextNode(`${ro} CPU%`));
          leg2.appendChild(it);
        });
        card.appendChild(leg2);
        card.appendChild(svg2);
      }

      box.appendChild(card);
    });
  }

  function renderAll() {
    syncButtons();
    updateKpis();
    renderLatency();
    renderThroughput();
    renderInternals();
  }

  document.querySelectorAll(".view-btn").forEach(b => b.addEventListener("click", () => {
    state.view = b.dataset.view === "median" ? "median" : Number(b.dataset.view);
    if (state.view !== "median") state.rep = state.view;
    else state.rep = DATA.runs[0].representative_repeat || 1;
    renderAll();
  }));
  document.querySelectorAll(".scale-btn").forEach(b => b.addEventListener("click", () => { state.scale = b.dataset.scale; renderAll(); }));
  document.querySelectorAll(".latmode-btn").forEach(b => b.addEventListener("click", () => { state.latmode = b.dataset.latmode; renderAll(); }));
  renderAll();
})();
"""


def _render_hero_spec_strip(data):
    """Show the 4 core test rules (load, fault, SLO 500ms budget, recovery) at the very top before any KPI."""
    bg = data["background"]
    wl = bg.get("workload") or {}
    slo = bg.get("slo") or {}
    rec = bg.get("recovery") or {}
    faults = bg.get("faults") or []
    items = []
    if wl.get("rate") is not None:
        items.append(("부하 조건", f'초당 {wl["rate"]}건 · {wl.get("measured_s", 120)}초 측정 (5회 반복)'))
    if faults:
        f_txt = ", ".join(f'{_fault_label_ko(f)} ({f["apply_at_s"]}~{f["remove_at_s"]}초)' for f in faults)
        items.append(("주입 장애", f_txt))
    else:
        items.append(("주입 장애", "없음 (정상 기준선)"))
    if slo:
        items.append((
            "성공 기준 (사전 정의 SLO)",
            f'{slo.get("budget_ms")}ms 이내 201 응답 · 성공률 {slo.get("success_ratio", 0)*100:.0f}% 이상',
        ))
    if rec and faults:
        items.append(("복구 기준", f'장애 해제 후 {rec.get("max_s")}초 내 연속 {rec.get("consecutive")}회 정상'))
    if not items:
        return ""
    cells = "".join(
        f'<div class="spec-item"><div class="spec-k">{escape(k)}</div><div class="spec-v">{escape(v)}</div></div>'
        for k, v in items
    )
    return f'<div class="spec-strip">{cells}</div>'


def render_html(data, analysis=None):
    """Render deterministic self-contained HTML from validated report_data and optional analysis."""
    runs = data["runs"]
    title = f'{data["problem"]}/{data["scenario"]}'
    eng = runs[0]["identity"].get("engine") or {}
    mem_gib = ((eng.get("memory_bytes") or 0) / (1024**3))
    env_label = f'{eng.get("product", "?")} · {eng.get("architecture", "?")} · {eng.get("cpus", "?")} CPU · {mem_gib:.0f} GiB'

    appendix_heading = "4. 상세 원시 데이터 및 부록" if analysis else "3. 상세 원시 데이터 및 부록"
    ai_hint = ""
    if not analysis:
        run_args = " ".join(f'results/{r["run_id"]}' for r in runs)
        ai_hint = (
            '<details><summary>AI 분석(analysis.json) 추가 방법</summary><div class="details-body">'
            '<p class="note" style="margin:0 0 6px">필요할 때 아래 명령으로 경량 JSON을 뽑아 LLM 분석을 합성할 수 있습니다:</p>'
            f'<pre>uv run chaos report {escape(run_args)} --json --compact\n'
            f'uv run chaos report {escape(run_args)} --analysis &lt;analysis.json&gt;</pre></div></details>'
        )

    brief = data["background"].get("scenario_brief") or {}
    faults = data["background"].get("faults") or []
    subtitle = brief.get("scenario_title") or (
        ", ".join(f'{_fault_label_ko(f)} ({f["apply_at_s"]}~{f["remove_at_s"]}초)' for f in faults)
        if faults
        else (data["background"].get("problem_description") or "장애 없는 정상 상태 기준선 테스트")
    )

    body_parts = [
        '<div class="wrap">',
        '<header class="hero">',
        '<div class="hero-top">',
        f'<div><h1>chaos-lab · {escape(title)}</h1>'
        f'<p class="subtitle">{escape(subtitle)}</p></div>',
        '<button type="button" id="theme-toggle" class="btn">테마 전환</button>',
        "</div>",
        '<div class="meta-line">',
        f'<span>비교 구현: <b>{", ".join(escape(r["impl"]) for r in runs)}</b></span>',
        f'<span>실행 환경: {escape(env_label)}</span>',
        "</div>",
        _render_hero_spec_strip(data),
        "</header>",
        _render_kpi_section(data, analysis),
        _render_background_section(data),
        _render_charts_section(data),
        _render_analysis_section(data, analysis),
        f"<h2>{appendix_heading}</h2>",
        *[_render_run_appendix(r, i) for i, r in enumerate(runs)],
        ai_hint,
        "</div>",
        '<div id="chaos-tooltip" class="tooltip" role="tooltip"></div>',
        f'<script id="chaos-report-data" type="application/json">{_safe_json_script(data)}</script>',
        (f'<script id="chaos-report-analysis" type="application/json">{_safe_json_script(analysis)}</script>' if analysis else ""),
        f"<script>{JS}</script>",
    ]

    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta name="chaos-renderer-version" content="{data["renderer_version"]}">'
        f"<title>chaos-lab · {escape(title)}</title>"
        f"<style>{CSS}</style></head><body>\n"
        + "\n".join(p for p in body_parts if p)
        + "\n</body></html>\n"
    )
