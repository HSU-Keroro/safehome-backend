"""App voice routes: upload -> text (no execution), request result -> spoken WAV from verified results."""
from urllib.parse import unquote

from app.voice import pronunciation_text, spoken_text
from conftest import submit, wait_for


def result(device, status, **state):
    return {"device_id": device, "status": status, "state": state, "evidence": "simulated", "error": None}


def test_spoken_text_uses_verified_results_and_particles():
    assert spoken_text({"status": "succeeded", "message": "x", "results": [result("light", "applied", power="off")]}) == "조명을 껐어요."
    assert spoken_text({"status": "succeeded", "message": "x", "results": [result("door", "applied", lock="locked")]}) == "도어락을 잠갔어요."
    assert spoken_text({"status": "succeeded", "message": "x",
                        "results": [result("air_conditioner", "already_satisfied", power="off")]}) == "에어컨은 이미 꺼져 있어요."
    assert spoken_text({"status": "cancelled", "message": "x", "results": []}) == "취소했어요. 기기 상태는 그대로예요."
    asked = {"status": "awaiting_confirmation", "message": "조명 끄기 작업을 진행할까요?", "results": []}
    assert spoken_text(asked) == "조명 끄기 작업을 진행할까요?"
    door = {**result("door", "not_executed", lock="unlocked", door_open="open"),
            "error": {"code": "DOOR_OPEN", "message": "x"}}
    assert spoken_text({"status": "failed", "message": "x", "results": [door]}) == "현관문이 열려 있어요. 먼저 문을 닫아 주세요."


def test_tv_pronunciation_preserves_korean_particles_and_other_words():
    assert pronunciation_text("TV 끄기 작업을 진행할까요?") == "티비 끄기 작업을 진행할까요?"
    assert pronunciation_text("TV를 껐어요. TV는 꺼져 있어요.") == "티비를 껐어요. 티비는 꺼져 있어요."
    assert pronunciation_text("tv를 켰어요. HDTV") == "티비를 켰어요. HDTV"


def test_request_speech_normalizes_tv_without_changing_result(setup_app):
    client, ai, driver = setup_app(direct_control=True)
    fake = FakeVoice()
    client.app.state.voice.speak = fake.speak
    request_id = submit(client, {"type": "device", "device_id": "tv", "action": "turn_off"})
    wait_for(client, request_id)
    response = client.get(f"/api/v1/requests/{request_id}/speech")
    assert response.status_code == 200
    assert "티비" in fake.spoken[0][0] and "TV" not in fake.spoken[0][0]
    assert client.get(f"/api/v1/requests/{request_id}").json()["results"][0]["device_id"] == "tv"


class FakeVoice:
    def __init__(self):
        self.uploads, self.spoken = [], []

    async def transcribe(self, data, request_id):
        self.uploads.append(data)
        return "불 꺼 줘"

    async def speak(self, text, speed, request_id):
        self.spoken.append((text, speed))
        return b"RIFF-fake-wav"


def test_transcription_returns_text_only_and_never_executes(setup_app):
    client, ai, driver = setup_app()
    fake = FakeVoice()
    client.app.state.voice.transcribe = fake.transcribe
    r = client.post("/api/v1/voice/transcriptions", content=b"m4a-bytes", headers={"Content-Type": "audio/mp4"})
    assert r.status_code == 200 and r.json() == {"text": "불 꺼 줘"}
    assert fake.uploads == [b"m4a-bytes"] and not driver.commands and not ai.calls


def test_transcription_rejects_wrong_type_and_missing_voice_service(setup_app):
    client, ai, driver = setup_app()
    assert client.post("/api/v1/voice/transcriptions", content=b"x",
                       headers={"Content-Type": "text/plain"}).status_code == 415
    r = client.post("/api/v1/voice/transcriptions", content=b"x", headers={"Content-Type": "audio/mp4"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "VOICE_UNAVAILABLE"


def test_request_speech_reads_backend_result(setup_app):
    client, ai, driver = setup_app(direct_control=True)
    fake = FakeVoice()
    client.app.state.voice.speak = fake.speak
    request_id = submit(client, {"type": "device", "device_id": "light", "action": "turn_off"})
    wait_for(client, request_id)
    r = client.get(f"/api/v1/requests/{request_id}/speech?speed=0.8")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert unquote(r.headers["x-spoken-text"]) == "조명을 껐어요." and fake.spoken == [("조명을 껐어요.", 0.8)]
    assert client.get(f"/api/v1/requests/{request_id}/speech?speed=3").status_code == 422
    assert client.get("/api/v1/requests/missing/speech").status_code == 404


def test_silence_is_rejected_not_transcribed():
    import array
    from app.voice import is_silent
    header = b"\0" * 44
    assert is_silent(header + array.array("h", [0, 3, -5] * 1000).tobytes())
    assert not is_silent(header + array.array("h", [0, 4000, -3000] * 1000).tobytes())
