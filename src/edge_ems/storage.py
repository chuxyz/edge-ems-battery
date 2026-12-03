"""SQLite outbox: persist first, publish later, update only after broker acknowledgement."""
import json
import sqlite3
import threading

class TelemetryStore:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    published INTEGER NOT NULL DEFAULT 0
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_pending ON telemetry(published, id)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def enqueue(self, payload):
        encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        with self.lock, self._connect() as db:
            cur = db.execute(
                "INSERT INTO telemetry(timestamp_utc, payload) VALUES (?, ?)",
                (payload["timestamp_utc"], encoded))
            return cur.lastrowid

    def oldest_pending(self, limit=100):
        with self.lock, self._connect() as db:
            rows = db.execute(
                "SELECT id, payload FROM telemetry WHERE published=0 ORDER BY id ASC LIMIT ?",
                (limit,)).fetchall()
        return [(row_id, json.loads(payload)) for row_id, payload in rows]

    def mark_published(self, row_id):
        with self.lock, self._connect() as db:
            db.execute("UPDATE telemetry SET published=1 WHERE id=?", (row_id,))

    def pending_count(self):
        with self.lock, self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM telemetry WHERE published=0").fetchone()[0]

    def total_count(self):
        with self.lock, self._connect() as db:
            return db.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]