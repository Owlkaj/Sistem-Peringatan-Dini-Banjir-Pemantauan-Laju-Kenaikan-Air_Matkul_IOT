# Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air Sungai (DAS Air Bengkulu)

Repositori Proyek Terpadu (PjBL) Mata Kuliah Teknologi Internet of Things (IoT) — **Kelompok 5** Prodi S1 Informatika FT UNIB.

## Pembagian Peran Tim Rekayasa (Kelompok 5)

1. **Device & Firmware Engineer:** Hatta Boehtiawan Saputra (G1A024052)
2. **Security & DevOps Engineer:** Ayuni Salsyabilla Putri (G1A024096)
3. **Back-End & Data Engineer:** Anggota 3 *(lengkapi nama & NPM)*
4. **Dashboard/Front-End Engineer & PM:** Anggota 4 *(lengkapi nama & NPM)*

## Spesifikasi Perangkat & Software Stack

- **Perangkat Keras (Wokwi & Fisik):** ESP32 DevKit-C V4, Sensor Ultrasonik **HC-SR04** (`TRIG` GPIO 5, `ECHO` GPIO 18 dengan pembagi tegangan resistor 1kΩ & 2kΩ), Sensor Suhu & Kelembaban **DHT22** (`GPIO 4`), 3 LED Indikator Status (`LED_HIJAU` GPIO 25, `LED_KUNING` GPIO 26, `LED_MERAH` GPIO 27 dengan resistor 220Ω), dan Buzzer Peringatan (`BUZZER_PIN` GPIO 33).
- **Software Stack:** VS Code + PlatformIO (Arduino C++ Non-Blocking `millis()`), Wokwi Simulator, ArduinoJson, PubSubClient (MQTT), HTTPClient (REST Fallback), Edge Gateway Python (SQLite Store-and-Forward), FastAPI (OpenAPI 3.1 + JWT RBAC), InfluxDB v2, Eclipse Mosquitto (TLS/mTLS + ACL), Grafana, Nginx, dan Docker Compose.

## Struktur Direktori Repositori

```text
├── firmware/                  # Kode sumber PlatformIO ESP32 Multi-Sensor & skematik Wokwi
│   ├── include/config.h       # Konfigurasi pin, ambang batas banjir, dan topik MQTT/HTTP
│   ├── src/main.cpp           # Akuisisi non-blocking HC-SR04 + DHT22, MQTT, HTTP fallback
│   ├── diagram.json           # Skematik Wokwi (ESP32 + HC-SR04 + DHT22 + 3 LED + Buzzer)
│   ├── platformio.ini         # Dependensi library Arduino ESP32
│   └── wokwi.toml             # Integrasi binary PlatformIO & Serial RFC2217 port 4000
├── edge_gateway/              # Layanan Edge Gateway & pengujian komunikasi
│   ├── wokwi_bridge.py        # Bridge Wokwi/Serial -> MQTT + HTTP REST + Store-and-Forward
│   ├── buffer_store.py        # Buffer offline SQLite WAL (FIFO)
│   └── benchmark_comm.py      # Eksperimen latensi MQTT QoS 0/1, HTTP REST & recovery rate
├── backend_api/               # Layanan RESTful API FastAPI (OpenAPI 3.1)
│   ├── app/                   # main.py, auth.py (JWT/RBAC), storage.py, alerting.py, mqtt_subscriber.py
│   ├── tests/test_e2e.py      # Pengujian otomatis End-to-End (pytest)
│   └── Dockerfile             # Image container FastAPI
├── dashboard/                 # Dashboard Web Real-Time (Dark Slate SCADA Theme)
│   └── index.html             # Multi-sensor, analitik ETA, alerting Ack, kendali buzzer
├── docker/                    # Orkestrasi kontainer & keamanan produksi (VPS)
│   ├── docker-compose.yml     # Mosquitto + InfluxDB v2 + FastAPI + Grafana + Nginx HTTPS
│   ├── mosquitto/config/      # mosquitto.conf (TLS/mTLS) & acl.conf (least privilege)
│   ├── certs/                 # Skrip pembuat CA, server, & sertifikat klien mTLS
│   ├── influxdb/              # Kebijakan retensi 30d & Flux downsampling task per jam
│   ├── grafana/provisioning/  # Auto-provisioning datasource InfluxDB
│   ├── nginx/default.conf     # Reverse proxy HTTPS & SSE
│   └── DEPLOY_VPS.md          # Panduan deployment Cloud/VPS
└── docs/                      # Dokumentasi lengkap Proposal, Minggu 9, dan Final
    ├── laporan-minggu-01.md
    ├── 01-proposal-perancangan.md
    ├── 02-pitching-7-menit.md
    ├── 03-desain-topik-mqtt-dan-payload.md
    ├── 04-laporan-eksperimen-komunikasi.md
    ├── 05-threat-model-stride-keamanan.md
    ├── 06-laporan-uji-end-to-end.md
    ├── openapi.json
    └── benchmark_results.json
```

