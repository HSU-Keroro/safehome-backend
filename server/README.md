> 최신 9종 정책·앱 음성·대기 질문 복구·한 번 확인 옵션은 [통합 안내](../docs/voice-device9-integration.md)를 우선 참고하세요. 아래 2026-11-08 정책 설명 일부는 당시 기본값/4종 기준입니다.

# Server

기준 문서: [2026-11-05 API 명세 사본](../contracts/api-v1.md). 앱용 REST 6개와 WebSocket 1개를 제공합니다. 8개 명세 중 `/internal/v1/interpret`는 **safehome-ai가 제공하는 API**이며 백엔드는 HTTP 클라이언트입니다. 모델 실행 엔드포인트를 중복 등록하지 않습니다.

## 실행

Python 3.11 이상, 저장소 루트에서 실행합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir server --env-file .env --host 127.0.0.1 --port 8000 --workers 1
```

Linux에서는 `.venv/bin/python`을 사용합니다. `.env`는 `--env-file`로 읽습니다. `/docs`는 Swagger, `/openapi.json`은 API 스키마입니다. 실제 바인딩은 CLI의 host/port 인자로 정합니다.

기본 `offline` 모드에서는 보고되지 않은 기기를 unknown으로 표시하고 최신 조회·제어를 DEVICE_OFFLINE으로 실패 처리합니다. `.env`의 `SAFEHOME_DEVICE_MODE=simulated`는 메모리 모의 기기를 사용하고 결과 근거는 simulated입니다. 초기 상태는 가스 open, 전열/조명 on, 잠금 unlocked, 센서 normal이며 재시작 시 초기화됩니다.

실제 AI가 준비되면 `SAFEHOME_AI_URL=http://127.0.0.1:8001/internal/v1/interpret`를 설정합니다. loopback만 허용하며 리다이렉트·환경 프록시를 사용하지 않습니다. 미준비/시간 초과/스키마 오류는 접수된 요청의 error에 기록합니다. [모의 서버](../simulator/README.md)로 모델 없이 연동을 개발할 수 있습니다.

## 승인한 개발용 정책

2026-11-08 사용자가 승인한 정책입니다. 최종 배포 정책과 시간값은 팀 확인 대상입니다.

- 모든 실제 제어 전에 확인합니다. 조회는 승인 없이 가능하고 최근 응답이 이미 목표 상태면 already_satisfied로 끝냅니다.
- 외출·취침 모두 가스 닫기 → 전열 끄기 → 조명 끄기 → 도어락 잠금 목표로 먼저 조회합니다. 필요한 제어만 질문합니다.
- 오류가 발생하면 이후 명령을 중단하고 not_executed를 기록합니다. 일부 성공·타임아웃을 전체 성공으로 안내하지 않습니다.
- 승인 후 상태를 재조회합니다. 새 제어 대상이 필요하면 기존 요청을 cancelled로 종료하고 새 ID로 재질문합니다. related_request_id로 연결하며 승인한 ID를 다시 대기로 돌리지 않습니다.
- 선언에 대한 점검 승인과 점검에서 발견한 기기의 제어 승인은 별도 질문입니다.
- 다른 제어·조회 발화나 버튼 요청은 같은 세션의 이전 확인 대기를 취소합니다. 단순 REST 결과 조회는 취소하지 않습니다. 연결 ID 없는 ‘응’은 아무것도 승인하지 않습니다.
- 모델 response를 상태·성공 근거로 사용하지 않고 서버에서 만든 안내만 최종 message·음성 이벤트에 담습니다.
- 5필드로 가스 밸브/화염·잠금/문 개폐를 구분할 수 없는 gas/door 자연어 상태 조회는 재질문합니다. 앱 기기 get_state는 밸브 위치/잠금 상태를 조회합니다. 화염·문 개폐 센서는 구현하지 않았습니다.

개발 기본값은 확인 만료 30초, fresh 30초, online 60초, 기기 제한 5초, 모델 제한 15초입니다. 명세의 확정값이 아닙니다. 상태 GET은 저장된 마지막 보고를 반환하며 신선도·연결·기기 상태를 따로 표시합니다.

## 앱·음성 연결

202는 접수이며 `request_id`로 조회합니다. 확인 버튼은 POST `/{id}/confirmation`에 decision=approve/cancel을 보냅니다. 음성은 실제로 읽은 질문 ID를 reply_to_request_id로 보냅니다. 새 발화 요청 성공과 원래 제어 완료를 구분해야 합니다.

선택 헤더 `Idempotency-Key`(1~128자)는 같은 본문·세션의 재접수에 기존 ID를 반환합니다. 다른 본문에 재사용하면 409 IDEMPOTENCY_CONFLICT입니다. 키 없이 재전송하면 새 ID이므로 클라이언트가 논리 작업마다 키를 재사용해야 합니다. 재승인은 409로 거절합니다.

