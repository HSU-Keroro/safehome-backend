"""App voice: phone recording -> internal STT text, and verified request result -> spoken WAV.

The app uploads the recording file itself (m4a/3gp/wav, body = file bytes). ffmpeg converts it to
16 kHz mono PCM16 WAV for the internal voice API (safehome-ai voice/api.py, loopback only).
Recognised text is only returned; the app then submits it through the ordinary request API, so
interpretation, confirmation and execution stay in one place.

Speech for a request is built only from the backend's verified result (status/results), never from
the model's own response text.
"""
import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path

import httpx
from fastapi import Depends, Request
from fastapi.responses import Response

from .errors import DomainError

logger = logging.getLogger("uvicorn.error")
MAX_UPLOAD = 10 * 1024 * 1024
MAX_SECONDS = 30
AUDIO_TYPES = {"audio/mp4", "audio/m4a", "audio/x-m4a", "audio/aac", "audio/3gpp", "audio/amr",
               "audio/wav", "audio/x-wav", "audio/wave", "audio/webm", "audio/mpeg", "audio/ogg",
               "application/octet-stream"}

# --- spoken text from a verified result -------------------------------------------------------
BUSY = {"accepted", "interpreting", "checking", "executing"}
GOOD = {"applied", "observed", "already_satisfied"}
FIELD = {"light": "power", "gas": "position", "heater": "power", "door": "lock", "air_conditioner": "power",
         "tv": "power", "air_purifier": "power", "curtain": "position", "robot_vacuum": "mode"}
SUBJ = {"light": "조명", "gas": "가스 밸브", "heater": "전열기구", "door": "도어락", "air_conditioner": "에어컨",
        "tv": "TV", "air_purifier": "공기청정기", "curtain": "커튼", "robot_vacuum": "로봇청소기"}
def _batchim(word):
    last = word[-1]
    return "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0


OBJ = {k: v + ("을" if _batchim(v) else "를") for k, v in SUBJ.items()}
TOPIC = {k: v + ("은" if _batchim(v) else "는") for k, v in SUBJ.items()}
DONE = {("power", "on"): "켰어요.", ("power", "off"): "껐어요.", ("position", "open"): "열었어요.",
        ("position", "closed"): "닫았어요.", ("lock", "locked"): "잠갔어요."}
VACUUM_DONE = {"cleaning": "로봇청소기 청소를 시작했어요.", "paused": "로봇청소기를 일시정지했어요.",
               "stopped": "로봇청소기를 현재 위치에 멈췄어요.", "off": "로봇청소기 전원을 껐어요.",
               "returning": "로봇청소기를 충전대로 보내고 있어요.", "docked": "로봇청소기가 충전대에 있어요."}
LABEL = {("power", "on"): "켜져 있어요.", ("power", "off"): "꺼져 있어요.", ("position", "open"): "열려 있어요.",
         ("position", "closed"): "닫혀 있어요.", ("lock", "locked"): "잠겨 있어요.",
         ("lock", "unlocked"): "잠금 해제 상태예요.", ("mode", "cleaning"): "청소 중이에요.",
         ("mode", "paused"): "잠시 멈춰 있어요.", ("mode", "stopped"): "현재 위치에 멈춰 있어요.",
         ("mode", "off"): "꺼져 있어요.", ("mode", "returning"): "충전대로 돌아가고 있어요.",
         ("mode", "docked"): "충전대에서 대기 중이에요."}


def _state(result):
    device, state = result["device_id"], result.get("state") or {}
    parts = []
    if device == "door" and state.get("door_open") == "open":
        parts.append("현관문이 열려 있어요.")
    parts.append(TOPIC[device] + " " + LABEL.get((FIELD[device], state.get(FIELD[device], "unknown")),
                                                 "상태를 확인하지 못했어요."))
    if device == "gas" and state.get("flame") == "on":
        parts.append("가스 불이 켜져 있어요.")
    return " ".join(parts)


def _done(result):
    device, state = result["device_id"], result.get("state") or {}
    value = state.get(FIELD[device])
    if device == "robot_vacuum":
        return VACUUM_DONE.get(value)
    tail = DONE.get((FIELD[device], value))
    return OBJ[device] + " " + tail if tail else None


def _problem(result):
    error = result.get("error") or {}
    if error.get("code") == "DOOR_OPEN":
        return "현관문이 열려 있어요. 먼저 문을 닫아 주세요."
    if error.get("code") == "PREVIOUS_DEVICE_FAILED":
        return None
    return SUBJ.get(result["device_id"], "기기") + " 상태를 확인하지 못했어요."


