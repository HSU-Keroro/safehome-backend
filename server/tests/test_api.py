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
        assert len(devices) == 10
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


def test_voice_approval_uses_linked_stored_plan(setup_app):
    outputs = {"응": intent("confirm", [], "approve")}
    client, ai, driver = setup_app(outputs=outputs)
    original = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    question = wait_for(client, original)["message"]
    reply = submit(client, {"type": "text", "text": "응"}, reply=original)
    delivery = wait_for(client, reply)
    assert delivery["status"] == "succeeded" and delivery["related_request_id"] == original
    assert ai.calls[-1].context.pending_confirmation is True
    assert ai.calls[-1].context.last_system_message == question
    assert wait_for(client, original, {"succeeded"})["results"][0]["state"] == {"power": "off"}
    assert "이미 모두 껐어요." not in delivery["message"]
    unlinked = submit(client, {"type": "text", "text": "응"})
    assert wait_for(client, unlinked)["status"] == "needs_clarification"
    assert len([c for c in driver.commands if c[2] == "turn_off"]) == 1


def test_routine_result_does_not_start_routine(setup_app):
    client, _, driver = setup_app(outputs={"과거": intent("routine_result", [], "leave_home")})
    original = submit(client, {"type": "routine", "name": "leave_home"})
    wait_for(client, original)
    assert client.get("/api/v1/routines/latest").status_code == 404
    client.post(f"/api/v1/requests/{original}/confirmation", json={"decision": "cancel"})
    commands = list(driver.commands)
    lookup = submit(client, {"type": "text", "text": "과거"})
    result = wait_for(client, lookup)
    assert result["status"] == "succeeded" and result["related_request_id"] == original
    assert driver.commands == commands
    assert client.get("/api/v1/routines/latest?type=sleep").status_code == 404


def test_changed_routine_scope_gets_new_question(setup_app):
    driver = SimulatedDriver()
    driver.states["light"] = {"power": "off"}
    client, _, driver = setup_app(driver=driver)
    original = submit(client, {"type": "routine", "name": "leave_home"})
    wait_for(client, original)
    driver.states["light"] = {"power": "on"}
    client.post(f"/api/v1/requests/{original}/confirmation", json={"decision": "approve"})
    parent = wait_for(client, original, {"cancelled"})
    child = wait_for(client, parent["related_request_id"])
    assert child["status"] == "awaiting_confirmation" and child["related_request_id"] == original
    assert all(c[2] == "get_state" for c in driver.commands)
    assert client.post(f"/api/v1/requests/{original}/confirmation", json={"decision": "approve"}).status_code == 409
    client.post(f"/api/v1/requests/{child['request_id']}/confirmation", json={"decision": "approve"})
    assert wait_for(client, child["request_id"], {"succeeded"})["status"] == "succeeded"


def test_routine_declaration_approval_then_new_control_question(setup_app):
    client, _, _ = setup_app(outputs={"나갈게": intent("leave_home", ["gas", "heater", "light", "door"], None, True)})
    original = submit(client, {"type": "text", "text": "나갈게"})
    first = wait_for(client, original)
    assert first["results"] == []
    client.post(f"/api/v1/requests/{original}/confirmation", json={"decision": "approve"})
    parent = wait_for(client, original, {"cancelled"})
    assert wait_for(client, parent["related_request_id"])["status"] == "awaiting_confirmation"


@pytest.mark.parametrize("device_id", ["gas", "door"])
def test_ambiguous_natural_status_does_not_assume_sensor(setup_app, device_id):
    client, _, driver = setup_app(outputs={"상태": intent("device_status", [device_id], None)})
    request_id = submit(client, {"type": "text", "text": "상태"})
    assert wait_for(client, request_id)["status"] == "needs_clarification"
    assert not driver.commands


class FailingDriver(SimulatedDriver):
    async def execute(self, request_id, device_id, action):
        if device_id == "heater" and action == "turn_off":
            self.commands.append((request_id, device_id, action))
            return unsuccessful(device_id, "TEST_REJECTED", "시험용 기기 거절")
        return await super().execute(request_id, device_id, action)


def test_partial_failure_stops_remaining_controls(setup_app):
    client, _, driver = setup_app(driver=FailingDriver())
    request_id = submit(client, {"type": "routine", "name": "sleep"})
    wait_for(client, request_id)
    client.post(f"/api/v1/requests/{request_id}/confirmation", json={"decision": "approve"})
    result = wait_for(client, request_id, {"partial_success"})
    statuses = {r["device_id"]: r["status"] for r in result["results"]}
    assert statuses == {"gas": "applied", "heater": "failed", "light": "not_executed", "door": "not_executed",
                        "tv": "not_executed", "robot_vacuum": "already_satisfied",
                        "air_conditioner": "observed", "air_purifier": "observed", "curtain": "observed"}
    assert result["results"][1]["error"]["code"] == "TEST_REJECTED"
    assert all(c[2] == "get_state" for c in driver.commands if c[1] in {"light", "door", "tv", "robot_vacuum"})
    assert client.get("/api/v1/routines/latest").json()["status"] == "partial_success"


def test_timeout_is_not_success(setup_app):
    class SlowDriver(SimulatedDriver):
        async def execute(self, *args):
            await asyncio.sleep(1)
    client, _, _ = setup_app(driver=SlowDriver(), device_timeout=0.02)
    request_id = submit(client, {"type": "device", "device_id": "gas", "action": "get_state"})
    result = wait_for(client, request_id)
    assert result["status"] == "failed" and result["results"][0]["status"] == "timeout"
    assert result["results"][0]["evidence"] == "unknown"


