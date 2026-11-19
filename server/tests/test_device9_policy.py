"""Policy and real API orchestration regression coverage, without physical devices."""
import json
from pathlib import Path

import pytest
from app.devices import DeviceReport
from app.schemas import ALLOW, DEVICE_POLICY, GOALS, Intent, STATE_FIELDS
from conftest import submit, wait_for


@pytest.mark.parametrize('device,action', [
    (device, action) for device, actions in ALLOW.items() for action in sorted(actions)
])
def test_all_allowed_actions_through_confirmation(setup_app, device, action):
    client, _, driver = setup_app()
    # Force a different state so controls cannot pass as already satisfied.
    if action != 'get_state':
        driver.states[device][STATE_FIELDS[device]] = 'unknown'
    request_id = submit(client, {'type': 'device', 'device_id': device, 'action': action})
    result = wait_for(client, request_id)
    if action == 'get_state':
        assert result['status'] == 'succeeded'
    else:
        # Unknown reports are rejected rather than being treated as verified states.
        assert result['status'] == 'failed'
        assert all(command[2] == 'get_state' for command in driver.commands)
        driver.states[device][STATE_FIELDS[device]] = next(
            value for value in {
                'power': ['on', 'off'], 'position': ['open', 'closed'],
                'lock': ['locked', 'unlocked'], 'mode': ['off', 'cleaning']
            }[STATE_FIELDS[device]] if value != GOALS[action])
        request_id = submit(client, {'type': 'device', 'device_id': device, 'action': action})
        waiting = wait_for(client, request_id)
        assert waiting['status'] == 'awaiting_confirmation'
        assert not any(command[2] == action for command in driver.commands)
        client.post(f'/api/v1/requests/{request_id}/confirmation', json={'decision': 'approve'})
        result = wait_for(client, request_id, {'succeeded'})
        assert result['results'][0]['state'] == {STATE_FIELDS[device]: GOALS[action]}
        assert sum(c[2] == action for c in driver.commands) == 1
    assert result['results'][0]['evidence'] == 'simulated'


@pytest.mark.parametrize('device,action', [('gas', 'open'), ('heater', 'turn_on'), ('door', 'unlock'),
                                        ('tv', 'open'), ('curtain', 'turn_on'), ('robot_vacuum', 'unlock')])
def test_disallowed_actions_never_reach_driver(setup_app, device, action):
    client, _, driver = setup_app()
    response = client.post('/api/v1/requests', json={'input': {
        'type': 'device', 'device_id': device, 'action': action}})
    assert response.status_code == 422
    assert not driver.commands
    with pytest.raises(ValueError):
        Intent(intent='device_control', needs_confirm=False, targets=[device], action=action, response='요청')


def test_sleep_preserves_cooling_air_and_curtain(setup_app):
    client, _, driver = setup_app()
    driver.states['robot_vacuum']['mode'] = 'cleaning'
    request_id = submit(client, {'type': 'routine', 'name': 'sleep'})
    assert wait_for(client, request_id)['status'] == 'awaiting_confirmation'
    client.post(f'/api/v1/requests/{request_id}/confirmation', json={'decision': 'approve'})
    result = wait_for(client, request_id, {'succeeded'})
    assert {r['device_id'] for r in result['results']} == set(DEVICE_POLICY)
    assert driver.states['tv'] == {'power': 'off'}
    assert driver.states['robot_vacuum'] == {'mode': 'off'}
    assert driver.states['air_conditioner'] == {'power': 'on'}
    assert driver.states['air_purifier'] == {'power': 'on'}
    assert driver.states['curtain'] == {'position': 'closed'}
    assert not any(c[1] in {'air_conditioner', 'air_purifier', 'curtain'} and c[2] != 'get_state' for c in driver.commands)


def test_inventory_and_runtime_contracts_match():
    root = Path(__file__).resolve().parents[3]
    policy = json.loads((root / 'safehome-backend/contracts/device-policy.json').read_text())
    for relative in ['safehome-ai/serving/device-policy.json', 'safehome-frontend/src/constants/device-policy.json']:
        # Independent checkouts remain usable when siblings are absent.
        if (root / relative).exists():
            assert json.loads((root / relative).read_text()) == policy
    assert len(DEVICE_POLICY) == 9
    for device, spec in DEVICE_POLICY.items():
        DeviceReport(device_id=device, online=True, state={spec['field']: spec['initial']}, evidence='simulated')