## Panduan Menjalankan Sistem

### 0. Persiapan Lingkungan Python (Cukup Sekali)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend_api\requirements.txt -r edge_gateway\requirements.txt
```

### 1. Menjalankan Simulasi Lengkap (Wokwi + Edge Gateway + Backend + Dashboard)

1. **Kompilasi Firmware ESP32 (PlatformIO):**
   ```powershell
   pio run -d firmware
   ```
2. **Jalankan Simulasi Wokwi di VS Code:**
   Buka [firmware/diagram.json](firmware/diagram.json), tekan `Ctrl + Shift + P` $\rightarrow$ **`Wokwi: Start Simulator`**, lalu klik tombol **Play**. *(Otomatis memancarkan Serial ESP32 ke port `4000` sesuai `firmware/wokwi.toml`).*
3. **Terminal 1 — Jalankan Backend FastAPI (Port `8000`):**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend_api --host 127.0.0.1 --port 8000
   ```
4. **Terminal 2 — Jalankan Edge Gateway (Bridge Wokwi & SQLite Store-and-Forward):**
   ```powershell
   .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
   ```
   *(Jika ingin tes cepat tanpa membuka Wokwi Simulator, tambahkan flag `--simulate`: `.\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py --simulate`)*
5. **Buka Dashboard & Dokumentasi API:**
   - **Dashboard Real-Time:** `http://127.0.0.1:8000/` *(Login Operator: `operator` / `operator123` atau Admin: `admin` / `admin123`)*
   - **Swagger OpenAPI 3.1:** `http://127.0.0.1:8000/docs`

### 2. Menjalankan dengan Perangkat Fisik ESP32 (Opsional)
1. Colokkan ESP32 ke port USB laptop lalu upload firmware:
   ```powershell
   pio run -d firmware -t upload
   ```
2. Jalankan Edge Gateway membaca port USB/COM fisik (ganti `COM3` sesuai Device Manager):
   ```powershell
   $env:SERIAL_PORT="COM3"; .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
   ```

### 3. Deployment Cloud / VPS (Docker Compose + Mosquitto mTLS + InfluxDB + Grafana + Nginx)
Panduan lengkap deployment produksi tersedia di [docker/DEPLOY_VPS.md](docker/DEPLOY_VPS.md). Ringkasnya:
```bash
cd docker
cp .env.example .env
./certs/generate_certs.sh
docker compose up -d --build
```

### 4. Pengujian Otomatis (E2E & Benchmark Komunikasi)
```powershell
# Uji End-to-End Backend, JWT RBAC, Retensi & Buffer Recovery
.\.venv\Scripts\python.exe -m pytest backend_api\tests\test_e2e.py -v

# Eksperimen Benchmark Latensi MQTT QoS 0/1, HTTP REST & Store-and-Forward
.\.venv\Scripts\python.exe edge_gateway\benchmark_comm.py --local-test --count 50
```