def _overview(by):
    parts = [_state(by["gas"]), _state(by["door"])]
    for value, ending in (("on", "켜져 있어요."), ("off", "꺼져 있어요.")):
        group = [SUBJ[d] for d in ("light", "heater", "air_conditioner", "tv", "air_purifier")
                 if (by[d].get("state") or {}).get("power") == value]
        if group:
            last = group[-1][-1]
            particle = "이" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "가"
            parts.append(", ".join(group) + particle + " " + ending)
    return " ".join(parts + [_state(by["curtain"]), _state(by["robot_vacuum"])])


def clean(message):
    for part in ("시뮬레이터에서 ", "기기 보고 기준으로 ", " 기기별 결과를 확인해 주세요.", "기기별 결과를 확인해 주세요."):
        message = message.replace(part, "")
    return message.strip()


def pronunciation_text(text):
    """Normalize device abbreviations only for synthesis; UI and commands stay intact."""
    return re.sub(r"(?<![A-Za-z])TV(?![A-Za-z])", "티비", text, flags=re.IGNORECASE)


def spoken_text(record):
    """Short Korean sentence for TTS, from the verified request result only."""
    status = record["status"]
    results = [r for r in record.get("results") or [] if r["device_id"] in FIELD]
    if status in BUSY:
        return "아직 처리하고 있어요. 잠시만 기다려 주세요."
    if record.get("message", "").startswith("최근 점검 기록"):
        return clean(record["message"])
    if status == "awaiting_confirmation":
        return record["message"]
    if status == "expired":
        return "확인 시간이 지나서 진행하지 않았어요. 필요하면 다시 말씀해 주세요."
    if status == "cancelled":
        return "취소했어요. 기기 상태는 그대로예요."
    if status in {"needs_clarification", "rejected"} or not results:
        return clean(record["message"])
    applied = [p for p in (_done(r) for r in results if r["status"] == "applied") if p]
    problems = [p for p in (_problem(r) for r in results if r["status"] not in GOOD) if p]
    if len(results) == 1 and not problems:
        r = results[0]
        if r["status"] == "applied":
            return applied[0] if applied else _state(r)
        text = _state(r)
        return text.replace(TOPIC[r["device_id"]] + " ", TOPIC[r["device_id"]] + " 이미 ", 1) \
            if r["status"] == "already_satisfied" else text
    if not applied and not problems and len(results) == 9 and all(r["status"] == "observed" for r in results):
        return _overview({r["device_id"]: r for r in results})
    if not applied and not problems:
        return "지금 바꿀 기기는 없어요."
    return " ".join(applied + problems)


