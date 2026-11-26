import argparse
import json
import os
import re
import ssl
import socket
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional

import paho.mqtt.client as mqtt
import requests

from buffer_store import LocalBufferStore

WOKWI_HOST = os.getenv("WOKWI_HOST", "127.0.0.1")
WOKWI_PORT = int(os.getenv("WOKWI_PORT", "4000"))
SERIAL_PORT = os.getenv("SERIAL_PORT", "")
SERIAL_BAUD = int(os.getenv("SERIAL_BAUD", "115200"))

HTTP_HOST = os.getenv("GATEWAY_HTTP_HOST", "127.0.0.1")
HTTP_PORT = int(os.getenv("GATEWAY_HTTP_PORT", "8080"))

MQTT_ENABLED = os.getenv("MQTT_ENABLED", "false").lower() == "true"
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASS = os.getenv("MQTT_PASS", "")
MQTT_USE_TLS = os.getenv("MQTT_USE_TLS", "false").lower() == "true"
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT", "")
MQTT_CLIENT_CERT = os.getenv("MQTT_CLIENT_CERT", "")
MQTT_CLIENT_KEY = os.getenv("MQTT_CLIENT_KEY", "")

BACKEND_API_URL = os.getenv(
    "BACKEND_API_URL", "http://127.0.0.1:8000/api/v1/telemetry/ingest"
)
BACKEND_FORWARD_ENABLED = os.getenv("BACKEND_FORWARD_ENABLED", "true").lower() == "true"
DEVICE_API_KEY = os.getenv("DEVICE_API_KEY", "dev-esp32-kel05-secret-key")

BASE_DIR = Path(__file__).resolve().parent.parent
DASHBOARD_FILE = BASE_DIR / "dashboard" / "index.html"
BUFFER_DB_PATH = Path(__file__).resolve().parent / "edge_buffer.db"

# Regex fallback untuk format teks Serial lama
LEGACY_PATTERN = re.compile(
    r"Jarak:\s*([0-9.]+)\s*cm\s*\|\s*Tinggi Air:\s*([0-9.]+)\s*cm\s*\|\s*"
    r"Laju:\s*([-0-9.]+)\s*cm/mnt\s*\(([^)]+)\)\s*\|\s*Status:\s*(AMAN|WASPADA|BAHAYA)"
)

state_lock = threading.Lock()
buffer_store = LocalBufferStore(BUFFER_DB_PATH)
http_session = requests.Session()

mqtt_client: Optional[mqtt.Client] = None
mqtt_connected = False

telemetry_state: Dict[str, Any] = {
    "wokwi_connected": False,
    "mqtt_connected": False,
    "http_ok": False,
    "buffer_pending": 0,
    "seq": 0,
    "device_id": "esp32-unib-kel05-node01",
    "location": "das-air-bengkulu-pos01",
    "jarak": 80.0,
    "tinggi": 20.0,
    "laju": 0.0,
    "info_laju": "STABIL",
    "suhu_c": 28.5,
    "kelembaban_pct": 78.0,
    "status": 0,
    "status_text": "AMAN",
    "protocol": "serial",
    "r_tinggi": [20.0, 20.0, 20.0, 20.0, 20.0],
    "terisi": 0,
    "raw_line": "",
    "timestamp": "--:--:--",
    "logs": [],
}


def strip_telnet_iac(data: bytes) -> bytes:
    """Bersihkan byte kontrol RFC2217 / Telnet IAC (0xFF) jika ada."""
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        b = data[i]
        if b == 0xFF:
            if i + 1 < n and data[i + 1] == 0xFF:
                out.append(0xFF)
                i += 2
            elif i + 1 < n and data[i + 1] == 0xFA:
                i += 2
                while i < n - 1 and not (data[i] == 0xFF and data[i + 1] == 0xF0):
                    i += 1
                i += 2
            else:
                i += 3
        else:
            out.append(b)
            i += 1
    return bytes(out)


