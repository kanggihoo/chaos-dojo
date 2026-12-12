# 리포트 LLM 분석 작성 가이드 (`analysis.json`)

실험이 끝난 뒤 LLM이 리포트에 해석을 붙일 때 따르는 표준 절차와 작성 규칙이다.
스키마 정본은 [`schemas/report-analysis.schema.json`](../../schemas/report-analysis.schema.json)에 있다.

## 1. 실행 워크플로우 (3단계)

1. **경량 입력 JSON 추출** — 원본 `results/`(수십 MB)를 직접 읽지 않고 아래 명령으로 요약 JSON만 뽑는다.
   ```
   uv run chaos report results/<run-1> results/<run-2> --json --compact
   ```
2. **`analysis.json` 작성** — 생성된 경량 JSON만 읽고 아래 6개 고정 슬롯을 채운다.
3. **최종 HTML 합성** — `--analysis`로 합성한다. (`--out`으로 원하는 경로 지정 가능, 기존 파일 덮어쓰기 금지)
   ```
   uv run chaos report results/<run-1> results/<run-2> --analysis <analysis.json>
   ```

## 2. 고정 슬롯별 작성 기준

| 필드 | 역할 | 작성 규칙 |
|---|---|---|
| `schema_version` | 버전 | `1` 고정 |
| `target_run_ids` | 대상 run 바인딩 | `report-data.json`의 `target_run_ids`와 정확히 같은 집합(불일치 시 exit 2 거부) |
| `executive_summary` | 최상단 핵심 결론 | 2~3문장, 결론 먼저. 가장 큰 수치 차이와 핵심 원인을 한눈에 요약 |
| `key_findings` | 핵심 발견 목록 | 각 항목은 `{ title, evidence, explanation }` 쌍. `evidence`에는 경량 JSON에 실제 있는 수치·시각만 쓰고, `explanation`에 백엔드 메커니즘(스레드 고갈·큐잉·DB 풀 대기 등)을 설명 |
| `impl_tradeoffs` | 구현별 장단점 | 비교 대상 impl마다 1개씩 `{ impl, strength, weakness, when_to_use }` 작성 |
| `follow_up_answers` | 후속 질문 정리 | `{ question, status, answer }`. `status`는 `"answered"`(이번 run으로 확인됨) 또는 `"open"`(다음 실험 후보) |
| `limitations_and_next` | 한계 및 다음 실험 | 편차(CV>10%) 원인, 시나리오가 보여 주지 못한 조건, 다음 impl/시나리오 제안 |

## 3. 표현 및 금지 규칙

- **실무 한국어 용어를 쓴다**: `정상 응답률`, `p99 응답 시간`, `장애 복구 시간`, `응답 유실 주문(타임아웃 후 DB 저장)`, `데이터 정합성 오류`처럼 바로 읽히는 표현을 쓰고, 어색한 직역이나 영문 전문어 남발을 피한다.
- **수치 조작·HTML 직접 작성 금지**: `report-data.json`에 없는 숫자를 지어내거나 HTML을 손으로 쓰지 않는다. 스키마에 없는 필드는 자동 거부된다.
- **교차 환경(`cross_env: true`) 금지**: 서로 다른 호스트·엔진 비교에서는 승자나 개선율 우열을 단정하지 않는다.
- **편차(CV>10%)와 한계 숨기지 않기**: `investigate: true` 항목이나 `not_full_five: true`가 있으면 `limitations_and_next`에서 원인을 짚는다.
