from conftest import submit, wait_for


def test_pending_recovers_same_session_and_disappears_after_decision(setup_app):
    client, ai, driver = setup_app(api_token="test-only-secret")
    a = {"authorization": "Bearer test-only-secret", "x-safehome-session": "a"}
    b = {**a, "x-safehome-session": "b"}
    path = "/api/v1/requests/pending"
    assert client.get(path).status_code == 401
    request_id = submit(client, {"type": "routine", "name": "leave_home"}, headers=a)
    question = wait_for(client, request_id, headers=a)
    commands_before = list(driver.commands)
    assert client.get(path, headers=b).json() == {"requests": []}
    recovered = client.get(path, headers=a).json()["requests"]
    assert recovered == [question]
    assert driver.commands == commands_before  # 복구 조회로 제어하지 않는다
    assert not ai.calls
    assert client.post(f"/api/v1/requests/{request_id}/confirmation", headers=a,
                       json={"decision": "cancel"}).status_code == 200
    assert client.get(path, headers=a).json() == {"requests": []}
    assert client.post(f"/api/v1/requests/{request_id}/confirmation", headers=a,
                       json={"decision": "approve"}).status_code == 409


def test_pending_excludes_expired_and_completed(setup_app):
    client, _, driver = setup_app(confirmation_seconds=0.2)
    request_id = submit(client, {"type": "routine", "name": "sleep"})
    wait_for(client, request_id)
    assert client.get('/api/v1/requests/pending').json()['requests'][0]['request_id'] == request_id
    wait_for(client, request_id, {"expired"})
    assert client.get('/api/v1/requests/pending').json() == {"requests": []}
    assert all(command[2] == 'get_state' for command in driver.commands)


def test_pending_removed_after_other_client_approval(setup_app):
    client, _, driver = setup_app()
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, request_id)
    assert client.get('/api/v1/requests/pending').json()['requests']
    client.post(f'/api/v1/requests/{request_id}/confirmation', json={'decision': 'approve'})
    wait_for(client, request_id, {'succeeded'})
    assert client.get('/api/v1/requests/pending').json() == {'requests': []}
    assert len([c for c in driver.commands if c[2] == 'turn_off']) == 1
