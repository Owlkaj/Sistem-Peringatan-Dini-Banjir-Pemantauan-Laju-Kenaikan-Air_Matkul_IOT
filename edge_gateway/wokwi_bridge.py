import json
import os
import re
import socket
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WOKWI_HOST = "127.0.0.1"
WOKWI_PORT = 4000
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 8080

DASHBOARD_FILE = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"

# Regex pencocok baris Serial dari firmware/src/main.cpp:
# Jarak:  80.0 cm | Tinggi Air:  20.0 cm | Laju:    0.0 cm/mnt (STABIL) | Status: AMAN    [0.0 - 39.9 cm]
SERIAL_PATTERN = re.compile(
    r"Jarak:\s*([0-9.]+)\s*cm\s*\|\s*Tinggi Air:\s*([0-9.]+)\s*cm\s*\|\s*"
    r"Laju:\s*([-0-9.]+)\s*cm/mnt\s*\(([^)]+)\)\s*\|\s*Status:\s*(AMAN|WASPADA|BAHAYA)"
)

state_lock = threading.Lock()
telemetry_state = {
    "wokwi_connected": False,
    "seq": 0,
    "jarak": 80.0,
    "tinggi": 20.0,
    "laju": 0.0,
    "info_laju": "STABIL",
    "status": 0,
    "status_text": "AMAN",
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
                # Subnegotiation hingga IAC SE (0xFF 0xF0)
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


def parse_serial_line(line: str):
    """Parse satu baris teks dari Serial Monitor Wokwi."""
    line = line.strip()
    if not line:
        return

    now_str = datetime.now().strftime("%H:%M:%S")
    match = SERIAL_PATTERN.search(line)

    with state_lock:
        if match:
            jarak = float(match.group(1))
            tinggi = float(match.group(2))
            laju = float(match.group(3))
            info_laju = match.group(4).strip()
            status_str = match.group(5).strip()

            status_map = {"AMAN": 0, "WASPADA": 1, "BAHAYA": 2}
            status_code = status_map.get(status_str, 0)

            r_tinggi = telemetry_state["r_tinggi"][1:] + [tinggi]
            terisi = min(5, telemetry_state["terisi"] + 1)
            seq = telemetry_state["seq"] + 1

            telemetry_state.update(
                {
                    "seq": seq,
                    "jarak": jarak,
                    "tinggi": tinggi,
                    "laju": laju,
                    "info_laju": info_laju,
                    "status": status_code,
                    "status_text": status_str,
                    "r_tinggi": r_tinggi,
                    "terisi": terisi,
                    "raw_line": line,
                    "timestamp": now_str,
                }
            )

        telemetry_state["logs"].append({"time": now_str, "line": line})
        if len(telemetry_state["logs"]) > 60:
            telemetry_state["logs"] = telemetry_state["logs"][-60:]


def wokwi_serial_worker():
    """Loop koneksi otomatis ke TCP RFC2217 Wokwi (127.0.0.1:4000)."""
    while True:
        try:
            with socket.create_connection((WOKWI_HOST, WOKWI_PORT), timeout=3.0) as sock:
                sock.settimeout(2.0)
                with state_lock:
                    telemetry_state["wokwi_connected"] = True
                print(f"[BRIDGE] Terhubung ke Wokwi Simulator di {WOKWI_HOST}:{WOKWI_PORT}")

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
                    print("[BRIDGE] Koneksi Wokwi terputus. Menunggu simulasi aktif...")
                telemetry_state["wokwi_connected"] = False
            time.sleep(1.0)


class BridgeHTTPRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Matikan log HTTP per-request agar terminal tetap bersih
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
    worker = threading.Thread(target=wokwi_serial_worker, daemon=True)
    worker.start()

    server = ThreadingHTTPServer((HTTP_HOST, HTTP_PORT), BridgeHTTPRequestHandler)
    print("================================================================")
    print("  WOKWI TELEMETRY BRIDGE & DASHBOARD SERVER AKTIF")
    print("================================================================")
    print(f"  Dashboard URL  : http://{HTTP_HOST}:{HTTP_PORT}")
    print(f"  Telemetry API  : http://{HTTP_HOST}:{HTTP_PORT}/api/state")
    print(f"  Target Wokwi   : {WOKWI_HOST}:{WOKWI_PORT} (rfc2217ServerPort)")
    print("================================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[BRIDGE] Server dihentikan.")


if __name__ == "__main__":
    main()

