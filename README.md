# SafeHome Backend

## 프로젝트 소개

**헬로시니**는 혼자 사는 어르신이 외출하거나 잠들기 전에 집 안 기기의 상태를 확인할 수 있도록 돕는 온디바이스 AI 스마트홈 프로젝트입니다. 사용자가 “나갈게”라고 말하거나 앱에서 외출·취침 버튼을 누르면 안전 점검이 시작됩니다. 가스 밸브, 전열기, 조명, 도어락의 상태를 확인하고, 조치가 필요한 기기는 사용자 확인을 받은 뒤 제어하고 결과를 안내합니다. 기기 제어는 시뮬레이터와 실습용 기기를 대상으로 합니다.

음성에서 사용자의 의도를 파악하는 AI와 점검을 수행하는 백엔드는 Orange Pi 5 Plus에서 실행하고, 모바일 앱은 로컬 네트워크로 연결하는 구조입니다. 이 저장소는 FastAPI 서버, 규칙 엔진, MQTT 기기 제어, ESP32 펌웨어와 시뮬레이터를 관리합니다. 백엔드는 AI가 해석한 의도를 검증하고 승인, 기기 상태 조회, 제어, 점검 이력 저장을 처리합니다.

## 팀 소개

**케로로소대**는 2026학년도 2학기 모바일시스템응용프로젝트 8분반 7팀입니다.

| 팀원 | 담당 |
| --- | --- |
| 정민지 | 팀장, 백엔드 API·안전 점검 로직, 개발·제출 문서 |
| 강경민, 김재우 | AI 모델 학습·평가, 음성 처리, Orange Pi 구동 |
| 양다원, 배민규 | 모바일 앱 UI, 백엔드 API 연동 |

## 현재 상태

2026-11-05 API 명세를 기준으로 요청 접수·조회, 승인/취소, 기기 상태, 최근 점검 기록, WebSocket 이벤트를 구현했습니다. SQLite에 요청·제안·기기 보고를 저장합니다. 자연어는 별도 AI HTTP 서버로 전달하며 모델 5필드를 검증합니다.

9종 가정 시뮬레이터, 파이 Qwen NPU, 앱 및 파이 음성의 공통 요청 흐름을 연결했습니다. 최신 검증 범위와 미완료 항목은 [통합 안내](docs/voice-device9-integration.md)를 참고하세요. ESP32·실제 가전은 별도 검증 대상이며 기본 모드는 `offline`입니다. [상세 실행·정책·제약](server/README.md)을 확인하세요.

## 저장소 구조

```text
safehome-backend/
├── server/       FastAPI, 규칙 엔진, MQTT, SQLite, WebSocket
├── firmware/     ESP32 펌웨어
├── simulator/    ESP32가 없을 때 사용하는 MQTT 기기 시뮬레이터
├── contracts/    API·의도 JSON·MQTT 메시지 규약
├── docs/         시스템 설계와 개발 문서
└── scripts/      설치·실행·성능 측정 스크립트
```

온디바이스 LLM 학습·양자화·RKLLM 변환(`ml/`)과 음성 파이프라인(`voice/`)은 [`safehome-ai`](https://github.com/HSU-Keroro/safehome-ai) 저장소에서 관리합니다.

## 로컬 실행

Python 3.11 이상이 필요합니다. 아래 명령은 저장소 루트에서 실행합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r server/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir server --env-file .env --host 127.0.0.1 --port 8000 --workers 1
```

서버가 실행되면 다음 주소에서 확인할 수 있습니다.

- 상태 확인: `http://127.0.0.1:8000/health`
- API 문서: `http://127.0.0.1:8000/docs`

`.env`에 실행 설정을 입력합니다. `.env`는 Git에 올리지 않습니다. Windows에서는 `.venv\Scripts\Activate.ps1`로 가상환경을 활성화합니다. 모의 기기는 `SAFEHOME_DEVICE_MODE=simulated`로 선택합니다.

## 브랜치 규칙

- `main`: 시연 또는 제출 가능한 안정 버전
- `develop`: 팀 기능이 합쳐지는 최신 개발 버전
- `feat/<name>`: 기능 개발
- `fix/<name>`: 버그 수정
- `docs/<name>`: 문서 수정
- `chore/<name>`: 설정과 개발 환경 작업

작업 브랜치는 `develop`에서 만들고 Pull Request도 `develop`으로 보냅니다. 시연 가능한 이정표에서만 `develop`을 `main`에 병합합니다. 자세한 절차는 [CONTRIBUTING.md](CONTRIBUTING.md)를 확인하세요.

## 저장소 간 책임 경계

- `safehome-ai`는 의도 JSON을 생성할 뿐 기기를 직접 제어하지 않습니다.
- `safehome-backend`(이 저장소)가 JSON 검증, 위험 동작 판단, 사용자 확인과 기기 제어를 담당합니다.
- 공통 규약의 기준 위치는 이 저장소의 [`contracts/`](contracts/README.md)입니다.

## 안전 원칙

- LLM은 의도 JSON만 생성하며 기기를 직접 제어하지 않습니다.
- 규칙 엔진이 스키마, 허용 대상, 위험 동작과 사용자 확인 여부를 검사한 뒤 제어 명령을 실행합니다.
- 실제 가스 배관, 현관 도어락, 220V 가전을 직접 제어하지 않습니다.
- 음성과 기기 상태 데이터는 Orange Pi 외부로 전송하지 않습니다.
