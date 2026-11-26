# Desain Hierarki Topik MQTT, Protokol Tambahan & Format Payload

Dokumen ini menetapkan kontrak komunikasi data antara **Node ESP32**, **Edge Gateway**, **Broker Eclipse Mosquitto**, dan **Backend FastAPI**.

---

## 1. Hierarki Topik MQTT

Pola penamaan topik mengikuti struktur hierarkis:
`<institusi>/<mata_kuliah>/<kelompok>/<domain>/<device_id>/<channel>`

| Topik MQTT | Arah | QoS | Retain | Fungsi |
| :--- | :---: | :-: | :---: | :--- |
| `unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry` | Node/GW $\rightarrow$ Broker | `1` | `false` | Pengiriman data multi-sensor periodik (`1 Hz`) |
| `unib/iot/kel05/banjir/esp32-unib-kel05-node01/alert` | Node/GW $\rightarrow$ Broker | `1` | `false` | Publikasi peristiwa saat `status_code >= 1` atau `laju >= 30.0` |
| `unib/iot/kel05/banjir/esp32-unib-kel05-node01/status` | Node $\rightarrow$ Broker | `1` | `true` | Status koneksi (`online: true`) & **Last Will and Testament (LWT)** (`online: false`) |
| `unib/iot/kel05/banjir/esp32-unib-kel05-node01/command` | Backend $\rightarrow$ Node | `1` | `false` | Perintah jarak jauh (`mute_buzzer`, `set_interval`, `reset_alarm`) |
| `unib/iot/kel05/banjir/gateway/status` | Gateway $\rightarrow$ Broker | `1` | `true` | Status kesehatan Edge Gateway + LWT |

> Pada sisi subscriber Backend (`backend_api/app/mqtt_subscriber.py`), backend berlangganan menggunakan *wildcard* tingkat tunggal `unib/iot/kel05/banjir/+/telemetry` agar siap menerima banyak node pos pantau sekaligus.

---

## 2. Protokol Tambahan (Dual-Protocol Design)

Selain **MQTT** sebagai protokol telemetri utama, sistem mengimplementasikan **HTTP/HTTPS RESTful API (OpenAPI 3.1)** sebagai protokol kedua dengan dua peran:
1. **HTTP REST Fallback pada Node & Edge Gateway (`POST /api/v1/telemetry/ingest`):** Apabila broker MQTT sedang tidak terjangkau (*down*) sementara jaringan IP/Wi-Fi aktif, firmware ESP32 maupun Edge Gateway otomatis mengirimkan payload JSON melalui HTTP POST dengan header `X-Device-API-Key`.
2. **Antarmuka Layanan Aplikasi & Analitik:** Dashboard dan layanan eksternal mengakses data historis, agregasi analitik, autentikasi JWT, serta konfirmasi alert melalui endpoint REST.

---

## 3. Skema & Contoh Payload JSON

### 3.1 Payload Telemetri (`.../telemetry` & `POST /api/v1/telemetry/ingest`)
```json
{
  "device_id": "esp32-unib-kel05-node01",
  "location": "das-air-bengkulu-pos01",
  "seq": 42,
  "uptime_ms": 42015,
  "jarak_cm": 48.0,
  "tinggi_air_cm": 52.0,
  "laju_cm_menit": 14.5,
  "info_laju": "NAIK",
  "suhu_c": 29.4,
  "kelembaban_pct": 81.2,
  "status_code": 1,
  "status": "WASPADA",
  "buzzer_muted": false,
  "protocol": "mqtt"
}
```

### 3.2 Payload LWT / Status Koneksi (`.../status`)
```json
{
  "device_id": "esp32-unib-kel05-node01",
  "online": false
}
```

### 3.3 Payload Perintah Jarak Jauh (`.../command`)
```json
{
  "cmd": "mute_buzzer",
  "value": true
}
```
Perintah yang didukung oleh `firmware/src/main.cpp` (`handleMqttCommand`):
- `mute_buzzer`: `true` / `false` (membungkam atau mengaktifkan kembali sirene buzzer di lapangan).
- `set_interval`: integer `500..10000` ms (mengubah interval baca sensor HC-SR04 secara dinamis).
- `reset_alarm`: `true` (mengaktifkan ulang alarm lokal).
