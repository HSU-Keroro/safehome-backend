import asyncio
from typing import Literal

from pydantic import model_validator

from .schemas import ALLOW, GOALS, INITIAL_STATES, STATE_FIELDS, STATE_VALUES, DeviceID, StrictModel
from .storage import iso


class DeviceReport(StrictModel):
    device_id: DeviceID | Literal["gas_sensor"]
    online: bool
    state: dict[str, str]
    evidence: Literal["sensor", "actuator_report", "simulated", "unknown"]

    @model_validator(mode="after")
    def state_matches_device(self):
        field = STATE_FIELDS[self.device_id]
        extra = {"flame": STATE_VALUES["power"]} if self.device_id == "gas" else (
            {"door_open": STATE_VALUES["position"]} if self.device_id == "door" else {})
        if (field not in self.state or set(self.state) - {field} - set(extra)
                or self.state[field] not in STATE_VALUES[field]
                or any(self.state[key] not in values for key, values in extra.items() if key in self.state)):
            raise ValueError("기기 상태 형식 오류")
        return self


def unsuccessful(device_id, code="DEVICE_OFFLINE", message="기기에 연결할 수 없어요.", status="failed"):
    return {"device_id": device_id, "status": status,
            "state": {STATE_FIELDS[device_id]: "unknown"}, "evidence": "unknown",
            "error": {"code": code, "message": message}}


class OfflineDriver:
    async def start(self, report, disconnect):
        self.report = report

    async def execute(self, request_id, device_id, action):
        return unsuccessful(device_id)

    async def close(self):
        pass


class SimulatedDriver(OfflineDriver):
    """Explicit opt-in, deterministic device substitute. Never drives GPIO."""

    def __init__(self):
        self.states = {device: dict(state) for device, state in INITIAL_STATES.items()}
        self.commands = []

    async def start(self, report, disconnect):
        await super().start(report, disconnect)
        for device_id, state in self.states.items():
            await self.report(DeviceReport(device_id=device_id, online=True, state=state,
                                           evidence="simulated"))

    async def execute(self, request_id, device_id, action):
        if action not in ALLOW.get(device_id, set()):
            return unsuccessful(device_id, "INVALID_INPUT", "허용되지 않는 기기 동작입니다.")
        self.commands.append((request_id, device_id, action))
        await asyncio.sleep(0)
        if action != "get_state":
            self.states[device_id] = {STATE_FIELDS[device_id]: GOALS[action]}
        state = dict(self.states[device_id])
        await self.report(DeviceReport(device_id=device_id, online=True, state=state,
                                       evidence="simulated"))
        return {"device_id": device_id, "status": "observed" if action == "get_state" else "applied",
                "state": state, "evidence": "simulated", "error": None}
