# Proposal & Perancangan Sistem Peringatan Dini Banjir & Pemantau Laju Kenaikan Muka Air Sungai

**Proyek Terpadu (PjBL) Mata Kuliah Teknologi Internet of Things (IoT)**  
**Program Studi S1 Informatika — Fakultas Teknik Universitas Bengkulu**  
**Dosen Pengampu:** Novalio Daratha, S.T., M.Sc., Ph.D.  
**Kelompok:** Kelompok 5  
**Studi Kasus:** Daerah Aliran Sungai (DAS) Air Bengkulu  

---

## 1. Latar Belakang Masalah & Profil Mitra

### 1.1 Latar Belakang Masalah
Kota dan Kabupaten Bengkulu secara geografis dilintasi oleh **Daerah Aliran Sungai (DAS) Air Bengkulu** yang bermuara ke Samudera Hindia. Pada musim penghujan dengan intensitas curah hujan tinggi di wilayah hulu (Bengkulu Tengah dan Kepahiang), debit air sungai dapat meningkat drastis dalam hitungan puluhan menit hingga meluap ke permukiman di wilayah hilir (Kecamatan Sungai Serut, Muara Bangkahulu, dan Ratu Agung).

Permasalahan utama pada pemantauan konvensional saat ini meliputi:
1. **Keterlambatan Informasi Ketinggian Air:** Pengukuran masih bergantung pada pembacaan papan duga (*peilschaal*) secara manual oleh petugas pos pantau.
2. **Tidak Ada Deteksi Laju Kenaikan (*Rate-of-Rise Anomaly*):** Kenaikan permukaan air mendadak (misalnya $\ge 30\text{ cm/menit}$) akibat kiriman air hulu sering tidak terdeteksi sejak dini.
3. **Rentan Kegagalan Jaringan Saat Cuaca Ekstrem:** Saat hujan lebat atau mati listrik, koneksi internet bisa terputus sehingga data sensor berisiko hilang (*data loss*) jika tidak memiliki mekanisme *local buffering*.

### 1.2 Profil Mitra / Pemangku Kepentingan
- **Mitra Utama (Simulasi/Studi Kasus):** Pos Pantau Hidrologi DAS Air Bengkulu & **BPBD Kota Bengkulu** (Badan Penanggulangan Bencana Daerah) sebagai pihak pengelola peringatan dini dan evakuasi warga.
- **Pengguna Akhir (End-User):**
  1. **Operator Pos Pantau / BPBD:** Memantau tinggi muka air, laju kenaikan, dan mengonfirmasi (*acknowledge*) status peringatan melalui Dashboard Web & Bot Telegram.
  2. **Masyarakat Bantaran Sungai:** Menerima peringatan lokal secara instan melalui indikator **3 Level LED (Hijau/Kuning/Merah)** dan **Sirene Buzzer**.

---

## 2. Kebutuhan Fungsional & Non-Fungsional

### 2.1 Kebutuhan Fungsional (Functional Requirements)
1. **Akuisisi Multi-Sensor Non-Blocking:** Node ESP32 harus membaca jarak muka air (`HC-SR04`) tiap `1000 ms` serta suhu & kelembaban udara pos pantau (`DHT22`) tiap `2000 ms` secara *non-blocking* (`millis()`).
2. **Klasifikasi Status 3 Tingkat:**
   - **AMAN (LED Hijau, Buzzer Mati):** Tinggi air `0.0 – 39.9 cm` (Jarak sensor `> 60.0 cm`).
   - **WASPADA (LED Kuning, Buzzer Bip Lambat 1000 Hz):** Tinggi air `40.0 – 69.9 cm` (Jarak sensor `30.1 – 60.0 cm`).
   - **BAHAYA (LED Merah, Buzzer Bip Cepat 2000 Hz):** Tinggi air `>= 70.0 cm` (Jarak sensor `<= 30.0 cm`).
