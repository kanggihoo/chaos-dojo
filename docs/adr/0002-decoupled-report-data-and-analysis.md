# Report data and LLM analysis are separate JSON contracts rendered into a single HTML

`chaos report` transforms stored run results into a versioned `report-data.json` contract and renders a self-contained HTML file (inline CSS/SVG and minimal vanilla JS) with zero Node.js or external CDN dependencies. Optional LLM-authored interpretation lives in a separate, schema-validated `analysis.json` file bound to the target `run_id` set and merged at render time via `--analysis`. We chose this so reports work offline and over `file://` on every supported host without adding a frontend toolchain, so LLM token cost stays low (via `--json --compact`) while preventing an LLM from altering measured numbers or hand-writing HTML, and so any future frontend or Rust CLI can consume the same `report-data.json` contract.

## Considered Options

- **React single-file bundle (Vite + chart library) committed as a template**: richer component ergonomics, but introduces a Node/Vite build pipeline for UI edits and couples the repo to a second toolchain outside the fixed `Docker + uv` host requirement.
- **Standalone React SPA fetching `.json` over HTTP**: suited for browsing many reports together, but cannot be opened directly via `file://` and requires running a local server.
- **Single editable report JSON where the LLM fills empty slots in place**: fewer files, but lets an LLM accidentally mutate numeric metrics, verdicts, or identity fields.
- **Calling an LLM API directly from `chaos report`**: one-step UX, but adds network, API key, cost, and nondeterminism to a deterministic offline harness.

## Consequences

- Charting and interactive controls (repeat switcher, Linear/Log latency scale toggle, config diff collapse) are implemented in inline SVG and minimal vanilla JS inside Python-generated HTML.
- LLM workflows follow a two-step contract (`chaos report ... --json --compact` → write `analysis.json` → `chaos report ... --analysis analysis.json`), enforced by `schemas/report-data.schema.json` and `schemas/report-analysis.schema.json`.
- Any future multi-report web viewer or Rust rewrite can consume `report-data.json` and `analysis.json` directly without re-parsing raw `k6/*.jsonl` or Prometheus exports.
- Existing historical `results/*/report.html` files remain untouched; byte-for-byte reproducibility (experiment-harness AC-35) applies within the same renderer version.
