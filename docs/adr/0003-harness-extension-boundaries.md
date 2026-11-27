# 하네스 확장은 네 가지 축의 경계를 지키며 필요 시점에만 연다

하네스(`chaos/`, `schemas/`)는 지금 필요한 기능만 구현하되, 새 `problem`·`scenario`가 필요로 할 확장 축을 아래 4가지로 고정하고 실제로 필요한 시점에만 `contract_version`과 공통 어휘로 연다.

1. **`faults[].action`**: 현재 Toxiproxy 기반 `latency`, `down`만 지원한다. 추후 `timeout`/`reset_peer`, WireMock `http-error`(5xx·확률), 컨테이너 `kill` 순으로 확장한다.
2. **`dependencies[].kind`**: 현재 `postgres`, `http-fake`만 지원한다. 추후 `redis`, `lb` 등 필요한 의존성 종류를 공통 러너 어휘로 추가한다.
3. **판정 어휘(`verdict.py`, `wrapper.js`)**: 현재 성공 상태 `201`과 주문 불변식 6종이 고정되어 있다. 추후 `problem.yaml`에서 성공 상태 코드와 불변식 종류를 선언해 고를 수 있게 연다.
4. **`contract_version` 상향 규칙**: 기존 스키마·판정 어휘를 깨는 확장은 `decisions.md`와 `spec.md` 승인을 먼저 거친 뒤 `contract_version`을 올리고, 모든 `problem`을 같은 커밋에서 새 버전으로 옮긴다.

## Considered Options

- **미래 필드를 스키마에 미리 모두 추가**: 아직 쓰지 않는 필드와 예시·러너 코드를 당장 유지해야 하고, 실제 시나리오를 짤 때 구조가 안 맞아 두 번 고칠 위험이 크다.
- **경계 없이 problem별 예외 분기 추가**: 하네스에 `problem` 전용 분기가 늘어나 [ADR-0001](0001-problems-as-data-generated-compose.md)의 데이터 기반·Rust 이식성 원칙을 깬다.

## Consequences

- 현재 `contract_version: 1` 범위 안의 작업(새 `impl`, `latency`/`down` 변형 `scenario`)은 하네스 수정 없이 바로 추가한다.
- 범위를 넘는 첫 `problem`·`scenario`(예: `retry`용 5xx 오류 응답, 동시성·재고 경합 `problem`)에 착수할 때만 필요한 축을 `spec` 승인을 거쳐 확장한다.
