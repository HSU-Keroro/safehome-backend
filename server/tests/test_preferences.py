from app.preferences import HomePreferences
from app.storage import Store
from conftest import submit, wait_for


def test_persist_preferences(tmp_path):
    path = str(tmp_path / 'home.db')
    store = Store(path)
    settings = HomePreferences().model_dump()
    settings['voiceGuide'] = False
    settings['voiceSpeed'] = 'fast'
    settings['routines']['sleep'].pop('light')
    store.save_home_preferences(settings)
    store.close()
    restored = Store(path)
    assert restored.home_preferences() == settings
    restored.close()


def test_settings_validation_and_access(setup_app):
    client, _, _ = setup_app(api_token='test')
    assert client.get('/api/v1/home-settings').status_code == 401
    headers = {'Authorization': 'Bearer test'}
    good = client.get('/api/v1/home-settings', headers=headers).json()
    for device, action in [('gas', 'open'), ('heater', 'turn_on'), ('door', 'unlock'), ('light', 'turn_on')]:
        bad = HomePreferences().model_dump()
        bad['routines']['sleep'][device] = action
        assert client.post('/api/v1/home-settings', headers=headers, json=bad).status_code == 422
    bad = HomePreferences().model_dump()
    del bad['routines']['sleep']['gas']
    assert client.post('/api/v1/home-settings', headers=headers, json=bad).status_code == 422
    good['voiceSpeed'] = 'invalid'
    assert client.post('/api/v1/home-settings', headers=headers, json=good).status_code == 422


def test_routine_preferences_change_execution_only_after_confirmation(setup_app):
    client, _, driver = setup_app()
    settings = client.get('/api/v1/home-settings').json()
    settings['routines']['sleep'].pop('light')
    settings['routines']['sleep']['curtain'] = 'close'
    assert client.post('/api/v1/home-settings', json=settings).status_code == 200
    assert not driver.commands  # Saving preferences never executes a device.
    driver.states['curtain']['position'] = 'open'
    rid = submit(client, {'type': 'routine', 'name': 'sleep'})
    result = wait_for(client, rid)
    assert result['status'] == 'awaiting_confirmation'
    # Light is inspected but is not in the executable proposal.
    record = client.app.state.service.store.get(rid)
    actions = record['plan']['actions']
    assert not any(a['device_id'] == 'light' for a in actions)
    assert {'device_id': 'curtain', 'action': 'close'} in actions
    # Updating settings during a pending question must not change what was approved.
    settings['routines']['sleep']['light'] = 'turn_off'
    client.post('/api/v1/home-settings', json=settings)
    assert client.post(f'/api/v1/requests/{rid}/confirmation', json={'decision': 'approve'}).status_code == 202
    final = wait_for(client, rid, {'succeeded'})
    light = next(r for r in final['results'] if r['device_id'] == 'light')
    assert light['state']['power'] == 'on'

    assert driver.states['curtain']['position'] == 'closed'


def test_voice_routine_uses_same_saved_preferences(setup_app):
    client, _, driver = setup_app(single_routine_confirm=True, outputs={
        '이제 자려고 해': {'intent': 'sleep', 'needs_confirm': True,
                       'targets': ['gas', 'heater', 'light', 'door'], 'action': None, 'response': '확인'}
    })
    prefs = client.get('/api/v1/home-settings').json()
    prefs['routines']['sleep'].pop('tv')
    prefs['routines']['sleep']['air_conditioner'] = 'turn_off'
    client.post('/api/v1/home-settings', json=prefs)
    rid = submit(client, {'type': 'text', 'text': '이제 자려고 해'})
    assert wait_for(client, rid)['status'] == 'awaiting_confirmation'
    plan = client.app.state.service.store.get(rid)['plan']
    assert not any(a['device_id'] == 'tv' for a in plan['actions'])
    assert {'device_id': 'air_conditioner', 'action': 'turn_off'} in plan['actions']
    client.post(f'/api/v1/requests/{rid}/confirmation', json={'decision': 'approve'})
    wait_for(client, rid, {'succeeded'})
    assert driver.states['tv']['power'] == 'on'
    assert driver.states['air_conditioner']['power'] == 'off'
