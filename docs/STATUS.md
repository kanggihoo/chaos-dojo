# 진행 현황 (2026-12-12)

실험 하네스(`experiment-harness`) 구현이 어디까지 왔는지, 어떻게 돌리는지, 무엇이 남았는지를 정리한다.
규칙의 원본은 [spec](specs/experiment-harness/spec.md)이고, 이 문서는 그 위의 진행 기록이다.

## 한 줄 요약

하네스와 첫 problem(`external-api`)의 3개 scenario × 2개 impl이 모두 구현돼 있고, `minipc`(`linux/amd64`, Ubuntu 26.04.1 LTS, Docker 29.10.1)에서 **6개 조합 모두 `exit 0` (5/5 valid)으로 완주**했다. `app.image_id` 동일(`AC-30`)과 `uv run pytest -m e2e` 40 passed까지 확인했다.

## 만든 것

| 위치 | 내용 |
|---|---|
| `chaos/` | Python CLI (`run`, `report`, `clean`). 검증 → Compose 생성 → 단계 실행 → 판정 → HTML 리포트 |
| `schemas/` | problem·scenario·impl·contract·결과 파일의 JSON Schema (이후 Rust CLI와 공유) |
| `chaos-contract.yaml` | 하네스 상수: 반복 5회, 고정 이미지 digest, 자원 예산 |
| `harness/` | Alloy 수집 설정, Grafana 대시보드, k6 wrapper |
| `problems/external-api/` | 주문 API(Spring Boot 4, Java 21, JdbcTemplate), WireMock 상품 API stub, k6 부하, scenario 3개, impl 2개 |
| `tests/` | 단위·흐름 테스트, 실제 Docker 테스트, 기록된 run 점검 |
| `results/` | 실제 실행 기록 (커밋함, 지우지 않음) |

- scenario: `baseline`(장애 없음), `api-slow`(lookup에 upstream 2,000 ms 지연, 40~80초), `api-down`(lookup 프록시 비활성화, 40~80초)
- impl: `naive`(lookup을 최대 10초 기다림), `timeout`(lookup 전체 호출을 300 ms에서 끊음). 같은 이미지를 쓰고 `impl.yaml`의 환경 변수만 다르다.

## 실행 방법

필요한 것: Docker 엔진(Compose v2 포함), uv. 개발은 macOS arm64 + OrbStack에서 했다.

```
uv sync                                                       # 처음 한 번
uv run chaos run external-api/api-slow --impl naive           # 5회 반복, 한 run에 약 25분
uv run chaos run external-api/api-down --impl timeout --predict notes/predict.md
uv run chaos report results/<run-id-1> results/<run-id-2>     # 같은 scenario의 run 비교 → reports/
uv run chaos clean                                            # 끝난 run의 잔여 컨테이너·네트워크 정리
uv run chaos clean --run <run-id>                             # 특정 run 강제 정리
```

- 실행 중: 터미널에 찍힌 `127.0.0.1` Grafana 주소에서 지표·로그·trace·장애 annotation을 본다(익명 읽기 전용).
- 실행 후: `results/<run-id>/report.html`.
- 종료 코드: 0 모든 repeat 완주(SLO를 놓쳐도 0), 2 입력 검증 실패(아무것도 만들지 않음), 3 그 밖의 실패·중단·incomplete repeat(부분 결과는 남음).
- 한 엔진에서 run은 하나만 돈다(Docker 위의 lock 컨테이너). 다른 run이 돌고 있거나 정리 안 된 lock이 있으면 exit 3이고, `chaos clean`이 안내된다.

테스트:

```
uv run pytest                  # 단위·흐름 (Docker 불필요, 수 초)
uv run pytest -m docker        # 실제 엔진: lock·clean, 앱 계약 테스트
uv run pytest -m e2e           # results/에 기록된 run 점검
```

## 실행 결과

`minipc` (`linux/amd64`, 2026-12-11 완주, 모든 조합 5/5 complete·valid, `exit 0`, 동일 앱 이미지 `sha256:1d2091c8...`):

