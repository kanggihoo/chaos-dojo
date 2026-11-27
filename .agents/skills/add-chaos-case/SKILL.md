---
name: add-chaos-case
description: 새 problem, scenario, impl을 chaos-lab에 추가할 때 사용하는 절차와 검증 체크리스트.
---

# 새 장애·시나리오·구현 추가 절차

## 1. 유형 판별과 사전 확인

먼저 이번 작업이 **scenario 추가 / impl 추가 / 새 problem 추가** 중 무엇인지 정한다.

작성 전 아래 문서를 먼저 읽는다.
- 스키마·필드 규칙: [schemas/README.md](../../../schemas/README.md)
- 대상 problem 계약·현황: `problems/<problem>/problem.yaml`, `problems/<problem>/README.md`
- 문서 작성·꼬리 질문 규칙: [problem-docs spec](../../../docs/specs/problem-docs/spec.md), [docs/templates/](../../../docs/templates/problem-README.md)
- 공통 HTTP 계약·확장 경계: [ADR-0002](../../../docs/adr/0002-common-http-error-contract.md), [ADR-0003](../../../docs/adr/0003-harness-extension-boundaries.md)

### 계약 범위 게이트
현재 `contract_version: 1`은 다음 범위만 지원한다.
- `dependencies[].kind`: `postgres`, `http-fake`
- `faults[].action`: `latency`, `down`
- 성공 응답 상태 코드: `201`, 불변식: 주문 불변식 6종

이 범위를 넘는 새 problem·장애·의존성이 필요하면 코드를 쓰기 전에 `AGENTS.md`의 spec 수정 규칙에 따라 사용자 승인을 먼저 받는다.

---

## 2. 유형별 파일 체크리스트

### A. 새 `scenario` 추가
1. `problems/<problem>/scenarios/<id>/scenario.yaml` 작성
   - `id`는 디렉터리 이름과 같아야 하고 `contract_version: 1`을 쓴다.
   - `faults[]`의 시점은 `apply_at_s < remove_at_s <= measured_s`를 만족해야 한다.
   - `workload.script`는 해당 `scenario.yaml` 기준 상대 경로로 적는다.
2. `problems/<problem>/scenarios/<id>/README.md` 작성 ([scenario-README.md](../../../docs/templates/scenario-README.md) 복사 후 안내 주석 전부 제거)
3. `problems/<problem>/README.md`의 `장애 범주`와 `꼬리 질문 목차` 갱신

### B. 새 `impl` 추가
1. 앱 코드 수정 (`AGENTS.md`의 `impl 코드` 규칙 준수)
   - 대응 부품 파일 추가 + `Impls.java` switch case 추가 + 단위·계약 테스트 추가
2. `problems/<problem>/impls/<id>/impl.yaml` 작성
   - `env` 값은 모두 문자열이어야 한다.
   - 의존성 주소·자격 증명은 `${chaos.dep.<name>.host}`·`port` 등 런타임 값 참조만 사용한다.
   - `provenance: PROVENANCE.md`를 지정한다.
3. `problems/<problem>/impls/<id>/README.md` 작성 ([impl-README.md](../../../docs/templates/impl-README.md) 기반)
4. `problems/<problem>/impls/<id>/PROVENANCE.md` 작성 ([PROVENANCE.md](../../../docs/templates/PROVENANCE.md) 기반)
5. `problems/<problem>/README.md`의 `대응 방법`과 `꼬리 질문 목차` 갱신

### C. 새 `problem` 추가
1. `problems/<id>/` 아래 `problem.yaml`, `openapi.yaml`, `schema.sql`, `stubs/`(필요 시 `lookup-openapi.yaml`), `k6/`, `app/` 구성
2. 최소 1개 `scenario`와 1개 `impl` 추가 (위 A, B 체크리스트 적용)
3. `problems/<id>/README.md` 작성 ([problem-README.md](../../../docs/templates/problem-README.md) 기반)
4. 앱 계약 테스트 경로 확인 ([tests/test_app_contract.py](../../../tests/test_app_contract.py))

---

## 3. 완료 기준 (검증 게이트)

아래 항목을 모두 통과해야 작업을 마친다.

1. **전 조합 입력 검증**: `uv run pytest tests/test_validate.py` 실행 시 `test_all_committed_closures_valid`가 새로 추가한 `(problem, scenario, impl)` 조합을 모두 통과한다.
2. **전체 단위·흐름 테스트**: `uv run pytest` 실행 시 기존 대비 새 실패가 없다.
3. **앱 계약 테스트**: 앱 코드를 바꿨고 Docker 엔진이 실행 중이면 `uv run pytest -m docker`를 통과한다.
4. **문서 자가 점검**:
   - `<!--` 안내 주석이 0건이다.
   - 결과·YAML 설정을 옮긴 표나 코드 블록이 0건이다.
   - 꼬리 질문의 `답함`·`열림` 형식을 지켰고, 중단된 run id를 적지 않았다.
5. **최종 검토**: Codex 검토 승인을 받는다.
