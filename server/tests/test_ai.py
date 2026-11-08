import httpx
import pytest
from pydantic import ValidationError

from app.ai import AIClient
from app.config import Settings
from app.errors import DomainError
from app.schemas import Intent, InterpretContext, InterpretInput
from conftest import intent


@pytest.mark.parametrize("output", [
    {**intent(), "needs_confirm": "false"}, {**intent(), "targets": ["gas_sensor"]},
    {**intent(), "action": "get_state"}, {**intent(), "extra": "injected"},
    {**intent(), "targets": ["light", "light"]}, {**intent(), "targets": ["gas"], "action": "open"},
    intent("confirm", ["light"], "approve"), intent("confirm", [], "approve", True),
    intent("device_status", ["door"], "lock"), intent("leave_home", ["light"], None),
    intent("small_talk", [], None, True),
])
def test_invalid_model_combinations(output):
    with pytest.raises(ValidationError):
        Intent.model_validate(output)


@pytest.mark.parametrize("output", [
    intent(), intent("device_status", ["light"], None), intent("confirm", [], "approve"),
    intent("confirm", [], "cancel"), intent("leave_home", ["gas", "heater", "light", "door"], None, True),
    intent("sleep", ["gas", "heater", "light", "door"], None), intent("routine_result", [], "leave_home"),
    intent("routine_result", [], None), intent("out_of_scope", [], None), intent("small_talk", [], None),
    intent(None, [], None),
])
def test_valid_model_combinations(output):
    assert Intent.model_validate(output).model_dump() == output


def input_request():
    return InterpretInput(request_id="opaque-id", text="불 꺼 줘",
                          context=InterpretContext(last_system_message=None, pending_confirmation=False))


async def test_ai_http_envelope_and_context():
    async def handler(request):
        import json
        body = json.loads(request.content)
        assert body == input_request().model_dump()
        return httpx.Response(200, json={"request_id": body["request_id"], "intent_json": intent()})
    ai = AIClient(Settings(ai_url="http://127.0.0.1:8001/internal/v1/interpret"))
    await ai.client.aclose()
    ai.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    assert (await ai.interpret(input_request())).intent == "device_control"
    await ai.close()


@pytest.mark.parametrize("status,payload,code", [
    (200, {"request_id": "other", "intent_json": intent()}, "MODEL_OUTPUT_INVALID"),
    (200, {"request_id": "opaque-id", "intent_json": {**intent(), "action": "unlock"}}, "MODEL_OUTPUT_INVALID"),
    (200, {"raw_output": "secret model text"}, "MODEL_OUTPUT_INVALID"),
    (502, {"error": "raw error"}, "MODEL_OUTPUT_INVALID"),
    (503, {}, "MODEL_UNAVAILABLE"), (504, {}, "MODEL_TIMEOUT"),
])
async def test_http_model_errors_are_sanitized(status, payload, code):
    ai = AIClient(Settings(ai_url="http://127.0.0.1:8001/internal/v1/interpret"))
    await ai.client.aclose()
    ai.client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status, json=payload)))
    with pytest.raises(DomainError) as error:
        await ai.interpret(input_request())
    assert error.value.code == code
    assert "raw" not in error.value.message
    await ai.close()


@pytest.mark.parametrize("exception,code", [(httpx.ReadTimeout("slow"), "MODEL_TIMEOUT"),
                                           (httpx.ConnectError("offline"), "MODEL_UNAVAILABLE")])
async def test_ai_transport_failures(exception, code):
    def handler(request):
        raise exception
    ai = AIClient(Settings(ai_url="http://127.0.0.1:8001/internal/v1/interpret"))
    await ai.client.aclose()
    ai.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(DomainError) as error:
        await ai.interpret(input_request())
    assert error.value.code == code
    await ai.close()