def setup_mqtt_client() -> None:
    global mqtt_client, mqtt_connected
    if not MQTT_ENABLED:
        return

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="edge-gateway-kel05",
    )

    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)

    if MQTT_USE_TLS and MQTT_CA_CERT:
        client.tls_set(
            ca_certs=MQTT_CA_CERT,
            certfile=MQTT_CLIENT_CERT or None,
            keyfile=MQTT_CLIENT_KEY or None,
            tls_version=ssl.PROTOCOL_TLS_CLIENT,
        )

    lwt_payload = json.dumps({"gateway_id": "edge-gateway-kel05", "online": False})
    client.will_set("unib/iot/kel05/banjir/gateway/status", lwt_payload, qos=1, retain=True)

    def on_connect(cli, userdata, flags, reason_code, properties):
        global mqtt_connected
        mqtt_connected = (reason_code == 0)
        with state_lock:
            telemetry_state["mqtt_connected"] = mqtt_connected
        if mqtt_connected:
            cli.publish(
                "unib/iot/kel05/banjir/gateway/status",
                json.dumps({"gateway_id": "edge-gateway-kel05", "online": True}),
                qos=1,
                retain=True,
            )
            print(f"[GATEWAY] Terhubung ke MQTT Broker {MQTT_HOST}:{MQTT_PORT}")

    def on_disconnect(cli, userdata, disconnect_flags, reason_code, properties):
        global mqtt_connected
        mqtt_connected = False
        with state_lock:
            telemetry_state["mqtt_connected"] = False

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(min_delay=1, max_delay=15)

    try:
        client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
        client.loop_start()
        mqtt_client = client
    except OSError as exc:
        print(f"[GATEWAY] Gagal inisialisasi MQTT: {exc}")


def forward_to_upstream(topic: str, payload: Dict[str, Any]) -> bool:
    """Kirim payload ke MQTT (jika aktif) dan/atau HTTP REST Backend. Return True jika minimal satu berhasil."""
    mqtt_ok = False
    http_ok = False

    if MQTT_ENABLED and mqtt_client is not None and mqtt_connected:
        try:
            raw = json.dumps(payload, separators=(",", ":"))
            info = mqtt_client.publish(topic, raw, qos=1)
            mqtt_ok = (info.rc == mqtt.MQTT_ERR_SUCCESS)
            if mqtt_ok and payload.get("status_code", 0) >= 1:
                alert_topic = topic.replace("/telemetry", "/alert")
                mqtt_client.publish(alert_topic, raw, qos=1)
        except Exception:
            mqtt_ok = False

    if BACKEND_FORWARD_ENABLED and BACKEND_API_URL:
        try:
            resp = http_session.post(
                BACKEND_API_URL,
                json=payload,
                headers={"X-Device-API-Key": DEVICE_API_KEY},
                timeout=1.5,
            )
            http_ok = 200 <= resp.status_code < 300
        except requests.RequestException:
            http_ok = False

    with state_lock:
        telemetry_state["http_ok"] = http_ok

    # Jika MQTT maupun HTTP keduanya mati/gagal, simpan ke buffer SQLite
    if (MQTT_ENABLED and not mqtt_ok) and (BACKEND_FORWARD_ENABLED and not http_ok):
        return False
    if (not MQTT_ENABLED) and BACKEND_FORWARD_ENABLED and not http_ok:
        return False
    return True


def flush_buffer_worker() -> None:
    """Worker latar belakang untuk mengirim ulang data di SQLite buffer (store-and-forward)."""
    while True:
        time.sleep(3.0)
        pending = buffer_store.count()
        with state_lock:
            telemetry_state["buffer_pending"] = pending
        if pending == 0:
            continue

        batch = buffer_store.peek_batch(limit=25)
        if not batch:
            continue

        acked_ids = []
        failed_ids = []
        for row_id, topic, payload, _retries in batch:
            if forward_to_upstream(topic, payload):
                acked_ids.append(row_id)
            else:
                failed_ids.append(row_id)
                break  # Stop batch saat upstream masih offline agar urutan FIFO terjaga

        if acked_ids:
            buffer_store.delete_ids(acked_ids)
        if failed_ids:
            buffer_store.increment_retries(failed_ids)

        with state_lock:
            telemetry_state["buffer_pending"] = buffer_store.count()


