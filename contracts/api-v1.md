> 로컬 9종 기기 확장: 최신 허용 동작·상태·루틴 범위는 [device-policy.json](device-policy.json) 및 [device-policy.md](device-policy.md)를 기준으로 합니다. 본문의 기존 4종 예시는 부분 예시입니다.

**팀 검토용 API 명세서** · 작성일 <date start="2026-11-05" />

기존 초안의 8개 API와 표 구성을 유지하고, 사용자가 제공한 「AI 모델 JSON 출력 규약」을 반영했다. 아래 API 목록의 기능명을 열면 **Header → Request → Response → Error** 순서로 상세 명세를 볼 수 있다.

## 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| REST 기준 경로 | 앱·음성 모듈용 `/api/v1`, AI 내부 호출용 `/internal/v1` |
| 서버 주소·포트 | 배포 구성 미확정. 경로와 구분하여 관리 |
| 요청·응답 형식 | JSON. WebSocket은 연결 후 JSON 이벤트 전달 |
| 식별자 | `request_id` 등은 불투명한 문자열. 예시 번호를 파싱해 의미를 판단하지 않음 |
| 시각 | ISO 8601 문자열. 예시는 UTC의 `Z` 표기이며 화면에서 한국 시간 등으로 변환 |
| 없는 값 | `null` 사용. 문자열 `"null"`과 구분 |
| 비어 있는 목록 | `[]` 사용 |
| 접수와 완료 | `202 Accepted`는 접수 성공. 실제 결과는 요청 조회의 `status`, `results`로 확인 |
| 상태 조회와 안전 | HTTP 조회 성공·기기 연결·최근 상태·실행 성공을 서로 구분 |

### 역할과 처리 흐름

앱·음성 모듈 → 요청 접수 → 자연어만 AI 해석 → 백엔드 검증·확인 → 기기 조회·제어 → 결과 조회·이벤트 전달.

- Llama와 Qwen은 같은 **5필드 의도 JSON**을 생성한다. 기기를 직접 제어하지 않는다.
- 백엔드는 모델 JSON의 형식·값·조합과 사용자·세션별 확인 대기 상태를 검사한다.
- `needs_confirm=true`인 제어 제안·외출/취침 선언은 확인을 기다린다. `false`여도 서버의 기기·동작·현재 상태 검사와 필요한 승인을 생략하지 않는다.
- 원터치·기기 버튼은 AI 해석을 건너뛰고 같은 백엔드 검증·실행 과정을 거친다.
- 제어 명령을 보냈거나 모델이 문장을 생성했다는 이유만으로 “껐어요”, “잠겼어요”라고 안내하지 않는다.

### 공통 오류 형식

```json
{
  "error": {
    "code": "INVALID_INPUT",
    "message": "요청 값이 올바르지 않습니다."
  }
}
```

HTTP 오류와 접수 후 처리 실패를 구분한다. 이미 접수한 요청이 처리 중 실패한 경우, 결과 조회는 `200 OK`로 조회 결과를 반환하고 본문의 `status`, `error`, 기기별 `results[].error`에 실패를 표시한다. FastAPI 기본 오류 응답도 이 형식으로 통일하는 구현이 필요하다.

### 구현 상태와 확인할 항목

- 기존 초안은 `/health`를 “개발 완료”, 나머지 7개를 “개발 전”으로 표시했다. 로컬 백엔드 코드에서도 `GET /health`와 `{"status":"ok"}` 반환을 확인했다. 이번 작업에서는 서버·앱·AI·기기 연동을 실행하지 않았다.
- `프론트_연동성공` 체크는 이번에 확인하지 않았으므로 모두 미체크로 둔다.
- 인증·페어링·사용자/세션 식별 방식, 승인 만료 시간, 상태 신선도·기기 응답 제한시간, 중복 요청 처리 방식은 미확정이다. 시간 예시는 기본 설정값을 뜻하지 않는다.
- 외출·취침별 목표 상태, 제어 전 확인 범위와 실패 시 중단 범위는 팀 합의가 필요하다.
- 가스 밸브/가스불, 도어락 잠금/문 개폐는 다른 정보다. 모델의 `targets` 하나만 보고 조회 종류를 임의로 정하지 않는다.
- AI는 5필드 JSON을 출력하지만 내부 HTTP 응답은 `request_id`와 `intent_json`으로 감싼다. 이 포장 필드는 모델 출력에 추가하지 않는다.

## 작성 근거

형식·경로·기존 필드: <mention url="https://app.notion.com/p/3d613ea7df63809199a1e72dde9b2725">API 명세서 (1)</mention> — 브라우저에서 8개 상세 항목 확인.

모델 입출력·의도·확인 규칙: 이번 대화에 첨부된 「AI 모델 JSON 출력 규약」 전체. 구현 범위 확인: 로컬 `safehome-backend/server/app/main.py` 및 백엔드·AI 서빙 README. 이 문서는 통합 명세 초안이며 팀 최종 승인이나 실제 구현 완료를 뜻하지 않는다.

## API 목록

# 1. 서버 생존 확인

GET `/health`

## Header

업무상 별도 필수 헤더 없음. 인증·사용자·세션 식별 방식은 공통 미확정 항목을 따른다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

```javascript
// 없음
```

### Body

```javascript
// 없음
```

## Response

**200 OK**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| status | String | 서버 응답 상태. `ok` |

```json
{
  "status": "ok"
}
```

### 처리 규칙

서버 생존 확인용이다. 이 응답만으로 AI 모델 로딩, MQTT 연결, 기기 연결·상태가 정상이라고 판단하지 않는다.

