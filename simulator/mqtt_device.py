"""MQTT-only model devices. No GPIO, relay, valve or lock hardware access."""

import argparse
import json
import threading
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from app.schemas import ALLOW, GOALS, STATE_FIELDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--prefix", default="safehome/v1")
    parser.add_argument("--fail-device", choices=list(ALLOW))
    parser.add_argument("--timeout-device", choices=list(ALLOW))
    args = parser.parse_args()
    prefix = args.prefix.rstrip("/")
    states = {"light": {"power": "on"}, "gas": {"position": "open"},
              "heater": {"power": "on"}, "door": {"lock": "unlocked"},
              "gas_sensor": {"alarm": "normal"}}
    # Keep processed command IDs for this process lifetime to avoid duplicate actions.
    processed = {}
    lock = threading.Lock()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def send_state(device_id, online=True):
        client.publish(f"{prefix}/devices/{device_id}/state", json.dumps({
            "device_id": device_id, "online": online, "state": dict(states[device_id]),
            "evidence": "simulated"}), qos=0, retain=False)

    def on_connect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(f"{prefix}/devices/+/command", qos=0)
            with lock:
                for device_id in states:
                    send_state(device_id)

    def on_message(client, userdata, message):
        if message.retain or len(message.payload) > 16384:
            return
        try:
            body = json.loads(message.payload)
            if set(body) != {"command_id", "request_id", "device_id", "action", "issued_at", "expires_at"}:
                return
            device_id, action = body["device_id"], body["action"]
            if (device_id not in ALLOW or action not in ALLOW[device_id] or
                    message.topic != f"{prefix}/devices/{device_id}/command" or
                    not isinstance(body["command_id"], str) or not isinstance(body["request_id"], str)):
                return
            expires = datetime.fromisoformat(body["expires_at"])
            if expires <= datetime.now(timezone.utc) or device_id == args.timeout_device:
                return
            with lock:
                cached = processed.get(body["command_id"])
                if cached is not None:
                    # A reused ID with different command content is never executed.
                    if cached[0] == body:
                        client.publish(f"{prefix}/devices/{device_id}/result", json.dumps(cached[1]))
                    return
                failed = device_id == args.fail_device
                if not failed and action != "get_state":
                    states[device_id] = {STATE_FIELDS[device_id]: GOALS[action]}
                result = {"command_id": body["command_id"], "request_id": body["request_id"],
                          "device_id": device_id, "action": action,
                          "status": "rejected" if failed else "observed" if action == "get_state" else "applied",
                          "state": dict(states[device_id]), "evidence": "simulated",
                          "error": {"code": "SIMULATED_REJECTION", "message": "시험용 기기 거절"} if failed else None}
                processed[body["command_id"]] = (body, result)
                send_state(device_id)
                client.publish(f"{prefix}/devices/{device_id}/result", json.dumps(result), qos=0, retain=False)
        except (ValueError, TypeError, KeyError):
            return

    client.on_connect, client.on_message = on_connect, on_message
    client.connect(args.host, args.port, 30)
    client.loop_start()
    try:
        while True:
            time.sleep(10)
            with lock:
                for device_id in states:
                    send_state(device_id)
    except KeyboardInterrupt:
        pass
    finally:
        with lock:
            for device_id in states:
                send_state(device_id, online=False)
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
