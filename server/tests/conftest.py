import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.devices import SimulatedDriver
from app.main import create_app
from app.schemas import Intent


def intent(kind="device_control", targets=None, action="turn_off", confirm=False):
    return {"intent": kind, "needs_confirm": confirm,
            "targets": ["light"] if targets is None else targets, "action": action,
            "response": "이미 모두 껐어요."}  # Must never be forwarded as a verified result.


class FakeAI:
    def __init__(self, outputs=None):
        self.outputs = outputs or {}
        self.calls = []

    async def interpret(self, request):
        self.calls.append(request)
        return Intent.model_validate(self.outputs.get(request.text, intent()))

    async def close(self):
        pass


def submit(client, source, headers=None, reply=None):
    body = {"input": source}
    if reply:
        body["reply_to_request_id"] = reply
    response = client.post("/api/v1/requests", json=body, headers=headers or {})
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "accepted"
    return response.json()["request_id"]


def wait_for(client, request_id, statuses=None, headers=None):
    statuses = statuses or {"awaiting_confirmation", "succeeded", "failed", "partial_success",
                            "needs_clarification", "rejected", "cancelled", "expired"}
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/requests/{request_id}", headers=headers or {})
        assert response.status_code == 200, response.text
        result = response.json()
        if result["status"] in statuses:
            return result
        time.sleep(0.005)
    raise AssertionError(f"request {request_id} did not reach {statuses}: {result}")


@pytest.fixture
def setup_app(tmp_path):
    clients = []

    def make(*, outputs=None, driver=None, **settings):
        config = Settings(database_path=str(tmp_path / f"test-{len(clients)}.db"), **settings)
        ai = FakeAI(outputs)
        device_driver = driver or SimulatedDriver()
        app = create_app(config, ai=ai, driver=device_driver)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client, ai, device_driver

    yield make
    for client in reversed(clients):
        client.__exit__(None, None, None)
