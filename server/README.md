# Server

FastAPI, 규칙 엔진, 사용자 확인 절차, MQTT, SQLite, WebSocket을 관리합니다.

`safehome-ai`가 생성한 의도 JSON을 받아 스키마와 허용 액션을 검증하고, 위험 동작은 사용자 확인을 거친 뒤에만 MQTT로 기기를 제어합니다. 기기 상태와 실행 이력은 SQLite에 저장하고, REST/WebSocket API로 모바일 앱에 제공합니다.
