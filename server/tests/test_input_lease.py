import pytest
from app.input_lease import InputLease
from app.errors import DomainError


def test_handoff_ack_renew_release_and_expiry():
    now = [10.0]
    lease = InputLease(clock=lambda: now[0])
    lease.status('local', board=True)
    assert lease.claim('local', 'phone-one')['board_present']
    assert not lease.status('local')['acknowledged']
    assert lease.acknowledge('local', 'phone-one')['acknowledged']
    now[0] += 2
    assert lease.claim('local', 'phone-one')['acknowledged']
    with pytest.raises(DomainError):
        lease.claim('local', 'phone-two')
    assert lease.release('local', 'phone-two')['active']
    assert not lease.release('local', 'phone-one')['active']
    assert not lease.claim('local', 'phone-two')['acknowledged']
    now[0] += 11
    assert not lease.status('local')['active']
    assert not lease.status('local')['board_present']


def test_scope_isolation_and_no_board_phone_support():
    lease = InputLease()
    assert not lease.claim('phone-only', 'phone-one')['board_present']
    assert not lease.status('other')['active']


def test_routes_use_existing_authentication(setup_app):
    client, _, _ = setup_app(api_token='secret')
    path = '/api/v1/audio/input-lease'
    assert client.get(path).status_code == 401
    assert client.post(path, json={'owner': 'phone-one'}).status_code == 401
    headers = {'Authorization': 'Bearer secret'}
    assert client.get(path + '?board=true', headers=headers).json()['board_present']
    assert client.post(path, json={'owner': 'phone-one'}, headers=headers).status_code == 200
    assert client.post(path + '/ack', json={'owner': 'phone-one'}, headers=headers).json()['acknowledged']
    assert client.post(path + '/release', json={'owner': 'phone-one'}, headers=headers).json()['active'] is False
