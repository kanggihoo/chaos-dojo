# 모든 problem은 공통 HTTP 상관 헤더와 RFC 9457 오류 계약을 따른다

모든 `problem`의 HTTP API는 공통 상관 헤더(`X-Request-Id` 소문자 UUIDv4, `X-Chaos-Cohort` `warmup | measured | probe`)와 RFC 9457 오류 본문(`application/problem+json`: `type`, `title`, `status`, `detail`, `requestId`, `type`은 `urn:chaos-lab:problem:<slug>`)을 따른다. 상태 코드는 아래 의미 기준을 공통으로 쓴다.

- `400`: 클라이언트 요청·검증 오류
- `409`: 비즈니스·경합 충돌(재고 없음, 중복 요청, 낙관적 락 충돌 등)
- `429`: 요청량 제한(rate limit / quota 초과) 거절
- `500`: 내부·DB 처리 오류(성공·실패 불확실 가능 → ambiguous 판정 대상)
- `502`: 업스트림 비정상 응답(5xx, 계약 위반 본문)
- `503`: 서버 보호·가용성 문제(업스트림 연결 불가, 풀 고갈, `circuit-breaker` open, `bulkhead` 포화)
- `504`: 업스트림 응답 시간 초과·호출 기한 초과

## Considered Options

- **problem별 자유 오류 형식**: 작성은 빠르지만 하네스(`wrapper.js`, `verdict.py`)가 `problem`마다 응답 파싱과 실패 상태 코드 분기를 따로 가져야 한다.
- **`429`와 `503`을 하나로 통합**: rate limit 거절과 서버 보호·의존성 장애가 같은 상태 코드에 섞여 실패 원인과 대응 효과를 구분해 해석하기 어렵다.
- **OTel `trace_id`로 `X-Request-Id` 대체**: trace는 샘플링이나 수집기 부하로 빠질 수 있는 진단용 데이터이므로, 100% 대조가 필요한 correctness 불변식 판정의 정본 키로 쓸 수 없다.

## Consequences

- 새 `problem`·`impl`은 이 상태 코드 기준과 RFC 9457 본문을 그대로 따른다.
- 하네스 불변식 판정(`verdict.py`)은 `429`·`503` 같은 확정 실패와 `500`·클라이언트 미확인(`ambiguous`)을 일관되게 구분한다.
- `X-Request-Id`는 실험 판정용 상관 키로 유지하되, 카디널리티 폭발을 막기 위해 Prometheus 지표 라벨에는 넣지 않는다.
