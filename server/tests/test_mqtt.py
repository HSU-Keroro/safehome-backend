import asyncio
import json

import pytest

from app.config import Settings
from app.mqtt import MQTTDriver


def acknowledgement(**changes):
    return {"command_id": "cmd-a", "request_id": "req-a", "device_id": "light", "action": "turn_off",
            "status": "applied", "state": {"power": "off"}, "evidence": "actuator_report", "error": None, **changes}


async def prepared_driver():
    driver = MQTTDriver(Settings())
    driver.loop = asyncio.get_running_loop()
    reports = []
    async def report(body):
        reports.append(body)
    driver.report = report
    future = driver.loop.create_future()
    driver.pending["cmd-a"] = (future, "req-a", "light", "turn_off")
    return driver, future, reports


async def test_mqtt_result_is_correlated_and_duplicates_ignored():
    driver, future, reports = await prepared_driver()
    payload = json.dumps(acknowledgement()).encode()
    await driver._handle("safehome/v1/devices/light/result", payload)
    assert future.result()["status"] == "applied"
    assert len(reports) == 1
    await driver._handle("safehome/v1/devices/light/result", payload)
    assert len(reports) == 1


@pytest.mark.parametrize("changes", [
    {"command_id": "old"}, {"request_id": "other"}, {"device_id": "gas"},
    {"action": "turn_on"}, {"evidence": "unknown"}, {"status": "observed"},
    {"state": {"position": "closed"}},
])
async def test_mqtt_wrong_or_unverifiable_report_cannot_complete_command(changes):
    driver, future, reports = await prepared_driver()
    await driver._handle("safehome/v1/devices/light/result", json.dumps(acknowledgement(**changes)).encode())
    assert not future.done() and not reports


async def test_mqtt_wrong_goal_is_failure():
    driver, future, reports = await prepared_driver()
    await driver._handle("safehome/v1/devices/light/result", json.dumps(acknowledgement(state={"power": "on"})).encode())
    assert future.result()["status"] == "failed" and not reports


async def test_mqtt_rejection_preserves_reason():
    driver, future, _ = await prepared_driver()
    error = {"code": "INTERLOCK", "message": "시험 기기 잠금"}
    await driver._handle("safehome/v1/devices/light/result", json.dumps(acknowledgement(status="rejected", error=error)).encode())
    assert future.result()["status"] == "failed" and future.result()["error"] == error


async def test_mqtt_retained_report_does_not_refresh_state():
    driver, future, reports = await prepared_driver()
    class Message:
        retain = True
        topic = "safehome/v1/devices/light/result"
        payload = json.dumps(acknowledgement()).encode()
    driver._message(None, None, Message())
    await asyncio.sleep(0)
    assert not future.done() and not reports
