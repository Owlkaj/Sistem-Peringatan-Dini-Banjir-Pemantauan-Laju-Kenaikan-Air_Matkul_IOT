# Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air (DAS Air Bengkulu)

Repositori Proyek Terpadu (*Project-Based Learning* / PjBL) Mata Kuliah **Teknologi Internet of Things (IoT)** — Program Studi S1 Informatika, Fakultas Teknik Universitas Bengkulu.

Sistem ini memantau tinggi muka air secara *real-time*, menghitung **laju kenaikan muka air (*rate-of-rise*, cm/menit)** berbasis jendela geser 5 sampel, mengaktifkan peringatan lokal 3 tingkat (3 LED + Passive Buzzer), menjamin 0% kehilangan data dengan *Edge Store-and-Forward* (SQLite WAL), serta menyediakan RESTful API OpenAPI 3.1, keamanan berlapis STRIDE (TLS/mTLS, ACL Broker, JWT RBAC), dan Dashboard SCADA Web.

---

## Identitas Tim & Dosen Pengampu

- **Dosen Pengampu:** `[Diisi sebelum pengumpulan]`
- **Kelompok:** `[Diisi sebelum pengumpulan]`

| No | Peran Rekayasa | Nama Anggota | NPM |
| :-: | :--- | :--- | :--- |
| 1 | **Device & Firmware Engineer** | `[Diisi sebelum pengumpulan]` | `[........]` |
| 2 | **Security & DevOps Engineer** | `[Diisi sebelum pengumpulan]` | `[........]` |
| 3 | **Back-End & Data Engineer** | `[Diisi sebelum pengumpulan]` | `[........]` |
| 4 | **Dashboard / Front-End Engineer & PM** | `[Diisi sebelum pengumpulan]` | `[........]` |

---

## Spesifikasi Perangkat Keras & Ambang Batas

### 1. Perangkat Keras (`firmware/include/config.h`)
- **Mikrokontroler:** DOIT ESP32 DevKit V1 (30-Pin, Wi-Fi/BLE, USB-SERIAL CH340).
- **Sensor Jarak Air:** Sensor Ultrasonik **HC-SR04 / HY-SRF05** (`TRIG` → `GPIO 5`, `ECHO` → `GPIO 18` melalui pembagi tegangan resistor **`1 kΩ` & `2 kΩ`** dari `5V → 3.33V`; pada HY-SRF05 pin `OUT` dibiarkan kosong/NC).
- **Aktuator Peringatan Lokal:**
  - `LED_HIJAU` (`GPIO 25` + `220 Ω`) — Status **AMAN**
  - `LED_KUNING` (`GPIO 26` + `220 Ω`) — Status **WASPADA**
  - `LED_MERAH` (`GPIO 27` + `220 Ω`) — Status **BAHAYA**
  - `BUZZER_PIN` (`GPIO 33`) — Passive Buzzer PWM (`1000 Hz` bip pelan saat WASPADA, `2000 Hz` bip cepat saat BAHAYA)

### 2. Kalibrasi Ambang Batas (Skala Uji Wadah `20.0 cm`)

| Status | Kondisi Tinggi Air (`tinggi_air_cm`) | Jarak Sensor (`jarak_cm`) | Indikator Aktuator |
| :--- | :--- | :--- | :--- |
| **AMAN** | `0.0 – 7.9 cm` | `> 12.0 cm` | LED Hijau menyala, Buzzer mati |
| **WASPADA** | `8.0 – 13.9 cm` | `6.1 – 12.0 cm` | LED Kuning menyala, Buzzer `1000 Hz` (150ms/2s) |
| **BAHAYA** | `>= 14.0 cm` | `<= 6.0 cm` | LED Merah menyala, Buzzer `2000 Hz` (200ms/0.4s) |

*(Catatan: Untuk skala tiang sungai lapangan 100 cm+, ubah konstanta `TINGGI_SENSOR_CM`, `BATAS_WASPADA_CM`, dan `BATAS_BAHAYA_CM` di [firmware/include/config.h](firmware/include/config.h)).*

---

## Software Stack & Arsitektur

