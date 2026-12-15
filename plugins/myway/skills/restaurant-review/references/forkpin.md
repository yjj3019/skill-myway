# FORKPIN 사용 규칙

FORKPIN은 한국 인허가 업소 레지스트리다. 이 문서는 2026-12-12에 공개 안내 페이지(`https://forkpin.kr/agent`, `https://forkpin.kr/llms.txt`)를 읽고 이 저장소에서 새로 정리한 것이다. 2026-12-15에 키 없이 세 조회와 지역 목록을 실제로 호출해 아래 필드·값 중 `outcome`(`identified`, `results`, `clarify`), `next_action`, `coverage`, `count`, `next_cursor`, `business.status`(`open`)·`license_status`, `identity`, `source`·`read_on`·`owner_confirmed`, 405의 `correct_call`, 400의 `missing_fields`가 일치함을 확인했다. `closed`, `branch_conflict`, `unknown_places`, `conditions`, 429·504는 보지 못했다. 값과 규칙은 바뀔 수 있으므로 호출 전에 두 페이지를 다시 읽고, 이 문서와 다르면 페이지를 따른다.

## 호출

| 용도 | 방식 | 필수 입력 |
|---|---|---|
| 지점 특정 | `POST https://forkpin.kr/v1/resolve` | `name`, 그리고 `area` 또는 `address` |
| 지역 검색 | `POST https://forkpin.kr/v1/search_places` | `area` (선택: `category_hint`, 예 "카페") |
| 상세 조회 | `POST https://forkpin.kr/v1/get_place` | `place_id` |
| 지역명 목록 | `GET https://forkpin.kr/v1/public/areas` | 없음 |

- 조회 3종은 JSON 본문을 쓰는 POST다. GET으로 부르면 405가 온다. 404·405 응답에는 올바른 호출 방법(`correct_call`)이 실려 오므로 그것을 따른다.
- `/v1/search`, `/v1/places`, `/v1/restaurants?name=` 같은 경로는 없다. 짐작한 경로를 시험하지 않는다.
- 읽기에는 키가 필요 없다. 무료 에이전트 키(`X-Agent-Key`)는 호출 한도를 늘린다. 키는 사용자가 직접 넣게 하고, 대화·파일·명령 인자에 평문으로 남기지 않는다.
- 안내 페이지가 요구하는 `manual_version`, `rules_version`은 호출 시점의 `llms.txt`에서 읽어 보낸다. 이 문서에 적힌 값을 쓰지 않는다.
- MCP로 연결된 환경이면 MCP 도구(`https://forkpin.kr/mcp`)를 써도 된다. 규칙은 같다.

## 지역 표기

- `area`는 시·도부터 동·읍·면까지 한글 전체로 쓴다. 예: "서울특별시 중구 명동", "제주특별자치도 제주시 애월읍".
- 로마자·약칭("명동", "강남")은 모호하다는 되물음(`clarify`)을 부를 수 있다. 불확실하면 지역명 목록으로 정식 명칭을 확인한다.
- 같은 동 이름이 여러 시·도에 있으면 각각 조회해 후보로 제시한다.

## 응답 해석

| 값 | 뜻 | 할 일 |
|---|---|---|
| `outcome: results`·`identified` | 확정 결과가 있음 | `places`만 사용 |
| `outcome: clarify`·`candidates` | 지역·지점이 모호함 | 후보를 보여 주고 사용자 선택을 받음 |
| `ask_user`, `branch_conflict` | 지점 충돌 | 지점을 고르지 않음 |
| `unknown_places`, `alternatives` | 미확정 | `get_place`로 확인 전에는 추천하지 않음 |
| `outcome: none` | 결과 없음 | `unknown_places`가 비어 있을 때만 "없음"이라고 말함 |
| `outcome: failed` | 실패 | 실패로 보고, 없다고 말하지 않음 |
| 응답의 `next_action` | 다음 단계 안내 | 따른다 |

- 영업 상태는 `business.status`(검색 카드)·`identity.status`(상세 조회)(`open`, `closed`, `unknown`), 인허가 상태는 `business.license_status`(검색 카드)·`identity.license_status`(상세 조회)다. 둘을 섞어 쓰지 않는다.
- 사실 값에는 `source`, `read_on`(KST), `owner_confirmed`가 붙는다. 업주 확인 메뉴는 표시된다. 그대로 인용한다.
- 조건 값은 `{state, tier, source}` 꼴이고 `state`는 `met`, `not_met`, `unknown`이다. `projected`는 기록됐으나 확인되지 않은 값이다.
- `unknown`은 기록이 없다는 뜻이다. "없다", "안 된다"로 바꿔 쓰지 않는다.
- 예약이 `met`이면 수집 당시 매장 페이지에서 예약 링크를 봤다는 뜻이다. 빈자리를 뜻하지 않는다. `tel:` 링크는 전화번호다.
- `coverage.in_collection_area`는 수집 지역 안인지를 알려 준다. `coverage.facts: license_only`면 영업시간·메뉴·가격·예약 정보가 없다. 상세 정보가 있는 업소는 전체 인허가 업소의 일부뿐이다.
- 결과 페이지를 넘기는 `next_cursor`는 30분 뒤 만료된다.
- FORKPIN은 예약·결제·전화·실시간 빈자리 확인을 하지 않는다. 리뷰와 평점도 제공하지 않는다.

## 오류와 접근 불가

- 429는 호출 한도 초과다. `Retry-After`를 지키고 연속 재시도하지 않는다.
- 504(MCP에서는 `isError`)는 검색 시간 초과다. 같은 조건으로 한 번만 다시 시도한다.
- 실행 환경의 네트워크 정책이 forkpin.kr 접속을 막으면(프록시 403, 연결 거부) 다른 경로로 우회하지 않는다. "FORKPIN 미확인(접근 불가)"로 적고, 실행 환경의 허용 도메인에 forkpin.kr을 추가해야 한다고 알린다. 추가 방법은 환경마다 다르므로 짐작해 안내하지 않는다.
- 접근 불가일 때는 다른 출처 두 곳에서 주소와 전화번호가 일치하는지로 지점을 대신 확인한다. 이 방법은 영업 상태와 인허가 상태를 증명하지 않는다.