## Error

별도 정의한 업무 오류 없음. 서버에 연결되지 않으면 HTTP 응답 자체를 받지 못할 수 있다.

로컬 코드의 경로와 반환값을 확인했다. 서버 실행·프론트 연동 검증은 이번에 수행하지 않았다.

---

# 2. 자연어 명령·원터치·기기버튼 요청 접수

POST `/api/v1/requests`

## Header

| 키 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| Content-Type | application/json | 필수 | 요청 본문 타입 |

인증·사용자·세션 식별 헤더는 공통 미확정 항목을 따른다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

```javascript
// 없음
```

### Body

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| input | Object | 필수 | 사용자 입력 |
| input.type | String | 필수 | `text`, `routine`, `device` 중 하나 |
| input.text | String | 조건부 | `type=text`일 때 필수. 사용자 발화 또는 입력 문장. 공백만 있는 값 금지 |
| input.name | String | 조건부 | `type=routine`일 때 필수. `leave_home`, `sleep` |
| input.device_id | String | 조건부 | `type=device`일 때 필수. `light`, `gas`, `heater`, `door`, `air_conditioner`, `tv`, `air_purifier`, `curtain`, `robot_vacuum` |
| input.action | String | 조건부 | `type=device`일 때 필수. 아래 기기별 허용 동작 |
| reply_to_request_id | String | 선택 | `type=text`에서 실제로 들려준 확인 질문의 요청 ID. 음성 승인·취소 연결에 사용 |

한 요청에는 하나의 `input.type`만 사용하며 해당 타입의 필드만 보낸다. 앱이 모델의 `intent`, `needs_confirm` 등을 이 API 입력으로 직접 보내지 않는다.

**일반 자연어**

```json
{
  "input": {
    "type": "text",
    "text": "불 꺼 줘"
  }
}
```

**외출 원터치**

```json
{
  "input": {
    "type": "routine",
    "name": "leave_home"
  }
}
```

**개별 기기 버튼**

```json
{
  "input": {
    "type": "device",
    "device_id": "light",
    "action": "turn_off"
  }
}
```

**음성 승인**

```json
{
  "input": {
    "type": "text",
    "text": "응, 진행해"
  },
  "reply_to_request_id": "req-001"
}
```

**최신 기기 상태 조회 버튼**

```json
{
  "input": {
    "type": "device",
    "device_id": "light",
    "action": "get_state"
  }
}
```

| device_id | 허용 input.action |
| --- | --- |
| light | `turn_on`, `turn_off`, `get_state` |
| gas | `close`, `get_state` |
| heater | `turn_off`, `get_state` |
| door | `lock`, `get_state` |
| air_conditioner, tv, air_purifier | `turn_on`, `turn_off`, `get_state` |
| curtain | `open`, `close`, `get_state` |
| robot_vacuum | `start`, `pause`, `stop`, `turn_off`, `return_to_base`, `get_state` |

`get_state`는 기존 API 초안의 **기기 조회 입력값**이다. 모델은 상태 조회 시 `intent=device_status`, `action=null`을 출력하며, 백엔드가 이를 조회 작업으로 변환한다. 가스 밸브 열기·전열기구 켜기·도어락 잠금 해제는 허용하지 않는다. `gas_sensor`는 기기 목록의 관측 항목이며 모델 제어 대상 9종에 포함하지 않는다.

## Response

**202 Accepted**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| request_id | String | 백엔드가 발급한 새 요청 ID |
| status | String | 접수 상태. `accepted` |

```json
{
  "request_id": "req-002",
  "status": "accepted"
}
```

### 처리 규칙

- `text`는 AI 해석 후 처리한다. `routine`·`device`는 AI를 거치지 않지만 같은 검증·확인·실행 로직을 사용한다.
- 외출·취침 원터치는 점검 요청으로 접수한다. 점검 중 발견한 기기를 자동으로 모두 제어한다는 뜻은 아니며 서버의 확인 정책을 따른다.
- 자연어 선언·제어 계획에서 모델이 `needs_confirm=true`를 반환하면 제안 내용을 저장하고 확인을 기다린다.
- `needs_confirm=false`도 실행 허가가 아니다. 허용 기기·동작·현재 상태·사용자 권한을 별도로 검증한다.
- 요청 ID는 접수마다 새로 발급한다. 완료·실패·추가 질문은 요청 결과 조회로 확인한다. 네트워크 재시도 시 중복 실행 방지 방식은 구현 전 확정해야 한다.

### 음성 승인·취소 연결

1. `req-001`이 확인 대기 중일 때 음성 모듈이 그 질문을 실제로 읽는다.
2. 답변 발화를 `reply_to_request_id=req-001`과 함께 보내면 새 발화 요청 `req-002`가 발급된다.
3. 백엔드는 연결한 질문에서 `last_system_message`, `pending_confirmation` 문맥을 구성한다. AI는 `confirm/approve` 또는 `confirm/cancel`을 해석한다.
4. 백엔드는 해석 후에도 원래 대상의 사용자·세션·대기 상태·만료·승인 범위를 재검사하고 버튼과 같은 내부 승인·취소 함수를 호출한다. 자기 HTTP API를 다시 호출하지 않는다.
5. `req-002`의 성공은 승인·취소 전달 성공이다. 원래 점검·제어 결과는 `req-001`에서 확인한다.