- **Firmware:** PlatformIO + Arduino-ESP32 (*Non-Blocking* `millis()`), ArduinoJson, PubSubClient (MQTT), HTTPClient (REST Fallback).
- **Edge Gateway:** Python + PySerial + SQLite WAL FIFO *Store-and-Forward* ([edge_gateway/wokwi_bridge.py](edge_gateway/wokwi_bridge.py)).
- **Backend & Storage:** FastAPI (**OpenAPI 3.1.0**, 13 endpoint), Pydantic v2, JWT (HS256) + RBAC, InfluxDB v2 (`30d` raw + Flux `365d` hourly aggregation) & SQLite WAL.
- **Keamanan & Infrastruktur:** Eclipse Mosquitto (`MQTTS :8883` + mTLS + ACL), Nginx Reverse Proxy (`HTTPS :443`), Grafana, Docker Compose ([docker/docker-compose.yml](docker/docker-compose.yml)).
- **Dashboard:** Dark Slate SCADA UI ([dashboard/index.html](dashboard/index.html)) dengan 4 kartu KPI HC-SR04, hidrograf 60 sampel, ETA ke ambang, penampang wadah, ack alert, dan ekspor CSV.

---

## Struktur Direktori Repositori

```text
├── LICENSE                            # Lisensi MIT proyek
├── README.md                          # Dokumentasi utama, instalasi & panduan cepat
├── firmware/                          # Kode sumber PlatformIO ESP32 & skematik Wokwi
│   ├── include/config.h               # Pinout GPIO, skala batas 20 cm, topik MQTT/HTTP
│   ├── src/main.cpp                   # Akuisisi non-blocking HC-SR04/HY-SRF05, LED & Buzzer
│   ├── diagram.json                   # Skematik Wokwi Simulator
│   ├── platformio.ini                 # Konfigurasi board & dependensi library ESP32
│   └── wokwi.toml                     # Konfigurasi port RFC2217 Wokwi (4000)
├── edge_gateway/                      # Layanan Edge Gateway & benchmark komunikasi
│   ├── wokwi_bridge.py                # Bridge COM Serial / Wokwi -> MQTT + HTTP + Store-and-Forward
│   ├── buffer_store.py                # Antrean offline FIFO berbasis SQLite WAL
│   └── benchmark_comm.py              # Uji latensi MQTT QoS 0/1, HTTP REST & recovery rate
├── backend_api/                       # Layanan RESTful API FastAPI (OpenAPI 3.1)
│   ├── app/                           # main.py, auth.py, schemas.py, storage.py, alerting.py, mqtt_subscriber.py
│   ├── tests/test_e2e.py              # Suite pengujian End-to-End (pytest)
│   └── Dockerfile                     # Image kontainer Backend FastAPI
├── dashboard/                         # Dashboard SCADA Web Real-Time
│   └── index.html                     # Antarmuka HC-SR04: hidrograf, ETA, log JSON & CSV
├── docker/                            # Orkestrasi kontainer & keamanan produksi (VPS)
│   ├── docker-compose.yml             # Mosquitto + InfluxDB v2 + FastAPI + Grafana + Nginx
│   ├── mosquitto/config/              # mosquitto.conf (TLS/mTLS) & acl.conf (least privilege)
│   ├── certs/                         # Skrip pembuat CA, server, & sertifikat klien mTLS
│   ├── influxdb/                      # Retensi 30 hari & Flux downsampling task 1 jam
│   ├── grafana/provisioning/          # Provisioning otomatis datasource InfluxDB
│   ├── nginx/default.conf             # Reverse proxy HTTPS & SSE
│   └── DEPLOY_VPS.md                  # Panduan deployment Cloud/VPS
└── docs/                              # Dokumentasi lengkap M1, M2, M3, dan M4
    ├── 01-proposal-perancangan.md     # Proposal desain, BoM, matriks keputusan, Gantt chart
    ├── 02-pitching-7-menit.md         # Naskah presentasi pitching 7 menit
    ├── 03-desain-topik-mqtt-dan-payload.md # Hierarki topik MQTT & skema payload JSON
    ├── 04-laporan-eksperimen-komunikasi.md # Hasil benchmark latensi & recovery rate
    ├── 05-threat-model-stride-keamanan.md  # Analisis ancaman STRIDE & mitigasi
    ├── 06-laporan-uji-end-to-end.md   # Laporan uji E2E, firmware build & uji fisik COM5
    ├── 07-manual-pengguna.md          # Manual pengguna lengkap & troubleshooting
    ├── 08-diagram-arsitektur-c4.md    # Diagram C4 (Context, Container, Component, Deployment)
    ├── openapi.json                   # Spesifikasi OpenAPI 3.1.0
    └── benchmark_results.json         # Data mentah hasil eksperimen komunikasi
```

