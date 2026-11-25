# Contracts

구현 기준과 개발용 추가 정책:

- [API 명세 사본](api-v1.md): 2026-11-05 문서 원문. 당시 구현 상태·미확정 표시는 역사적 문맥입니다.
- [현재 실행·정책](../server/README.md): 2026-11-08 구현과 사용자가 승인한 개발 정책.
- [OpenAPI](openapi.json): 앱용 REST 실제 스키마. WebSocket 이벤트는 API 명세를 따릅니다.
- [의도 JSON Schema](intent.schema.json), [AI 입력](interpret-input.schema.json), [AI 응답](interpret-output.schema.json).
- [MQTT 개발 규약](mqtt.md): 기존 API 명세에 없던 전송 상세의 구현용 제안. 펌웨어 담당과 합의 후 사용합니다.

스키마는 `python scripts/export_contracts.py`로 재생성합니다. intent별 조합은 JSON Schema의 타입/허용값 검사에 더해 server/app/schemas.py의 Intent 검증기를 반드시 통과해야 합니다.

`safehome-backend`, `safehome-ai`, `safehome-mobile`, ESP32가 함께 사용하는 다음 규약의 **기준 위치**입니다.

- LLM 의도 JSON 스키마
- FastAPI 요청·응답 형식
- MQTT 토픽과 메시지 형식
- WebSocket 이벤트 형식

`safehome-ai`는 이 규약을 참조만 하고 별도 규약을 만들지 않습니다. 모든 저장소가 같은 필드 이름과 상태값을 사용하도록 변경 시 팀원과 먼저 합의합니다.


- [가정 설정·음성 전환 추가 API](home-audio.md): 루틴 저장, 안내 설정, 폰·보드 입력 점유.
