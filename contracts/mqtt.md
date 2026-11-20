# MQTT 개발용 연동 규약 v1

2026-11-08 구현용 제안입니다. 2026-11-05 API 명세에는 MQTT 전송 상세가 없으므로 기존 확정 규약으로 간주하지 않습니다. 실제 펌웨어 적용 전 팀 합의가 필요합니다. 모델 기기·시뮬레이터만 대상으로 합니다.

기본 prefix는 `safehome/v1`입니다. device_id는 light, gas, heater, door, air_conditioner, tv, air_purifier, curtain, robot_vacuum이며 gas_sensor는 보고만 합니다. 모든 publish는 JSON, QoS 0, retain=false입니다. 브로커/펌웨어는 외부 인터넷에 공개하지 않고 보드 내부 또는 신뢰하는 모형용 로컬 네트워크에서 사용합니다. TLS·기기 인증·브로커 ACL은 별도 배포 과제입니다.

## 명령: `<prefix>/devices/<device_id>/command`

```json
{
  "command_id": "opaque-command-id",
  "request_id": "opaque-request-id",
  "device_id": "light",
  "action": "turn_off",
  "issued_at": "2026-11-08T00:00:00Z",
  "expires_at": "2026-11-08T00:00:05Z"
}
```

허용 action: light turn_on/turn_off/get_state, gas close/get_state, heater turn_off/get_state, door lock/get_state, air_conditioner·tv·air_purifier turn_on/turn_off/get_state, curtain open/close/get_state, robot_vacuum start/pause/stop/turn_off/return_to_base/get_state. command_id는 명령마다 새 ID입니다. 기기는 만료·retained 명령을 실행하지 않아야 하며 처리한 command_id를 중복 실행하면 안 됩니다. 시뮬레이터는 프로세스 수명 동안 중복 ID를 보관합니다. 펌웨어의 재시작 간 중복 억제 저장은 별도 구현 대상입니다.

백엔드는 제한 시간 초과·재연결·재시작·WebSocket 끊김에 명령을 재전송하지 않습니다. QoS 0은 메시지 유실을 허용하며 응답이 없으면 timeout입니다. 제어 실패로 물리 상태를 추정하지 않습니다. 실제 적용/미적용 여부가 불명확하면 현장 확인이 필요합니다.

## 명령 결과: `<prefix>/devices/<device_id>/result`

```json
{
  "command_id": "opaque-command-id",
  "request_id": "opaque-request-id",
  "device_id": "light",
  "action": "turn_off",
  "status": "applied",
  "state": {"power": "off"},
  "evidence": "simulated",
  "error": null
}
```

get_state 결과는 observed, 제어 결과는 applied입니다. 거절은 rejected, 실패는 failed이며 error에 code/message를 보냅니다. 백엔드는 rejected를 API failed로 옮기고 사유를 보존합니다. 명령 ID·요청 ID·기기·동작이 모두 일치해야 완료로 연결합니다. 중복·늦은 응답은 명령 완료에 재반영하지 않습니다. applied의 상태가 목표와 다르거나 근거가 unknown이면 성공으로 인정하지 않습니다. actuator_report는 물리 상태 독립 센서 관측과 구분합니다.

## 주기 상태 보고: `<prefix>/devices/<device_id>/state`

```json
{
  "device_id": "gas_sensor",
  "online": true,
  "state": {"alarm": "normal"},
  "evidence": "simulated"
}
```

정확히 위 4필드를 보냅니다. 상태 필드/허용값은 API 명세와 같습니다. evidence는 sensor/actuator_report/simulated/unknown입니다. 백엔드 reported_at은 수신 시각입니다. retained 보고는 신선도 근거로 쓰지 않습니다. 시뮬레이터는 연결 시·명령 시·10초마다 보고하고 정상 종료 시 online=false를 보냅니다. 연결 단절은 마지막 보고 시각과 별도로 처리합니다.

본 개발 규약은 원격 기기의 실제 측정 시각·부팅 ID·순번을 전달하지 않습니다. 네트워크 지연/순서 뒤바뀜에 대한 엄격한 보장은 없으며 수신 시각과 실제 측정 시각을 같다고 주장하지 않습니다. 최종 펌웨어에는 순번·재시작 식별 및 모형 실측 검증을 추가할 수 있습니다.

9종 기기별 상태 필드·허용 동작·외출/취침 범위의 기준은 [device-policy.json](device-policy.json)입니다. 로봇청소기 mode는 cleaning/paused/stopped/off/returning/docked/unknown이며 returning은 복귀 완료가 아닙니다. docked는 별도 장치 보고가 있을 때만 사용합니다.
