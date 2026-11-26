import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend_api"))
sys.path.insert(0, str(ROOT_DIR / "edge_gateway"))

from app.main import create_app  # noqa: E402
from app.schemas import TelemetryIn  # noqa: E402
from buffer_store import LocalBufferStore  # noqa: E402


def _make_client(tmp_path: Path) -> TestClient:
    app = create_app(
        db_path=tmp_path / "test_hydrology.db",
        mqtt_enabled=False,
        alert_cooldown_sec=0,
    )
    return TestClient(app)


def _login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_openapi_31_and_health(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        spec = client.get("/openapi.json").json()
        assert spec["openapi"] == "3.1.0"
        assert "/api/v1/telemetry/ingest" in spec["paths"]
        assert "/api/v1/analytics/summary" in spec["paths"]
        assert "/api/v1/storage/retention/apply" in spec["paths"]

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"


def test_jwt_authentication_and_rbac(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        bad = client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"})
        assert bad.status_code == 401

        viewer_token = _login(client, "viewer", "viewer123")
        admin_token = _login(client, "admin", "admin123")

        me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {viewer_token}"})
        assert me_resp.status_code == 200
        assert me_resp.json()["role"] == "viewer"

        # Viewer tidak boleh menjalankan retention policy
        deny = client.post(
            "/api/v1/storage/retention/apply",
            headers={"Authorization": f"Bearer {viewer_token}"},
        )
        assert deny.status_code == 403

        # Admin diperbolehkan
        allow = client.post(
            "/api/v1/storage/retention/apply",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert allow.status_code == 200


def test_end_to_end_multisensor_ingest_alerts_analytics_and_ack(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        op_token = _login(client, "operator", "operator123")
        device_headers = {"X-Device-API-Key": "dev-esp32-kel05-secret-key"}

        # 1. Tolak ingest tanpa auth
        unauth = client.post(
            "/api/v1/telemetry/ingest",
            json={"jarak_cm": 80, "tinggi_air_cm": 20, "status_code": 0, "status": "AMAN"},
        )
        assert unauth.status_code == 401

        # 2. Ingest 3 paket progresif (AMAN -> WASPADA -> BAHAYA + NAIK CEPAT)
        samples = [
            {
                "seq": 1,
                "jarak_cm": 75.0,
                "tinggi_air_cm": 25.0,
                "laju_cm_menit": 5.0,
                "info_laju": "NAIK",
                "suhu_c": 28.5,
                "kelembaban_pct": 76.0,
                "status_code": 0,
                "status": "AMAN",
                "protocol": "mqtt",
            },
            {
                "seq": 2,
                "jarak_cm": 50.0,
                "tinggi_air_cm": 50.0,
                "laju_cm_menit": 10.0,
                "info_laju": "NAIK",
                "suhu_c": 29.0,
                "kelembaban_pct": 80.0,
                "status_code": 1,
                "status": "WASPADA",
                "protocol": "mqtt",
            },
            {
                "seq": 3,
                "jarak_cm": 20.0,
                "tinggi_air_cm": 80.0,
                "laju_cm_menit": 35.0,
                "info_laju": "NAIK CEPAT!",
                "suhu_c": 36.0,
                "kelembaban_pct": 85.0,
                "status_code": 2,
                "status": "BAHAYA",
                "protocol": "http",
            },
        ]
        for s in samples:
            r = client.post("/api/v1/telemetry/ingest", json=s, headers=device_headers)
            assert r.status_code == 201
            assert r.json()["suhu_c"] == s["suhu_c"]

        # 3. Verifikasi /latest dan /history
        latest = client.get("/api/v1/telemetry/latest").json()
        assert latest["status"] == "BAHAYA"
        assert latest["tinggi_air_cm"] == 80.0
        assert latest["kelembaban_pct"] == 85.0

        history = client.get("/api/v1/telemetry/history?limit=10").json()
        assert len(history) == 3

        # 4. Verifikasi Analitik & Agregasi
        analytics = client.get("/api/v1/analytics/summary?minutes=60&bucket_minutes=5").json()
        assert analytics["sample_count"] == 3
        assert analytics["min_tinggi_cm"] == 25.0
        assert analytics["max_tinggi_cm"] == 80.0
        assert analytics["peak_laju_cm_menit"] == 35.0
        assert len(analytics["buckets"]) >= 1

        # 5. Verifikasi Alert Engine (WASPADA, BAHAYA, ANOMALY, WEATHER) dan Ack Operator
        alerts = client.get("/api/v1/alerts").json()
        categories = {a["category"] for a in alerts}
        assert "LEVEL_WASPADA" in categories
        assert "LEVEL_BAHAYA" in categories
        assert "RATE_OF_RISE_ANOMALY" in categories
        assert "HIGH_AMBIENT_TEMP" in categories

        first_alert_id = alerts[0]["id"]
        ack_resp = client.post(
            f"/api/v1/alerts/{first_alert_id}/ack",
            headers={"Authorization": f"Bearer {op_token}"},
        )
        assert ack_resp.status_code == 200
        assert ack_resp.json()["acknowledged"] is True
        assert ack_resp.json()["acknowledged_by"] == "operator"

        # 6. Verifikasi remote device command
        cmd_resp = client.post(
            "/api/v1/devices/esp32-unib-kel05-node01/command",
            json={"cmd": "mute_buzzer", "value": True},
            headers={"Authorization": f"Bearer {op_token}"},
        )
        assert cmd_resp.status_code == 200
        assert cmd_resp.json()["cmd"] == "mute_buzzer"


def test_retention_policy_purges_old_raw_and_keeps_hourly_agg(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        admin_token = _login(client, "admin", "admin123")
        repo = client.app.state.repo

        old_ts = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
        fresh_ts = datetime.now(timezone.utc).isoformat()

        repo.insert_telemetry(
            TelemetryIn(
                seq=1,
                jarak_cm=70.0,
                tinggi_air_cm=30.0,
                laju_cm_menit=0.0,
                suhu_c=27.5,
                kelembaban_pct=75.0,
                status_code=0,
                status="AMAN",
                timestamp=old_ts,
            )
        )
        repo.insert_telemetry(
            TelemetryIn(
                seq=2,
                jarak_cm=55.0,
                tinggi_air_cm=45.0,
                laju_cm_menit=2.0,
                suhu_c=28.0,
                kelembaban_pct=77.0,
                status_code=1,
                status="WASPADA",
                timestamp=fresh_ts,
            )
        )

        apply_resp = client.post(
            "/api/v1/storage/retention/apply?raw_days=30&agg_days=365",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert apply_resp.status_code == 200
        body = apply_resp.json()
        assert body["purged_raw_rows"] == 1
        assert body["aggregated_buckets"] >= 2

        stats = client.get("/api/v1/storage/retention").json()
        assert stats["total_telemetry_rows"] == 1
        assert stats["total_hourly_buckets"] >= 2


def test_edge_gateway_sqlite_store_and_forward_recovery(tmp_path: Path) -> None:
    store = LocalBufferStore(tmp_path / "edge_test.db")
    try:
        for i in range(5):
            store.enqueue(
                "unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry",
                {"seq": i + 1, "tinggi_air_cm": 20.0 + i, "jarak_cm": 80.0 - i, "status_code": 0, "status": "AMAN"},
            )
        assert store.count() == 5

        with _make_client(tmp_path) as client:
            batch = store.peek_batch(limit=10)
            acked = []
            for row_id, _topic, payload, _retries in batch:
                resp = client.post(
                    "/api/v1/telemetry/ingest",
                    json=payload,
                    headers={"X-Device-API-Key": "dev-esp32-kel05-secret-key"},
                )
                assert resp.status_code == 201
                acked.append(row_id)
            store.delete_ids(acked)

        assert store.count() == 0
    finally:
        store.close()
