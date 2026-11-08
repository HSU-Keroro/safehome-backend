import asyncio
from typing import Literal

from pydantic import model_validator

from .schemas import GOALS, STATE_FIELDS, STATE_VALUES, StrictModel
from .storage import iso


class DeviceReport(StrictModel):
    device_id: Literal["light", "gas", "heater", "door", "gas_sensor"]
    online: bool
    state: dict[str, str]
    evidence: Literal["sensor", "actuator_report", "simulated", "unknown"]

    @model_validator(mode="after")
    def state_matches_device(self):
        field = STATE_FIELDS[self.device_id]
        if set(self.state) != {field} or self.state[field] not in STATE_VALUES[field]:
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
        self.states = {"light": {"power": "on"}, "gas": {"position": "open"},
                       "heater": {"power": "on"}, "door": {"lock": "unlocked"},
                       "gas_sensor": {"alarm": "normal"}}
        self.commands = []

    async def start(self, report, disconnect):
        await super().start(report, disconnect)
        for device_id, state in self.states.items():
            await self.report(DeviceReport(device_id=device_id, online=True, state=state,
                                           evidence="simulated"))

    async def execute(self, request_id, device_id, action):
        self.commands.append((request_id, device_id, action))
        await asyncio.sleep(0)
        if action != "get_state":
            self.states[device_id] = {STATE_FIELDS[device_id]: GOALS[action]}
        state = dict(self.states[device_id])
        await self.report(DeviceReport(device_id=device_id, online=True, state=state,
                                       evidence="simulated"))
        return {"device_id": device_id, "status": "observed" if action == "get_state" else "applied",
                "state": state, "evidence": "simulated", "error": None}