3. **Perhitungan Laju Kenaikan Air (*Rate-of-Rise*):** Menghitung kecepatan kenaikan muka air (`cm/menit`) dari jendela geser 5 sampel terakhir dan menandai anomali `NAIK CEPAT!` jika $\ge 30.0\text{ cm/menit}$.
4. **Komunikasi Multi-Protokol & Store-and-Forward:** Mendukung MQTT (utama) dan HTTP REST (cadangan/*fallback*), serta *local buffering* berbasis SQLite pada Edge Gateway saat koneksi *upstream* terputus.
5. **RESTful API & Analitik:** Menyediakan dokumentasi OpenAPI 3.1, statistik min/rata-rata/maks, estimasi waktu menuju ambang Waspada/Bahaya (ETA), manajemen peringatan (*acknowledge*), serta kendali aktuator jarak jauh (`mute_buzzer`, `set_interval`).
6. **Dashboard Real-Time & Alerting:** Menampilkan hidrograf *time-series*, penampang sensor, status pin GPIO, dan log telemetri dengan pembaruan *real-time*.

### 2.2 Kebutuhan Non-Fungsional (Non-Functional Requirements)
1. **Ketersediaan & Toleransi Kesalahan:** Data tidak hilang saat jaringan putus (*recovery rate* 100% melalui *buffer* SQLite); koneksi MQTT menggunakan *exponential backoff* non-blocking dan *Last Will and Testament* (LWT).
2. **Keamanan Informasi:** Enkripsi transport **TLS 1.2+ / mTLS** pada MQTT port `8883` dan HTTPS pada Nginx, otorisasi **ACL Broker**, autentikasi **JWT (HS256)** dengan **RBAC** (`admin`, `operator`, `viewer`), dan `X-Device-API-Key` untuk *ingest* perangkat.
3. **Kinerja:** Latensi lokal pengiriman telemetri MQTT `< 5 ms`, HTTP REST `< 20 ms`, dan responsivitas antarmuka *real-time* (`1 Hz`).
4. **Portabilitas Deployment:** Seluruh layanan server dikemas dalam kontainer **Docker Compose** agar siap di-*deploy* ke Cloud/VPS.

---

## 3. Arsitektur Berlapis (5-Layer IoT Architecture)

```mermaid
flowchart TB
  subgraph L1["1. Perception & Actuation Layer (ESP32 DevKit-C V4)"]
    S1["HC-SR04 Ultrasonic<br/>(GPIO 5 TRIG, GPIO 18 ECHO + 1k/2k Divider)"]
    S2["DHT22 Temp/Humidity<br/>(GPIO 4)"]
    A1["3x LED Indikator<br/>(GPIO 25 Hijau, 26 Kuning, 27 Merah)"]
    A2["Buzzer Sirene<br/>(GPIO 33)"]
  end

  subgraph L2["2. Network & Edge Gateway Layer"]
    MQTT["Eclipse Mosquitto Broker<br/>(MQTTS 8883 TLS/mTLS + ACL)"]
    GW["Edge Gateway Python<br/>(wokwi_bridge.py + SQLite Store-and-Forward)"]
    HTTP["HTTP REST Fallback<br/>(POST /api/v1/telemetry/ingest)"]
  end

  subgraph L3["3. Middleware & Ingestion Layer"]
    API["FastAPI Backend (OpenAPI 3.1)<br/>JWT Auth + RBAC + AlertEngine"]
    SUB["MQTTIngestionService<br/>(Subscribe telemetry -> DB)"]
  end

  subgraph L4["4. Data & Storage Layer"]
    INFLUX["InfluxDB v2<br/>(Bucket 30d Raw + 365d Hourly Agg)"]
    SQLITE["SQLite Time-Series & Alerts<br/>(Persistence & Fallback)"]
  end

  subgraph L5["5. Application & Presentation Layer"]
    DASH["Dashboard Web Dark Slate<br/>(dashboard/index.html)"]
    GRAF["Grafana Analytics<br/>(/grafana/)"]
    TG["Telegram Bot Alerting"]
  end

  S1 --> GW
  S2 --> GW
  S1 --> MQTT
  S2 --> MQTT
  MQTT --> SUB
  GW --> MQTT
  GW --> HTTP
  HTTP --> API
  SUB --> API
  API --> INFLUX
  API --> SQLITE
  API --> DASH
  INFLUX --> GRAF
  API --> TG
  API -->|"Command MQTT"| MQTT
  MQTT -->|"mute_buzzer / set_interval"| A2
```

---

## 4. Matriks Keputusan Pemilihan Perangkat Keras & Protokol

### 4.1 Matriks Keputusan Perangkat Keras (Skor 1–5)

| Kriteria (Bobot) | **ESP32 DevKit-C V4** | Arduino Uno + ESP-01 | Raspberry Pi 4 (Edge Node) |
| :--- | :---: | :---: | :---: |
| Biaya Ekonomis (25%) | **5** (Rp 65.000) | 4 | 2 (Rp 950.000) |
| Konektivitas Wi-Fi/TLS Bawaan (25%) | **5** (Terintegrasi) | 3 (At-command lambat) | 5 |
| Kemampuan Non-Blocking & SRAM (25%) | **5** (Dual-core 240 MHz, 520 KB) | 2 (Single-core 16 MHz, 2 KB) | 5 |
| Konsumsi Daya Lapangan (25%) | **4** (Deep Sleep < 1 mA) | 3 | 1 (Butuh daya besar) |
| **Total Skor Terbobot** | **4.75 (Terpilih)** | **3.00** | **3.25** |

| Sensor Pilihan | Alternatif | Alasan Pemilihan Teknis |
| :--- | :--- | :--- |
| **HC-SR04 (+ Pembagi Tegangan 1kΩ/2kΩ)** | Pelampung mekanik / Sensor tekanan | Pengukuran non-kontak sehingga bebas lumpur/sampah sungai, presisi 3 mm, didukung penuh Wokwi Simulator. |
| **DHT22 (AM2302)** | DHT11 | Rentang suhu `-40..80 °C` (±0.5 °C) dan kelembaban `0–100%` lebih akurat untuk pemantauan cuaca ekstrem di pos pantau. |

### 4.2 Matriks Keputusan Protokol Komunikasi (Skor 1–5)

| Kriteria (Bobot) | **MQTT (Utama)** | **HTTP REST (Cadangan)** | CoAP |
| :--- | :---: | :---: | :---: |
| Overhead Header & Efisiensi Bandwidth (30%) | **5** (Header min. 2 byte) | 2 (Header teks besar) | 5 |
| Dukungan Pub/Sub & Perintah 2-Arah (25%) | **5** (Native topic + LWT) | 2 (Harus polling) | 3 |
| Kemudahan Integrasi Web/OpenAPI & Firewall (25%) | 4 | **5** (Standar web & OpenAPI 3.1) | 2 |
| Keamanan Transport Standar Industri (20%) | **5** (TLS/mTLS + ACL) | **5** (HTTPS + JWT) | 4 |
| **Total Skor Terbobot** | **4.75 (Protokol Utama)** | **3.35 (Protokol Tambahan/Fallback)** | **3.55** |

---

## 5. Skema Awal Basis Data & Kebijakan Retensi

### 5.1 Skema Time-Series (InfluxDB v2)
- **Measurement:** `hydrology_telemetry`
- **Tags (Terindeks):** `device_id`, `location`, `status`, `protocol`
- **Fields:** `jarak_cm` (float), `tinggi_air_cm` (float), `laju_cm_menit` (float), `suhu_c` (float), `kelembaban_pct` (float), `status_code` (int), `seq` (int)
- **Kebijakan Retensi & Agregasi:**
  - Bucket `banjir_telemetry`: data mentah per detik disimpan **30 hari**.
  - Bucket `banjir_hourly`: *Flux downsampling task* (`downsample_hydrology_1h`) menghitung agregasi rata-rata per jam dan disimpan **365 hari**.

### 5.2 Skema Relasional Pendukung (`backend_api/app/storage.py` — SQLite WAL)
1. **`telemetry`**: menyimpan rekaman mentah (`id`, `device_id`, `location`, `seq`, `uptime_ms`, `jarak_cm`, `tinggi_air_cm`, `laju_cm_menit`, `info_laju`, `suhu_c`, `kelembaban_pct`, `status_code`, `status`, `buzzer_muted`, `protocol`, `received_at`).
2. **`telemetry_hourly_agg`**: agregasi per jam (`bucket_hour`, `device_id`, `avg_tinggi_cm`, `max_tinggi_cm`, `min_tinggi_cm`, `avg_laju_cm_menit`, `avg_suhu_c`, `avg_kelembaban_pct`, `sample_count`).
3. **`alerts`**: catatan peringatan (`id`, `device_id`, `severity`, `category`, `message`, `tinggi_air_cm`, `laju_cm_menit`, `created_at`, `acknowledged`, `acknowledged_by`, `acknowledged_at`).

---

## 6. Analisis Risiko Keamanan Awal

| Aset / Jalur | Potensi Ancaman Awal | Dampak | Mitigasi yang Dirancang |
| :--- | :--- | :--- | :--- |
| Koneksi Node $\leftrightarrow$ Broker MQTT | Penyadapan payload & injeksi data banjir palsu (*Spoofing*) | Kepanikan warga akibat alarm palsu | Enkripsi **TLS 1.2+ / mTLS** port `8883`, autentikasi username/password, dan **ACL Broker** per topik. |
| Endpoint REST API | Akses tidak sah ke kendali buzzer (`mute_buzzer`) & penghapusan data | Alarm lapangan dimatikan pihak luar | Autentikasi **JWT (HS256)** dengan **RBAC** (`admin`, `operator`, `viewer`) + `X-Device-API-Key` untuk device. |
| Integritas Data Sensor | Payload korup atau nilai luar batas dikirim ke DB | Grafik rusak & error server | Validasi ketat tipe dan batas nilai pada Pydantic (`TelemetryIn`: `0 <= jarak_cm <= 500`). |

---

## 7. Bill of Materials (BoM)

| No | Komponen | Spesifikasi Teknis | Qty | Estimasi Harga Satuan | Total (Rp) |
| :-: | :--- | :--- | :-: | ---: | ---: |
| 1 | Mikrokontroler ESP32 | ESP32 DevKit-C V4 / DevKit V1 (Wi-Fi/BLE) | 1 | 65.000 | 65.000 |
| 2 | Sensor Ultrasonik | HC-SR04 (Jarak 2–400 cm) | 1 | 15.000 | 15.000 |
| 3 | Sensor Suhu & Kelembaban | Modul DHT22 / AM2302 (3-pin PCB) | 1 | 35.000 | 35.000 |
| 4 | Passive Buzzer | Buzzer 5V (mendukung `tone()` 1000/2000 Hz) | 1 | 5.000 | 5.000 |
| 5 | LED Indikator 5mm | Merah, Kuning, Hijau (masing-masing 1) | 3 | 1.000 | 3.000 |
| 6 | Resistor 220 Ω | 1/4 Watt (pembatas arus LED) | 3 | 500 | 1.500 |
| 7 | Resistor 1 kΩ & 2 kΩ | 1/4 Watt (pembagi tegangan ECHO 5V $\rightarrow$ 3.3V) | 2 | 500 | 1.000 |
| 8 | Breadboard | MB-102 830 titik | 1 | 20.000 | 20.000 |
| 9 | Kabel Jumper & USB Data | 1 set M-M, 1 set M-F, 1 kabel USB Data | 1 pkt | 30.000 | 30.000 |
| | **Total Estimasi Biaya** | *(Belum termasuk biaya sewa VPS opsional)* | | | **Rp 175.500** |

---

## 8. Jadwal Pelaksanaan (Gantt Chart 16 Minggu)

### 8.1 Tabel Timeline Pengerjaan
| Fase / Aktivitas | M1–M2 | M3–M4 | M5–M6 | M7–M8 | M9–M10 | M11–M12 | M13–M14 | M15–M16 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. Riset Masalah, Proposal & BoM | ██ | | | | | | | |
| 2. Desain Arsitektur, DB & Skematik Wokwi | | ██ | | | | | | |
| 3. Firmware Multi-Sensor Non-Blocking | | | ██ | ██ | | | | |
| 4. Edge Gateway, MQTT + HTTP & Benchmark | | | | ██ | ██ | | | |
| 5. Backend FastAPI (OpenAPI 3.1) & InfluxDB | | | | | ██ | ██ | | |
| 6. Keamanan (TLS/mTLS, ACL, JWT, STRIDE) | | | | | | ██ | ██ | |
| 7. Dashboard Real-Time, Grafana & Docker VPS | | | | | | | ██ | |
| 8. Uji End-to-End, Perakitan Fisik & Pitching | | | | | | | | ██ |

### 8.2 Alur Dependensi Tahapan Proyek
```mermaid
flowchart LR
  P1["M1–M4: Proposal, BoM,<br/>Arsitektur & Skematik"] --> P2["M5–M8: Firmware Multi-Sensor<br/>Non-Blocking"]
  P2 --> P3["M8–M10: Edge Gateway,<br/>MQTT + HTTP & Benchmark"]
  P3 --> P4["M10–M13: FastAPI OpenAPI 3.1,<br/>InfluxDB & Docker"]
  P4 --> P5["M12–M14: TLS/mTLS, ACL,<br/>JWT & STRIDE"]
  P5 --> P6["M15–M16: Dashboard, Uji E2E,<br/>Alat Fisik & Pitching"]
```

---

## 9. Pembagian Peran Tim (Kelompok 5)

| Peran Rekayasa | Anggota | Tanggung Jawab Utama |
| :--- | :--- | :--- |
| **Device & Firmware Engineer** | Hatta Boehtiawan Saputra (G1A024052) | Desain skematik Wokwi/fisik (`diagram.json`), pemrograman *non-blocking* multi-sensor ESP32 (`main.cpp`), kalibrasi sensor & aktuator. |
| **Security & DevOps Engineer** | Ayuni Salsyabilla Putri (G1A024096) | Konfigurasi TLS/mTLS, Mosquitto ACL, autentikasi JWT/RBAC, Threat Model STRIDE, kontainerisasi Docker Compose & deployment VPS. |
| **Back-End & Data Engineer** | Aika Kautsar Utsmut (G1A024066) | Pengembangan Edge Gateway (`wokwi_bridge.py`, `buffer_store.py`), RESTful API FastAPI, skema InfluxDB, retensi & agregasi data. |
| **Dashboard/Front-End Engineer & PM** | Fadilla Rizky Ramadani (G1A024012) | Antarmuka Dashboard Dark Slate (`dashboard/index.html`), Grafana, dokumentasi laporan uji E2E, koordinasi jadwal & pitching. |
