# Manual Pengguna (User Manual)

Panduan resmi perakitan perangkat keras, pengunggahan firmware, pengoperasian sistem, serta penanganan kendala (*troubleshooting*) untuk **Sistem Peringatan Dini Banjir & Pemantau Laju Kenaikan Muka Air IoT**.

---

## 1. Daftar Perangkat Keras & Pemetaan Pin Fisik

Proyek ini mendukung modul sensor ultrasonik **HC-SR04 (4-pin)** maupun **HY-SRF05 (5-pin)** pada papan **DOIT ESP32 DevKit V1 (30-Pin)**.

| Komponen | Pin Komponen | Pin ESP32 (`config.h`) | Keterangan Rangkaian |
| :--- | :--- | :--- | :--- |
| **Ultrasonik** (`HC-SR04` / `HY-SRF05`) | `VCC` | `VIN` (5V) | Catu daya 5V dari USB ESP32 |
| | `TRIG` | `D5` (`GPIO 5`) | Sinyal pemicu pulsa 10 µs |
| | `ECHO` | `D18` (`GPIO 18`) | **Wajib** lewat pembagi tegangan `R1 = 1kΩ` seri & `R2 = 2kΩ` ke `GND` (menurunkan `5V → 3.33V`) |
| | `OUT` *(khusus HY-SRF05)* | — | **Biarkan kosong / tidak terhubung (NC)** |
| | `GND` | `GND` | Terhubung ke rel negatif (`GND`) bersama |
| **LED Hijau** (`AMAN`) | `+` (kaki panjang) / `-` (pendek) | `D25` (`GPIO 25`) / `GND` | Pasang seri resistor `220Ω` di sisi `+` (`D25`) |
| **LED Kuning** (`WASPADA`) | `+` (kaki panjang) / `-` (pendek) | `D26` (`GPIO 26`) / `GND` | Pasang seri resistor `220Ω` di sisi `+` (`D26`) |
| **LED Merah** (`BAHAYA`) | `+` (kaki panjang) / `-` (pendek) | `D27` (`GPIO 27`) / `GND` | Pasang seri resistor `220Ω` di sisi `+` (`D27`) |
| **Passive Buzzer** | `+` / `-` | `D33` (`GPIO 33`) / `GND` | Sinyal PWM `tone()` `1000 Hz` / `2000 Hz` |

> **Peringatan Keselamatan Rangkaian:** Selalu cabut kabel USB dari laptop saat memasang atau memindahkan kabel sensor, dan pastikan `VCC` (`5V`) tidak tertukar dengan `GND`.

---

## 2. Kalibrasi Ambang Batas & Skala Pengujian (`config.h`)

Pengaturan ambang batas berada pada [firmware/include/config.h](../firmware/include/config.h). Saat ini sistem dikalibrasi untuk **skala uji wadah/gelas (`20.0 cm`)**:

| Status | Indikator Lokal | Tinggi Air (`tinggi_air_cm`) | Jarak Sensor ke Permukaan (`jarak_cm`) |
| :--- | :--- | :--- | :--- |
| **AMAN** | LED Hijau menyala, Buzzer mati | `0.0 – 7.9 cm` | `> 12.0 cm` |
| **WASPADA** | LED Kuning menyala, Buzzer bip pelan (`1000 Hz`) | `8.0 – 13.9 cm` | `6.1 – 12.0 cm` |
| **BAHAYA** | LED Merah menyala, Buzzer bip cepat (`2000 Hz`) | `>= 14.0 cm` | `<= 6.0 cm` |

Jika ingin beralih ke **skala sungai / tiang pantau (`100 cm`)**, sesuaikan `TINGGI_SENSOR_CM`, `BATAS_WASPADA_CM`, dan `BATAS_BAHAYA_CM` pada `firmware/include/config.h`, `backend_api/app/alerting.py`, `backend_api/app/storage.py`, dan `dashboard/index.html`.

---

## 3. Build & Upload Firmware ESP32

1. Pastikan driver **USB-SERIAL CH340** sudah terpasang dan cek nomor port COM di Windows Device Manager (misalnya `COM5`).
2. Pastikan tidak ada program lain (Edge Gateway atau Serial Monitor) yang sedang membuka port `COM5`.
3. Kompilasi dan unggah firmware via PlatformIO:
   ```powershell
   pio run -d firmware
   pio run -d firmware -t upload --upload-port COM5
   ```
   *(Jika muncul `Connecting........` dan tidak lanjut otomatis, tekan dan tahan tombol **`BOOT`** pada ESP32 sampai proses `Writing...` berjalan, lalu lepaskan.)*
4. Saat ESP32 selesai booting, sistem menjalankan *self-test*: LED Hijau → Kuning → Merah berkedip bergantian diikuti 1× bunyi bip buzzer.

