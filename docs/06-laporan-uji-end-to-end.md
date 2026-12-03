# Laporan Pengujian End-to-End (E2E) & Verifikasi Sistem

Dokumen ini merangkum seluruh hasil pengujian terverifikasi yang dijalankan langsung pada perangkat keras fisik (`COM5`), kode sumber, antarmuka dashboard, serta konfigurasi kontainer repositori.

---

## 1. Ringkasan Status Verifikasi Komponen

| Komponen | Metode Verifikasi | Hasil Aktual | Status |
| :--- | :--- | :--- | :---: |
| **Firmware ESP32 (HC-SR04 / HY-SRF05)** | `pio run -d firmware` | `[SUCCESS]` — RAM **`9.5%`** (30.984 B), Flash **`35.5%`** (465.215 B), `firmware.bin` & `firmware.elf` terbangun | **LULUS** |
| **Uji Perangkat Fisik (`COM5` + HY-SRF05)** | Pembacaan serial `115200 baud` skala wadah `20 cm` | Transisi **AMAN (`6.4 cm` / `4.1 cm`)** ↔ **WASPADA (`10.8 cm`)** ↔ **BAHAYA (`14.1–14.4 cm`)** & LED/Buzzer aktif real-time | **LULUS** |
| **Integrasi Gateway → Backend → Dashboard** | `wokwi_bridge.py` (`SERIAL_PORT=COM5`) + FastAPI `:8000` | Aliran JSON `COM5` masuk ke `/api/v1/telemetry/latest` (`http_ok: true`, `buffer_pending: 0`) | **LULUS** |
| **Validasi Dashboard Web (`dashboard/index.html`)** | `node --check` pada skrip inline | Exit code `0`, 4 kartu KPI khusus HC-SR04 aktif, sintaks JavaScript valid | **LULUS** |
| **Backend API & Pipeline Ingestion** | `.\.venv\Scripts\python.exe -m pytest backend_api\tests\test_e2e.py -v` | **`5 passed`** (seluruh skenario CRUD, RBAC, alert, retensi, dan buffer recovery lulus) | **LULUS** |
| **Spesifikasi OpenAPI 3.1** | Inspeksi `app.openapi()` & ekspor [openapi.json](openapi.json) | Versi **`3.1.0`**, total **`13` endpoint/path** terdaftar | **LULUS** |
| **Kinerja Komunikasi & Buffer Recovery** | `python edge_gateway/benchmark_comm.py --local-test --count 50` | 0% *packet loss*, MQTT QoS 1 mean `0.24 ms`, HTTP REST mean `5.02 ms`, *buffer recovery* **100.0%** (20/20 paket) | **LULUS** |
| **Konfigurasi Docker Compose Stack** | `docker compose -f docker/docker-compose.yml --env-file docker/.env.example config -q` | Exit code `0`, tidak ada error maupun warning sintaks | **LULUS** |
| **Sertifikat TLS / mTLS** | `generate_certs.ps1` + `openssl verify -CAfile ca.crt ...` | `server.crt: OK`, `client-esp32.crt: OK`, `client-gateway.crt: OK`, `client-backend.crt: OK` | **LULUS** |

---

## 2. Rincian Skenario Pengujian Otomatis (`backend_api/tests/test_e2e.py`)

| No | Nama Kasus Uji (`test_e2e.py`) | Cakupan yang Diverifikasi | Hasil |
| :-: | :--- | :--- | :---: |
| 1 | `test_openapi_31_and_health` | Memastikan `openapi == "3.1.0"`, ketersediaan path `/api/v1/telemetry/ingest`, `/api/v1/analytics/summary`, `/api/v1/storage/retention/apply`, dan status `/health == "ok"`. | **PASSED** |
| 2 | `test_jwt_authentication_and_rbac` | Login salah $\rightarrow$ `401`; login `viewer` & `admin` berhasil; `viewer` ditolak mengakses `/storage/retention/apply` (`403`); `admin` diizinkan (`200`). | **PASSED** |
| 3 | `test_end_to_end_multisensor_ingest_alerts_analytics_and_ack` | Ingest tanpa token/API key ditolak (`401`); ingest 3 paket progresif dari `AMAN` $\rightarrow$ `WASPADA` $\rightarrow$ `BAHAYA` + laju `35.0 cm/mnt`; verifikasi `/telemetry/latest`, `/history`, `/analytics/summary`, pemicuan kategori alert, konfirmasi `ack` oleh `operator`, serta dispatch perintah. | **PASSED** |
| 4 | `test_retention_policy_purges_old_raw_and_keeps_hourly_agg` | Memasukkan 1 baris data berusia 45 hari dan 1 baris data baru; menjalankan retensi (`raw_days=30`); memastikan 1 data lama terhapus (`purged_raw_rows == 1`) sementara bucket agregasi per jam tetap tersimpan (`total_hourly_buckets >= 2`). | **PASSED** |
| 5 | `test_edge_gateway_sqlite_store_and_forward_recovery` | Menyimpan 5 paket telemetri ke `LocalBufferStore` saat offline, membaca batch FIFO, mengirim ke API `/ingest` (`201 Created`), lalu menghapus baris dari buffer hingga sisa `0`. | **PASSED** |

