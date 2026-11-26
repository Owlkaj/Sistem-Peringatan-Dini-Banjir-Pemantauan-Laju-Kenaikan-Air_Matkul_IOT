import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import settings
from .schemas import (
    AggregatedBucket,
    AlertOut,
    AnalyticsSummary,
    RetentionApplyOut,
    RetentionPolicyOut,
    TelemetryIn,
    TelemetryOut,
)

try:
    from influxdb_client import InfluxDBClient, Point
    from influxdb_client.client.write_api import SYNCHRONOUS
except ImportError:  # pragma: no cover
    InfluxDBClient = None  # type: ignore
    Point = None  # type: ignore
    SYNCHRONOUS = None  # type: ignore


class TimeSeriesRepository:
    """Repositori data deret waktu dengan InfluxDB v2 + penyimpanan lokal SQLite sebagai persistence & fallback."""

    def __init__(self, sqlite_path: Optional[Path] = None) -> None:
        self.sqlite_path = Path(sqlite_path or settings.sqlite_db_path)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.sqlite_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._init_schema()

        self._influx_client = None
        self._influx_write = None
        self.influxdb_connected = False
        self._init_influxdb()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    location TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    uptime_ms INTEGER NOT NULL,
                    jarak_cm REAL NOT NULL,
                    tinggi_air_cm REAL NOT NULL,
                    laju_cm_menit REAL NOT NULL,
                    info_laju TEXT NOT NULL,
                    suhu_c REAL,
                    kelembaban_pct REAL,
                    status_code INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    buzzer_muted INTEGER NOT NULL DEFAULT 0,
                    protocol TEXT NOT NULL,
                    received_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_telemetry_dev_time ON telemetry(device_id, received_at DESC)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS telemetry_hourly_agg (
                    bucket_hour TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    avg_tinggi_cm REAL NOT NULL,
                    max_tinggi_cm REAL NOT NULL,
                    min_tinggi_cm REAL NOT NULL,
                    avg_laju_cm_menit REAL NOT NULL,
                    avg_suhu_c REAL,
                    avg_kelembaban_pct REAL,
                    sample_count INTEGER NOT NULL,
                    PRIMARY KEY (bucket_hour, device_id)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL,
                    message TEXT NOT NULL,
                    tinggi_air_cm REAL NOT NULL,
                    laju_cm_menit REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    acknowledged INTEGER NOT NULL DEFAULT 0,
                    acknowledged_by TEXT,
                    acknowledged_at TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC)"
            )
            self._conn.commit()

    def _init_influxdb(self) -> None:
        if not (settings.influxdb_url and settings.influxdb_token and InfluxDBClient is not None):
            return
        try:
            client = InfluxDBClient(
                url=settings.influxdb_url,
                token=settings.influxdb_token,
                org=settings.influxdb_org,
                timeout=2000,
            )
            if client.ping():
                self._influx_client = client
                self._influx_write = client.write_api(write_options=SYNCHRONOUS)
                self.influxdb_connected = True
        except Exception:
            self.influxdb_connected = False

    def _write_influx_point(self, item: TelemetryOut) -> None:
        if not (self._influx_write and Point is not None):
            return
        try:
            pt = (
                Point("hydrology_telemetry")
                .tag("device_id", item.device_id)
                .tag("location", item.location)
                .tag("status", item.status)
                .tag("protocol", item.protocol)
                .field("jarak_cm", float(item.jarak_cm))
                .field("tinggi_air_cm", float(item.tinggi_air_cm))
                .field("laju_cm_menit", float(item.laju_cm_menit))
                .field("status_code", int(item.status_code))
                .field("seq", int(item.seq))
            )
            if item.suhu_c is not None:
                pt = pt.field("suhu_c", float(item.suhu_c))
            if item.kelembaban_pct is not None:
                pt = pt.field("kelembaban_pct", float(item.kelembaban_pct))
            self._influx_write.write(bucket=settings.influxdb_bucket, org=settings.influxdb_org, record=pt)
        except Exception:
            pass

    @staticmethod
    def _row_to_telemetry(row: sqlite3.Row) -> TelemetryOut:
        return TelemetryOut(
            id=int(row["id"]),
            device_id=row["device_id"],
            location=row["location"],
            seq=int(row["seq"]),
            uptime_ms=int(row["uptime_ms"]),
            jarak_cm=float(row["jarak_cm"]),
            tinggi_air_cm=float(row["tinggi_air_cm"]),
            laju_cm_menit=float(row["laju_cm_menit"]),
            info_laju=row["info_laju"],
            suhu_c=float(row["suhu_c"]) if row["suhu_c"] is not None else None,
            kelembaban_pct=float(row["kelembaban_pct"]) if row["kelembaban_pct"] is not None else None,
            status_code=int(row["status_code"]),
            status=row["status"],
            buzzer_muted=bool(row["buzzer_muted"]),
            protocol=row["protocol"],
            timestamp=row["received_at"],
            received_at=row["received_at"],
        )

    @staticmethod
    def _row_to_alert(row: sqlite3.Row) -> AlertOut:
        return AlertOut(
            id=int(row["id"]),
            device_id=row["device_id"],
            severity=row["severity"],
            category=row["category"],
            message=row["message"],
            tinggi_air_cm=float(row["tinggi_air_cm"]),
            laju_cm_menit=float(row["laju_cm_menit"]),
            created_at=row["created_at"],
            acknowledged=bool(row["acknowledged"]),
            acknowledged_by=row["acknowledged_by"],
            acknowledged_at=row["acknowledged_at"],
        )

    def insert_telemetry(self, item: TelemetryIn) -> TelemetryOut:
        ts = item.timestamp or datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO telemetry (
                    device_id, location, seq, uptime_ms, jarak_cm, tinggi_air_cm,
                    laju_cm_menit, info_laju, suhu_c, kelembaban_pct,
                    status_code, status, buzzer_muted, protocol, received_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.device_id,
                    item.location,
                    item.seq,
                    item.uptime_ms,
                    item.jarak_cm,
                    item.tinggi_air_cm,
                    item.laju_cm_menit,
                    item.info_laju,
                    item.suhu_c,
                    item.kelembaban_pct,
                    item.status_code,
                    item.status,
                    int(item.buzzer_muted),
                    item.protocol,
                    ts,
                ),
            )
            self._conn.commit()
            row_id = int(cur.lastrowid)
            row = self._conn.execute("SELECT * FROM telemetry WHERE id = ?", (row_id,)).fetchone()

        out = self._row_to_telemetry(row)
        self._write_influx_point(out)
        return out

    def get_latest(self, device_id: Optional[str] = None) -> Optional[TelemetryOut]:
        with self._lock:
            if device_id:
                row = self._conn.execute(
                    "SELECT * FROM telemetry WHERE device_id = ? ORDER BY id DESC LIMIT 1",
                    (device_id,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM telemetry ORDER BY id DESC LIMIT 1"
                ).fetchone()
        return self._row_to_telemetry(row) if row else None

    def get_history(
        self, device_id: Optional[str] = None, limit: int = 100, minutes: int = 60
    ) -> List[TelemetryOut]:
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        with self._lock:
            if device_id:
                rows = self._conn.execute(
                    """
                    SELECT * FROM telemetry
                    WHERE device_id = ? AND received_at >= ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (device_id, cutoff, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT * FROM telemetry
                    WHERE received_at >= ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (cutoff, limit),
                ).fetchall()
        # Kembalikan urut kronologis (lama -> baru) agar mudah di-plot
        return [self._row_to_telemetry(r) for r in reversed(rows)]

    def get_analytics(
        self, device_id: str = "esp32-unib-kel05-node01", minutes: int = 60, bucket_minutes: int = 5
    ) -> AnalyticsSummary:
        rows = self.get_history(device_id=device_id, limit=5000, minutes=minutes)
        if not rows:
            return AnalyticsSummary(
                device_id=device_id,
                window_minutes=minutes,
                sample_count=0,
                current_tinggi_cm=0.0,
                min_tinggi_cm=0.0,
                max_tinggi_cm=0.0,
                avg_tinggi_cm=0.0,
                peak_laju_cm_menit=0.0,
                avg_suhu_c=None,
                avg_kelembaban_pct=None,
                eta_waspada_menit=None,
                eta_bahaya_menit=None,
                buckets=[],
            )

        heights = [r.tinggi_air_cm for r in rows]
        rates = [r.laju_cm_menit for r in rows]
        temps = [r.suhu_c for r in rows if r.suhu_c is not None]
        hums = [r.kelembaban_pct for r in rows if r.kelembaban_pct is not None]

        latest = rows[-1]
        eta_waspada = None
        eta_bahaya = None
        if latest.laju_cm_menit > 0.5:
            if latest.tinggi_air_cm < 40.0:
                eta_waspada = round((40.0 - latest.tinggi_air_cm) / latest.laju_cm_menit, 1)
            if latest.tinggi_air_cm < 70.0:
                eta_bahaya = round((70.0 - latest.tinggi_air_cm) / latest.laju_cm_menit, 1)

        # Agregasi time-bucket
        bucket_map: Dict[str, List[TelemetryOut]] = {}
        step_sec = max(60, bucket_minutes * 60)
        for r in rows:
            dt = datetime.fromisoformat(r.received_at.replace("Z", "+00:00"))
            epoch_bucket = int(dt.timestamp() // step_sec) * step_sec
            b_iso = datetime.fromtimestamp(epoch_bucket, tz=timezone.utc).isoformat()
            bucket_map.setdefault(b_iso, []).append(r)

        buckets: List[AggregatedBucket] = []
        for b_iso in sorted(bucket_map.keys()):
            items = bucket_map[b_iso]
            b_h = [x.tinggi_air_cm for x in items]
            b_l = [x.laju_cm_menit for x in items]
            b_t = [x.suhu_c for x in items if x.suhu_c is not None]
            b_rh = [x.kelembaban_pct for x in items if x.kelembaban_pct is not None]
            buckets.append(
                AggregatedBucket(
                    bucket_start=b_iso,
                    avg_tinggi_cm=round(sum(b_h) / len(b_h), 2),
                    max_tinggi_cm=round(max(b_h), 2),
                    min_tinggi_cm=round(min(b_h), 2),
                    avg_laju_cm_menit=round(sum(b_l) / len(b_l), 2),
                    avg_suhu_c=round(sum(b_t) / len(b_t), 2) if b_t else None,
                    avg_kelembaban_pct=round(sum(b_rh) / len(b_rh), 2) if b_rh else None,
                    sample_count=len(items),
                )
            )

        return AnalyticsSummary(
            device_id=device_id,
            window_minutes=minutes,
            sample_count=len(rows),
            current_tinggi_cm=round(latest.tinggi_air_cm, 2),
            min_tinggi_cm=round(min(heights), 2),
            max_tinggi_cm=round(max(heights), 2),
            avg_tinggi_cm=round(sum(heights) / len(heights), 2),
            peak_laju_cm_menit=round(max(rates), 2),
            avg_suhu_c=round(sum(temps) / len(temps), 2) if temps else None,
            avg_kelembaban_pct=round(sum(hums) / len(hums), 2) if hums else None,
            eta_waspada_menit=eta_waspada,
            eta_bahaya_menit=eta_bahaya,
            buckets=buckets,
        )

    def insert_alert(
        self, device_id: str, severity: str, category: str, message: str, tinggi: float, laju: float
    ) -> AlertOut:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO alerts (device_id, severity, category, message, tinggi_air_cm, laju_cm_menit, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (device_id, severity, category, message, tinggi, laju, now_iso),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM alerts WHERE id = ?", (int(cur.lastrowid),)).fetchone()
        return self._row_to_alert(row)

    def list_alerts(self, limit: int = 50, unacknowledged_only: bool = False) -> List[AlertOut]:
        with self._lock:
            if unacknowledged_only:
                rows = self._conn.execute(
                    "SELECT * FROM alerts WHERE acknowledged = 0 ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [self._row_to_alert(r) for r in rows]

    def acknowledge_alert(self, alert_id: int, username: str) -> Optional[AlertOut]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                UPDATE alerts
                SET acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
                WHERE id = ?
                """,
                (username, now_iso, alert_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            row = self._conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        return self._row_to_alert(row) if row else None

    def apply_retention_and_aggregation(
        self, raw_days: Optional[int] = None, agg_days: Optional[int] = None
    ) -> RetentionApplyOut:
        raw_keep = raw_days if raw_days is not None else settings.raw_retention_days
        agg_keep = agg_days if agg_days is not None else settings.hourly_retention_days
        raw_cutoff = (datetime.now(timezone.utc) - timedelta(days=raw_keep)).isoformat()
        agg_cutoff = (datetime.now(timezone.utc) - timedelta(days=agg_keep)).isoformat()

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO telemetry_hourly_agg (
                    bucket_hour, device_id, avg_tinggi_cm, max_tinggi_cm, min_tinggi_cm,
                    avg_laju_cm_menit, avg_suhu_c, avg_kelembaban_pct, sample_count
                )
                SELECT
                    substr(received_at, 1, 13) || ':00:00+00:00' AS bucket_hour,
                    device_id,
                    ROUND(AVG(tinggi_air_cm), 2),
                    ROUND(MAX(tinggi_air_cm), 2),
                    ROUND(MIN(tinggi_air_cm), 2),
                    ROUND(AVG(laju_cm_menit), 2),
                    ROUND(AVG(suhu_c), 2),
                    ROUND(AVG(kelembaban_pct), 2),
                    COUNT(*)
                FROM telemetry
                GROUP BY bucket_hour, device_id
                ON CONFLICT(bucket_hour, device_id) DO UPDATE SET
                    avg_tinggi_cm = excluded.avg_tinggi_cm,
                    max_tinggi_cm = excluded.max_tinggi_cm,
                    min_tinggi_cm = excluded.min_tinggi_cm,
                    avg_laju_cm_menit = excluded.avg_laju_cm_menit,
                    avg_suhu_c = excluded.avg_suhu_c,
                    avg_kelembaban_pct = excluded.avg_kelembaban_pct,
                    sample_count = excluded.sample_count
                """
            )
            agg_count = self._conn.execute("SELECT COUNT(*) FROM telemetry_hourly_agg").fetchone()[0]
            purged_raw = self._conn.execute(
                "DELETE FROM telemetry WHERE received_at < ?", (raw_cutoff,)
            ).rowcount
            purged_agg = self._conn.execute(
                "DELETE FROM telemetry_hourly_agg WHERE bucket_hour < ?", (agg_cutoff,)
            ).rowcount
            self._conn.commit()

        return RetentionApplyOut(
            aggregated_buckets=int(agg_count),
            purged_raw_rows=int(purged_raw),
            purged_agg_rows=int(purged_agg),
            applied_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_retention_stats(self) -> RetentionPolicyOut:
        with self._lock:
            raw_count = self._conn.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]
            agg_count = self._conn.execute("SELECT COUNT(*) FROM telemetry_hourly_agg").fetchone()[0]
            alert_count = self._conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]

        backend = "InfluxDB v2 + SQLite Fallback" if self.influxdb_connected else "SQLite Time-Series Store"
        return RetentionPolicyOut(
            raw_retention_days=settings.raw_retention_days,
            hourly_aggregate_retention_days=settings.hourly_retention_days,
            storage_backend=backend,
            influxdb_connected=self.influxdb_connected,
            total_telemetry_rows=int(raw_count),
            total_hourly_buckets=int(agg_count),
            total_alerts=int(alert_count),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()
        if self._influx_client is not None:
            try:
                self._influx_client.close()
            except Exception:
                pass
