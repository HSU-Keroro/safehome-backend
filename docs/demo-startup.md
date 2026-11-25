# 레포 기준 시연 시작

이 실행기는 기존 로컬 `outputs/` 실행기를 레포 경로로 정리한 별도 진입점이다. 기존 시연 프로세스와 보드 배포는 변경하지 않는다. 새 경로의 실기기 리허설을 통과하기 전에는 기존 실행기를 보존한다.

## 설치

세 저장소를 같은 부모 폴더 아래 `safehome-backend`, `safehome-ai`, `safehome-frontend` 이름으로 둔다. Backend는 develop, AI는 main, frontend는 dev에 이번 변경을 반영한 버전을 사용한다.

```bash
cd safehome-backend
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements-dev.txt
.venv/bin/python -m pip install -r ../safehome-ai/serving/requirements-rkllm.txt
```

앱 음성용 Python 환경에는 `safehome-ai/voice/requirements-api.txt`를 설치한다. `--voice-python`으로 그 환경의 Python을 지정한다. Node/npm을 설치한 뒤 frontend에서 `npm ci`를 실행한다. Mac PATH에 ffmpeg, ssh를 준비한다. 앱을 USB로 열려면 adb도 준비한다.

제공된 SenseVoice와 VITS 모델은 별도 디렉터리 아래 `sense-voice/`, `tts-ko/`로 준비한다. 가중치는 저장소에 넣지 않는다. 음성 API 모델 준비는 AI voice 문서를 따른다.

보드에서는 AI `serving/STOP_SERVER.md`에 따라 모델 서버가 loopback 8081에서 실행 중이어야 한다. SSH 키와 보드 호스트 키를 미리 확인한다. 기존 `HostKeyAlias`를 쓰는 환경에서만 그 옵션을 지정한다.

## 실행

```bash
.venv/bin/python scripts/start_demo.py --board <BOARD_IP> \
  --voice-models /absolute/path/provided/models \
  --voice-python /absolute/path/voice-venv/bin/python --check-only
```

`--check-only`는 경로·기본 실행 도구만 확인하며 서비스 시작/보드 접속/모델 로드는 하지 않는다. 실제 시작은 해당 옵션을 빼고 같은 명령을 실행한다. 기존 서비스가 쓰는 포트는 덮어쓰지 않는다. `--no-open-ui`는 브라우저·앱을 자동으로 열지 않는다. 여러 Android 장치가 있으면 `--device <SERIAL>`로 선택한다. 특정 장치 번호는 코드에 저장하지 않는다.

실행 구성: 시뮬레이터8766 → SSH(로컬18091→보드8081, 보드18000→Mac8000) → AI어댑터8002 → 앱음성8003 → 백엔드8000 → Expo18081. 보드 STT·NPU·TTS, Mac 로컬 허브와 앱용 STT/TTS, 폰 화면·입력 구성이다. Mac에서 시뮬레이터만 실행되는 구조라고 설명하지 않는다.

백엔드는 시뮬레이터의 bridge-token을 파일에서 읽는다. 로그·DB·PID는 무시되는 `.tmp/demo/`에 저장한다. 기존 로컬 시연 DB와 루틴 설정을 자동 가져오지 않는다. 실행 중인 서버와 충돌하면 시작을 중단한다. Ctrl+C는 이 실행기가 시작한 자식만 종료한다. 파이 모델 서버나 다른 실행기의 프로세스는 종료하지 않는다.

보드 마이크는 별도로 AI `voice/board/README.md`의 명령으로 시작한다. 실기기 입력·재생과 자동 시작 설정은 이 파일을 추가했다고 검증된 것이 아니다. 기존 운영 경로를 옮길 때는 별도로 백업·리허설한다.
