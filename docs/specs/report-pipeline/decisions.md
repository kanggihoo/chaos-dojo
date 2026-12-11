# 리포트 파이프라인 (report-pipeline) 결정 사항

Glossary: [GLOSSARY.md](../../../GLOSSARY.md) · ADRs: [0002](../../adr/0002-decoupled-report-data-and-analysis.md)

## D-1 범위와 기존 chaos report 통합
- Status: settled
- Decision: 기존 `chaos report`를 `results/ → report-data.json → self-contained HTML` 2단계 파이프라인으로 업그레이드한다. 비교 단위는 단일 run 또는 같은 scenario의 1~N개 impl 비교로 고정한다. 이미 커밋된 과거 `results/*/report.html`은 건드리지 않고, `experiment-harness`의 AC-35 재현성 검사는 동일 렌더러 버전 기준 재현으로 조정한다.
- Rejected: 기존 `chaos report`를 두고 별도 명령 추가 → 리포트 체계가 둘로 갈라진다 · problem 전체 매트릭스(여러 scenario × impl) 종합 리포트를 함께 포함 → scenario마다 장애 타임라인과 해석 축이 달라 이번 범위를 넘긴다
- Reuse: `chaos/report.py#report_cmd` (modify) — 2단계 변환·렌더링과 새 옵션으로 확장한다 · `chaos/report.py#render_runs` (modify) — 새 HTML 렌더러로 교체한다 · `tests/test_e2e_results.py#test_recorded_run` (modify) — 과거 렌더러 버전의 커밋된 `report.html`을 덮어쓰지 않고 동일 버전 재현성만 검사한다 · `docs/specs/experiment-harness/spec.md#AC-35` (modify) — 재현성 기준을 동일 렌더러 버전으로 한정한다

## D-2 렌더링 기술 스택
- Status: settled
- Decision: Node·React 빌드 없이 Python이 정규화된 `report-data.json`을 내장한 단일 self-contained HTML(인라인 CSS/SVG + 최소 바닐라 JS)을 생성한다. 외부 네트워크 없이 오프라인과 `file://`에서 동작하며, 표준 `.json` 계약을 분리해 추후 별도 프론트엔드 소비를 열어 둔다.
- ADR: [0002](../../adr/0002-decoupled-report-data-and-analysis.md)

## D-3 CLI 표면과 출력 파일 규칙
- Status: settled
- Decision: `chaos report <runs...>`는 기본으로 `reports/<YYYYMMDD-HHMMSS>-<무작위>.html` 1개를 만든다. `--json`은 HTML 대신 `report-data.json`을 쓰고, `--compact`는 긴 시계열 배열을 뺀 요약 통계 JSON(LLM 입력용)을 출력한다. `--analysis <file>`은 분석 JSON을 합성해 HTML을 만들고, `--out <path>`는 지정 경로에 쓰되 기존 파일이 있으면 덮어쓰지 않고 exit 2로 거부한다. `reports/`는 gitignore를 유지한다.
- Rejected: 기본 실행마다 `.json`과 `.html` 두 파일을 `reports/`에 동시 생성 → 1실행 1파일 가정(`tests/test_report.py`)과 충돌한다 · `reports/` 전체를 git에 커밋 → 임시 리포트로 저장소가 오염되고 AC-14와 충돌한다
- Reuse: `chaos/cli.py#main` (modify) — `report` 서브커맨드에 `--json`, `--compact`, `--analysis`, `--out` 인자를 추가한다 · `chaos/report.py#report_cmd` (modify) — 새 옵션 처리와 파일 쓰기 규칙을 구현한다

## D-4 데이터 구역과 LLM 분석 2파일 분리·합성
- Status: settled
- Decision: 스크립트가 결정론적으로 `report-data.json`을 만들고, LLM은 `--json --compact` 출력만 읽어 고정 6필드(`schema_version`, `target_run_ids`, `executive_summary`, `key_findings`, `impl_tradeoffs`, `follow_up_answers`, `limitations_and_next`)의 `analysis.json`만 작성한다. `--analysis` 합성 시 스키마와 `target_run_ids` 집합 일치를 검증하고 어긋나면 exit 2로 거부한다.
- Reuse: `chaos/validate.py#schema_errors` (reuse) — `report-data`와 `report-analysis` JSON Schema 검증에 그대로 호출한다
- ADR: [0002](../../adr/0002-decoupled-report-data-and-analysis.md)

