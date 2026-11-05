# Laporan Praktikum Minggu 1 & Spesifikasi Awal Proyek IoT

**Kelompok:** Kelompok 5 — Prodi S1 Informatika FT UNIB  
**Judul Proyek:** Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air Sungai (_Rate-of-Rise Anomaly_) Berbasis IoT pada DAS Air Bengkulu (Studi Kasus A)

---

## BAGIAN A: Pemilihan Sensor, Aktuator, dan Software Stack Proyek

### 1. Pemilihan Perangkat Keras (Perception & Device Layer)

| Komponen                             | Pin / Konfigurasi                  | Peran pada Sistem                   | Alasan Pemilihan Teknis & Ekonomis                                                                                                                                               |
| :----------------------------------- | :--------------------------------- | :---------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **ESP32 DevKit-C V4**                | Mikrokontroler Utama               | _Edge Node_ & Pemroses Data         | Memiliki dual-core 240 MHz, 520 KB SRAM, Wi-Fi & BLE terintegrasi, mendukung pemrograman _non-blocking_ (`millis()`), serta harga terjangkau.                                    |
| **Sensor Ultrasonik HC-SR04**        | `TRIG`: GPIO 5, `ECHO`: GPIO 18    | Sensor Tinggi Muka Air Sungai       | Mengukur jarak pantulan gelombang ultrasonik ke permukaan air (tinggi sensor `100 cm`) tanpa kontak langsung dengan air/lumpur; menghitung laju kenaikan air (_rate-of-rise_).    |
| **Rangkaian Pembagi Tegangan**       | Resistor `1 kΩ` & `2 kΩ` (GPIO 18) | Proteksi Tegangan Pin `ECHO`        | Menurunkan sinyal keluaran `ECHO` 5V dari HC-SR04 menjadi ~3,3V agar aman bagi pin GPIO ESP32.                                                                                   |
| **3x LED Indikator + Resistor 220Ω** | Hijau (25), Kuning (26), Merah (27)| Indikator Visual Status 3 Level     | Memberikan indikator visual langsung di lokasi untuk status **AMAN** (Hijau), **WASPADA** (Kuning, $\ge 40\text{ cm}$), dan **BAHAYA** (Merah, $\ge 70\text{ cm}$).              |
| **Active/Passive Buzzer**            | `BUZZER_PIN`: GPIO 33              | Aktuator Peringatan Suara (Sirene)  | Menghasilkan pola bunyi berbeda secara _non-blocking_: bip lambat (`1000 Hz`) saat **WASPADA** dan bip cepat terus-menerus (`2000 Hz`) saat **BAHAYA** atau kenaikan air cepat.  |

### 2. Parameter Logika Deteksi Banjir & Laju Kenaikan (`sketch.ino` / `main.cpp`)

- **Tinggi Pemasangan Sensor (`TINGGI_SENSOR_CM`):** `100.0 cm` dari dasar sungai.
- **Batas Waspada (`BATAS_WASPADA_CM`):** `40.0 cm` (Status naik ke `WASPADA`).
- **Batas Bahaya (`BATAS_BAHAYA_CM`):** `70.0 cm` (Status naik ke `BAHAYA`).
- **Batas Laju Kenaikan Cepat (`LAJU_CEPAT_CM_MENIT`):** `30.0 cm/menit` dihitung dari 5 sampel terakhir (`JUMLAH_SAMPEL = 5`, interval baca `1000 ms`). Jika laju $\ge 30\text{ cm/menit}$ dan status belum `BAHAYA`, level status otomatis dinaikkan 1 tingkat lebih awal sebagai peringatan dini.

### 3. Spesifikasi Tumpukan Perangkat Lunak (Software Stack End-to-End)

- **IDE & Simulator:** Visual Studio Code, PlatformIO IDE (Framework Arduino C++), dan Wokwi Simulator.
- **Protokol & Middleware (Tahap Lanjutan):** Protokol MQTT (Broker Eclipse Mosquitto), RESTful API dengan Python FastAPI, dan kontainerisasi Docker Compose.
- **Basis Data & Visualisasi (Tahap Lanjutan):** InfluxDB (_Time-Series Database_), Dashboard Grafana _real-time_, dan Bot Telegram _alerting_.
- **Tata Kelola Kode:** Git dan GitHub dengan struktur 5 direktori standar.

---

## BAGIAN B: Lembar Pengamatan Eksperimen 3 (Blocking vs Non-Blocking)

### 3.1 Tabel Pengamatan Eksperimen 3

| Parameter Uji                                      | Mode Blocking (`delay(2000)`)                                                                                                                                                                                                          | Mode Non-Blocking (`millis()`)                                                                                                                                                                                                             | Kesimpulan Teknis                                                                                              |
| :------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------- |
| **1. Rata-rata Jeda Respons Aktuator/Tombol (ms)** | Sangat lambat (berkisar **1.000 ms – 2.000 ms** tergantung kapan interupsi terjadi di tengah siklus `delay`).                                                                                                                          | Sangat cepat / instan (**< 50 ms**, langsung dieksekusi pada siklus `loop()` berikutnya, termasuk pola bip `updateBuzzer()`).                                                                                                              | Mode _non-blocking_ (`millis()`) menjaga CPU tetap responsif tanpa menghentikan eksekusi program.              |
| **2. Keberhasilan Deteksi 5 Tekanan Tombol Cepat** | **Gagal sebagian besar** (hanya **1 dari 5** tekanan yang terdeteksi karena CPU berhenti selama 2.000 ms).                                                                                                                             | **Berhasil 100%** (**5 dari 5** tekanan tombol terdeteksi seluruhnya secara akurat).                                                                                                                                                       | Penggunaan `delay()` menyebabkan mikrokontroler kehilangan _event_ interupsi/input penting selama masa tunggu. |
| **3. Contoh Keluaran Serial Monitor**              | `Tinggi air: 45.0 cm \| Laju: 32.0 cm/menit \| Status: BAHAYA`                                                                                                                                                                         | `Tinggi air: 45.0 cm \| Laju: 32.0 cm/menit \| Status: BAHAYA`                                                                                                                                                                             | Pada mode _non-blocking_, pembacaan sensor berjalan tiap `1000 ms` sementara `updateBuzzer()` berjalan mulus.  |

