# Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air Sungai (DAS Air Bengkulu)

Repositori Proyek Terpadu (PjBL) Mata Kuliah Teknologi Internet of Things (IoT) — **Kelompok 5** Prodi S1 Informatika FT UNIB.

## Pembagian Peran Tim Rekayasa (Kelompok 5)

1. **Device & Firmware Engineer:** []
2. **Back-End & Data Engineer:** []
3. **Security & DevOps Engineer:** [Ayuni Salsyabilla Putri (G1A024096)]
4. **Dashboard/Front-End Engineer & PM:** []

## Spesifikasi Perangkat & Software Stack

- **Perangkat Keras (Simulasi Wokwi):** ESP32 DevKit V1, Sensor Ultrasonik HC-SR04 (Tinggi Air), Sensor DHT22 (Suhu & Kelembapan), Layar OLED SSD1306 I2C, Buzzer Sirene, LED Indikator, dan Pushbutton Darurat.
- **Software Stack:** VS Code + PlatformIO (Arduino C++ Non-Blocking `millis()`), Wokwi Simulator, ArduinoJson, MQTT (Eclipse Mosquitto), Python FastAPI, InfluxDB, Docker Compose, dan Grafana.

## Struktur Direktori Standar

- `/firmware` : Kode sumber PlatformIO & konfigurasi simulasi Wokwi (`diagram.json`, `wokwi.toml`).
- `/edge-gateway` : Layanan _edge gateway_ dan _local buffering_.
- `/backend-api` : Layanan RESTful API (FastAPI), _subscriber_ MQTT, dan skema basis data.
- `/docker` : Konfigurasi orkestrasi kontainer (`docker-compose.yml`).
- `/docs` : Laporan mingguan, proposal, diagram arsitektur, dan dokumen pengujian.