def parse_serial_line(line: str) -> None:
    """Parse satu baris JSON multi-sensor atau format teks lama dari Serial Monitor."""
    line = line.strip()
    if not line:
        return

    now_str = datetime.now().strftime("%H:%M:%S")
    parsed_payload: Optional[Dict[str, Any]] = None

    if line.startswith("{") and line.endswith("}"):
        try:
            obj = json.loads(line)
            if "tinggi_air_cm" in obj and "jarak_cm" in obj:
                parsed_payload = {
                    "device_id": obj.get("device_id", "esp32-unib-kel05-node01"),
                    "location": obj.get("location", "das-air-bengkulu-pos01"),
                    "seq": int(obj.get("seq", 0)),
                    "uptime_ms": int(obj.get("uptime_ms", 0)),
                    "jarak_cm": float(obj["jarak_cm"]),
                    "tinggi_air_cm": float(obj["tinggi_air_cm"]),
                    "laju_cm_menit": float(obj.get("laju_cm_menit", 0.0)),
                    "info_laju": str(obj.get("info_laju", "STABIL")),
                    "suhu_c": float(obj["suhu_c"]) if obj.get("suhu_c") is not None else None,
                    "kelembaban_pct": float(obj["kelembaban_pct"]) if obj.get("kelembaban_pct") is not None else None,
                    "status_code": int(obj.get("status_code", 0)),
                    "status": str(obj.get("status", "AMAN")),
                    "protocol": str(obj.get("protocol", "serial")),
                }
        except (ValueError, TypeError):
            parsed_payload = None
    else:
        match = LEGACY_PATTERN.search(line)
        if match:
            jarak = float(match.group(1))
            tinggi = float(match.group(2))
            laju = float(match.group(3))
            info_laju = match.group(4).strip()
            status_str = match.group(5).strip()
            status_map = {"AMAN": 0, "WASPADA": 1, "BAHAYA": 2}
            parsed_payload = {
                "device_id": "esp32-unib-kel05-node01",
                "location": "das-air-bengkulu-pos01",
                "seq": telemetry_state["seq"] + 1,
                "uptime_ms": 0,
                "jarak_cm": jarak,
                "tinggi_air_cm": tinggi,
                "laju_cm_menit": laju,
                "info_laju": info_laju,
                "suhu_c": telemetry_state.get("suhu_c", 28.5),
                "kelembaban_pct": telemetry_state.get("kelembaban_pct", 78.0),
                "status_code": status_map.get(status_str, 0),
                "status": status_str,
                "protocol": "serial",
            }

    if parsed_payload is not None:
        with state_lock:
            r_tinggi = telemetry_state["r_tinggi"][1:] + [parsed_payload["tinggi_air_cm"]]
            terisi = min(5, telemetry_state["terisi"] + 1)
            seq = telemetry_state["seq"] + 1
            telemetry_state.update(
                {
                    "seq": seq,
                    "device_id": parsed_payload["device_id"],
                    "location": parsed_payload["location"],
                    "jarak": parsed_payload["jarak_cm"],
                    "tinggi": parsed_payload["tinggi_air_cm"],
                    "laju": parsed_payload["laju_cm_menit"],
                    "info_laju": parsed_payload["info_laju"],
                    "suhu_c": parsed_payload["suhu_c"],
                    "kelembaban_pct": parsed_payload["kelembaban_pct"],
                    "status": parsed_payload["status_code"],
                    "status_text": parsed_payload["status"],
                    "protocol": parsed_payload["protocol"],
                    "r_tinggi": r_tinggi,
                    "terisi": terisi,
                    "raw_line": line,
                    "timestamp": now_str,
                }
            )

        topic = f"unib/iot/kel05/banjir/{parsed_payload['device_id']}/telemetry"
        if not forward_to_upstream(topic, parsed_payload):
            buffer_store.enqueue(topic, parsed_payload)
            with state_lock:
                telemetry_state["buffer_pending"] = buffer_store.count()

    with state_lock:
        telemetry_state["logs"].append({"time": now_str, "line": line})
        if len(telemetry_state["logs"]) > 60:
            telemetry_state["logs"] = telemetry_state["logs"][-60:]


def physical_serial_worker() -> None:
    """Baca langsung dari port COM / USB serial fisik jika SERIAL_PORT diset."""
    import serial  # type: ignore

    while True:
        try:
            with serial.Serial(SERIAL_PORT, SERIAL_BAUD, timeout=1) as ser:
                with state_lock:
                    telemetry_state["wokwi_connected"] = True
                print(f"[GATEWAY] Membaca port serial fisik {SERIAL_PORT} ({SERIAL_BAUD} baud)")
                while True:
                    raw = ser.readline()
                    if raw:
                        parse_serial_line(raw.decode("utf-8", errors="ignore"))
        except Exception as exc:
            with state_lock:
                telemetry_state["wokwi_connected"] = False
            print(f"[GATEWAY] Menunggu port serial {SERIAL_PORT}: {exc}")
            time.sleep(2.0)


def wokwi_serial_worker() -> None:
    """Loop koneksi otomatis ke TCP RFC2217 Wokwi (127.0.0.1:4000)."""
    while True:
        try:
            with socket.create_connection((WOKWI_HOST, WOKWI_PORT), timeout=3.0) as sock:
                sock.settimeout(2.0)
                with state_lock:
                    telemetry_state["wokwi_connected"] = True
                print(f"[GATEWAY] Terhubung ke Wokwi Simulator di {WOKWI_HOST}:{WOKWI_PORT}")

                buffer = ""
                while True:
                    try:
                        chunk = sock.recv(1024)
                        if not chunk:
                            break
                        clean_bytes = strip_telnet_iac(chunk)
                        text = clean_bytes.decode("utf-8", errors="ignore")
                        buffer += text
                        while "\n" in buffer:
                            line, buffer = buffer.split("\n", 1)
                            parse_serial_line(line)
                    except socket.timeout:
                        continue
        except (ConnectionRefusedError, TimeoutError, OSError):
            pass
        finally:
            with state_lock:
                if telemetry_state["wokwi_connected"]:
                    print("[GATEWAY] Koneksi Wokwi terputus. Menunggu simulasi aktif...")
                telemetry_state["wokwi_connected"] = False
            time.sleep(1.0)


