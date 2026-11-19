"""Exact-text fixtures for integration development, NOT a natural-language model.

Run separately from the backend. The production endpoint belongs to safehome-ai.
"""

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.schemas import Intent, InterpretInput, InterpretOutput

app = FastAPI(title="SafeHome AI fixture server (no model)")


@app.exception_handler(RequestValidationError)
async def invalid_input(request, error):
    invalid_json = any(item["type"] == "json_invalid" for item in error.errors())
    return JSONResponse(status_code=400 if invalid_json else 422, content={"error": {
        "code": "INVALID_JSON" if invalid_json else "INVALID_INPUT",
        "message": "JSON 형식이 올바르지 않습니다." if invalid_json else "해석 요청 값이 올바르지 않습니다."}})


@app.post("/internal/v1/interpret", response_model=InterpretOutput)
async def interpret(body: InterpretInput):
    kind, targets, action, confirm = None, [], None, False
    fixtures = {
        "불 꺼 줘": ("device_control", ["light"], "turn_off", False),
        "불 켜 줘": ("device_control", ["light"], "turn_on", False),
        "조명 상태 알려 줘": ("device_status", ["light"], None, False),
        "나 외출할게": ("leave_home", ["gas", "heater", "light", "door"], None, True),
        "외출 점검해 줘": ("leave_home", ["gas", "heater", "light", "door"], None, False),
        "취침 점검해 줘": ("sleep", ["gas", "heater", "light", "door"], None, False),
        "외출 점검 결과 알려 줘": ("routine_result", [], "leave_home", False),
        "고마워": ("small_talk", [], None, False),
        "세탁기 켜 줘": ("out_of_scope", [], None, False),
    }
    # Exact examples only; this fixture does not perform speech recognition or LLM inference.
    for device, name in [('air_conditioner', '에어컨'), ('tv', 'TV'), ('air_purifier', '공기청정기')]:
        for verb, action in [('켜', 'turn_on'), ('꺼', 'turn_off')]:
            fixtures[f'{name} {verb} 줘'] = ('device_control', [device], action, False)
    for text, device, action in [
        ('커튼 열어 줘', 'curtain', 'open'), ('커튼 닫아 줘', 'curtain', 'close'),
        ('청소 시작해 줘', 'robot_vacuum', 'start'), ('청소기 잠깐 멈춰 줘', 'robot_vacuum', 'pause'),
        ('청소기 정지해 줘', 'robot_vacuum', 'stop'), ('청소기 꺼 줘', 'robot_vacuum', 'turn_off'),
        ('청소기 충전대로 보내 줘', 'robot_vacuum', 'return_to_base')]:
        fixtures[text] = ('device_control', [device], action, False)
    for text in ['가스 열어 줘', '전열기구 켜 줘', '도어락 열어 줘']:
        fixtures[text] = ('out_of_scope', [], None, False)
    if body.text in fixtures:
        kind, targets, action, confirm = fixtures[body.text]
    elif (body.context.pending_confirmation and body.context.last_system_message and
          body.text in {"응, 진행해", "취소"}):
        kind, action = "confirm", "approve" if body.text == "응, 진행해" else "cancel"
    return InterpretOutput(request_id=body.request_id, intent_json=Intent(
        intent=kind, needs_confirm=confirm, targets=targets, action=action,
        response="개발용 고정 입력의 해석 결과입니다."))