def test_leave_checks_nine_and_controls_eight_after_approval(setup_app):
    client, _, driver = setup_app()
    driver.states['robot_vacuum']['mode'] = 'cleaning'
    driver.states['curtain']['position'] = 'open'
    request_id = submit(client, {'type': 'routine', 'name': 'leave_home'})
    result = wait_for(client, request_id)
    assert result['status'] == 'awaiting_confirmation'
    assert {r['device_id'] for r in result['results']} == set(DEVICE_POLICY)
    assert all(c[2] == 'get_state' for c in driver.commands)
    client.post(f'/api/v1/requests/{request_id}/confirmation', json={'decision': 'approve'})
    result = wait_for(client, request_id, {'succeeded'})
    changed = {device for _, device, action in driver.commands if action != 'get_state'}
    assert changed == set(DEVICE_POLICY) - {'curtain'}
    assert driver.states['curtain'] == {'position': 'open'}
    assert next(r for r in result['results'] if r['device_id'] == 'curtain')['status'] == 'observed'


@pytest.mark.parametrize('source', [{'type': 'status'}, {'type': 'text', 'text': '전체 기기 상태 알려줘'},
                                   {'type': 'text', 'text': '취침 전 기기 상태만 확인해줘'}])
def test_overview_is_read_only_without_ai_or_consent(setup_app, source):
    client, ai, driver = setup_app()
    before = json.loads(json.dumps(driver.states))
    request_id = submit(client, source)
    result = wait_for(client, request_id)
    assert result['status'] == 'succeeded'
    assert len(result['results']) == 9
    assert not ai.calls
    assert all(c[2] == 'get_state' for c in driver.commands)
    assert driver.states == before
    assert '에어컨' in result['message'] and '로봇청소기' in result['message']
    assert client.get('/api/v1/routines/latest').status_code == 404


def test_overview_keeps_checking_other_devices_after_one_fails(setup_app):
    from app.devices import SimulatedDriver, unsuccessful
    class OneOffline(SimulatedDriver):
        async def execute(self, request_id, device_id, action):
            if device_id == 'gas':
                self.commands.append((request_id, device_id, action))
                return unsuccessful(device_id)
            return await super().execute(request_id, device_id, action)
    client, _, driver = setup_app(driver=OneOffline())
    request_id = submit(client, {'type': 'status'})
    result = wait_for(client, request_id)
    assert result['status'] == 'partial_success'
    assert len(result['results']) == 9
    assert next(r for r in result['results'] if r['device_id'] == 'robot_vacuum')['status'] == 'observed'
    assert all(c[2] == 'get_state' for c in driver.commands)


def test_overview_accepts_stt_shortened_status():
    from app.overview import is_overview
    assert is_overview('전체 기기상 알려줘.')
    assert is_overview('전체 기기상 확인해줘')
    assert not is_overview('기기상으로 불 꺼줘')
    assert not is_overview('전체 기기상 꺼 줘')


def test_routine_tidy_up_phrases():
    from app.overview import routine_request
    for text in ['자기 전에 정리해 줘', '자기 전에 정리해줘.', '이제 잘게 정리 좀 해 줘', '잠들기 전에 집 정리 부탁해',
                 '자기 전에 마무리해 줘', '자기 전에 챙겨 줘']:
        assert routine_request(text) == 'sleep', text
    for text in ['외출 전에 정리해 줘', '나갈게 정리해 줘', '나가기 전에 마무리해 줘']:
        assert routine_request(text) == 'leave_home', text
    for text in ['자기 전에 불 정리해 줘', '자기 전에 정리하지 마', '자기 전에 상태만 확인해 줘', '정리해 줘',
                 '자기 전에 점검해 줘', '어제 취침 정리 결과 알려줘', '외출 전에 가스 정리해 줘', '나중에 자기 전에 정리해 줘']:
        assert routine_request(text) is None, text


def test_routine_tidy_up_runs_sleep_routine_without_model(setup_app):
    from conftest import submit, wait_for
    client, ai, driver = setup_app(direct_control=True)
    waiting = wait_for(client, submit(client, {"type": "text", "text": "자기 전에 정리해 줘"}))
    assert not ai.calls
    assert waiting["status"] == "awaiting_confirmation"
    assert {r["device_id"] for r in waiting["results"]} >= {"gas", "heater", "light", "door", "tv", "robot_vacuum"}
    assert all(c[2] == "get_state" for c in driver.commands)