---

## 4. Menjalankan Sistem Pemantauan (Backend, Edge Gateway & Dashboard)

### 4.1 Persiapan Lingkungan Python (Sekali Saja)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend_api\requirements.txt -r edge_gateway\requirements.txt
```

### 4.2 Menjalankan Layanan (2 Terminal)
- **Terminal 1 — Backend FastAPI (`:8000`):**
  ```powershell
  $env:MQTT_ENABLED="false"
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend_api --host 127.0.0.1 --port 8000
  ```
- **Terminal 2 — Edge Gateway Bridge (`:8080`):**
  - **Mode Perangkat Fisik ESP32 (mis. `COM5`):**
    ```powershell
    $env:SERIAL_PORT="COM5"
    $env:MQTT_ENABLED="false"
    .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
    ```
  - **Mode Wokwi Simulator (port RFC2217 `4000`):**
    ```powershell
    .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py
    ```
  - **Mode Uji Lokal Tanpa Hardware (`--simulate`):**
    ```powershell
    .\.venv\Scripts\python.exe edge_gateway\wokwi_bridge.py --simulate
    ```

---

## 5. Menggunakan Dashboard SCADA Web

Buka browser dan akses **`http://127.0.0.1:8000/`** *(dokumentasi OpenAPI 3.1 tersedia di `http://127.0.0.1:8000/docs`)*.

1. **Panel KPI Utama:** Memantau `Tinggi Muka Air (cm)`, `Jarak HC-SR04 (cm & µs)`, `Laju Kenaikan (cm/menit)`, serta `Status Peringatan` + indikator LED/Buzzer aktif.
2. **Hidrograf & Penampang Wadah:** Menampilkan grafik deret waktu 60 sampel terakhir, garis batas `Waspada (8 cm)` dan `Bahaya (14 cm)`, serta estimasi waktu tiba ke ambang (*ETA*).
3. **Login Operator / Admin:** Klik **`Login Operator`** di kanan atas. Akun default pengembangan:
   - Operator: `operator` / `operator123` *(konfirmasi alert & kirim perintah remote)*
   - Admin: `admin` / `admin123` *(akses penuh termasuk kebijakan retensi)*
   - Viewer: `viewer` / `viewer123` *(hanya baca)*
4. **Konfirmasi Peringatan (*Acknowledge*) & Ekspor CSV:** Operator dapat menekan **`Ack`** pada peringatan aktif, membungkam buzzer lewat tombol remote jika mode MQTT aktif, serta mengunduh log telemetri lewat tombol **`Unduh CSV`** (`telemetri-banjir-hcsr04.csv`).

---

## 6. Deployment Produksi (Docker Compose)

Untuk menjalankan stack lengkap (**Eclipse Mosquitto mTLS + InfluxDB v2 + FastAPI + Grafana + Nginx HTTPS**) di server VPS, ikuti panduan rinci di [docker/DEPLOY_VPS.md](../docker/DEPLOY_VPS.md).

---

## 7. Penanganan Kendala Umum (Troubleshooting)

| Gejala | Penyebab Utama | Solusi Cepat |
| :--- | :--- | :--- |
| Sensor terasa panas saat dicolok | Kutub `VCC` dan `GND` terbalik atau IC sensor rusak/short internal | Segera cabut USB, periksa ulang urutan pin pada badan sensor, ganti unit sensor bila tetap panas saat polaritas benar. |
| Output selalu `sensor_timeout` | Target di zona buta `< 2 cm`, permukaan miring, atau kabel `TRIG`/`ECHO` longgar | Arahkan kedua transduser tegak lurus ke benda berjarak `3–20 cm`; cek koneksi `D5`, `D18`, dan resistor `1kΩ/2kΩ`. |
| `jarak_cm` terkunci di `0.2 cm` | Resistor `R2 (2kΩ)` ke `GND` terlepas sehingga `D18` menangkap imbas pulsa `TRIG` | Pastikan ujung bawah `R2 (2kΩ)` menancap erat di jalur `GND` yang terhubung ke pin `GND` ESP32. |
| Gagal membuka `COM5` (`Access Denied`) | Port serial sedang dipakai Edge Gateway atau Serial Monitor | Hentikan proses `wokwi_bridge.py` / Serial Monitor sebelum melakukan `pio run -t upload` atau pembacaan serial baru. |
| Gagal upload (`Failed to connect to ESP32`) | Papan ESP32 tidak masuk mode *bootloader* otomatis | Tekan dan tahan tombol **`BOOT`** di papan ESP32 saat `Connecting...`, lepaskan setelah proses penulisan (`Writing...`) mulai. |
