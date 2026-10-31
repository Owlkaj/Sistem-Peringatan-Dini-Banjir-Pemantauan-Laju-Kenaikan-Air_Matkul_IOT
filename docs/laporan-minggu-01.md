# Laporan Praktikum Minggu 1 & Spesifikasi Awal Proyek IoT

**Kelompok:** Kelompok 5 — Prodi S1 Informatika FT UNIB  
**Judul Proyek:** Sistem Peringatan Dini Banjir & Pemantauan Laju Kenaikan Muka Air Sungai (_Rate-of-Rise Anomaly_) Berbasis IoT pada DAS Air Bengkulu (Studi Kasus A)

---

## BAGIAN A: Pemilihan Sensor, Aktuator, dan Software Stack Proyek

### 1. Pemilihan Perangkat Keras (Perception & Device Layer)

| Komponen                      | Peran pada Sistem                  | Alasan Pemilihan Teknis & Ekonomis                                                                                                                                               |
| :---------------------------- | :--------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **ESP32 DevKit V1**           | Mikrokontroler Utama (_Edge Node_) | Memiliki dual-core 240 MHz, 520 KB SRAM, Wi-Fi & BLE terintegrasi, mendukung pemrograman _non-blocking_ (`millis()`), _deep sleep_, serta harga terjangkau.                      |
| **Sensor Ultrasonik HC-SR04** | Sensor 1 (Tinggi Muka Air Sungai)  | Mengukur jarak pantulan gelombang ultrasonik ke permukaan air tanpa kontak langsung dengan lumpur sungai; mudah dikalibrasi untuk menghitung laju kenaikan air (_rate-of-rise_). |
| **Sensor DHT22 (AM2302)**     | Sensor 2 (Suhu & Kelembapan Udara) | Akurasi pembacaan suhu dan kelembapan udara lebih presisi dibanding DHT11 sebagai indikator cuaca ekstrem di sekitar pos pantau sungai.                                          |
| **Layar OLED SSD1306 I2C**    | Indikator Visual Lokal             | Menampilkan tinggi air, laju kenaikan, suhu, dan status siaga secara langsung di pos pantau hanya dengan 2 pin komunikasi data I2C (`SDA` & `SCL`).                              |
| **Buzzer & LED Merah**        | Aktuator Peringatan Lokal          | Memberikan peringatan dini suara (sirene) dan visual secara instan di lokasi ketika tinggi air melewati batas bahaya atau naik >= 15 cm secara mendadak.                         |
| **Pushbutton Darurat**        | Input Interupsi Manual             | Memungkinkan petugas pos pantau mengaktifkan mode pengiriman data siaga cepat (`500 ms`) secara manual.                                                                          |

### 2. Spesifikasi Tumpukan Perangkat Lunak (Software Stack End-to-End)

- **IDE & Simulator:** Visual Studio Code, PlatformIO IDE (Framework Arduino C++), dan Wokwi Simulator.
- **Pustaka Firmware:** `DHT sensor library`, `Adafruit Unified Sensor`, `ArduinoJson`, `Adafruit GFX`, dan `Adafruit SSD1306`.
- **Protokol & Middleware (Tahap Lanjutan):** Protokol MQTT (Broker Eclipse Mosquitto), RESTful API dengan Python FastAPI, dan kontainerisasi Docker Compose.
- **Basis Data & Visualisasi (Tahap Lanjutan):** InfluxDB (_Time-Series Database_), Dashboard Grafana _real-time_, dan Bot Telegram _alerting_.
- **Tata Kelola Kode:** Git dan GitHub dengan struktur 5 direktori standar.

---

## BAGIAN B: Lembar Pengamatan Eksperimen 3 (Blocking vs Non-Blocking)

### 3.1 Tabel Pengamatan Eksperimen 3

