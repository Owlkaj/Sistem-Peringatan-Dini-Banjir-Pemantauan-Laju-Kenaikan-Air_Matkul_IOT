# Laporan Pengujian End-to-End (E2E) & Verifikasi Sistem

Dokumen ini merangkum seluruh hasil pengujian terverifikasi yang dijalankan langsung pada kode sumber dan konfigurasi repositori.

---

## 1. Ringkasan Status Verifikasi Komponen

| Komponen | Metode Verifikasi | Hasil Aktual | Status |
| :--- | :--- | :--- | :---: |
| **Firmware ESP32 Multi-Sensor** | `pio.exe run -d D:\jhk\iot\firmware` | `[SUCCESS] Took 89.00 seconds` — RAM `15.0%` (49.252 B), Flash `89.9%` (1.177.983 B), `firmware.bin` & `firmware.elf` terbangun | **LULUS** |
| **Backend API & Pipeline Ingestion** | `pytest backend_api/tests/test_e2e.py -v` | **`5 passed`** dalam `2.02 detik` | **LULUS** |
| **Spesifikasi OpenAPI 3.1** | Inspeksi `app.openapi()` & ekspor [docs/openapi.json](file:///d:/jhk/iot/docs/openapi.json) | Versi **`3.1.0`**, total **`13` endpoint/path** terdaftar | **LULUS** |
| **Kinerja Komunikasi & Buffer Recovery** | `python edge_gateway/benchmark_comm.py --local-test --count 50` | 0% *packet loss*, MQTT QoS 1 mean `0.24 ms`, HTTP REST mean `5.02 ms`, *buffer recovery* **100.0%** (20/20 paket) | **LULUS** |
| **Konfigurasi Docker Compose Stack** | `docker compose -f docker/docker-compose.yml --env-file docker/.env.example config -q` | Exit code `0`, tidak ada error maupun warning sintaks | **LULUS** |
| **Sertifikat TLS / mTLS** | `generate_certs.ps1` + `openssl verify -CAfile ca.crt ...` | `server.crt: OK`, `client-esp32.crt: OK`, `client-gateway.crt: OK`, `client-backend.crt: OK` | **LULUS** |

---

## 2. Rincian Skenario Pengujian Otomatis (`backend_api/tests/test_e2e.py`)

| No | Nama Kasus Uji (`test_e2e.py`) | Cakupan yang Diverifikasi | Hasil |
| :-: | :--- | :--- | :---: |
| 1 | `test_openapi_31_and_health` | Memastikan `openapi == "3.1.0"`, ketersediaan path `/api/v1/telemetry/ingest`, `/api/v1/analytics/summary`, `/api/v1/storage/retention/apply`, dan status `/health == "ok"`. | **PASSED** |
| 2 | `test_jwt_authentication_and_rbac` | Login salah $\rightarrow$ `401`; login `viewer` & `admin` berhasil; `viewer` ditolak mengakses `/storage/retention/apply` (`403`); `admin` diizinkan (`200`). | **PASSED** |
| 3 | `test_end_to_end_multisensor_ingest_alerts_analytics_and_ack` | Ingest tanpa token/API key ditolak (`401`); ingest 3 paket progresif (HC-SR04 + DHT22) dari `AMAN` $\rightarrow$ `WASPADA` $\rightarrow$ `BAHAYA` + laju `35.0 cm/mnt` + suhu `36.0 C`; verifikasi `/telemetry/latest`, `/history`, `/analytics/summary`, pemicuan 4 kategori alert (`LEVEL_WASPADA`, `LEVEL_BAHAYA`, `RATE_OF_RISE_ANOMALY`, `HIGH_AMBIENT_TEMP`), konfirmasi `ack` oleh `operator`, serta dispatch perintah `mute_buzzer`. | **PASSED** |
| 4 | `test_retention_policy_purges_old_raw_and_keeps_hourly_agg` | Memasukkan 1 baris data berusia 45 hari dan 1 baris data baru; menjalankan retensi (`raw_days=30`); memastikan 1 data lama terhapus (`purged_raw_rows == 1`) sementara bucket agregasi per jam tetap tersimpan (`total_hourly_buckets >= 2`). | **PASSED** |
| 5 | `test_edge_gateway_sqlite_store_and_forward_recovery` | Menyimpan 5 paket telemetri ke `LocalBufferStore` saat offline, membaca batch FIFO, mengirim ke API `/ingest` (`201 Created`), lalu menghapus baris dari buffer hingga sisa `0`. | **PASSED** |

---

## 3. Kesesuaian Terhadap Seluruh Target Deliverable

1. **Proposal & Desain Awal:** Terdokumentasi di [01-proposal-perancangan.md](file:///d:/jhk/iot/docs/01-proposal-perancangan.md) dan naskah presentasi di [02-pitching-7-menit.md](file:///d:/jhk/iot/docs/02-pitching-7-menit.md).
2. **Target Minggu 9:** Firmware multi-sensor (`HC-SR04` + `DHT22`) non-blocking (`millis()`), Edge Gateway SQLite *store-and-forward*, protokol MQTT + HTTP REST fallback, desain topik & payload ([03-desain-topik-mqtt-dan-payload.md](file:///d:/jhk/iot/docs/03-desain-topik-mqtt-dan-payload.md)), dan eksperimen benchmark komunikasi ([04-laporan-eksperimen-komunikasi.md](file:///d:/jhk/iot/docs/04-laporan-eksperimen-komunikasi.md)).
3. **Target Akhir (Final):** RESTful API OpenAPI 3.1 ([openapi.json](file:///d:/jhk/iot/docs/openapi.json)), penyimpanan *time-series* dengan kebijakan retensi & agregasi, stack Docker Compose siap VPS ([DEPLOY_VPS.md](file:///d:/jhk/iot/docker/DEPLOY_VPS.md)), TLS/mTLS + ACL + JWT + STRIDE ([05-threat-model-stride-keamanan.md](file:///d:/jhk/iot/docs/05-threat-model-stride-keamanan.md)), Dashboard Dark Slate dengan alerting & analitik ([dashboard/index.html](file:///d:/jhk/iot/dashboard/index.html)), dan laporan uji E2E ini.