## D-5 배경지식 출처와 페이지 읽기 순서
- Status: settled
- Decision: 배경지식은 `results/<run-id>/inputs/` 스냅샷 내부 파일에서만 추출한다(YAML·계약·resolved 설정 필수, 스냅샷 `README.md` 지정 섹션 선택). 리포트는 상단 요약(KPI·경고·LLM 결론) → 실험 배경·타임라인 도식·impl 설정 Diff 표 → 백엔드 차트 4종 → LLM 상세 분석 → 접이식 원시 판정표·부록 순으로 배치한다. 분석 구역 외 모든 구역은 코드가 자동 생성한다.
- Rejected: 현재 저장소의 README를 직접 읽기 → 과거 run이 실행 당시 설명과 어긋나고 AC-39에 위배된다 · YAML 수치만 표시하고 README 설명 배제 → 백엔드 테스트 배경과 장애 의도가 전달되지 않는다

## D-6 백엔드 핵심 차트 4종과 시계열·비교 표시
- Status: settled
- Decision: 모든 scenario 공통 레이아웃으로 인라인 SVG 차트 4종(구간별 비교 바, 요청·상태코드 타임라인, 응답 지연 타임라인, `metrics/`·`docker-stats` 기반 앱 내부 자원 시계열)과 5회 repeat 산포 스트립을 제공한다. HTML용 `report-data.json`은 repeat 1~5의 2초 버킷 시계열을 담고, 대표 repeat(valid 중 201 p99 중앙값 근접)를 기본 표시하며 repeat 전환을 지원한다. 비교 시 지연은 같은 축 overlay + Y축 `Linear / Log` 토글, 상태 스택·내부 자원은 impl별 패널로 배치한다.
- Rejected: 5초 버킷 대표 repeat 1개만 단일 JSON에 저장 → HTML 차트 해상도가 뭉개지고 다른 repeat 전환이 불가능하다 · 모든 차트를 단일 축 overlay로만 그리기 → `naive`(14 s)와 `timeout`(0.2 s)처럼 스케일 차가 큰 지표나 스택 차트가 겹쳐 읽기 어렵다

## D-7 부분 run 및 누락 파일 폴백
- Status: settled
- Decision: `run.json`과 존재하는 `repeat.json`의 스키마 위반은 기존대로 exit 2로 거부한다. 중단된 부분 run(exit 3)이나 최소 테스트 fixture처럼 `inputs/`, `k6/measured.jsonl`, `metrics/*.json`, `docker-stats.jsonl`이 일부 없어도 실패하지 않고 해당 배경·차트 구역만 "데이터 없음" 안내로 폴백해 끝까지 렌더링한다.
- Rejected: 시계열·`inputs/` 파일 누락 시 리포트 생성을 거부 → 부분 run 열람(AC-39)과 기존 최소 fixture 테스트가 깨진다

## D-8 스키마 · 작성 가이드 · 용어
- Status: settled
- Decision: `schemas/report-data.schema.json`과 `schemas/report-analysis.schema.json`(각 valid/invalid 예시 포함)을 커밋한다. `AGENTS.md`에 토큰 효율적 리포트 분석 작성 절차(`--json --compact` → `analysis.json` → `--analysis`)를 추가한다. `GLOSSARY.md`에 `Report data`와 `Analysis` 용어를 정의한다.
- Reuse: none (modify) — `AGENTS.md`의 작업 규칙에 리포트 분석 작성 절차 2~3줄을 추가한다

## D-9 절대 일어나면 안 되는 것
- Status: settled
- Decision: 다음은 절대 일어나면 안 된다. (1) `analysis.json`이 수치·판정·신원·설정 필드를 덮어쓰거나 변조, (2) `target_run_ids` 불일치 또는 스키마 위반 `analysis.json` 합성, (3) `results/` 수정, 결과 밖 값(시각·난수·현재 저장소 README·홈 경로·자격 증명) 혼입, 비결정적 출력, (4) `--allow-cross-env` 비교에서의 승자·순위·변화량(delta) 강조, (5) 외부 CDN·네트워크 참조, (6) 기존 하네스 경고·증거(`완전한 5회 결과 아님`, `조사 신호`, `dirty`, `ambiguous`, 관측 스택 한계, 재현 명령) 누락.
