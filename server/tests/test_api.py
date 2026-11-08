import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.devices import DeviceReport, OfflineDriver, SimulatedDriver, unsuccessful
from app.main import create_app
from app.storage import iso, utcnow
from conftest import FakeAI, intent, submit, wait_for


def test_health_and_initial_unknown(tmp_path):
    with TestClient(create_app(Settings(database_path=str(tmp_path / "offline.db")))) as client:
        assert client.get("/health").json() == {"status": "ok"}
        devices = client.get("/api/v1/devices").json()["devices"]
        assert len(devices) == 5
        assert all(d["online"] is False and d["freshness"] == "unknown" and
                   d["evidence"] == "unknown" and d["reported_at"] is None for d in devices)
        request_id = submit(client, {"type": "device", "device_id": "light", "action": "get_state"})
        assert wait_for(client, request_id)["status"] == "failed"
        text_id = submit(client, {"type": "text", "text": "불 꺼 줘"})
        assert wait_for(client, text_id)["error"]["code"] == "MODEL_UNAVAILABLE"


@pytest.mark.parametrize("source", [
    {"type": "text", "text": "  "}, {"type": "text", "text": 1},
    {"type": "routine", "name": "other"}, {"type": "device", "device_id": "gas", "action": "open"},
    {"type": "device", "device_id": "gas", "action": "lock"},
    {"type": "device", "device_id": "gas_sensor", "action": "get_state"},
    {"type": "device", "device_id": "heater", "action": "turn_on"},
    {"type": "device", "device_id": "door", "action": "unlock"},
    {"type": "text", "text": "불 꺼 줘", "name": "sleep"},
])
def test_invalid_inputs_are_uniform(setup_app, source):
    client, ai, driver = setup_app()
    response = client.post("/api/v1/requests", json={"input": source})
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == "INVALID_INPUT"
    assert not ai.calls and not driver.commands


def test_json_and_framework_errors(setup_app):
    client, _, _ = setup_app()
    response = client.post("/api/v1/requests", content="{", headers={"content-type": "application/json"})
    assert response.status_code == 400 and response.json()["error"]["code"] == "INVALID_JSON"
    for path in ("/api/v1/requests/missing", "/api/v1/routines/latest", "/absent"):
        response = client.get(path)
        assert response.status_code == 404 and set(response.json()) == {"error"}
    assert client.get("/api/v1/routines/latest?type=invalid").status_code == 422
    assert client.post("/api/v1/requests/missing/confirmation", json={"decision": "yes"}).status_code == 422


def test_button_confirmation_and_duplicate_approval(setup_app):
    client, ai, driver = setup_app()
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    waiting = wait_for(client, request_id)
    assert waiting["status"] == "awaiting_confirmation"
    assert waiting["confirmation_expires_at"] and waiting["results"][0]["state"] == {"power": "on"}
    assert not ai.calls
    assert all(c[2] == "get_state" for c in driver.commands)
    response = client.post(f"/api/v1/requests/{request_id}/confirmation", json={"decision": "approve"})
    assert response.status_code == 202 and response.json()["status"] == "checking"
    final = wait_for(client, request_id, {"succeeded"})
    assert final["results"][0]["status"] == "applied"
    assert final["results"][0]["evidence"] == "simulated"
    assert "시뮬레이터" in final["message"]
    assert final["confirmation_expires_at"] is None
    assert client.post(f"/api/v1/requests/{request_id}/confirmation", json={"decision": "approve"}).status_code == 409
    assert len([c for c in driver.commands if c[2] == "turn_off"]) == 1


def test_atomic_concurrent_approval(setup_app):
    client, _, driver = setup_app()
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, request_id)
    def approve():
        return client.post(f"/api/v1/requests/{request_id}/confirmation", json={"decision": "approve"}).status_code
    with ThreadPoolExecutor(2) as pool:
        statuses = list(pool.map(lambda _: approve(), range(2)))
    assert sorted(statuses) == [202, 409]
    wait_for(client, request_id, {"succeeded"})
    assert len([c for c in driver.commands if c[2] == "turn_off"]) == 1


def test_cancel_and_expiry(setup_app):
    client, _, driver = setup_app(confirmation_seconds=0.2)
    first = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, first)
    response = client.post(f"/api/v1/requests/{first}/confirmation", json={"decision": "cancel"})
    assert response.status_code == 200 and response.json()["status"] == "cancelled"
    second = submit(client, {"type": "routine", "name": "sleep"})
    wait_for(client, second)
    wait_for(client, second, {"expired"})
    response = client.post(f"/api/v1/requests/{second}/confirmation", json={"decision": "approve"})
    assert response.status_code == 409 and response.json()["error"]["code"] == "CONFIRMATION_EXPIRED"
    assert client.get("/api/v1/routines/latest").json()["status"] == "expired"
    assert all(c[2] == "get_state" for c in driver.commands)


def test_new_device_query_cancels_old_question(setup_app):
    client, _, _ = setup_app()
    old = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, old)
    new = submit(client, {"type": "device", "device_id": "door", "action": "get_state"})
    assert wait_for(client, new)["status"] == "succeeded"
    assert wait_for(client, old)["status"] == "cancelled"
    response = client.post("/api/v1/requests", json={"input": {"type": "text", "text": "응"}, "reply_to_request_id": old})
    assert response.status_code == 409 and response.json()["error"]["code"] == "REPLY_TARGET_NOT_PENDING"


def test_session_scope_and_optional_token(setup_app):
    client, _, _ = setup_app(api_token="test-only-secret")
    assert client.get("/api/v1/devices").status_code == 401
    a = {"authorization": "Bearer test-only-secret", "x-safehome-session": "a"}
    b = {**a, "x-safehome-session": "b"}
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"}, headers=a)
    wait_for(client, request_id, headers=a)
    assert client.get(f"/api/v1/requests/{request_id}", headers=b).status_code == 404
    assert client.post(f"/api/v1/requests/{request_id}/confirmation", headers=b, json={"decision": "approve"}).status_code == 404
    assert client.post("/api/v1/requests", headers=b, json={"input": {"type": "text", "text": "응"}, "reply_to_request_id": request_id}).status_code == 404


def test_idempotency_is_persisted_and_scoped(setup_app):
    client, _, driver = setup_app()
    source = {"type": "device", "device_id": "light", "action": "turn_off"}
    headers = {"idempotency-key": "one-operation"}
    first = submit(client, source, headers)
    wait_for(client, first)
    assert submit(client, source, headers) == first
    response = client.post("/api/v1/requests", headers=headers, json={"input": {**source, "action": "turn_on"}})
    assert response.status_code == 409 and response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert len(driver.commands) == 1
