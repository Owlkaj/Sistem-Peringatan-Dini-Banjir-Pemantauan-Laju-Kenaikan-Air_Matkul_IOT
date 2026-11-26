# Laporan Eksperimen Kinerja Komunikasi (Minggu 9)

**Tujuan:** Mengukur dan membandingkan kinerja komunikasi protokol **MQTT (QoS 0 dan QoS 1)**, **HTTP REST**, waktu **Reconnection**, serta efektivitas mekanisme **Store-and-Forward Buffer SQLite** pada Edge Gateway.

---

## 1. Lingkungan & Skenario Pengujian

- **Skrip Pengujian Otomatis:** [edge_gateway/benchmark_comm.py](file:///d:/jhk/iot/edge_gateway/benchmark_comm.py) (`--local-test --count 50`)
- **Dataset Hasil Mentah:** [docs/benchmark_results.json](file:///d:/jhk/iot/docs/benchmark_results.json)
- **Lingkungan Uji:** Localhost loopback (`127.0.0.1`), Python 3.14, `paho-mqtt 2.2.0` terhadap socket broker MQTT 3.1.1 lokal, `requests 2.34.2` terhadap server FastAPI Uvicorn, dan SQLite WAL ([edge_gateway/buffer_store.py](file:///d:/jhk/iot/edge_gateway/buffer_store.py)).
- **Ukuran Sampel:** `50` paket telemetri JSON per protokol + `20` paket uji pemulihan *offline buffer*.

---

## 2. Hasil Pengukuran Latensi, Packet Loss & Throughput

| Protokol / Mode | Terkirim | Diterima | Packet Loss (%) | Min (ms) | Mean (ms) | Median / P50 (ms) | P95 (ms) | Max (ms) | Throughput (msg/s) |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| **MQTT QoS 0** | 50 | 50 | **0.0%** | 0.03 | **0.04** | 0.03 | 0.06 | 0.14 | **945.6** |
| **MQTT QoS 1 (PUBACK)** | 50 | 50 | **0.0%** | 0.16 | **0.24** | 0.23 | 0.32 | 0.63 | **786.3** |
| **HTTP REST (`POST /ingest`)** | 50 | 50 | **0.0%** | 3.47 | **5.02** | 4.96 | 5.63 | 11.25 | **198.6** |

### Analisis Perbandingan Protokol
1. **MQTT QoS 0 vs QoS 1:** QoS 0 memiliki latensi rata-rata tercepat (`0.04 ms`) karena *fire-and-forget* tanpa balasan `PUBACK`. QoS 1 hanya menambah sedikit overhead jabat tangan `PUBACK` (rata-rata `0.24 ms`), namun menjamin paket benar-benar diterima broker. Untuk sistem peringatan dini banjir, **MQTT QoS 1** dipilih karena keandalannya tetap berada jauh di bawah batas 1 ms pada jaringan lokal.
2. **MQTT vs HTTP REST:** HTTP REST membutuhkan waktu rata-rata `5.02 ms` (~21 kali lebih lambat daripada MQTT QoS 1) akibat overhead header HTTP dan parsing validasi API + penulisan database per request. Oleh karena itu, HTTP REST sangat tepat diposisikan sebagai **protokol cadangan (*fallback*)** dan jalur *flush* dari Edge Gateway.

---

## 3. Hasil Eksperimen Reconnection & Pemulihan Buffer (Store-and-Forward)

Pengujian mensimulasikan putusnya koneksi *upstream* ketika **20 paket** berturut-turut diproduksi oleh sensor, lalu Edge Gateway menyimpannya ke `LocalBufferStore` (SQLite) dan melakukan *reconnect* serta pengosongan (*flush*) secara berurutan (FIFO) saat server kembali aktif.

| Metrik Pengujian | Nilai Terukur |
| :--- | :---: |
| Jumlah Paket Saat Offline (*Queued*) | **20 paket** |
| Total Waktu Penulisan ke Buffer SQLite (`enqueue`) | **17.94 ms** (~0.90 ms/paket) |
| Waktu Reconnect Klien MQTT ke Broker | **12.83 ms** |
| Total Waktu Flush 20 Paket ke Backend API | **77.94 ms** (~3.90 ms/paket) |
| Jumlah Paket Berhasil Dipulihkan | **20 paket** |
| Sisa Paket Tertinggal di Buffer | **0 paket** |
| **Tingkat Pemulihan (*Recovery Rate*)** | **100.0%** |

---

## 4. Kesimpulan Eksperimen Minggu 9
1. Seluruh protokol mencatat **0.0% packet loss** dalam kondisi koneksi stabil.
2. Pemilihan **MQTT QoS 1** sebagai protokol utama memberikan keseimbangan terbaik antara kecepatan (`0.24 ms` rata-rata) dan jaminan pengiriman pesan.
3. Kombinasi **MQTT *exponential backoff*** di firmware ESP32 dan **SQLite *store-and-forward*** di Edge Gateway terbukti mampu mencegah hilangnya data sensor (`100.0% recovery rate`) saat terjadi gangguan jaringan sementara.