---

## 3. Hasil Pengujian Perangkat Fisik (`COM5`, Skala Wadah 20 cm)

Pengujian dilakukan langsung pada papan **DOIT ESP32 DevKit V1 (30-Pin)** terhubung ke sensor **HY-SRF05** (pembagi tegangan `1kΩ/2kΩ`), 3 LED indikator (`220Ω`), dan Passive Buzzer melalui port `COM5` (`115200 baud`).

| Seq | Jarak Sensor (`jarak_cm`) | Tinggi Air (`tinggi_air_cm`) | Laju (`cm/menit`) | Status | Respons Perangkat Keras |
| :-: | ---: | ---: | ---: | :---: | :--- |
| `#1` | `13.6 cm` | `6.4 cm` | `0.0` (`STABIL`) | **AMAN** | LED Hijau menyala, Buzzer mati |
| `#2` | `5.9 cm` | `14.1 cm` | `+407.2` (`NAIK CEPAT!`) | **BAHAYA** | LED Merah menyala + Buzzer bip cepat `2000 Hz` |
| `#3` | `5.6 cm` | `14.4 cm` | `+224.0` (`NAIK CEPAT!`) | **BAHAYA** | LED Merah menyala + Buzzer bip cepat `2000 Hz` |
| `#4` | `15.8 cm` | `4.2 cm` | `-42.2` (`SURUT`) | **AMAN** | LED Hijau menyala, Buzzer mati |
| `#6` | `9.2 cm` | `10.8 cm` | `-50.1` (`SURUT`) | **WASPADA** | LED Kuning menyala + Buzzer bip pelan `1000 Hz` |
| `#7` | `9.1 cm` | `10.9 cm` | `-52.2` (`SURUT`) | **WASPADA** | LED Kuning menyala + Buzzer bip pelan `1000 Hz` |

---

## 4. Kelengkapan Deliverable Repositori Final

1. **Proposal & Desain Awal (M1):** [01-proposal-perancangan.md](01-proposal-perancangan.md) dan naskah presentasi di [02-pitching-7-menit.md](02-pitching-7-menit.md).
2. **Layer Perangkat & Protokol (M2):** Firmware ESP32 non-blocking ([main.cpp](../firmware/src/main.cpp)), Edge Gateway SQLite *store-and-forward* ([wokwi_bridge.py](../edge_gateway/wokwi_bridge.py)), protokol MQTT + HTTP REST fallback, desain topik & payload ([03-desain-topik-mqtt-dan-payload.md](03-desain-topik-mqtt-dan-payload.md)), dan benchmark komunikasi ([04-laporan-eksperimen-komunikasi.md](04-laporan-eksperimen-komunikasi.md)).
3. **Cloud, Keamanan & Dashboard (M3):** RESTful API OpenAPI 3.1 ([openapi.json](openapi.json)), retensi 30d/365d, stack Docker Compose siap VPS ([DEPLOY_VPS.md](../docker/DEPLOY_VPS.md)), TLS/mTLS + ACL + JWT + STRIDE ([05-threat-model-stride-keamanan.md](05-threat-model-stride-keamanan.md)), dan Dashboard SCADA ([dashboard/index.html](../dashboard/index.html)).
4. **Repositori Final (M4):** [README.md](../README.md), [LICENSE](../LICENSE), Manual Pengguna ([07-manual-pengguna.md](07-manual-pengguna.md)), Diagram C4 ([08-diagram-arsitektur-c4.md](08-diagram-arsitektur-c4.md)), dan laporan uji E2E ini.
