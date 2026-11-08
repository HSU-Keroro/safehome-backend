from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DeviceID = Literal["light", "gas", "heater", "door"]
Routine = Literal["leave_home", "sleep"]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
ALLOW = {
    "light": {"turn_on", "turn_off", "get_state"},
    "gas": {"close", "get_state"},
    "heater": {"turn_off", "get_state"},
    "door": {"lock", "get_state"},
}
STATE_FIELDS = {"light": "power", "gas": "position", "heater": "power",
                "door": "lock", "gas_sensor": "alarm"}
STATE_VALUES = {"power": {"on", "off", "unknown"},
                "position": {"open", "closed", "unknown"},
                "lock": {"locked", "unlocked", "unknown"},
                "alarm": {"normal", "detected", "unknown"}}
GOALS = {"turn_on": "on", "turn_off": "off", "close": "closed", "lock": "locked"}
ROUTINE_ACTIONS = {"gas": "close", "heater": "turn_off", "light": "turn_off", "door": "lock"}
TERMINAL = {"succeeded", "partial_success", "needs_clarification", "rejected",
            "failed", "cancelled", "expired"}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TextInput(StrictModel):
    type: Literal["text"]
    text: NonEmpty


class RoutineInput(StrictModel):
    type: Literal["routine"]
    name: Routine


class DeviceInput(StrictModel):
    type: Literal["device"]
    device_id: DeviceID
    action: Literal["turn_on", "turn_off", "close", "lock", "get_state"]

    @model_validator(mode="after")
    def allowed_action(self):
        if self.action not in ALLOW[self.device_id]:
            raise ValueError("허용되지 않는 기기 동작")
        return self


class RequestInput(StrictModel):
    input: Annotated[TextInput | RoutineInput | DeviceInput, Field(discriminator="type")]
    reply_to_request_id: NonEmpty | None = None

    @model_validator(mode="after")
    def reply_only_text(self):
        if self.reply_to_request_id is not None and self.input.type != "text":
            raise ValueError("reply_to_request_id는 text에서만 허용")
        return self


class ConfirmationInput(StrictModel):
    decision: Literal["approve", "cancel"]


class Intent(StrictModel):
    intent: Literal["device_control", "device_status", "confirm", "leave_home", "sleep",
                    "routine_result", "out_of_scope", "small_talk"] | None
    needs_confirm: bool
    targets: list[DeviceID]
    action: str | None
    response: NonEmpty

    @model_validator(mode="after")
    def validate_combination(self):
        if len(set(self.targets)) != len(self.targets):
            raise ValueError("중복 대상")
        if self.intent == "device_control":
            valid = len(self.targets) == 1 and self.action in ALLOW[self.targets[0]] - {"get_state"}
        elif self.intent == "device_status":
            valid = len(self.targets) == 1 and self.action is None and not self.needs_confirm
        elif self.intent in {"leave_home", "sleep"}:
            valid = set(self.targets) == set(ROUTINE_ACTIONS) and self.action is None
        elif self.intent == "confirm":
            valid = not self.targets and self.action in {"approve", "cancel"} and not self.needs_confirm
        elif self.intent == "routine_result":
            valid = not self.targets and self.action in {None, "leave_home", "sleep"} and not self.needs_confirm
        else:
            valid = not self.targets and self.action is None and not self.needs_confirm
        if not valid:
            raise ValueError("intent/targets/action/needs_confirm 조합 오류")
        return self


class InterpretContext(StrictModel):
    last_system_message: NonEmpty | None
    pending_confirmation: bool


class InterpretInput(StrictModel):
    request_id: NonEmpty
    text: NonEmpty
    context: InterpretContext


class InterpretOutput(StrictModel):
    request_id: NonEmpty
    intent_json: Intent


class ErrorDetail(StrictModel):
    code: str
    message: str


class ErrorResponse(StrictModel):
    error: ErrorDetail


class DeviceResult(StrictModel):
    device_id: str
    status: Literal["applied", "observed", "already_satisfied", "failed", "timeout", "not_executed"]
    state: dict[str, str] | None
    evidence: Literal["sensor", "actuator_report", "simulated", "unknown"]
    error: ErrorDetail | None


class RequestResult(StrictModel):
    request_id: str
    status: Literal["accepted", "interpreting", "checking", "awaiting_confirmation", "executing",
                    "succeeded", "partial_success", "needs_clarification", "rejected", "failed",
                    "cancelled", "expired"]
    message: str
    confirmation_expires_at: str | None
    related_request_id: str | None
    results: list[DeviceResult]
    error: ErrorDetail | None


class Accepted(StrictModel):
    request_id: str
    status: Literal["accepted"] = "accepted"


class ConfirmationResult(StrictModel):
    request_id: str
    status: Literal["checking", "cancelled"]


class DeviceSnapshot(StrictModel):
    device_id: str
    online: bool
    freshness: Literal["fresh", "stale", "unknown"]
    state: dict[str, str]
    evidence: Literal["sensor", "actuator_report", "simulated", "unknown"]
    reported_at: str | None


class Devices(StrictModel):
    devices: list[DeviceSnapshot]


class RoutineResult(StrictModel):
    request_id: str
    routine: Routine
    status: Literal["succeeded", "partial_success", "failed", "cancelled", "expired"]
    message: str
    finished_at: str
    results: list[DeviceResult]