| Parameter Uji                                      | Mode Blocking (`delay(2000)`)                                                                                                                                                                                                          | Mode Non-Blocking (`millis()`)                                                                                                                                                                                                             | Kesimpulan Teknis                                                                                              |
| :------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------- |
| **1. Rata-rata Jeda Respons Tombol Darurat (ms)**  | Sangat lambat (berkisar **1.000 ms – 2.000 ms** tergantung kapan tombol ditekan di tengah siklus `delay`).                                                                                                                             | Sangat cepat / instan (**< 50 ms**, langsung terdeteksi pada siklus `loop()` berikutnya).                                                                                                                                                  | Mode _non-blocking_ (`millis()`) menjaga CPU tetap responsif tanpa menghentikan eksekusi program.              |
| **2. Keberhasilan Deteksi 5 Tekanan Tombol Cepat** | **Gagal sebagian besar** (hanya **1 dari 5** tekanan yang terdeteksi karena CPU berhenti selama 2.000 ms).                                                                                                                             | **Berhasil 100%** (**5 dari 5** tekanan tombol terdeteksi seluruhnya secara akurat).                                                                                                                                                       | Penggunaan `delay()` menyebabkan mikrokontroler kehilangan _event_ interupsi/input penting selama masa tunggu. |
| **3. Contoh Keluaran JSON saat Suhu = 35°C**       | `{"device_id":"esp32-unib-kel05","seq":5,"uptime_ms":10012,"mode":"blocking","interval_ms":2000,"water_level_cm":100.00,"rate_of_rise_cm":0.00,"temp_c":35.00,"hum_pct":78.00,"ror_anomaly":false,"status_siaga":"AMAN","alert":true}` | `{"device_id":"esp32-unib-kel05","seq":5,"uptime_ms":10004,"mode":"non-blocking","interval_ms":2000,"water_level_cm":100.00,"rate_of_rise_cm":0.00,"temp_c":35.00,"hum_pct":78.00,"ror_anomaly":false,"status_siaga":"AMAN","alert":true}` | Pada suhu 35°C (>= 32°C), atribut `"alert"` berubah menjadi `true` dan LED indikator menyala pada kedua mode.  |

---

## BAGIAN C: Jawaban Pertanyaan Analisis Praktikum Minggu 1 (Level C1–C6)

### 1. [C1 — Mengingat] Fungsi Berkas `platformio.ini`, `wokwi.toml`, dan `diagram.json`

- **`platformio.ini`:** Berkas konfigurasi utama proyek PlatformIO yang mendefinisikan platform mikrokontroler (`espressif32`), tipe papan (`esp32doit-devkit-v1`), _framework_ (`arduino`), kecepatan _Serial Monitor_ (`115200`), serta daftar pustaka eksternal (`lib_deps`) yang diunduh otomatis.
- **`wokwi.toml`:** Berkas konfigurasi jembatan yang mengarahkan ekstensi Wokwi Simulator ke lokasi berkas biner hasil kompilasi PlatformIO (`firmware.bin` dan `firmware.elf`) di dalam folder `.pio/build/`.
- **`diagram.json`:** Berkas skema rangkaian virtual berformat JSON yang mendefinisikan daftar komponen perangkat keras (`parts`), posisi tata letak visual, serta jalur pengabelan antar-pin (`connections`) pada simulator Wokwi.

### 2. [C2 — Memahami] Alasan `.pio/` dan `.env` Wajib Masuk ke `.gitignore`

- **Direktori `.pio/`:** Berisi berkas biner hasil kompilasi (`firmware.bin`, `firmware.elf`), _cache object files_, dan pustaka unduhan yang ukurannya sangat besar serta spesifik terhadap mesin lokal. Jika ikut di-_commit_, ukuran repositori Git akan membengkak dan memicu konflik _merge_ antar-anggota tim.
- **Berkas `.env`:** Menyimpan kredensial rahasia seperti _password_ Wi-Fi, _token_ API, kunci akses _broker_ MQTT, atau kredensial basis data. Memasukkannya ke `.gitignore` mencegah kebocoran data sensitif ke repositori publik.

### 3. [C3 — Menerapkan] Perhitungan Ukuran Payload JSON dan Kuota Bulanan

