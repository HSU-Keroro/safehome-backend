"""Run two local HTTP servers and verify the real network flow, then stop both."""

import json
import socket
import sqlite3
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, closing
from pathlib import Path

import httpx
import uvicorn
from websockets.sync.client import connect


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root / "server"), str(root)]
    from app.config import Settings
    from app.main import create_app
    from simulator.ai_server import app as ai_app
    temp = root / ".tmp"
    temp.mkdir(exist_ok=True)
    ai_port, api_port = free_port(), free_port()
    while ai_port == api_port:
        api_port = free_port()
    servers = []
    threads = []
    with tempfile.TemporaryDirectory(dir=temp, prefix="smoke-") as work, ExitStack() as stack:
        config = Settings(database_path=str(Path(work) / "smoke.db"), device_mode="simulated",
                          ai_url=f"http://127.0.0.1:{ai_port}/internal/v1/interpret")
        try:
            for app, port in ((ai_app, ai_port), (create_app(config), api_port)):
                server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                                                       log_level="error"))
                thread = threading.Thread(target=server.run, daemon=True)
                servers.append(server)
                threads.append(thread)
                thread.start()
            http = stack.enter_context(httpx.Client(base_url=f"http://127.0.0.1:{api_port}",
                                                   timeout=5, trust_env=False))
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    api_ok = http.get("/health").status_code == 200
                    ai_ok = http.get(f"http://127.0.0.1:{ai_port}/openapi.json").status_code == 200
                    if api_ok and ai_ok:
                        break
                except httpx.HTTPError:
                    pass
                if any(not thread.is_alive() for thread in threads):
                    raise RuntimeError("A local server exited unexpectedly")
                time.sleep(0.05)
            else:
                raise RuntimeError("Local servers did not become ready")

            def submit(text, reply=None):
                body = {"input": {"type": "text", "text": text}}
                if reply:
                    body["reply_to_request_id"] = reply
                response = http.post("/api/v1/requests", json=body)
                assert response.status_code == 202, response.text
                return response.json()["request_id"]

            def poll(request_id, expected):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    result = http.get(f"/api/v1/requests/{request_id}").json()
                    if result["status"] == expected:
                        return result
                    time.sleep(0.01)
                raise AssertionError(f"Expected {expected}: {result}")

            events = []
            with connect(f"ws://127.0.0.1:{api_port}/api/v1/events", open_timeout=5) as websocket:
                request_id = submit("불 꺼 줘")
                waiting = poll(request_id, "awaiting_confirmation")
                assert waiting["results"][0]["state"] == {"power": "on"}
                while True:
                    event = json.loads(websocket.recv(timeout=5))
                    events.append(event["type"])
                    if event["type"] == "speech.requested" and event["data"]["request_id"] == request_id:
                        break
                reply_id = submit("응, 진행해", request_id)
                delivery = poll(reply_id, "succeeded")
                final = poll(request_id, "succeeded")
                assert delivery["related_request_id"] == request_id
                assert final["results"][0]["state"] == {"power": "off"}
                assert final["results"][0]["evidence"] == "simulated"
                assert http.post(f"/api/v1/requests/{request_id}/confirmation",
                                 json={"decision": "approve"}).status_code == 409
                routine_id = submit("외출 점검해 줘")
                poll(routine_id, "awaiting_confirmation")
                assert http.post(f"/api/v1/requests/{routine_id}/confirmation",
                                 json={"decision": "approve"}).status_code == 202
                poll(routine_id, "succeeded")
                latest = http.get("/api/v1/routines/latest?type=leave_home").json()
                assert latest["request_id"] == routine_id and latest["status"] == "succeeded"
                with closing(sqlite3.connect(config.database_path)) as database:
                    persisted = database.execute("SELECT status FROM requests WHERE id=?", (request_id,)).fetchone()
                    assert persisted == ("succeeded",)
            print(json.dumps({"status": "passed", "checks": ["real HTTP", "AI fixture HTTP envelope",
                "WebSocket question", "linked voice approval", "simulated device report", "duplicate approval 409",
                "routine result", "SQLite persistence"], "event_types": sorted(set(events))}, ensure_ascii=False))
        finally:
            for server in servers:
                server.should_exit = True
            for thread in threads:
                thread.join(timeout=10)
                if thread.is_alive():
                    raise RuntimeError("Local server did not stop")


if __name__ == "__main__":
    main()
