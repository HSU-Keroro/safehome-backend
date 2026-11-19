"""Development policy defaults; production values must be agreed by the team."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


@dataclass(frozen=True)
class Settings:
    database_path: str = "data/safehome.db"
    device_mode: str = "offline"
    ai_url: str | None = None
    api_token: str | None = None
    confirmation_seconds: float = 30
    # Clear single-device controls (device button, model needs_confirm=false) run without a question.
    direct_control: bool = False
    # Routine declarations ('이제 자려고 해') ask only once (the device-change question).
    single_routine_confirm: bool = False
    freshness_seconds: float = 30
    online_seconds: float = 60
    device_timeout: float = 5
    model_timeout: float = 15
    bridge_url: str = "http://127.0.0.1:8766"
    bridge_token_file: str | None = None
    bridge_poll_seconds: float = 1
    # Internal STT/TTS API (safehome-ai voice/api.py), loopback only; ffmpeg converts phone recordings.
    voice_url: str | None = None
    ffmpeg: str = "ffmpeg"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    mqtt_prefix: str = "safehome/v1"

    def __post_init__(self):
        if self.device_mode not in {"offline", "simulated", "mqtt", "virtual_home"}:
            raise ValueError("SAFEHOME_DEVICE_MODE: offline, simulated, mqtt, virtual_home 중 선택")
        for value in (self.confirmation_seconds, self.freshness_seconds,
                      self.online_seconds, self.device_timeout, self.model_timeout, self.bridge_poll_seconds):
            if not 0 < value < float("inf"):
                raise ValueError("시간 설정은 유한한 양수여야 합니다.")
        if self.online_seconds < self.freshness_seconds:
            raise ValueError("online_seconds는 freshness_seconds 이상이어야 합니다.")
        bridge = urlparse(self.bridge_url)
        if (bridge.scheme != "http" or bridge.hostname not in {"127.0.0.1", "localhost", "::1"}
                or bridge.username or bridge.password or bridge.query or bridge.fragment or bridge.path not in {"", "/"}):
            raise ValueError("가정 시뮬레이터는 loopback HTTP 주소만 허용합니다.")
        if self.device_mode == "virtual_home" and not self.bridge_token_file:
            raise ValueError("가정 시뮬레이터 인증 파일이 필요합니다.")
        if self.voice_url:
            voice = urlparse(self.voice_url)
            if voice.scheme != "http" or voice.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("음성 API URL은 loopback HTTP 주소여야 합니다.")
        if self.ai_url:
            url = urlparse(self.ai_url)
            if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("AI URL은 보드 내부 loopback HTTP 주소여야 합니다.")
            if url.username or url.password or url.query or url.fragment:
                raise ValueError("AI URL에 인증 정보·query·fragment를 넣을 수 없습니다.")

    @classmethod
    def from_env(cls):
        return cls(
            database_path=os.getenv("SAFEHOME_DB_PATH", str(Path("data") / "safehome.db")),
            device_mode=os.getenv("SAFEHOME_DEVICE_MODE", "offline"),
            ai_url=os.getenv("SAFEHOME_AI_URL") or None,
            api_token=os.getenv("SAFEHOME_API_TOKEN") or None,
            confirmation_seconds=float(os.getenv("SAFEHOME_CONFIRMATION_SECONDS", "30")),
            direct_control=os.getenv("SAFEHOME_DIRECT_CONTROL", "0") in {"1", "true", "yes"},
            single_routine_confirm=os.getenv("SAFEHOME_SINGLE_ROUTINE_CONFIRM", "0") in {"1", "true", "yes"},
            freshness_seconds=float(os.getenv("SAFEHOME_FRESHNESS_SECONDS", "30")),
            online_seconds=float(os.getenv("SAFEHOME_ONLINE_SECONDS", "60")),
            device_timeout=float(os.getenv("SAFEHOME_DEVICE_TIMEOUT", "5")),
            model_timeout=float(os.getenv("SAFEHOME_MODEL_TIMEOUT", "15")),
            bridge_url=os.getenv("SAFEHOME_BRIDGE_URL", "http://127.0.0.1:8766"),
            bridge_token_file=os.getenv("SAFEHOME_BRIDGE_TOKEN_FILE") or None,
            bridge_poll_seconds=float(os.getenv("SAFEHOME_BRIDGE_POLL_SECONDS", "1")),
            voice_url=os.getenv("SAFEHOME_VOICE_URL") or None,
            ffmpeg=os.getenv("SAFEHOME_FFMPEG", "ffmpeg"),
            mqtt_host=os.getenv("MQTT_HOST", "127.0.0.1"),
            mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
            mqtt_prefix=os.getenv("SAFEHOME_MQTT_PREFIX", "safehome/v1").rstrip("/"),
        )
