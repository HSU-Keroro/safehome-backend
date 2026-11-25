# 가정 설정과 폰·보드 음성 전환

공통 백엔드의 추가 API이다. 기존 REST 인증과 `X-Safehome-Session`(기본 `local`)을 그대로 적용한다. 계정 로그인/가구 페어링 API는 아니다. OpenAPI는 `python scripts/export_contracts.py`로 생성한다.

## 가정 설정

- `GET /api/v1/home-settings`: `routines`, `voiceGuide`, `voiceSpeed` 반환.
- `POST /api/v1/home-settings`: 같은 전체 객체를 저장하고 반환. 잘못된 설정은 422.
- `routines`에는 `leave_home`, `sleep`이 모두 있어야 한다. 각 값은 기기 ID→동작 사전이다.
- 가스 `close`, 전열기구 `turn_off`, 도어락 `lock`은 필수이다. 나머지 6종은 끄기(커튼 `close`) 또는 사전에서 제외해 유지한다.
- `voiceGuide`: boolean, `voiceSpeed`: `slow | normal | fast`.
- 설정은 세션별이 아닌 단일 가정 공유값이며 SQLite에 저장한다. 설정 저장 자체는 기기를 작동시키지 않는다. 이미 승인 대기 중인 제안은 변경하지 않고 다음 루틴부터 반영한다.

