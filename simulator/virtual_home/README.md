# 9종 가정 시뮬레이터·공통 상태 브리지

2026-11-18 파이 음성 시험에 사용한 기존 시뮬레이터와 9종 브리지 소스를 레포 안으로 옮긴 실행본이다. 상태 변경은 가상 가정에만 반영하며 실제 가전/GPIO를 제어하지 않는다. 기존 버전별 모듈 이름은 실행 동작을 보존하기 위해 유지했다. 과거 개별 main 함수 대신 **아래 launcher만 실행**한다.

레포 루트에서 Python 표준 라이브러리만으로 실행:

```bash
python simulator/virtual_home/device9_server.py
```

브라우저에서 `http://127.0.0.1:8766`을 연다. 3D 렌더링용 외부 라이브러리 로드 조건은 HTML을 확인한다. 모델 추론·STT/TTS는 이 시뮬레이터가 아닌 앱/보드와 공통 백엔드를 사용한다. 과거 맥 개인 경로에 의존하던 독립 모델·음성 실행은 이 공유본에서 지원하지 않는다.

첫 실행 시 같은 폴더에 `bridge-token`이 생성된다. 실제 토큰과 상태/로그는 Git에서 제외한다. 백엔드에 아래를 설정하고 **workers=1**로 실행한다.

```bash
export SAFEHOME_DEVICE_MODE=virtual_home
export SAFEHOME_BRIDGE_URL=http://127.0.0.1:8766
export SAFEHOME_BRIDGE_TOKEN_FILE="$PWD/simulator/virtual_home/bridge-token"
export SAFEHOME_AI_URL=http://127.0.0.1:8002/internal/v1/interpret
export SAFEHOME_DIRECT_CONTROL=1
export SAFEHOME_SINGLE_ROUTINE_CONFIRM=1
export SAFEHOME_MODEL_TIMEOUT=30
PYTHONPATH=server python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

`SAFEHOME_AI_URL`은 `safehome-ai`의 실제 RKLLM 어댑터를 먼저 시작한 경우다. 모형 AI로 시험했다면 실제 모델 검증으로 기록하지 않는다. 모델 가중치·보드 런타임은 별도 준비한다. 다른 PC/실제 폰에서 접속할 때는 서버 bind 주소와 `SAFEHOME_API_TOKEN`, 앱 환경변수를 별도로 맞춘다.

장면 설정 버튼은 시험 시작 상태를 준비하기 위한 수동 조작이다. 가스를 열거나 전열을 켜는 장면을 만들 수 있어도 앱·음성의 금지 정책이 바뀌는 것은 아니다. backend 내부 명령은 토큰, revision, 만료, command ID 중복, 열린 문 잠금 차단을 검사한다.

선택 `initial-state.json`은 개발자의 로컬 장면 스냅샷이며 공유본에는 포함하지 않는다. 파일이 없으면 기본 가상 상태로 시작한다.