def simulated_sensor_worker() -> None:
    """Generator data uji lokal bila dijalankan dengan argumen --simulate."""
    step = 0
    while True:
        with state_lock:
            telemetry_state["wokwi_connected"] = True
        tinggi = 22.0 + (step % 65) * 1.0
        jarak = round(max(0.0, 100.0 - tinggi), 1)
        status_code = 2 if tinggi >= 70.0 else (1 if tinggi >= 40.0 else 0)
        status_text = ["AMAN", "WASPADA", "BAHAYA"][status_code]
        sample = {
            "device_id": "esp32-unib-kel05-node01",
            "location": "das-air-bengkulu-pos01",
            "seq": step + 1,
            "uptime_ms": (step + 1) * 1000,
            "jarak_cm": jarak,
            "tinggi_air_cm": round(tinggi, 1),
            "laju_cm_menit": 12.0 if step > 0 else 0.0,
            "info_laju": "NAIK",
            "suhu_c": round(28.0 + (step % 7) * 0.4, 1),
            "kelembaban_pct": round(76.0 + (step % 5) * 0.8, 1),
            "status_code": status_code,
            "status": status_text,
            "protocol": "mqtt" if mqtt_connected else "http",
        }
        parse_serial_line(json.dumps(sample))
        step += 1
        time.sleep(1.0)


class BridgeHTTPRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index.html"):
            if DASHBOARD_FILE.exists():
                content = DASHBOARD_FILE.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self._send_cors_headers()
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_response(404)
                self.end_headers()
            return

        if self.path.startswith("/api/state"):
            with state_lock:
                telemetry_state["buffer_pending"] = buffer_store.count()
                payload = json.dumps(telemetry_state).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self._send_cors_headers()
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.path.startswith("/api/stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "keep-alive")
            self._send_cors_headers()
            self.end_headers()

            last_seq = -1
            last_conn = None
            try:
                while True:
                    with state_lock:
                        curr_seq = telemetry_state["seq"]
                        curr_conn = telemetry_state["wokwi_connected"]
                        snapshot = dict(telemetry_state)

                    if curr_seq != last_seq or curr_conn != last_conn:
                        data = json.dumps(snapshot)
                        self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        last_seq = curr_seq
                        last_conn = curr_conn
                    time.sleep(0.25)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

        self.send_response(404)
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description="Edge Gateway & Wokwi Serial Bridge")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Jalankan generator sensor simulasi internal tanpa perlu Wokwi aktif",
    )
    args = parser.parse_args()

    setup_mqtt_client()
    threading.Thread(target=flush_buffer_worker, daemon=True).start()

    if args.simulate:
        threading.Thread(target=simulated_sensor_worker, daemon=True).start()
        source_desc = "Simulator Internal (--simulate)"
    elif SERIAL_PORT:
        threading.Thread(target=physical_serial_worker, daemon=True).start()
        source_desc = f"Port Serial Fisik {SERIAL_PORT}"
    else:
        threading.Thread(target=wokwi_serial_worker, daemon=True).start()
        source_desc = f"Wokwi TCP {WOKWI_HOST}:{WOKWI_PORT}"

    server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), BridgeHTTPRequestHandler)
    print("================================================================")
    print("  EDGE GATEWAY (STORE-AND-FORWARD) & WOKWI BRIDGE AKTIF")
    print("================================================================")
    print(f"  Sumber Input   : {source_desc}")
    print(f"  Dashboard URL  : http://{HTTP_HOST}:{HTTP_PORT}")
    print(f"  Gateway State  : http://{HTTP_HOST}:{HTTP_PORT}/api/state")
    print(f"  MQTT Upstream  : {'AKTIF -> ' + MQTT_HOST + ':' + str(MQTT_PORT) if MQTT_ENABLED else 'NONAKTIF'}")
    print(f"  HTTP Upstream  : {BACKEND_API_URL if BACKEND_FORWARD_ENABLED else 'NONAKTIF'}")
    print(f"  Local Buffer   : {BUFFER_DB_PATH}")
    print("================================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[GATEWAY] Edge Gateway dihentikan.")
        if mqtt_client is not None:
            mqtt_client.loop_stop()
        buffer_store.close()


if __name__ == "__main__":
    main()