연결 ID가 없는데 “응”만 입력되면 현재 대기 요청을 임의로 승인하지 않고 재질문한다. 해석 도중 새 질문이 생겨도 승인 대상 ID를 바꾸지 않는다. 확인 중 다른 제어·조회 요청으로 바뀌면 이전 제안을 종료하고 새 요청을 처리한다.

## Error

| 상태 코드 | 에러 코드 | 메시지 | 원인 |
| --- | --- | --- | --- |
| 400 | INVALID_JSON | JSON 형식이 올바르지 않습니다. | JSON 문법 오류 |
| 422 | INVALID_INPUT | 요청 값이 올바르지 않습니다. | 필수 필드·타입·조건부 필드·허용 입력값 오류 |
| 404 | REQUEST_NOT_FOUND | 응답 대상 요청을 찾을 수 없습니다. | reply_to_request_id에 해당하는 요청 없음 |
| 409 | CONTROL_BUSY | 다른 제어 요청을 처리 중입니다. | 접수 단계에서 확인한 제어 충돌 |
| 409 | REPLY_TARGET_NOT_PENDING | 답할 수 있는 질문이 아닙니다. | 연결한 질문이 유효한 확인 대기 상태가 아님 |

```json
{
  "error": {
    "code": "INVALID_INPUT",
    "message": "요청 값이 올바르지 않습니다."
  }
}
```

이 표는 접수 시점 오류다. 접수 후 AI·기기 처리 오류는 발급된 요청의 결과에 기록한다.

---

# 3. 요청 처리 상태·결과 조회

GET `/api/v1/requests/{request_id}`

## Header

업무상 별도 필수 헤더 없음. 인증·사용자·세션 식별 방식은 공통 미확정 항목을 따른다.

## Request

### Path Variable

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| request_id | String | 필수 | 조회할 요청 ID |

### Query String

```javascript
// 없음
```

### Body

```javascript
// 없음
```

## Response

**200 OK**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| request_id | String | 조회한 요청 ID |
| status | String | 요청 전체 처리 상태 |
| message | String | 백엔드가 상태·결과에 맞게 검증한 사용자 안내 |
| confirmation_expires_at | String 또는 null | 확인 대기 만료 시각. 대기가 아니면 null |
| related_request_id | String 또는 null | 승인 대상 또는 새로 확인할 요청 등 관련 요청 ID |
| results | Array&lt;Object&gt; | 기기별 결과. 없으면 [] |
| error | Object 또는 null | 처리 오류의 code·message. 없으면 null |

**확인 대기**

```json
{
  "request_id": "req-001",
  "status": "awaiting_confirmation",
  "message": "외출 전 안전 점검을 해 드릴까요?",
  "confirmation_expires_at": "2026-11-05T12:00:30Z",
  "related_request_id": null,
  "results": [],
  "error": null
}
```

**음성 승인 전달 성공**

```json
{
  "request_id": "req-002",
  "status": "succeeded",
  "message": "승인을 전달했어요. 점검을 계속할게요.",
  "confirmation_expires_at": null,
  "related_request_id": "req-001",
  "results": [],
  "error": null
}
```

`req-002`의 성공으로 `req-001`의 기기 제어 완료를 판단하지 않는다. 만료 시각은 형식 예시이며 실제 대기 시간은 미확정이다.

### status 값

| 값 | 의미 |
| --- | --- |
| accepted | 요청 접수 |
| interpreting | 자연어 AI 해석 중 |
| checking | 최초 검사 또는 승인 후 재검사 |
| awaiting_confirmation | 사용자 확인 대기 |
| executing | 기기 제어 진행 |
| succeeded | 해당 요청 처리 성공. 발화 처리와 실제 제어 요청을 구분 |
| partial_success | 일부 작업만 성공 |
| needs_clarification | 대상·의미 등이 불명확하여 재질문 필요 |
| rejected | 미지원 요청 또는 정책상 거절 |
| failed | 처리 실패 또는 실행 결과 미확인 |
| cancelled | 승인 전 취소 또는 새 요청으로 이전 제안 종료 |
| expired | 확인 대기 시간 만료 |

상태 조회는 `checking`에서 `succeeded`로 끝날 수 있다. 모든 요청이 `executing`을 거치는 것은 아니다. 잡담도 기기 실행 없이 처리할 수 있다.

### results 항목

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| device_id | String | 대상 기기 ID |
| status | String | 기기별 결과 상태 |
| state | Object 또는 null | 보고된 상태. 기기별 필드는 전체 기기 상태 API와 동일 |
| evidence | String | `sensor`, `actuator_report`, `simulated`, `unknown` |
| error | Object 또는 null | 기기별 오류의 code·message. 없으면 null |

```json
{
  "device_id": "light",
  "status": "applied",
  "state": {
    "power": "off"
  },
  "evidence": "actuator_report",
  "error": null
}
```

| 기기 결과 status | 의미 |
| --- | --- |
| applied | 제어 장치가 명령을 처리했다고 보고 |
| observed | 상태 조회 결과를 보고 |
| already_satisfied | 최근 상태를 확인한 결과 이미 목표 상태여서 제어 생략 |
| failed | 기기 거절·처리 실패. 원인 코드·메시지 보존 |
| timeout | 제한시간까지 결과를 받지 못함. 실제 실행 여부가 불명확할 수 있음 |
| not_executed | 앞선 실패 등의 이유로 명령을 보내지 않음 |

MQTT의 `applied`·`observed`는 같은 API 결과값으로 옮기고, `rejected`·`failed`는 API의 `failed`로 옮기되 사유를 보존한다. 일부 성공·타임아웃을 전체 성공으로 표시하지 않는다. `actuator_report`는 독립 센서의 물리 상태 관측과 구분한다.