선택 헤더 `X-Safehome-Session`(영문/숫자/밑줄/하이픈 1~64자, 기본 local)은 요청·승인·이력·요청 이벤트를 구분합니다. 앱·음성은 같은 값을 사용합니다. **단일 가구 개발용 대화 구분**이며 계정 인증/다중 사용자 권한 모델이 아닙니다. 기기·가스 경고는 가구의 모든 연결에 전달합니다.

loopback은 토큰 없이 실행 가능합니다. LAN은 `SAFEHOME_API_TOKEN`을 설정하고 REST·WebSocket 모두 `Authorization: Bearer <설정값>` 헤더를 보내야 합니다. 토큰 없는 비 loopback 접근은 403입니다. Swagger의 Authorize를 사용할 수 있습니다. 실제 인증·페어링은 미구현입니다.

WebSocket `/api/v1/events`는 수신 전용입니다. 명령을 보내면 1008, 느린 소비자로 큐 256개가 차면 1011로 닫습니다. 재연결 후 REST로 상태를 복구합니다. 이벤트 재전송·영속 보관은 제공하지 않습니다.

## 저장·실행 제약

SQLite는 SAFEHOME_DB_PATH에 원 입력·서버 제안·확인·결과·기기 보고를 저장합니다. 상대경로는 작업 디렉터리 기준입니다. DB를 커밋하지 않습니다. 보관 기간·삭제·암호화는 팀 합의 대상입니다.

**DB당 서버 프로세스 1개, workers=1**로 실행합니다. 승인 원자성·직렬화는 프로세스 내 잠금으로 보장하므로 다중 워커/다중 서버/다중 가구에는 적합하지 않습니다.

정상 종료 시 미완료 요청을 failed로 종료합니다. 비정상 종료 후 재시작은 SERVER_RESTARTED로 실패 처리하고 제어를 재전송하지 않습니다. 기기 캐시는 오프라인에서 시작합니다. 완료 이력과 중복 방지 키는 유지합니다. /health는 프로세스 생존만 뜻합니다.

## 검증

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/smoke_test.py
.\.venv\Scripts\python.exe scripts/export_contracts.py
```

smoke_test는 임시 loopback HTTP 서버 두 개로 텍스트→고정 입력 AI→확인→음성 승인→모의 기기→SQLite→조회, WebSocket 질문, 중복 승인 거절을 확인하고 서버/임시 DB를 정리합니다. 실제 LLM·MQTT 브로커·ESP32·모바일 UI 검증과 구분합니다. Python 3.13 Windows의 검증 의존성은 requirements-dev.lock에 보관합니다.

### 가정 설정 (로컬 구현, 2026-11-23)

`GET /api/v1/home-settings`로 외출·취침 루틴과 `voiceGuide`, `voiceSpeed`를 읽고,
`POST /api/v1/home-settings`로 전체 설정을 저장한다. 기존 API와 같은 인증을 적용한다.
기기가 공유되는 가정 단위 설정이며 SQLite에 보존된다. 설정 저장은 기기를 실행하지 않는다.
가스 닫기·전열기구 끄기·도어락 잠그기는 필수이고, 나머지는 끄기(커튼은 닫기) 또는 유지로 설정한다.
승인 대기 중 설정을 바꿔도 해당 질문의 실행 대상은 바뀌지 않으며, 다음 루틴부터 새 설정을 사용한다.

앱 설정 화면에서 루틴을 눌러 편집·저장한다. 음성 안내는 자동 재생을 제어하며 수동 듣기는 유지한다.
속도는 slow=0.65, normal=1.0, fast=1.5이다. 저장 실패는 오류로 표시한다.
파이용 로컬 소스의 `voice_preferences.py`와 `safehome_voice_backend.py`는 같은 설정을 읽도록 준비했다.
2026-11-23 사용자 요청으로 파이에 설정 연동만 배포하고 음성 프로그램을 재시작했다.
모델과 기존 대화·승인 정책은 변경하지 않았다. 설정은 다음 안내 음성부터 반영된다.

실행 중인 Mac 서버는 재시작해야 새 API가 생긴다. Terminal 시연 실행기가 서버들을 함께 관리할 때는
백엔드 PID 하나만 종료하면 실행기가 나머지 서비스도 종료하므로, 시연 Terminal에서 Ctrl+C 후
기존 시작 명령으로 다시 실행한다. 기존 DB는 유지한다.

## 폰·파이 오디오 전환

[추가 API 계약](../contracts/home-audio.md)을 참고하세요. `input-lease`는 10초 만료이며 앱이 녹음·재생하는 동안 갱신합니다. 새 앱/Pi 코드는 이 API가 필요하므로 백엔드를 먼저 배포하고 Pi·앱 순서로 반영합니다. 원복은 앱·Pi부터 합니다. 부분 배포 상태에서는 마이크가 대기할 수 있습니다.

[레포 기준 시연 실행](../docs/demo-startup.md)은 기존 로컬 실행기와 별도이며 실행 중인 서비스를 대체하지 않습니다.
