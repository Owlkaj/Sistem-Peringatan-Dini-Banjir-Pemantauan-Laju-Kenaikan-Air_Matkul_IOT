# Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air Sungai (DAS Air Bengkulu)

Repositori Proyek Terpadu (PjBL) Mata Kuliah Teknologi Internet of Things (IoT) — **Kelompok 5** Prodi S1 Informatika FT UNIB.

## Pembagian Peran Tim Rekayasa (Kelompok 5)

1. **Device & Firmware Engineer:** [Hatta Boehtiawan Saputra(G1A024052)]
2. **Back-End & Data Engineer:** []
3. **Security & DevOps Engineer:** [Ayuni Salsyabilla Putri (G1A024096)]
4. **Dashboard/Front-End Engineer & PM:** []

## Spesifikasi Perangkat & Software Stack

- **Perangkat Keras (Simulasi Wokwi):** ESP32 DevKit-C V4, Sensor Ultrasonik HC-SR04 (Tinggi Air: `TRIG` GPIO 5, `ECHO` GPIO 18 dengan pembagi tegangan resistor 1kΩ & 2kΩ), 3 LED Indikator Status (`LED_HIJAU` GPIO 25, `LED_KUNING` GPIO 26, `LED_MERAH` GPIO 27 dengan resistor 220Ω), dan Buzzer Peringatan (`BUZZER_PIN` GPIO 33).
- **Software Stack:** VS Code + PlatformIO (Arduino C++ Non-Blocking `millis()`), Wokwi Simulator, MQTT (Eclipse Mosquitto), Python FastAPI, InfluxDB, Docker Compose, dan Grafana.

## Struktur Direktori Standar

- `/firmware` : Kode sumber PlatformIO & konfigurasi simulasi Wokwi (`diagram.json`, `wokwi.toml`, `src/main.cpp`).
- `/edge_gateway` : Layanan _edge gateway_ dan _local buffering_.
- `/backend_api` : Layanan RESTful API (FastAPI), _subscriber_ MQTT, dan skema basis data.
- `/docker` : Konfigurasi orkestrasi kontainer (`docker-compose.yml`).
- `/docs` : Laporan mingguan, proposal, diagram arsitektur, dan dokumen pengujian.