## Error

| 상태 코드 | 에러 코드 | 메시지 | 원인 |
| --- | --- | --- | --- |
| 404 | REQUEST_NOT_FOUND | 요청을 찾을 수 없습니다. | 조회 범위에 해당 요청 ID 없음 |

```json
{
  "error": {
    "code": "REQUEST_NOT_FOUND",
    "message": "요청을 찾을 수 없습니다."
  }
}
```

---

# 4. 확인 대기 요청 승인·취소

POST `/api/v1/requests/{request_id}/confirmation`

## Header

| 키 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| Content-Type | application/json | 필수 | 요청 본문 타입 |

인증·사용자·세션 식별 헤더는 공통 미확정 항목을 따른다.

## Request

### Path Variable

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| request_id | String | 필수 | 승인·취소할 원래 요청 ID |

### Query String

```javascript
// 없음
```

### Body

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| decision | String | 필수 | `approve`: 승인, `cancel`: 취소 |

```json
{
  "decision": "approve"
}
```

### 입력 방식별 차이

| 구분 | 버튼 | 음성 |
| --- | --- | --- |
| 호출 API | 이 confirmation API | POST /api/v1/requests |
| 전달값 | 경로의 원래 요청 ID + decision | 발화 + reply_to_request_id |
| AI 해석 | 없음 | confirm/approve 또는 confirm/cancel 해석 |
| 이후 처리 | 공통 승인·취소 함수 | 같은 공통 승인·취소 함수 |

## Response

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| request_id | String | 승인·취소 대상인 원래 요청 ID |
| status | String | 승인 접수 후 `checking`, 취소 완료 시 `cancelled` |

**202 Accepted — 승인 접수**

```json
{
  "request_id": "req-001",
  "status": "checking"
}
```

**200 OK — 취소 완료**

```json
{
  "request_id": "req-001",
  "status": "cancelled"
}
```

### 처리 규칙

- 대상이 같은 사용자·세션의 유효한 확인 대기 요청인지, 만료되지 않았는지 검사한다. 대상 기기·동작은 모델의 승인 JSON이 아니라 서버에 저장한 제안에서 가져온다.
- 대기 상태 확인과 승인·취소 상태 변경을 원자적으로 처리하여 중복 승인이 같은 명령을 두 번 실행하지 않게 한다.
- 승인 후에는 `checking`으로 현재 기기 상태·허용 동작·승인 범위를 다시 검사한 뒤 진행한다. 승인 접수 응답은 실행 완료가 아니다.
- 재검사로 제안 범위가 달라지면 기존 요청을 종료하고 새 요청 ID로 다시 확인한다. 기존 ID를 다시 승인 대기로 돌리지 않으며 관련 요청을 `related_request_id`로 연결한다.
- 취소는 저장된 제안을 종료한다. 이미 수행한 동작을 되돌리는 API가 아니다.
- 확인 중 다른 제어·조회 요청이 들어오면 이전 제안을 종료하므로 이후 이전 질문에 답해도 실행하지 않는다.

## Error

| 상태 코드 | 에러 코드 | 메시지 | 원인 |
| --- | --- | --- | --- |
| 400 | INVALID_JSON | JSON 형식이 올바르지 않습니다. | JSON 문법 오류 |
| 422 | INVALID_INPUT | 승인 또는 취소를 선택해 주세요. | decision 누락 또는 허용값 오류 |
| 404 | REQUEST_NOT_FOUND | 요청을 찾을 수 없습니다. | 대상 요청 없음 |
| 409 | REQUEST_NOT_PENDING | 현재 확인 대기 중인 요청이 아닙니다. | 이미 승인·취소됐거나 실행 중인 요청 |
| 409 | CONFIRMATION_EXPIRED | 확인 시간이 지났습니다. 다시 요청해 주세요. | 확인 대기 만료 |

```json
{
  "error": {
    "code": "CONFIRMATION_EXPIRED",
    "message": "확인 시간이 지났습니다. 다시 요청해 주세요."
  }
}
```

---

# 5. 전체 기기 상태 조회

GET `/api/v1/devices`

## Header

업무상 별도 필수 헤더 없음. 인증·사용자·세션 식별 방식은 공통 미확정 항목을 따른다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

```javascript
// 없음
```

### Body

```javascript
// 없음
```

## Response

**200 OK**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| devices | Array&lt;Object&gt; | 등록된 기기 목록. 없으면 [] |
| devices[].device_id | String | 기기 ID |
| devices[].online | Boolean | 기기 연결 상태 |
| devices[].freshness | String | `fresh`, `stale`, `unknown` |
| devices[].state | Object | 기기별 마지막 보고 상태 |
| devices[].evidence | String | 상태 정보의 근거 |
| devices[].reported_at | String 또는 null | 백엔드가 마지막 보고를 수신한 시각. 보고가 없으면 null |

```json
{
  "devices": [
    {
      "device_id": "light",
      "online": true,
      "freshness": "fresh",
      "state": {
        "power": "off"
      },
      "evidence": "actuator_report",
      "reported_at": "2026-11-05T12:00:00Z"
    }
  ]
}
```

### 기기별 state

| device_id | 상태 필드 | 허용값 | 구분 |
| --- | --- | --- | --- |
| gas | position | `open`, `closed`, `unknown` | 가스 밸브 위치 |
| heater | power | `on`, `off`, `unknown` | 전열기구 전원 |
| light | power | `on`, `off`, `unknown` | 조명 전원 |
| door | lock | `locked`, `unlocked`, `unknown` | 도어락 잠금 상태 |
| gas_sensor | alarm | `normal`, `detected`, `unknown` | 가스 센서 관측값. 모델의 제어 대상 목록과 별개 |

