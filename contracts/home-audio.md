# 가정 설정과 폰·보드 음성 전환

공통 백엔드의 추가 API이다. 기존 REST 인증과 `X-Safehome-Session`(기본 `local`)을 그대로 적용한다. 계정 로그인/가구 페어링 API는 아니다. OpenAPI는 `python scripts/export_contracts.py`로 생성한다.

## 가정 설정

- `GET /api/v1/home-settings`: `routines`, `voiceGuide`, `voiceSpeed` 반환.
- `POST /api/v1/home-settings`: 같은 전체 객체를 저장하고 반환. 잘못된 설정은 422.
- `routines`에는 `leave_home`, `sleep`이 모두 있어야 한다. 각 값은 기기 ID→동작 사전이다.
- 가스 `close`, 전열기구 `turn_off`, 도어락 `lock`은 필수이다. 나머지 6종은 끄기(커튼 `close`) 또는 사전에서 제외해 유지한다.
- `voiceGuide`: boolean, `voiceSpeed`: `slow | normal | fast`.
- 설정은 세션별이 아닌 단일 가정 공유값이며 SQLite에 저장한다. 설정 저장 자체는 기기를 작동시키지 않는다. 이미 승인 대기 중인 제안은 변경하지 않고 다음 루틴부터 반영한다.

## 음성 입력 점유

단일 백엔드 프로세스의 세션별 임시 상태이다. DB에 저장하지 않으며 재시작하면 초기화된다. `workers=1`로 실행한다.

| 요청 | 의미 |
|---|---|
| `GET /api/v1/audio/input-lease` | 현재 점유 조회 |
| `GET /api/v1/audio/input-lease?board=true` | 보드가 연결 상태를 알리며 조회 |
| `POST /api/v1/audio/input-lease` | 폰의 점유 획득/갱신 |
| `POST /api/v1/audio/input-lease/ack` | 보드가 마이크를 닫은 후 응답 |
| `POST /api/v1/audio/input-lease/release` | 소유한 폰이 해제 |

POST 본문은 `{"owner":"phone-audio-example"}`이다. owner는 영문·숫자·밑줄·하이픈 8~100자이며 실제 클라이언트는 매 점유마다 식별자를 만든다. 다른 소유자의 유효한 점유가 있으면 획득은 409 `AUDIO_BUSY`이다. 다른 소유자의 ack/release는 기존 점유를 바꾸지 않는다.

응답은 `active`, `owner`(없으면 null), `acknowledged`, `remaining_seconds`, `board_present`이다. TTL은 마지막 갱신부터 10초, 보드 존재 판단은 마지막 조회부터 3초이다.

폰은 2초마다 갱신한다. 보드가 있으면 폰은 ack를 받은 후 녹음·재생한다. 보드는 약 0.2초마다 확인하고 arecord 종료와 VAD 버퍼 초기화를 마친 뒤 ack한다. 보드가 없으면 폰만 사용할 수 있다. 녹음·재생이 겹치는 여러 앱 내부 단계는 한 점유를 공유한다. 백그라운드·완료·오류에는 폰 오디오를 멈추고 점유를 해제한다. 폰이 사라지면 TTL 만료로 복구한다. 보드가 백엔드에 연결되지 않으면 마이크를 대기하고 재연결을 시도한다.

이 전환은 두 마이크의 중복 입력을 줄이는 방식이다. 음향 반향 제거 기능이나 다중 보드 중재 기능은 아니다.

## 안내 경로

백엔드의 요청 상태와 실행 결과가 화면·음성의 공통 근거이다. 폰이 시작한 요청은 폰에서 자동 안내하며 파이가 시작한 질문·결과는 파이에서 안내한다. 앱에서 파이 질문을 승인·취소하면 파이는 그 요청을 조회해 결과를 안내한다. 폰의 명시적인 다시 듣기는 별도로 가능하다. 안내 끄기와 속도는 공통 가정 설정을 사용한다.