---

## Panduan Menjalankan Sistem

### 0. Persiapan Lingkungan Python (Sekali Saja)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend_api\requirements.txt -r edge_gateway\requirements.txt
```

### 1. Menjalankan dengan Perangkat Fisik ESP32 (USB Serial)
1. **Kompilasi & Upload Firmware** *(ganti `COM5` sesuai Device Manager; tahan tombol `BOOT` saat `Connecting...` jika diperlukan)*:
   ```powershell
   pio run -d firmware
   pio run -d firmware -t upload --upload-port COM5
   ```
2. **Terminal 1 — Jalankan Backend FastAPI (Port `8000`):**
   ```powershell
   $env:MQTT_ENABLED = "false"
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend_api --host 127.0.0.1 --port 8000
   ```
3. **Terminal 2 — Jalankan Edge Gateway membaca `COM5` (Port `8080`):**
   ```powershell
   $env:SERIAL_PORT = "COM5"
   $env:MQTT_ENABLED = "false"
   .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
   ```
4. **Buka Dashboard & API Docs:**
   - **Dashboard SCADA:** `http://127.0.0.1:8000/` *(Operator: `operator` / `operator123`, Admin: `admin` / `admin123`)*
   - **Swagger OpenAPI 3.1:** `http://127.0.0.1:8000/docs`

### 2. Menjalankan Mode Simulasi (Wokwi / Simulator Internal)
- **Simulasi Wokwi (VS Code):** aktifkan `ENABLE_WIFI_NETWORK 1` di `firmware/include/config.h`, buka [firmware/diagram.json](firmware/diagram.json), jalankan `Wokwi: Start Simulator`, lalu jalankan Edge Gateway tanpa `SERIAL_PORT`:
  ```powershell
  .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
  ```
- **Uji Cepat Tanpa Perangkat / Tanpa Wokwi (`--simulate`):**
  ```powershell
  .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py --simulate
  ```

### 3. Deployment Cloud / VPS (Docker Compose)
Lihat panduan lengkap pada [docker/DEPLOY_VPS.md](docker/DEPLOY_VPS.md):
```bash
cd docker
cp .env.example .env
./certs/generate_certs.sh
docker compose up -d --build
```

### 4. Pengujian Otomatis (E2E & Benchmark Komunikasi)
```powershell
# Uji End-to-End Backend API, JWT RBAC, Retensi & SQLite Buffer Recovery
.\.venv\Scripts\python.exe -m pytest backend_api\tests\test_e2e.py -v

# Eksperimen Benchmark Latensi MQTT QoS 0/1, HTTP REST & Recovery Rate
.\.venv\Scripts\python.exe edge_gateway\benchmark_comm.py --local-test --count 50
```

---

## Dokumentasi Lengkap (Milestone 1 – 4)

- **Arsitektur C4 (Level 1–4):** [docs/08-diagram-arsitektur-c4.md](docs/08-diagram-arsitektur-c4.md)
- **Manual Pengguna & Troubleshooting:** [docs/07-manual-pengguna.md](docs/07-manual-pengguna.md)
- **Proposal & BoM:** [docs/01-proposal-perancangan.md](docs/01-proposal-perancangan.md) | [docs/02-pitching-7-menit.md](docs/02-pitching-7-menit.md)
- **Desain Topik MQTT & Eksperimen:** [docs/03-desain-topik-mqtt-dan-payload.md](docs/03-desain-topik-mqtt-dan-payload.md) | [docs/04-laporan-eksperimen-komunikasi.md](docs/04-laporan-eksperimen-komunikasi.md)
- **Keamanan STRIDE & Laporan Uji E2E:** [docs/05-threat-model-stride-keamanan.md](docs/05-threat-model-stride-keamanan.md) | [docs/06-laporan-uji-end-to-end.md](docs/06-laporan-uji-end-to-end.md)

---

## Lisensi

Proyek ini dirilis di bawah lisensi **MIT License** — lihat berkas [LICENSE](LICENSE) untuk rincian lengkap.