### evidence 값

| 값 | 의미 |
| --- | --- |
| sensor | 센서 관측 |
| actuator_report | GPIO·서보 등 제어 장치 보고 |
| simulated | 시뮬레이터 결과 |
| unknown | 근거 없음 |

### 처리 규칙

- 이 GET은 저장된 마지막 보고 상태를 반환한다. 최신 상태를 새로 요청하려면 요청 접수 API의 `input.type=device`, `input.action=get_state`를 사용한다.
- `online=false`를 전원 꺼짐이나 밸브 닫힘으로 바꾸지 않는다. 연결 상태·데이터 신선도·기기 상태를 각각 표시한다.
- 오래된 보고는 `stale`, 받은 적 없는 보고는 `unknown`으로 표시한다. 신선도·연결 판단 시간 기준은 미확정이다.
- 보고가 없으면 해당 상태 필드도 `unknown`, `reported_at=null`, `evidence=unknown`으로 반환한다.
- `gas.position`은 가스불 상태가 아니고, `door.lock`은 문 열림·닫힘 상태가 아니다. 필요한 센서나 구분 정보가 없으면 재질문하거나 확인 불가를 안내한다.
- `actuator_report`를 독립 센서로 실제 물리 상태를 확인한 것처럼 표현하지 않는다.

## Error

별도 정의한 업무 오류 없음. 기기가 오프라인이어도 목록 조회는 `200 OK`로 응답하고 해당 기기의 `online`, `freshness`, `state`에 표시한다. 등록 기기가 없으면 다음을 반환한다.

```json
{
  "devices": []
}
```

---

# 6. 최근 외출·취침 점검 결과 조회

GET `/api/v1/routines/latest`

## Header

업무상 별도 필수 헤더 없음. 인증·사용자·세션 식별 방식은 공통 미확정 항목을 따른다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| type | String | 선택 | `leave_home` 또는 `sleep`. 생략하면 종류와 무관한 가장 최근 종료 결과 |

```text
/api/v1/routines/latest
/api/v1/routines/latest?type=leave_home
/api/v1/routines/latest?type=sleep
```

### Body

```javascript
// 없음
```

## Response

**200 OK**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| request_id | String | 조회한 점검의 원래 요청 ID |
| routine | String | `leave_home`, `sleep` |
| status | String | 종료한 점검의 상태 |
| message | String | 실제 결과에 맞는 안내 |
| finished_at | String | 점검 요청 종료 시각 |
| results | Array&lt;Object&gt; | 기기별 결과. 요청 결과 조회와 같은 구조 |

**가스 밸브 응답이 없어 점검을 중단한 예시**

```json
{
  "request_id": "req-001",
  "routine": "leave_home",
  "status": "failed",
  "message": "가스 밸브 상태를 확인하지 못해 점검을 중단했어요.",
  "finished_at": "2026-11-05T12:01:00Z",
  "results": [
    {
      "device_id": "gas",
      "status": "timeout",
      "state": {
        "position": "unknown"
      },
      "evidence": "unknown",
      "error": {
        "code": "DEVICE_TIMEOUT",
        "message": "기기 응답이 없어요."
      }
    }
  ]
}
```

| status | 의미 |
| --- | --- |
| succeeded | 점검 처리 성공 |
| partial_success | 일부 작업만 성공 |
| failed | 점검 실패 또는 결과 확인 불가 |
| cancelled | 점검 요청 취소 |
| expired | 확인 대기 만료로 종료 |

`results[]`는 `device_id`, `status`, `state`, `evidence`, `error`로 구성한다. 기기별 상태값도 요청 처리 상태·결과 조회 API와 동일하다.

### 처리 규칙

- `finished_at`을 기준으로 가장 최근에 종료한 기록 한 건을 반환한다. `type`이 있으면 해당 종류만 조회한다.
- 성공 기록만 골라서 반환하지 않는다. 최근 기록이 실패·취소·만료라면 그대로 보여준다.
- 진행 중인 점검은 포함하지 않는다. 진행 상태는 원래 `request_id`로 요청 처리 상태·결과 조회 API에서 확인한다.
- 조회를 호출해도 새 점검이나 기기 제어를 시작하지 않는다.
- AI가 `intent=routine_result`, `action=leave_home` 또는 `sleep`을 출력하면 해당 종류의 과거 결과 조회로 연결한다. 이 `action`을 새 점검 실행으로 해석하지 않는다.
- HTTP `200`은 기록 조회 성공이다. 점검 자체가 성공했는지는 본문의 `status`와 기기별 결과로 판단한다.

## Error

| 상태 코드 | 에러 코드 | 메시지 | 원인 |
| --- | --- | --- | --- |
| 422 | INVALID_INPUT | 조회할 루틴 종류가 올바르지 않습니다. | type에 허용하지 않는 값 |
| 404 | ROUTINE_RESULT_NOT_FOUND | 해당 점검 기록이 없습니다. | 조회 조건에 맞는 종료 기록 없음 |

```json
{
  "error": {
    "code": "ROUTINE_RESULT_NOT_FOUND",
    "message": "해당 점검 기록이 없습니다."
  }
}
```

---

# 7. 텍스트 해석 요청 - AI 서버 제공

POST `/internal/v1/interpret`

## Header

