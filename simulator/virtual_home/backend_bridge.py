"""Authenticated app-backend adapter for the existing virtual household state.

Loopback HTTP only. The caller has collected consent; this endpoint still checks
policy, expiry, revision, door position and duplicate command IDs. No GPIO access.
"""
import copy
import hashlib
import json
import time
from collections import OrderedDict
from pathlib import Path
from datetime import datetime, timezone

POLICY = json.loads(Path(__file__).with_name('device-policy.json').read_text())
CACHE = OrderedDict()


def snapshot(bridge):
    state = bridge.base.SIM.snapshot()
    core = copy.deepcopy({key: state[key] for key in ['devices', 'gas_flame', 'door_open']})
    encoded = json.dumps(core, sort_keys=True, ensure_ascii=False).encode()
    return {'revision': hashlib.sha256(encoded).hexdigest(), 'snapshot': core,
            'observed_at': datetime.now(timezone.utc).isoformat(), 'evidence': 'simulated'}


def handle_get(handler, bridge):
    if handler.path != '/internal/v1/state': return False
    if handler.headers.get('X-Sim-Token') != bridge.base.TOKEN:
        handler.send({'error': {'code': 'UNAUTHORIZED', 'message': '인증 실패'}}, 403)
        return True
    with bridge.base.MUTATION_LOCK:
        handler.send(snapshot(bridge))
    return True


def fail(handler, code, message, status=409):
    handler.send({'error': {'code': code, 'message': message}}, status)


def handle_post(handler, bridge):
    if handler.path != '/internal/v1/command': return False
    if handler.headers.get('X-Sim-Token') != bridge.base.TOKEN:
        fail(handler, 'UNAUTHORIZED', '인증 실패', 403); return True
    try:
        size = int(handler.headers.get('Content-Length', '0'))
        if not 0 < size <= 8192: raise ValueError('입력 크기')
        body = json.loads(handler.rfile.read(size))
        if not isinstance(body, dict) or set(body) != {'command_id','request_id','device_id','action','revision','expires_at'}:
            raise ValueError('필드 오류')
        if any(not isinstance(body[k],str) or not 0 < len(body[k]) <= 128 for k in body):
            raise ValueError('필드 타입/길이 오류')
        device, action = body['device_id'], body['action']
        if device not in POLICY['devices'] or action not in POLICY['devices'][device]['actions']:
            fail(handler, 'INVALID_INPUT', '허용되지 않는 기기 동작입니다.', 422); return True
        encoded = json.dumps(body, sort_keys=True)
        if body['command_id'] in CACHE:
            previous, result = CACHE[body['command_id']]
            if previous != encoded: fail(handler,'IDEMPOTENCY_CONFLICT','동일 명령 ID의 내용이 다릅니다.')
            else: handler.send(result)
            return True
        deadline = datetime.fromisoformat(body['expires_at'].replace('Z','+00:00'))
        remaining = (deadline - datetime.now(timezone.utc)).total_seconds()
        if not 0 < remaining <= 15:
            fail(handler, 'COMMAND_EXPIRED', '명령 시간이 지났거나 유효하지 않습니다.'); return True
        if body['revision'] != snapshot(bridge)['revision']:
            fail(handler, 'STATE_CHANGED', '기기 상태가 바뀌어 실행하지 않았어요. 다시 확인해 주세요.'); return True
        sim = bridge.base.SIM
        if device == 'door' and action == 'lock' and sim.door_open != 'closed':
            fail(handler, 'DOOR_OPEN', '현관문이 열려 있어요. 먼저 문을 닫아 주세요.'); return True
        # Do not let stale legacy voice proposals survive a control from the app.
        sim.pending = None
        sim.draft = None
        sim.devices[device] = POLICY['devices'][device]['actions'][action]
        if device == 'gas': sim.flame = 'off'
        if device == 'robot_vacuum':
            sim.robot_return_at = time.time()+4 if action == 'return_to_base' else None
        sim.record({'source':'app_backend','request_id':body['request_id'],
                    'command_id':body['command_id'],'device_id':device,'action':action,
                    'simulation_message': POLICY['devices'][device]['label']+' 앱 요청 반영',
                    'model_inference':False})
        result = {**snapshot(bridge), 'command_id':body['command_id'], 'request_id':body['request_id'],
                  'device_id':device, 'action':action}
        CACHE[body['command_id']] = (encoded, result)
        while len(CACHE) > 256: CACHE.popitem(last=False)
        handler.send(result)
    except (ValueError, KeyError, TypeError, OverflowError):
        fail(handler, 'INVALID_INPUT', '명령 형식이 올바르지 않습니다.', 422)
    return True
