# Simulator

ESP32 없이 백엔드와 모바일 앱을 개발할 수 있도록 MQTT 기기 상태와 응답을 흉내 내는 시뮬레이터를 관리합니다.

## 기기

빠른 개발은 백엔드의 `SAFEHOME_DEVICE_MODE=simulated`로 가능하며 브로커가 필요하지 않습니다.

MQTT는 로컬 브로커를 별도 실행하고 `SAFEHOME_DEVICE_MODE=mqtt`로 선택합니다. 저장소 루트에서:

```powershell
$env:PYTHONPATH = "server"
.\.venv\Scripts\python.exe -m simulator.mqtt_device --host 127.0.0.1 --port 1883
```

Linux는 `PYTHONPATH=server .venv/bin/python -m simulator.mqtt_device`입니다. `--fail-device gas`는 거절, `--timeout-device gas`는 무응답을 재현합니다. 실제 GPIO·설비에 접근하지 않습니다. 상태는 메모리에 보관하며 재시작 시 초기화합니다. [개발용 MQTT 규약](../contracts/mqtt.md)을 사용합니다.

## AI 고정 입력 서버

실제 모델 서버는 safehome-ai가 제공합니다. ai_server.py는 정확히 일치하는 개발 문장만 해석하는 **연동용 대역**입니다. 일반 자연어 이해·모델 성능을 제공하지 않습니다.

```powershell
$env:PYTHONPATH = "server"
.\.venv\Scripts\python.exe -m uvicorn simulator.ai_server:app --host 127.0.0.1 --port 8001
```

백엔드 `.env`에서 `SAFEHOME_AI_URL=http://127.0.0.1:8001/internal/v1/interpret`를 설정합니다. 고정 문장: 불 꺼 줘, 불 켜 줘, 조명 상태 알려 줘, 나 외출할게, 외출 점검해 줘, 취침 점검해 줘, 외출 점검 결과 알려 줘, 고마워, 세탁기 켜 줘. 유효한 질문 문맥에서 ‘응, 진행해’와 ‘취소’를 지원하며 나머지는 intent=null입니다.