| 키 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| Content-Type | application/json | 필수 | 요청 본문 타입 |

백엔드가 AI 처리 계층에 호출하는 내부 인터페이스다. 내부 호출의 접근 제한과 실제 프로세스·포트 구성은 미확정이다. 앱이 이 API를 직접 호출하여 기기를 제어하지 않는다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

```javascript
// 없음
```

### Body

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| request_id | String | 필수 | 이번 발화 요청 ID. HTTP 추적용 |
| text | String | 필수 | STT 결과 또는 사용자가 입력한 문장. 공백만 있는 값 금지 |
| context | Object | 필수 | 백엔드가 서버 상태에서 구성한 문맥 |
| context.last_system_message | String 또는 null | 필수 | 연결한 직전 확인 질문. 없으면 null |
| context.pending_confirmation | Boolean | 필수 | 연결한 질문이 현재 유효한 확인 대기인지 |

**직전 질문에 대한 답변**

```json
{
  "request_id": "req-002",
  "text": "응, 꺼 줘",
  "context": {
    "last_system_message": "불을 꺼 드릴까요?",
    "pending_confirmation": true
  }
}
```

**확인 질문이 없는 새 요청**

```json
{
  "request_id": "req-003",
  "text": "가스 밸브 잠가 줘",
  "context": {
    "last_system_message": null,
    "pending_confirmation": false
  }
}
```

모델에 제공하는 입력은 첨부 규약의 `text`·`context`다. `request_id`는 내부 HTTP 호출의 추적 필드이며 모델 출력 필드가 아니다. 백엔드는 `reply_to_request_id`에 해당하는 저장된 제안과 실제 읽은 질문을 기준으로 문맥을 만든다. AI가 승인 대상 ID를 선택하지 않는다.

## Response

**200 OK**

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| request_id | String | 전달받은 이번 발화 요청 ID |
| intent_json | Object | 검증 대상인 모델 출력 JSON. 아래 5개 필드 |

```json
{
  "request_id": "req-002",
  "intent_json": {
    "intent": "confirm",
    "needs_confirm": false,
    "targets": [],
    "action": "approve",
    "response": "진행하겠다는 답변을 확인했어요."
  }
}
```

위의 바깥 객체는 **HTTP 응답**이다. Llama와 Qwen의 **모델 출력**은 `intent_json` 안의 5필드이며 요청 ID·실제 기기 결과·TTS 속도를 넣지 않는다.

### 모델 출력 5개 필드

| 필드 | 타입 | 의미 |
| --- | --- | --- |
| intent | String 또는 null | 사용자 요청 종류 |
| needs_confirm | Boolean | 요청 해석 단계에서 추가 확인·점검 제안이 필요한지 |
| targets | Array&lt;String&gt; | 요청 대상 기기 |
| action | String 또는 null | 기기 동작, 승인·취소, 결과 조회 구분 |
| response | String | 앱 표시·TTS 안내 문구 후보 |

```json
{
  "intent": "device_control",
  "needs_confirm": false,
  "targets": [
    "light"
  ],
  "action": "turn_off",
  "response": "조명 끄기 요청을 확인했어요."
}
```

`null`·`true`·`false`는 JSON 값 그대로 사용한다. 문자열 `"null"`·`"true"`·`"false"`로 보내지 않는다.

### intent 허용값

| 값 | 의미 | 예시 |
| --- | --- | --- |
| device_control | 단일 기기 제어 요청 또는 대신 처리할지 제안 | “불 꺼 줘” |
| device_status | 단일 기기 상태 조회 | “도어락 잠겨 있는지 확인해 줘” |
| confirm | 유효한 확인 질문에 대한 승인·취소 | 질문을 들은 뒤 “응, 그렇게 해 줘” |
| leave_home | 외출 선언 또는 외출 점검 요청 | “나 외출할게” |
| sleep | 취침 선언 또는 취침 점검 요청 | “나 이제 잘게” |
| routine_result | 점검 진행 상황 또는 과거 결과 조회 | “외출 점검 결과 알려 줘” |
| out_of_scope | 지원하지 않는 요청 | “세탁기 켜 줘” |
| small_talk | 잡담 | “고마워” |
| null | 대상·동작·답변 의미 확정 불가 | 질문 없이 “응”만 입력 |

현재 학습 모델이 `small_talk`을 출력하므로 이를 허용값에서 누락하지 않는다. `intent=null`은 정상적인 해석 불가 표현이며 JSON 형식 오류와 구분한다. 기기 실행 없이 재질문한다.

### needs_confirm 판단 기준

| 발화 종류 | 값 | 처리 의미 |
| --- | --- | --- |
| 명확한 직접 제어 요청 | false | 요청 해석에 추가 확인 불필요 |
| 사용자가 직접 하겠다는 기기 제어 계획 | true | 대신 처리할지 제안 |
| 외출·취침 선언 | true | 안전 점검을 할지 제안 |
| 명시적인 외출·취침 점검 요청 | false | 상태 조회부터 진행 |
| 승인·취소·상태 조회·잡담·미지원·해석 불가 | false | 추가 확인 제안 없음 |

이 값은 “위험한 기기인지”만 나타내는 필드가 아니다. `true`인 제안은 확인을 기다리며, `false`여도 실제 실행 전에는 백엔드의 허용 기기·동작·현재 상태·승인 정책을 검사한다. 어느 값도 사용자 승인이 이미 있었다는 뜻은 아니다.

### targets 허용값과 형태

