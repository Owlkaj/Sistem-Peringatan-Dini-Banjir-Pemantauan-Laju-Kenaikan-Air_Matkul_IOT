import argparse
import json
import socket
import statistics
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import paho.mqtt.client as mqtt
import requests
import uvicorn

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "edge_gateway"))
sys.path.insert(0, str(ROOT_DIR / "backend_api"))

from buffer_store import LocalBufferStore  # noqa: E402


class MiniMQTTBroker:
    """Broker MQTT 3.1.1 lokal ringan untuk eksperimen latensi QoS 0 & QoS 1 secara deterministik."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(16)
        self.port = self._sock.getsockname()[1]
        self._running = True
        self.received_qos0 = 0
        self.received_qos1 = 0
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def _accept_loop(self) -> None:
        self._sock.settimeout(0.2)
        while self._running:
            try:
                conn, _ = self._sock.accept()
                threading.Thread(target=self._client_loop, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    @staticmethod
    def _read_exact(conn: socket.socket, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = conn.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("EOF")
            buf.extend(chunk)
        return bytes(buf)

    @staticmethod
    def _read_rem_len(conn: socket.socket) -> int:
        mult = 1
        val = 0
        while True:
            b = MiniMQTTBroker._read_exact(conn, 1)[0]
            val += (b & 0x7F) * mult
            if (b & 0x80) == 0:
                return val
            mult *= 128

    def _client_loop(self, conn: socket.socket) -> None:
        try:
            while self._running:
                hdr = self._read_exact(conn, 1)[0]
                rem_len = self._read_rem_len(conn)
                payload = self._read_exact(conn, rem_len) if rem_len > 0 else b""
                pkt_type = (hdr >> 4) & 0x0F

                if pkt_type == 1:  # CONNECT -> CONNACK
                    conn.sendall(b"\x20\x02\x00\x00")
                elif pkt_type == 3:  # PUBLISH
                    qos = (hdr >> 1) & 0x03
                    topic_len = struct.unpack(">H", payload[:2])[0]
                    idx = 2 + topic_len
                    if qos == 1:
                        pkt_id = payload[idx : idx + 2]
                        self.received_qos1 += 1
                        conn.sendall(b"\x40\x02" + pkt_id)  # PUBACK
                    else:
                        self.received_qos0 += 1
                elif pkt_type == 12:  # PINGREQ -> PINGRESP
                    conn.sendall(b"\xD0\x00")
                elif pkt_type == 14:  # DISCONNECT
                    break
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def stop(self) -> None:
        self._running = False
        try:
            self._sock.close()
        except OSError:
            pass


def compute_stats(latencies_ms: List[float], sent: int, received: int, duration_s: float) -> Dict[str, Any]:
    sorted_lat = sorted(latencies_ms)
    n = len(sorted_lat)
    p50 = sorted_lat[int(0.50 * (n - 1))] if n else 0.0
    p95 = sorted_lat[int(0.95 * (n - 1))] if n else 0.0
    loss_pct = ((sent - received) / sent * 100.0) if sent > 0 else 0.0
    return {
        "sent": sent,
        "received": received,
        "packet_loss_pct": round(loss_pct, 2),
        "min_ms": round(min(sorted_lat), 2) if n else 0.0,
        "mean_ms": round(statistics.mean(sorted_lat), 2) if n else 0.0,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(max(sorted_lat), 2) if n else 0.0,
        "throughput_msg_s": round(received / duration_s, 1) if duration_s > 0 else 0.0,
    }


def make_sample_payload(seq: int) -> Dict[str, Any]:
    tinggi = round(25.0 + (seq % 50) * 0.8, 1)
    status_code = 2 if tinggi >= 70.0 else (1 if tinggi >= 40.0 else 0)
    return {
        "device_id": "esp32-unib-kel05-node01",
        "location": "das-air-bengkulu-pos01",
        "seq": seq,
        "uptime_ms": seq * 1000,
        "jarak_cm": round(100.0 - tinggi, 1),
        "tinggi_air_cm": tinggi,
        "laju_cm_menit": 6.0,
        "info_laju": "NAIK",
        "suhu_c": 29.1,
        "kelembaban_pct": 79.0,
        "status_code": status_code,
        "status": ["AMAN", "WASPADA", "BAHAYA"][status_code],
        "protocol": "mqtt",
    }


def bench_mqtt(host: str, port: int, qos: int, count: int, broker_ref: MiniMQTTBroker) -> Dict[str, Any]:
    connected_evt = threading.Event()
    client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id=f"bench-qos{qos}")

    def on_connect(cli, userdata, flags, rc, props):
        if rc == 0:
            connected_evt.set()

    client.on_connect = on_connect
    client.connect(host, port, keepalive=30)
    client.loop_start()
    connected_evt.wait(timeout=3.0)

    latencies: List[float] = []
    topic = "unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry"
    t0_all = time.perf_counter()

    for i in range(1, count + 1):
        payload = json.dumps(make_sample_payload(i), separators=(",", ":"))
        t0 = time.perf_counter()
        info = client.publish(topic, payload, qos=qos)
        if qos == 1:
            info.wait_for_publish(timeout=3.0)
        latencies.append((time.perf_counter() - t0) * 1000.0)

    # Beri jeda singkat agar paket QoS 0 terakhir terbaca oleh socket broker
    time.sleep(0.05)
    duration_s = time.perf_counter() - t0_all
    client.loop_stop()
    client.disconnect()

    received = broker_ref.received_qos1 if qos == 1 else broker_ref.received_qos0
    return compute_stats(latencies, count, min(count, received), duration_s)


def bench_http_rest(base_url: str, count: int) -> Dict[str, Any]:
    session = requests.Session()
    headers = {"X-Device-API-Key": "dev-esp32-kel05-secret-key"}
    latencies: List[float] = []
    received = 0
    t0_all = time.perf_counter()

    for i in range(1, count + 1):
        payload = make_sample_payload(i)
        payload["protocol"] = "http"
        t0 = time.perf_counter()
        resp = session.post(f"{base_url}/api/v1/telemetry/ingest", json=payload, headers=headers, timeout=5.0)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if 200 <= resp.status_code < 300:
            received += 1

    duration_s = time.perf_counter() - t0_all
    session.close()
    return compute_stats(latencies, count, received, duration_s)


def bench_reconnect_and_buffer(base_url: str, broker_host: str, broker_port: int, offline_packets: int = 20) -> Dict[str, Any]:
    """Uji waktu reconnection MQTT & 100% pemulihan buffer SQLite Edge Gateway saat backend/broker kembali online."""
    with tempfile.TemporaryDirectory() as tmpdir:
        store = LocalBufferStore(Path(tmpdir) / "bench_buffer.db")

        # 1. Simulasi fase offline: enqueue paket ke SQLite
        t0_enq = time.perf_counter()
        for i in range(1, offline_packets + 1):
            store.enqueue(
                "unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry",
                make_sample_payload(1000 + i),
            )
        enqueue_ms = (time.perf_counter() - t0_enq) * 1000.0
        buffered_count = store.count()

        # 2. Ukur waktu MQTT reconnect
        reconn_evt = threading.Event()
        cli = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id="bench-reconn")
        cli.on_connect = lambda c, u, f, rc, p: reconn_evt.set() if rc == 0 else None
        t0_rec = time.perf_counter()
        cli.connect(broker_host, broker_port, keepalive=30)
        cli.loop_start()
        reconn_evt.wait(timeout=3.0)
        reconnect_ms = (time.perf_counter() - t0_rec) * 1000.0

        # 3. Flush buffer FIFO ke HTTP REST Backend
        t0_flush = time.perf_counter()
        session = requests.Session()
        headers = {"X-Device-API-Key": "dev-esp32-kel05-secret-key"}
        flushed = 0
        batch = store.peek_batch(limit=100)
        acked_ids = []
        for row_id, _topic, payload, _retries in batch:
            resp = session.post(f"{base_url}/api/v1/telemetry/ingest", json=payload, headers=headers, timeout=5.0)
            if 200 <= resp.status_code < 300:
                acked_ids.append(row_id)
                flushed += 1
        store.delete_ids(acked_ids)
        flush_ms = (time.perf_counter() - t0_flush) * 1000.0

        remaining = store.count()
        session.close()
        cli.loop_stop()
        cli.disconnect()
        store.close()

        return {
            "offline_packets_queued": buffered_count,
            "enqueue_total_ms": round(enqueue_ms, 2),
            "mqtt_reconnect_ms": round(reconnect_ms, 2),
            "buffer_flush_ms": round(flush_ms, 2),
            "recovered_packets": flushed,
            "remaining_in_buffer": remaining,
            "recovery_rate_pct": round((flushed / offline_packets) * 100.0, 2),
        }


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Kinerja Komunikasi IoT (MQTT QoS 0/1, HTTP REST, Buffer Recovery)")
    parser.add_argument("--local-test", action="store_true", help="Jalankan broker & API lokal sementara secara otomatis")
    parser.add_argument("--count", type=int, default=50, help="Jumlah paket uji per protokol")
    args = parser.parse_args()

    broker = MiniMQTTBroker()
    api_port = find_free_port()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        from app.main import create_app  # noqa: E402

        test_app = create_app(db_path=Path(tmpdir) / "bench_hydrology.db", mqtt_enabled=False, alert_cooldown_sec=0)
        config = uvicorn.Config(test_app, host="127.0.0.1", port=api_port, log_level="error")
        server = uvicorn.Server(config)
        api_thread = threading.Thread(target=server.run, daemon=True)
        api_thread.start()

        base_url = f"http://127.0.0.1:{api_port}"
        for _ in range(40):
            try:
                if requests.get(f"{base_url}/health", timeout=0.5).status_code == 200:
                    break
            except requests.RequestException:
                time.sleep(0.1)

        mqtt_qos0 = bench_mqtt("127.0.0.1", broker.port, qos=0, count=args.count, broker_ref=broker)
        mqtt_qos1 = bench_mqtt("127.0.0.1", broker.port, qos=1, count=args.count, broker_ref=broker)
        http_rest = bench_http_rest(base_url, count=args.count)
        reconn = bench_reconnect_and_buffer(base_url, "127.0.0.1", broker.port, offline_packets=20)

        server.should_exit = True
        api_thread.join(timeout=3.0)
        test_app.state.repo.close()
        broker.stop()

    results = {
        "sample_size_per_protocol": args.count,
        "mqtt_qos0": mqtt_qos0,
        "mqtt_qos1": mqtt_qos1,
        "http_rest": http_rest,
        "reconnect_and_buffer_recovery": reconn,
    }

    out_path = ROOT_DIR / "docs" / "benchmark_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print("=== HASIL BENCHMARK KOMUNIKASI IOT ===")
    print(json.dumps(results, indent=2))
    print(f"\nTersimpan ke: {out_path}")


if __name__ == "__main__":
    main()
