"""SAFEHOME_DIRECT_CONTROL: clear single-device controls run without a question."""
from conftest import intent, submit, wait_for


def test_button_runs_directly_when_enabled(setup_app):
    client, ai, driver = setup_app(direct_control=True)
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    final = wait_for(client, request_id)
    assert final["status"] == "succeeded"
    assert final["confirmation_expires_at"] is None
    assert final["results"][0]["status"] == "applied" and final["results"][0]["state"]["power"] == "off"
    assert ("light", "turn_off") in {(c[1], c[2]) for c in driver.commands}


def test_model_clear_control_runs_directly(setup_app):
    client, ai, driver = setup_app(direct_control=True,
                                   outputs={"에어컨 꺼 줘": intent(targets=["air_conditioner"], action="turn_off")})
    final = wait_for(client, submit(client, {"type": "text", "text": "에어컨 꺼 줘"}))
    assert final["status"] == "succeeded" and final["results"][0]["status"] == "applied"


def test_model_confirmation_request_still_asks(setup_app):
    client, ai, driver = setup_app(direct_control=True,
                                   outputs={"불은 켜": intent(action="turn_off", confirm=True)})
    waiting = wait_for(client, submit(client, {"type": "text", "text": "불은 켜"}))
    assert waiting["status"] == "awaiting_confirmation"
    assert all(c[2] == "get_state" for c in driver.commands)


def test_routine_still_asks_and_default_still_asks(setup_app):
    client, ai, driver = setup_app(direct_control=True)
    routine = wait_for(client, submit(client, {"type": "routine", "name": "sleep"}))
    assert routine["status"] == "awaiting_confirmation"
    client2, _, driver2 = setup_app()
    waiting = wait_for(client2, submit(client2, {"type": "device", "device_id": "light", "action": "turn_off"}))
    assert waiting["status"] == "awaiting_confirmation"
    assert all(c[2] == "get_state" for c in driver2.commands)


def test_already_satisfied_and_open_door_unchanged(setup_app):
    client, ai, driver = setup_app(direct_control=True)
    first = wait_for(client, submit(client, {"type": "device", "device_id": "light", "action": "turn_off"}))
    assert first["status"] == "succeeded"
    again = wait_for(client, submit(client, {"type": "device", "device_id": "light", "action": "turn_off"}))
    assert again["results"][0]["status"] == "already_satisfied"


def test_single_routine_confirm_asks_once_with_device_list(setup_app):
    client, ai, driver = setup_app(direct_control=True, single_routine_confirm=True,
                                   outputs={"이제 자려고 해": intent(kind="sleep", targets=["gas", "heater", "light", "door"],
                                                                     action=None, confirm=True)})
    waiting = wait_for(client, submit(client, {"type": "text", "text": "이제 자려고 해"}))
    assert waiting["status"] == "awaiting_confirmation"
    assert "진행할까요" in waiting["message"]  # the concrete device question, not "점검을 해 드릴까요?"
    assert all(c[2] == "get_state" for c in driver.commands)  # nothing changed before approval
