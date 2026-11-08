"""Development MQTT contract in contracts/mqtt.md; no automatic command retries."""

import asyncio
import json
import logging
from datetime import timedelta

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from .devices import DeviceReport, unsuccessful
from .schemas import DeviceResult, GOALS, STATE_FIELDS
from .storage import identifier, iso, utcnow

logger = logging.getLogger(__name__)


class MQTTDriver:
    def __init__(self, settings):
        self.settings = settings
        self.pending = {}
        self.connected = False
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=identifier("backend"))
        self.client.on_connect = self._connect
        self.client.on_disconnect = self._disconnect
        self.client.on_message = self._message
        self.tasks = set()

    def schedule(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def start(self, report, disconnect):
        self.loop = asyncio.get_running_loop()
        self.report, self.disconnect = report, disconnect
        self.client.connect_async(self.settings.mqtt_host, self.settings.mqtt_port, 30)
        self.client.loop_start()

    def _connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            return
        client.subscribe([(f"{self.settings.mqtt_prefix}/devices/+/state", 0),
                          (f"{self.settings.mqtt_prefix}/devices/+/result", 0)])
        self.loop.call_soon_threadsafe(setattr, self, "connected", True)

    def _disconnect(self, client, userdata, flags, reason_code, properties):
        self.loop.call_soon_threadsafe(self._disconnected)

    def _disconnected(self):
        self.connected = False
        for future, request_id, device_id, action in self.pending.values():
            if not future.done():
                future.set_result(unsuccessful(device_id, "DEVICE_DISCONNECTED",
                                              "기기 연결이 끊겨 실행 결과를 확인하지 못했어요."))
        self.schedule(self.disconnect())

    def _message(self, client, userdata, message):
        # Retained reports are historical; receiving them does not prove freshness.
        if not message.retain and len(message.payload) <= 16384:
            self.loop.call_soon_threadsafe(self.schedule,
                                           self._handle(message.topic, bytes(message.payload)))

    async def _handle(self, topic, payload):
        try:
            body = json.loads(payload)
            base = f"{self.settings.mqtt_prefix}/devices/"
            if not topic.startswith(base):
                return
            device_id, kind = topic[len(base):].split("/")
            if kind == "state":
                report = DeviceReport.model_validate(body)
                if report.device_id == device_id:
                    await self.report(report)
                return
            if kind != "result" or not isinstance(body, dict):
                return
            pending = self.pending.get(body.get("command_id"))
            if not pending:
                return
            future, request_id, expected_device, action = pending
            if (future.done() or body.get("request_id") != request_id or
                    body.get("device_id") != expected_device or device_id != expected_device or
                    body.get("action") != action):
                return
            raw_status = body.get("status")
            if raw_status not in {"observed", "applied", "rejected", "failed"}:
                return
            status = "failed" if raw_status in {"rejected", "failed"} else raw_status
            error = body.get("error")
            if status == "failed" and error is None:
                error = {"code": "DEVICE_REJECTED", "message": "기기가 요청을 처리하지 못했어요."}
            result = DeviceResult(device_id=device_id, status=status, state=body.get("state"),
                                  evidence=body.get("evidence"), error=error)
            if status in {"observed", "applied"}:
                if error is not None or result.evidence == "unknown":
                    return
                if status != ("observed" if action == "get_state" else "applied"):
                    return
                report = DeviceReport(device_id=device_id, online=True,
                                      state=result.state, evidence=result.evidence)
                if action != "get_state" and report.state[STATE_FIELDS[device_id]] != GOALS[action]:
                    future.set_result(unsuccessful(device_id, "DEVICE_STATE_MISMATCH",
                                                  "기기 보고가 요청한 목표 상태와 다릅니다."))
                    return
                await self.report(report)
            if not future.done():
                future.set_result(result.model_dump())
        except (ValueError, TypeError, KeyError, ValidationError):
            logger.warning("Ignored invalid MQTT device message")

    async def execute(self, request_id, device_id, action):
        if not self.connected:
            return unsuccessful(device_id)
        command_id = identifier("cmd")
        future = self.loop.create_future()
        self.pending[command_id] = (future, request_id, device_id, action)
        command = {"command_id": command_id, "request_id": request_id, "device_id": device_id,
                   "action": action, "issued_at": iso(),
                   "expires_at": iso(utcnow() + timedelta(seconds=self.settings.device_timeout))}
        try:
            info = self.client.publish(f"{self.settings.mqtt_prefix}/devices/{device_id}/command",
                                       json.dumps(command), qos=0, retain=False)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                return unsuccessful(device_id)
            return await asyncio.wait_for(future, self.settings.device_timeout)
        except TimeoutError:
            return unsuccessful(device_id, "DEVICE_TIMEOUT", "기기 응답이 없어요.", "timeout")
        finally:
            self.pending.pop(command_id, None)

    async def close(self):
        self.client.disconnect()
        await asyncio.to_thread(self.client.loop_stop)
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
