# Dek Slide & Naskah Presentasi Pitching (Durasi 7 Menit)

**Judul Proyek:** Sistem Peringatan Dini Banjir & Pemantau Laju Kenaikan Air Sungai (DAS Air Bengkulu)  
**Tim:** Kelompok 5 — S1 Informatika FT UNIB  

---

## Ringkasan Alokasi Waktu (Total: 7 Menit 00 Detik)

| Segmen | Slide | Durasi | Kumulatif |
| :--- | :---: | :---: | :---: |
| Pembuka & Latar Belakang Masalah | Slide 1–2 | 01:00 | 00:00 – 01:00 |
| Solusi & Arsitektur 5-Layer | Slide 3–4 | 01:30 | 01:00 – 02:30 |
| Perangkat Keras, Protokol & Keamanan | Slide 5–6 | 01:30 | 02:30 – 04:00 |
| Demo Live / Hasil Eksperimen & Dashboard | Slide 7–8 | 02:00 | 04:00 – 06:00 |
| Anggaran (BoM), Roadmap & Penutup | Slide 9 | 01:00 | 06:00 – 07:00 |

---

## Rancangan Konten Slide & Naskah Pembicara

### Slide 1 — Judul & Identitas Tim `(00:00 – 00:20)`
- **Isi Slide:** Judul proyek, lokasi studi kasus (DAS Air Bengkulu), nama anggota Kelompok 5 dan pembagian peran.
- **Naskah:** *"Selamat pagi/siang Bapak/Ibu dosen penguji. Kami dari Kelompok 5 S1 Informatika FT UNIB mempersembahkan sistem peringatan dini banjir dan pemantau laju kenaikan muka air sungai berbasis IoT untuk studi kasus DAS Air Bengkulu."*

### Slide 2 — Masalah Lapangan & Mitra `(00:20 – 01:00)`
- **Isi Slide:** 3 masalah utama (pengukuran papan duga manual, tidak ada deteksi *rate-of-rise* kenaikan mendadak, jaringan terputus saat cuaca ekstrem) + mitra pos pantau BPBD.
- **Naskah:** *"Di DAS Air Bengkulu, luapan banjir sering datang tiba-tiba dari kiriman air hulu. Pemantauan manual tidak cukup cepat memberi waktu evakuasi. Oleh karena itu, sistem kami tidak hanya membaca tinggi air, tetapi juga menghitung laju kenaikan air per menit untuk mendeteksi anomali sejak dini."*

### Slide 3 — Solusi & Klasifikasi 3 Level Peringatan `(01:00 – 01:45)`
- **Isi Slide:** Tabel ambang batas (`AMAN` < 40 cm, `WASPADA` 40–69.9 cm, `BAHAYA` >= 70 cm) + deteksi `NAIK CEPAT!` ($\ge 30\text{ cm/menit}$) + kondisi cuaca `DHT22`.
- **Naskah:** *"Kami membagi status risiko ke dalam tiga level tegas: Aman (LED Hijau), Waspada (LED Kuning dengan bip lambat 1000 Hz), dan Bahaya (LED Merah dengan bip cepat 2000 Hz), dilengkapi pemantauan suhu dan kelembaban pos pantau menggunakan DHT22."*

### Slide 4 — Arsitektur Berlapis & Multi-Protokol `(01:45 – 02:30)`
- **Isi Slide:** Diagram arsitektur 5-layer (*ESP32 Multi-Sensor $\rightarrow$ Edge Gateway SQLite Buffer $\rightarrow$ MQTT TLS & HTTP REST $\rightarrow$ FastAPI + InfluxDB $\rightarrow$ Dashboard & Grafana*).
- **Naskah:** *"Arsitektur kami dirancang dalam lima lapisan. ESP32 berjalan non-blocking dengan millis(), mengirim data melalui MQTT sebagai protokol utama dan HTTP REST sebagai fallback. Di sisi lapangan, Edge Gateway dilengkapi buffer SQLite agar nol data hilang saat koneksi terputus."*

### Slide 5 — Keamanan Berlapis (Security-by-Design) `(02:30 – 03:15)`
- **Isi Slide:** TLS 1.2+/mTLS port 8883, ACL Mosquitto per topik, JWT RBAC (`admin`, `operator`, `viewer`), validasi Pydantic, dan Threat Model STRIDE.
- **Naskah:** *"Karena sistem menyangkut keselamatan publik, aspek keamanan menjadi prioritas. Komunikasi broker dienkripsi dengan Mutual TLS dan dibatasi dengan ACL per perangkat, sementara REST API dilindungi JWT dengan kontrol akses berbasis peran."*

### Slide 6 — Retensi Data & Analitik Prediktif Sederhana `(03:15 – 04:00)`
- **Isi Slide:** Skema InfluxDB (retensi 30 hari mentah, 365 hari agregasi per jam) + rumus ETA menuju level Waspada/Bahaya.
- **Naskah:** *"Untuk mencegah pembengkakan penyimpanan jangka panjang, data mentah disimpan 30 hari dan diagregasi otomatis setiap jam untuk disimpan hingga satu tahun. Dashboard juga menghitung estimasi waktu tersisa sebelum air menyentuh batas Waspada dan Bahaya."*

### Slide 7 — Demo Live Wokwi + Edge Gateway + Dashboard `(04:00 – 05:15)`
- **Isi Slide:** Tangkapan layar / demo langsung simulasi Wokwi (`HC-SR04` + `DHT22`) menggerakkan hidrograf, status GPIO, dan feed alert di Dashboard Dark Slate.
- **Naskah:** *"Berikut demo langsung sistem kami. Ketika sensor HC-SR04 di Wokwi digeser ke jarak 50 cm atau 20 cm, ESP32 langsung merespons secara non-blocking, menyalakan LED dan buzzer sesuai level, sementara Edge Gateway meneruskan JSON ke Dashboard secara real-time."*

### Slide 8 — Hasil Uji Kinerja & End-to-End `(05:15 – 06:00)`
- **Isi Slide:** Tabel benchmark komunikasi (MQTT QoS 0 vs QoS 1 vs HTTP REST, *recovery rate* buffer SQLite 100%, dan 5/5 skenario uji E2E lulus).
- **Naskah:** *"Dari hasil pengujian kami, MQTT QoS 1 mencatatkan latensi rata-rata sub-milidetik dengan 0% packet loss, dan mekanisme store-and-forward berhasil memulihkan 100% paket yang sempat tertahan saat offline."*

### Slide 9 — BoM, Roadmap & Penutup `(06:00 – 07:00)`
- **Isi Slide:** Ringkasan BoM (total Rp 175.500 per node), jadwal 16 minggu, kesiapan deployment Docker Compose di VPS.
- **Naskah:** *"Dengan biaya perangkat keras sekitar 175 ribu rupiah per node dan tumpukan layanan yang sudah siap di-deploy lewat Docker Compose, solusi ini ekonomis, andal, dan siap diterapkan di DAS Air Bengkulu. Terima kasih."*