# --- audio plumbing ---------------------------------------------------------------------------
async def to_wav(data, ffmpeg):
    """Any phone recording -> 16 kHz mono PCM16 WAV (temp files: mp4 needs a seekable input)."""
    with tempfile.TemporaryDirectory(prefix="safehome-voice-") as tmp:
        src, dst = Path(tmp) / "in", Path(tmp) / "out.wav"
        src.write_bytes(data)
        proc = await asyncio.create_subprocess_exec(
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(src),
            "-t", str(MAX_SECONDS), "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", "-f", "wav", str(dst),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        try:
            await asyncio.wait_for(proc.wait(), 20)
        except TimeoutError:
            proc.kill()
            raise DomainError(422, "AUDIO_INVALID", "녹음 파일을 처리하지 못했어요.") from None
        if proc.returncode != 0 or not dst.exists() or dst.stat().st_size <= 44:
            raise DomainError(422, "AUDIO_INVALID", "녹음 파일을 읽지 못했어요. 다시 녹음해 주세요.")
        wav = dst.read_bytes()
        if is_silent(wav):
            # STT invents words such as "그." from silence; never turn silence into a request.
            raise DomainError(422, "AUDIO_SILENT", "소리가 들리지 않았어요. 마이크 가까이에서 다시 말씀해 주세요.")
        return wav


SILENCE_PEAK = 300  # 16-bit peak ≈ -40 dBFS; normal speech is far louder


def is_silent(wav):
    """Peak of the PCM16 data chunk (ffmpeg headers can be longer than 44 bytes)."""
    import array, io, wave
    try:
        with wave.open(io.BytesIO(wav)) as w:
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        frames = wav[44:]
    samples = array.array("h", frames[: len(frames) // 2 * 2])
    return not samples or max(abs(min(samples)), max(samples)) < SILENCE_PEAK


class VoiceClient:
    def __init__(self, settings):
        self.url = settings.voice_url.rstrip("/") if settings.voice_url else None
        self.ffmpeg = settings.ffmpeg
        self.client = httpx.AsyncClient(timeout=30, trust_env=False, follow_redirects=False)

    def _need(self):
        if not self.url:
            raise DomainError(503, "VOICE_UNAVAILABLE", "음성 기능이 준비되지 않았어요.")

    async def transcribe(self, data, request_id):
        self._need()
        wav = await to_wav(data, self.ffmpeg)
        try:
            r = await self.client.post(self.url + "/internal/v1/stt", content=wav,
                                       headers={"Content-Type": "audio/wav", "X-Request-ID": request_id})
        except httpx.HTTPError:
            raise DomainError(503, "VOICE_UNAVAILABLE", "음성 인식을 할 수 없어요.") from None
        if r.status_code != 200:
            raise DomainError(503 if r.status_code >= 500 else 422, "STT_FAILED", "말씀을 알아듣지 못했어요. 다시 말씀해 주세요.")
        return (r.json().get("text") or "").strip()

    async def speak(self, text, speed, request_id):
        self._need()
        try:
            r = await self.client.post(self.url + "/internal/v1/tts",
                                       json={"request_id": request_id, "text": text[:500], "speed": speed})
        except httpx.HTTPError:
            raise DomainError(503, "VOICE_UNAVAILABLE", "음성 안내를 만들 수 없어요.") from None
        if r.status_code != 200:
            raise DomainError(503, "TTS_FAILED", "음성 안내를 만들 수 없어요.")
        return r.content

    async def close(self):
        await self.client.aclose()


def register(app, config, session, service):
    """Adds the two voice routes; called from create_app."""
    voice = VoiceClient(config)
    app.state.voice = voice

    @app.post("/api/v1/voice/transcriptions", tags=["voice"],
              openapi_extra={"requestBody": {"content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}},
                                             "required": True}})
    async def transcribe(request: Request, scope=Depends(session)):
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        # Phones label the same m4a differently (audio/mp4, audio/mp4a-latm, video/mp4 ...);
        # ffmpeg decides whether it is really audio.
        # React Native may send a Blob body without any type at all.
        if kind and kind not in AUDIO_TYPES and not kind.startswith(("audio/", "video/")):
            logger.warning("voice upload rejected: content-type=%r", kind)
            raise DomainError(415, "AUDIO_TYPE", "녹음 파일 형식을 확인해 주세요.")
        logger.info("voice upload: content-type=%r bytes=%s", kind, request.headers.get("content-length"))
        size = int(request.headers.get("content-length") or 0)
        if size > MAX_UPLOAD:
            raise DomainError(413, "AUDIO_TOO_LARGE", "녹음이 너무 길어요. 짧게 다시 말씀해 주세요.")
        data = await request.body()
        if not data or len(data) > MAX_UPLOAD:
            raise DomainError(413 if data else 422, "AUDIO_INVALID", "녹음 파일이 비어 있거나 너무 커요.")
        from .storage import identifier
        debug_dir = os.getenv("SAFEHOME_VOICE_DEBUG_DIR")  # 개발 진단용: 마지막 녹음만 덮어써서 보관
        if debug_dir:
            Path(debug_dir).mkdir(parents=True, exist_ok=True)
            (Path(debug_dir) / "last-upload.bin").write_bytes(data)
        text = await voice.transcribe(data, identifier("stt"))
        if debug_dir:
            (Path(debug_dir) / "last-text.txt").write_text(text, encoding="utf-8")
        return {"text": text}

    @app.get("/api/v1/requests/{request_id}/speech", tags=["voice"], response_class=Response,
             responses={200: {"content": {"audio/wav": {}}}})
    async def speech(request_id: str, speed: float = 1.0, scope=Depends(session), svc=Depends(service)):
        if not 0.5 <= speed <= 2.0:
            raise DomainError(422, "INVALID_INPUT", "음성 속도는 0.5~2.0 사이여야 해요.")
        record = await svc.result(request_id, scope)
        text = pronunciation_text(spoken_text(record))
        audio = await voice.speak(text, speed, request_id)
        from urllib.parse import quote
        return Response(audio, media_type="audio/wav",
                        headers={"Cache-Control": "no-store", "X-Spoken-Text": quote(text)})

    return voice