| 값 | 의미 |
| --- | --- |
| light | 조명 |
| gas | 가스 관련 대상 |
| heater | 전열기구·난방 관련 대상 |
| door | 도어락·문 관련 대상 |

| 상황 | targets |
| --- | --- |
| 단일 기기 제어·조회 | 해당 기기 하나. 예: `["light"]` |
| 외출·취침 전체 점검 | `["gas", "heater", "light", "door"]` |
| 승인·취소·잡담·미지원·해석 불가·점검 결과 조회 | `[]` |

현재 모델 규약의 단일 기기 제어·조회와 전체 루틴 점검을 구분한다. `gas_sensor`는 이 출력 허용값에 추가하지 않는다.

가스 밸브/가스불, 도어락 잠금/문 개폐는 다른 상태지만 현재 5필드에는 조회 종류를 나누는 필드가 없다. 예를 들어 `targets=["door"]`만 보고 문이 닫혔는지 조회하라는 뜻이라고 확정하지 않는다. 구분할 정보가 없으면 실행 가능한 조회로 임의 변환하지 않고 재질문·확인 불가로 처리한다. 세부 조회 매핑은 팀 합의 항목이다.

### action 허용값

**기기 제어**

| targets | action | 의미 |
| --- | --- | --- |
| ["light"] | turn_on | 조명 켜기 |
| ["light"] | turn_off | 조명 끄기 |
| ["gas"] | close | 가스 밸브 닫기 |
| ["heater"] | turn_off | 전열기구 끄기 |
| ["door"] | lock | 도어락 잠그기 |

가스 밸브 열기·전열기구 켜기·도어락 잠금 해제는 허용하지 않는다.

**승인·취소·결과 조회 등**

| intent | action | 의미 |
| --- | --- | --- |
| confirm | approve | 저장된 직전 제안 승인 |
| confirm | cancel | 저장된 직전 제안 취소 |
| routine_result | leave_home | 과거 외출 점검 결과 조회 |
| routine_result | sleep | 과거 취침 점검 결과 조회 |
| device_status | null | 상태 조회. 모델은 get_state를 출력하지 않음 |
| leave_home·sleep | null | 외출·취침 점검 또는 그 제안 |
| out_of_scope·small_talk·null | null | 실행할 기기 동작 없음 |

`routine_result/action=leave_home`을 새 외출 점검으로 실행하지 않는다. 진행 중 점검·종류 미지정 결과 조회의 세부 `action` 표현은 첨부 규약에서 확정되지 않았다. 서버 문맥에서 대상 요청을 명확히 연결할 수 있는지 확인하고, 불명확하면 재질문한다.

### 대표 모델 출력 예시

**상태 조회 — “불이 켜져 있는지 확인해 줘”**

```json
{
  "intent": "device_status",
  "needs_confirm": false,
  "targets": [
    "light"
  ],
  "action": null,
  "response": "조명 상태를 확인할게요."
}
```

**외출 선언 — “나 외출할게”**

```json
{
  "intent": "leave_home",
  "needs_confirm": true,
  "targets": [
    "gas",
    "heater",
    "light",
    "door"
  ],
  "action": null,
  "response": "외출 전 안전 점검을 해 드릴까요?"
}
```

**직접 제어 — “가스 밸브 잠가 줘”**

```json
{
  "intent": "device_control",
  "needs_confirm": false,
  "targets": [
    "gas"
  ],
  "action": "close",
  "response": "가스 밸브 닫기 요청을 확인했어요."
}
```

**최근 외출 점검 결과 조회**

```json
{
  "intent": "routine_result",
  "needs_confirm": false,
  "targets": [],
  "action": "leave_home",
  "response": "최근 외출 점검 결과를 확인할게요."
}
```

**미지원 — “세탁기 켜 줘”**

```json
{
  "intent": "out_of_scope",
  "needs_confirm": false,
  "targets": [],
  "action": null,
  "response": "현재 지원하지 않는 요청이에요."
}
```

### 백엔드 검증·문맥 처리

1. 모델 출력 JSON의 파싱, 5개 필드 존재·자료형·허용값, intent·targets·action 조합을 검사한다. 허용하지 않은 필드·대상·동작은 실행으로 연결하지 않는다.
2. 확인 대기는 사용자·세션별로 제안 내용, 대상 기기·동작 또는 점검 종류, 실제 확인 질문, 만료 시각과 함께 저장한다.
3. `confirm/approve` 또는 `confirm/cancel`의 `targets=[]`는 정상이다. 실행 대상은 저장한 제안에서 가져온다.
4. 모델 해석 뒤에도 원래 질문의 유효성·만료·상태를 다시 검사한다. 대기가 없거나 만료됐으면 실행하지 않는다.
5. 확인 중 다른 제어·조회 요청이 들어오면 이전 제안을 종료하고 새 요청을 처리한다. 승인 대상을 새 질문으로 자동 변경하지 않는다.
6. `response` 문구를 파싱해 기기 실행을 결정하지 않는다. 검증된 필드와 서버 상태를 사용한다.
7. `response`는 요청 해석 안내다. 실제 기기 응답 전에는 성공·상태를 단정하지 않도록 백엔드가 검증하고 최종 `message`·음성 안내를 만든다. TTS 속도는 별도 사용자 설정이다.

### 모델 오류와 API 오류 구분

실행 코드가 터미널에 표시하는 `error`, `raw_output`, `execution_allowed`는 모델의 5필드가 아니다. 내부 오류 정보와 HTTP 응답도 구분한다. 모델 원문을 앱 응답에 그대로 노출하지 않고 아래 표준 오류로 변환한다.

