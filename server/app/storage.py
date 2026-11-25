import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .schemas import RequestResult, STATE_FIELDS


def utcnow():
    return datetime.now(timezone.utc)


def iso(value=None):
    return (value or utcnow()).isoformat().replace("+00:00", "Z")


def identifier(prefix):
    return f"{prefix}-{uuid4().hex}"


class Store:
    """All writes run on the single ASGI event loop, under Service.lock."""

    def __init__(self, path):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS requests (
                id TEXT PRIMARY KEY, scope TEXT NOT NULL, status TEXT NOT NULL,
                routine TEXT, finished_at TEXT, document TEXT NOT NULL,
                idempotency_key TEXT, fingerprint TEXT,
                UNIQUE(scope, idempotency_key)
            );
            CREATE INDEX IF NOT EXISTS latest_routines
                ON requests(scope, routine, finished_at);
            CREATE TABLE IF NOT EXISTS home_preferences (
                id INTEGER PRIMARY KEY CHECK(id=1), document TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY, document TEXT NOT NULL
            );
        """)
        for device, field in STATE_FIELDS.items():
            self.db.execute("INSERT OR IGNORE INTO devices VALUES (?, ?)", (device, json.dumps({
                "device_id": device, "state": {field: "unknown"}, "reported_at": None,
                "evidence": "unknown", "online": False,
            })))
        self.db.commit()

    def save(self, record):
        self.db.execute("""INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET status=excluded.status, routine=excluded.routine,
                finished_at=excluded.finished_at, document=excluded.document""", (
                    record["request_id"], record["scope"], record["status"], record.get("routine"),
                    record.get("finished_at"), json.dumps(record, ensure_ascii=False),
                    record.get("idempotency_key"), record.get("fingerprint")))
        self.db.commit()

    def get(self, request_id, scope=None):
        row = self.db.execute("SELECT scope, document FROM requests WHERE id=?", (request_id,)).fetchone()
        if row is None or (scope is not None and scope != row["scope"]):
            return None
        return json.loads(row["document"])

    def all_active(self):
        rows = self.db.execute("SELECT document FROM requests WHERE finished_at IS NULL").fetchall()
        return [json.loads(row[0]) for row in rows]

    def by_key(self, scope, key):
        row = self.db.execute("SELECT document FROM requests WHERE scope=? AND idempotency_key=?",
                              (scope, key)).fetchone()
        return json.loads(row[0]) if row else None

    def latest(self, scope, routine=None):
        sql = "SELECT document FROM requests WHERE scope=? AND routine IS NOT NULL AND finished_at IS NOT NULL"
        args = [scope]
        if routine:
            sql += " AND routine=?"
            args.append(routine)
        row = self.db.execute(sql + " ORDER BY finished_at DESC, rowid DESC LIMIT 1", args).fetchone()
        return json.loads(row[0]) if row else None

    def devices(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT document FROM devices ORDER BY rowid")]

    def device(self, device_id):
        row = self.db.execute("SELECT document FROM devices WHERE id=?", (device_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_device(self, device):
        self.db.execute("UPDATE devices SET document=? WHERE id=?",
                        (json.dumps(device), device["device_id"]))
        self.db.commit()

    def home_preferences(self):
        from .preferences import HomePreferences
        row = self.db.execute("SELECT document FROM home_preferences WHERE id=1").fetchone()
        return HomePreferences.model_validate(json.loads(row[0]) if row else {}).model_dump()

    def save_home_preferences(self, document):
        self.db.execute("INSERT INTO home_preferences VALUES (1, ?) "
                        "ON CONFLICT(id) DO UPDATE SET document=excluded.document",
                        (json.dumps(document, ensure_ascii=False),))
        self.db.commit()

    def close(self):
        self.db.close()


def public_result(record):
    return RequestResult.model_validate({field: record[field] for field in RequestResult.model_fields}).model_dump()
