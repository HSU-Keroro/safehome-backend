# 백엔드 구현 검증 — 2026-11-08 한국 시간

기준: contracts/api-v1.md의 2026-11-05 API 명세와 사용자가 승인한 개발용 제어 정책. 작업 브랜치: feat/api-v1-backend. 검증 당시 커밋·push·배포는 수행하지 않았습니다.

검증 흐름은 ‘HTTP 입력 → AI 내부 HTTP 호출 → 서버 5필드 검증 → 저장된 질문 승인 → 기기 최신 조회/제어 보고 → SQLite 저장 → REST 조회·WebSocket 안내’입니다.

| 확인 경계 | 실제 검증 | 결과 |
| --- | --- | --- |
| REST 입력·오류 | 필수/조건부/타입/미지원 동작, JSON 400·입력 422, OpenAPI 오류 포장 | 통과 |
| 확인 상태 | 버튼/음성 동일 승인 함수, 만료·취소·다른 요청·중복·동시 승인 | 통과 |
| AI | 5필드·조합·HTTP 포장/ID 일치, 미준비·시간 초과·잘못된 응답 | 모의 HTTP transport로 통과 |
| 승인 대상 | 해석 중 새 질문이 생겨도 기존 ID만 검사, 새 범위는 새 ID | 통과 |
| 기기 | offline·simulated, 이미 만족·무응답·부분 실패·나머지 제어 중단 | 통과 |
| MQTT 경계 | ID/기기/동작 매칭, 거절 사유·목표 불일치·중복/retained 보고 | 콜백 모의 입력으로 통과 |
| 상태·저장 | stale/online/unknown 구분, 재시작 후 실패 처리·키/이력 유지 | 통과 |
| 이벤트 | 요청·질문·기기·가스 경고, 경고의 request_id=null | TestClient 통과 |
| 실제 네트워크 | Uvicorn 2개·고정 입력 AI, 텍스트→음성 승인→simulated 결과, 루틴 조회, SQLite 확인 | 통과 |

실행 결과:

```text
python -m pytest -q -o faulthandler_timeout=20 --basetemp=.tmp/pytest-final
78 passed, 1 warning in 3.73s

python scripts/smoke_test.py
status: passed (exit 0)
checks: real HTTP, AI fixture HTTP envelope, WebSocket question,
        linked voice approval, simulated device report, duplicate approval 409,
        routine result, SQLite persistence

python scripts/export_contracts.py
Exported 4 schemas

python -m compileall -q server/app simulator scripts
exit 0

git diff --check
exit 0
```

환경: Windows, Python 3.13.2. 의존성은 server/requirements-dev.lock에 기록했습니다. 경고 1개는 Starlette TestClient의 httpx 사용에 대한 폐기 예정 안내이며 테스트 실패가 아닙니다.

검증 한계: 실제 Llama/Qwen·RKLLM·STT/TTS, MQTT 브로커 왕복, ESP32/센서/GPIO, 모바일 화면, Orange Pi 성능은 실행하지 않았습니다. 시뮬레이터의 성공을 실제 설비 성공으로 간주하지 않습니다. 인증/페어링·보관/삭제 정책·시간 한계·펌웨어 MQTT 규약의 팀 최종 합의도 남아 있습니다. 현재는 단일 가구, DB당 한 프로세스·workers=1입니다.