## Error

| 상태 코드 | 에러 코드 | 메시지 | 원인 |
| --- | --- | --- | --- |
| 400 | INVALID_JSON | JSON 형식이 올바르지 않습니다. | 해석 요청 본문의 JSON 문법 오류 |
| 422 | INVALID_INPUT | 해석 요청 값이 올바르지 않습니다. | 필수 입력·문맥 필드·자료형 오류 |
| 502 | MODEL_OUTPUT_INVALID | AI 응답 형식이 올바르지 않습니다. | 모델 JSON 파싱·필드·허용값·조합 검증 실패 |
| 503 | MODEL_UNAVAILABLE | AI 모델이 준비되지 않았습니다. | 모델 로딩 전 또는 사용 불가 |
| 504 | MODEL_TIMEOUT | AI 응답 시간이 초과되었습니다. | 추론 제한시간 초과 |

```json
{
  "error": {
    "code": "MODEL_OUTPUT_INVALID",
    "message": "AI 응답 형식이 올바르지 않습니다."
  }
}
```

허용된 `intent=null`, `out_of_scope`, `small_talk`은 502 사유가 아니다. 모델 해석 결과로 정상 반환한 뒤 백엔드가 재질문·미지원 안내·잡담 응답으로 처리한다.

---

# 8. 실시간 이벤트 전달

WebSocket `/api/v1/events`

## Header

WebSocket 연결에 필요한 표준 핸드셰이크는 클라이언트 라이브러리가 처리한다. 별도 업무 헤더는 정의하지 않았다. 인증·세션 식별 및 연결 정책은 미확정이다.

## Request

### Path Variable

```javascript
// 없음
```

### Query String

```javascript
// 없음
```

### Body

연결 시 별도 업무 요청 본문 없음. 기기 제어·승인·취소는 REST API를 사용한다. 이 WebSocket은 서버 이벤트 수신 용도다.

## Response

연결 성공 후 서버가 다음 구조의 JSON 이벤트를 보낸다.

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| event_id | String | 이벤트 ID |
| type | String | 이벤트 종류 |
| occurred_at | String | 이벤트 발생 시각 |
| data | Object | 이벤트별 데이터 |

**요청 상태 변경**

```json
{
  "event_id": "evt-001",
  "type": "request.updated",
  "occurred_at": "2026-11-05T12:00:00Z",
  "data": {
    "request_id": "req-001",
    "status": "awaiting_confirmation",
    "message": "외출 전 안전 점검을 해 드릴까요?",
    "related_request_id": null
  }
}
```

**음성 질문**

```json
{
  "event_id": "evt-002",
  "type": "speech.requested",
  "occurred_at": "2026-11-05T12:00:00Z",
  "data": {
    "utterance_id": "utt-001",
    "request_id": "req-001",
    "text": "외출 전 안전 점검을 해 드릴까요?"
  }
}
```

### 이벤트 목록

| type | 수신 대상 | data |
| --- | --- | --- |
| request.updated | 앱·음성 모듈 | request_id: String, status: String, message: String, related_request_id: String 또는 null |
| device.updated | 앱 | device_id: String |
| alert.raised | 앱·음성 모듈 | alert_id: String, device_id: String, code: String, message: String |
| speech.requested | 보드 음성 모듈 | utterance_id: String, request_id: String 또는 null, text: String |

`request.updated.status`는 요청 처리 상태·결과 조회 API와 같은 값이다. `device.updated`는 변경 알림이며 기기 상세 상태는 `GET /api/v1/devices`로 조회한다.

### 처리 규칙

- 음성 모듈은 실제로 읽은 질문의 `request_id`를 보관하고 사용자 답변의 `reply_to_request_id`에 연결한다. 아직 읽지 않은 새 질문으로 연결 대상을 바꾸지 않는다.
- 질문이 취소·만료되면 해당 질문에 대한 응답 연결을 폐기한다. 서버는 이벤트 전달 여부와 관계없이 실제 상태·만료를 다시 검사한다.
- `utterance_id`로 같은 안내의 중복 낭독을 막는다. 요청과 무관한 경고 안내는 `request_id=null`을 허용하며 승인 질문으로 연결하지 않는다.
- 모델의 `response`를 검증 없이 읽지 않는다. 백엔드가 검증한 안내만 `speech.requested.text`로 전달한다.
- 이벤트에는 전체 결과가 없을 수 있다. 확인 만료 시각·기기별 결과·처리 오류는 REST 요청 조회에서 확인한다.
- 재연결하면 등록 기기 상태와 이미 알고 있는 요청 ID의 결과를 REST로 다시 조회한다. 이벤트 재전송·순서 보장·보관 정책은 미확정이다.
- 연결이 끊겼다는 이유로 제어 명령을 자동 재전송하지 않는다. WebSocket 단절 자체를 기기 실행 실패로 확정하지 않는다.

## Error

연결 후 오류는 REST 오류 JSON 대신 WebSocket 연결 종료로 처리한다.

| 종료 코드 | 의미 | 클라이언트 처리 |
| --- | --- | --- |
| 1000 | 정상 종료 | 필요 시 다시 연결 |
| 1008 | 연결 정책 위반 | 원인 확인 후 다시 연결 |
| 1011 | 서버 내부 오류 | 간격을 두고 재연결 |

연결 수립 이전의 인증·정책 오류 응답 방식은 인증 설계와 함께 확정한다. 연결 단절 뒤에는 REST 요청 조회로 실제 처리 결과를 확인한다.