- **Ukuran 1 Baris Payload JSON Standar Eksperimen 3:**
  Contoh baris keluaran fungsi `kirimTelemetriJson()` standar:
  `{"device_id":"esp32-unib-node01","seq":1,"uptime_ms":2000,"mode":"non-blocking","temp_c":35.00,"hum_pct":78.00,"alert":true}`
  Panjang karakter teks = **124 karakter (124 byte)**, ditambah karakter baris baru `\r\n` (2 byte) dari `Serial.println()` = **126 byte per paket**.
- **Total Pengiriman Selama 30 Hari (Interval 2 Detik Tanpa Henti):**
  - Paket per menit = $60 / 2 = 30\text{ paket}$
  - Paket per hari = $30 \times 60 \times 24 = 43.200\text{ paket/hari}$
  - Paket per 30 hari = $43.200 \times 30 = 1.296.000\text{ paket/bulan}$
- **Total Kuota Data Bulanan:**
  $$1.296.000\text{ paket} \times 126\text{ byte} = 163.296.000\text{ byte} \approx \mathbf{163,30\text{ MB}} \text{ (atau } \mathbf{155,73\text{ MiB}}\text{)}$$

### 4. [C4 — Menganalisis] Mengapa `delay(2000)` Menyebabkan Tombol Darurat Tidak Terdeteksi

Fungsi `delay(2000)` bersifat _blocking_, artinya instruksi tersebut menghentikan seluruh siklus kerja CPU mikrokontroler selama 2.000 ms penuh. Selama periode jeda tersebut, fungsi `loop()` tidak berputar sehingga baris kode `digitalRead(PIN_TOMBOL_DARURAT)` tidak dieksekusi sama sekali. Akibatnya, penekanan tombol yang terjadi saat CPU sedang berhenti di dalam `delay(2000)` akan terlewatkan dan tidak terdeteksi.

### 5. [C5 — Mengevaluasi] Perbandingan `ArduinoJson` (`JsonDocument`) vs `Serial.printf()` Manual

- **Kelebihan `ArduinoJson` (`JsonDocument`):** Mengelola alokasi memori secara aman dan terukur, mencegah _buffer overflow_, otomatis menangani karakter khusus (_escaping_) serta pemformatan struktur JSON yang valid, dan sangat mudah dipelihara ketika jumlah atribut sensor bertambah banyak atau bersarang (_nested_). Kekurangannya adalah membutuhkan sedikit tambahan memori Flash/RAM untuk memuat pustaka.
- **Kelebihan & Kekurangan `Serial.printf()` Manual:** Lebih ringan untuk struktur teks yang sangat pendek dan statis, namun sangat rawan kesalahan penulisan tanda kutip/koma (_syntax error_ JSON), berisiko mengalami _buffer overflow_ jika ukuran _string_ melampaui kapasitas penyangga, serta sulit dipelihara pada sistem multi-sensor yang kompleks.

### 6. [C6 — Mencipta] Modifikasi Kode untuk Pengubahan Interval Otomatis (`2000 ms` <-> `500 ms`)

Modifikasi dilakukan dengan mengganti konstanta statis menjadi variabel dinamis `unsigned long intervalTelemetriMs = 2000;` dan menambahkan variabel _toggle_ `bool modeDaruratManual = false;` pada blok pembacaan tombol darurat di dalam `loop()`:

```cpp
bool statusTombol = digitalRead(PIN_TOMBOL_DARURAT);
if (statusTombol == LOW && statusTombolSebelumnya == HIGH) {
  modeDaruratManual = !modeDaruratManual;
  intervalTelemetriMs = modeDaruratManual ? 500 : 2000;
  digitalWrite(PIN_LED_ALERT, !digitalRead(PIN_LED_ALERT));
  Serial.printf("{\"event\":\"emergency_button\",\"pressed_at_ms\":%lu,\"interval_ms\":%lu}\n",
                millis(), intervalTelemetriMs);
  delay(50); // Debounce singkat
}
statusTombolSebelumnya = statusTombol;
```
