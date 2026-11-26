import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple


class LocalBufferStore:
    """Penyimpanan buffer lokal berbasis SQLite untuk mekanisme store-and-forward saat offline."""

    def __init__(self, db_path: str | Path = "edge_gateway/edge_buffer.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS buffered_telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                topic TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                retries INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_buffer_created ON buffered_telemetry(created_at)"
        )
        self._conn.commit()

    def enqueue(self, topic: str, payload: Dict[str, Any]) -> int:
        """Simpan paket telemetri ke SQLite agar tidak hilang saat jaringan terputus."""
        raw = json.dumps(payload, separators=(",", ":"))
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO buffered_telemetry (created_at, topic, payload_json, retries) VALUES (?, ?, ?, 0)",
                (time.time(), topic, raw),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def peek_batch(self, limit: int = 50) -> List[Tuple[int, str, Dict[str, Any], int]]:
        """Ambil batch terlama (FIFO) untuk dikirim ulang ke server."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, topic, payload_json, retries FROM buffered_telemetry ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        result: List[Tuple[int, str, Dict[str, Any], int]] = []
        for row_id, topic, payload_json, retries in rows:
            result.append((row_id, topic, json.loads(payload_json), retries))
        return result

    def delete_ids(self, ids: List[int]) -> int:
        """Hapus baris yang telah berhasil dikirim ke upstream."""
        if not ids:
            return 0
        placeholders = ",".join("?" for _ in ids)
        with self._lock:
            cur = self._conn.execute(
                f"DELETE FROM buffered_telemetry WHERE id IN ({placeholders})", ids
            )
            self._conn.commit()
            return cur.rowcount

    def increment_retries(self, ids: List[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._lock:
            self._conn.execute(
                f"UPDATE buffered_telemetry SET retries = retries + 1 WHERE id IN ({placeholders})",
                ids,
            )
            self._conn.commit()

    def count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM buffered_telemetry").fetchone()
        return int(row[0]) if row else 0

    def purge_older_than(self, max_age_seconds: int = 86400) -> int:
        cutoff = time.time() - max_age_seconds
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM buffered_telemetry WHERE created_at < ?", (cutoff,)
            )
            self._conn.commit()
            return cur.rowcount

    def close(self) -> None:
        with self._lock:
            self._conn.close()
