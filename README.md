# SafeHome Backend

인터넷 연결 없이 Orange Pi 5 Plus에서 동작하는 고령 1인 가구용 외출·취침 안전 점검 시스템의 백엔드 저장소입니다.

FastAPI 서버, 규칙 엔진, MQTT 기기 제어, ESP32 펌웨어와 시뮬레이터를 함께 관리합니다. 온디바이스 LLM 학습·변환·서빙과 음성 처리는 `safehome-ai`, 모바일 앱은 `safehome-mobile` 저장소에서 각각 관리합니다.

## 현재 상태

프로젝트 초기 설정 단계입니다. 지금 실행 가능한 기능은 서버 상태 확인 API뿐이며, 기능은 `develop` 브랜치에서 순차적으로 추가합니다.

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

Python 3.10 이상이 필요합니다. 아래 명령은 저장소 루트에서 실행합니다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r server/requirements.txt
uvicorn app.main:app --app-dir server --reload
```

서버가 실행되면 다음 주소에서 확인할 수 있습니다.

- 상태 확인: `http://127.0.0.1:8000/health`
- API 문서: `http://127.0.0.1:8000/docs`

환경변수가 필요할 때는 `.env.example`을 복사해 `.env`를 만들고 실제 값을 입력합니다. `.env`는 Git에 올리지 않습니다.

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