def test_busy_is_rejected_before_acceptance(setup_app):
    release = threading.Event()
    class BlockingDriver(SimulatedDriver):
        async def execute(self, *args):
            while not release.is_set():
                await asyncio.sleep(0.002)
            return await super().execute(*args)
    client, _, _ = setup_app(driver=BlockingDriver())
    first = submit(client, {"type": "device", "device_id": "gas", "action": "get_state"})
    response = client.post("/api/v1/requests", json={"input": {"type": "routine", "name": "sleep"}})
    assert response.status_code == 409 and response.json()["error"]["code"] == "CONTROL_BUSY"
    release.set()
    assert wait_for(client, first)["status"] == "succeeded"


def test_stale_state_is_distinct_from_offline(setup_app):
    client, _, _ = setup_app()
    service = client.app.state.service
    async def age_report():
        async with service.lock:
            device = service.store.device("light")
            device["reported_at"] = iso(utcnow() - timedelta(seconds=40))
            service.store.save_device(device)
    client.portal.call(age_report)
    light = next(d for d in client.get("/api/v1/devices").json()["devices"] if d["device_id"] == "light")
    assert light["freshness"] == "stale" and light["online"] is True
    client.portal.call(service.disconnected)
    light = next(d for d in client.get("/api/v1/devices").json()["devices"] if d["device_id"] == "light")
    assert light["online"] is False and light["state"] == {"power": "on"}


def test_restart_preserves_history_and_does_not_replay(tmp_path):
    config = Settings(database_path=str(tmp_path / "persistent.db"))
    source = {"type": "routine", "name": "sleep"}
    headers = {"idempotency-key": "persist"}
    with TestClient(create_app(config, ai=FakeAI(), driver=SimulatedDriver())) as client:
        request_id = submit(client, source, headers)
        wait_for(client, request_id)
        # Simulate a crash checkpoint copied before graceful shutdown changes it.
        checkpoint = client.app.state.service.store.get(request_id)
    second_driver = SimulatedDriver()
    from app.storage import Store
    store = Store(config.database_path)
    store.save(checkpoint)
    store.close()
    with TestClient(create_app(config, ai=FakeAI(), driver=second_driver)) as client:
        result = wait_for(client, request_id)
        assert result["status"] == "failed" and result["error"]["code"] == "SERVER_RESTARTED"
        assert client.get("/api/v1/routines/latest").json()["request_id"] == request_id
        assert submit(client, source, headers) == request_id
        assert not second_driver.commands


def test_websocket_request_and_speech_events(setup_app):
    client, _, _ = setup_app()
    with client.websocket_connect("/api/v1/events") as socket:
        request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
        received = []
        while True:
            event = socket.receive_json()
            received.append(event)
            assert set(event) == {"event_id", "type", "occurred_at", "data"}
            if event["type"] == "speech.requested":
                assert event["data"]["request_id"] == request_id
                assert event["data"]["utterance_id"]
                break
        assert any(e["type"] == "request.updated" and e["data"]["status"] == "awaiting_confirmation" for e in received)


def test_websocket_alert_has_no_confirmation_target(setup_app):
    client, _, _ = setup_app()
    with client.websocket_connect("/api/v1/events") as socket:
        report = DeviceReport(device_id="gas_sensor", online=True,
                              state={"alarm": "detected"}, evidence="sensor")
        client.portal.call(client.app.state.service.report, report)
        assert socket.receive_json()["type"] == "device.updated"
        assert socket.receive_json()["type"] == "alert.raised"
        speech = socket.receive_json()
        assert speech["type"] == "speech.requested" and speech["data"]["request_id"] is None


def test_voice_inference_cannot_retarget_new_question(setup_app):
    release = threading.Event()
    started = threading.Event()

    class DelayedAI(FakeAI):
        async def interpret(self, request):
            started.set()
            while not release.is_set():
                await asyncio.sleep(0.002)
            return intent("confirm", [], "approve")

    client, _, driver = setup_app()
    client.app.state.service.ai = DelayedAI()
    original = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, original)
    reply = submit(client, {"type": "text", "text": "응"}, reply=original)
    assert started.wait(timeout=2)
    newer = submit(client, {"type": "device", "device_id": "door", "action": "lock"})
    wait_for(client, newer)
    release.set()
    result = wait_for(client, reply)
    assert result["status"] == "failed" and result["error"]["code"] == "REQUEST_NOT_PENDING"
    assert wait_for(client, original)["status"] == "cancelled"
    assert wait_for(client, newer)["status"] == "awaiting_confirmation"
    assert all(c[2] == "get_state" for c in driver.commands)


@pytest.mark.parametrize("kind,status", [(None, "needs_clarification"),
                                         ("out_of_scope", "rejected"), ("small_talk", "succeeded")])
def test_non_control_intents_never_execute(setup_app, kind, status):
    client, _, driver = setup_app(outputs={"입력": intent(kind, [], None)})
    request_id = submit(client, {"type": "text", "text": "입력"})
    assert wait_for(client, request_id)["status"] == status
    assert not driver.commands


def test_unconfigured_lan_access_is_denied(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "lan.db")))
    with TestClient(app, client=("192.168.1.10", 12345)) as client:
        assert client.get("/health").status_code == 200
        response = client.get("/api/v1/devices")
        assert response.status_code == 403 and response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_openapi_errors_match_runtime_envelope(setup_app):
    client, _, _ = setup_app()
    operation = client.get("/openapi.json").json()["paths"]["/api/v1/requests"]["post"]
    assert operation["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith("ErrorResponse")
    assert operation["responses"]["202"]["content"]["application/json"]["schema"]["$ref"].endswith("Accepted")