| 시나리오 | impl | 예산(500 ms) 안 201 비율 | 201 p99 | time-to-recovery | ambiguous | run ID |
|---|---|---:|---:|---:|---:|---|
| `baseline` | `naive` | 1.0000 | 81.0 ms | n/a | 0 | `results/20261210-222704-external-api-baseline-naive-5b62ab` |
| `baseline` | `timeout` | 0.9997 | 81.0 ms | n/a | 0 | `results/20261210-210636-external-api-baseline-timeout-7b54d9` |
| `api-down` | `naive` | 0.6667 | 114.0 ms | 912 ms | 0 | `results/20261210-203202-external-api-api-down-naive-731dae` |
| `api-down` | `timeout` | 0.6665 | 90.0 ms | 904 ms | 0 | `results/20261210-200738-external-api-api-down-timeout-a84ed4` |
| `api-slow` | `naive` | 0.6487 | 13,716.0 ms | 1,932 ms | 124 | `results/20261210-224419-external-api-api-slow-naive-8dc18c` |
| `api-slow` | `timeout` | 0.6634 | 179.0 ms | 851 ms | 0 | `results/20261210-214109-external-api-api-slow-timeout-c9c1bc` |

- `api-down --impl timeout` run은 `AC-13` 환경변수(`.env`·`DOCKER_DEFAULT_PLATFORM`·`COMPOSE_FILE`·`COMPOSE_PROFILES`) 조건으로 실행했다.
- 비교 리포트: `uv run chaos report` 으로 다시 만들 수 있다(`reports/`는 커밋하지 않음).
- `results/`의 나머지 run(이전 Mac run 및 중단·부분 실패 run)은 결과는 버리지 않는다는 원칙(D-21)에 따라 남겨 두었다.

## 실제 실행에서 찾아 고친 것

테스트로는 드러나지 않았고, 다시 만들지 않도록 기록한다.

1. k6 VU가 연결을 계속 잡아 Tomcat 연결 한도를 채움 → `noVUConnectionReuse`.
2. Alloy가 k6 요청별 로그를 tail하다 CPU 예산을 다 씀 → k6 로그 제외, 신호별 exporter.
3. downstream 지연 toxic 제거가 timeout impl에서 멈춤 → upstream 지연 (spec 수정).
4. Grafana가 준비되자마자 서비스 계정 생성이 실패 → 준비 한도 안에서 재시도.
5. 같은 소스인데 이미지 ID가 매번 다름 → 재현 빌드(Gradle 설정, `SOURCE_DATE_EPOCH=0`, provenance·SBOM 끔).
6. containerd 이미지 저장소에서 `docker build -q`가 출력한 ID로 이미지를 찾지 못함 → 입력 해시 태그로 빌드하고 태그로 조회.
7. OrbStack은 Docker 네트워크끼리 라우팅을 막지 않아 앱·k6가 Toxiproxy API에 닿음 → API를 컨테이너 loopback에만 열고 `docker exec toxiproxy-cli`로 제어 (spec 수정).
8. Linux 네이티브 Docker에서 k6 컨테이너(UID 12345)가 host 775 권한의 `repeats/<n>/k6`에 summary를 쓰지 못함 → `(rd / "k6").chmod(0o777)`.
9. `docker stats`가 컨테이너 기동/종료 시 `CPUPerc`에 `"--"`를 내보내 수집 스레드가 종료됨 → 비숫자 `CPUPerc` 건너뛰기.

## 상태 및 다음 후보

- `experiment-harness` 수용 기준 **43/43 검증 완료** (`minipc` 6개 조합 완주 + `e2e` 통과 + `AC-34` live Grafana 확인).
- `report-pipeline` 구현 완료 (`results/ → report-data.json → 단일 HTML/SVG` + `--json --compact` / `--analysis` 합성, 스키마 2종, [docs/templates/report-analysis.md](templates/report-analysis.md)).
- `external-api/problem.yaml` 의존성 자원 재배분 완료: WireMock(`lookup`) 메모리·CPU 상한 도달로 인한 정상 구간 스파이크를 줄이기 위해 `db(0.3/256)` · `toxiproxy(0.2/128)` · `lookup(0.5/640)`으로 조정.

다음 작업:
1. **`minipc` 복구 후 새 기준선 6개 조합 재실행**: `git pull` 후 재배분된 `problem.yaml` 기준으로 `external-api` 6개 조합을 다시 돌려 깨끗한 기준 `results/` 확보 → 비교 리포트 3종 + `analysis.json` 작성.
2. `external-api` 추가 impl 구현 (`circuit breaker`, `bulkhead`, `retry`, `cache fallback` 중 택1).
3. 다음 problem 시작: [PLAN.md](PLAN.md)의 동시성 재고 경합 실험.
