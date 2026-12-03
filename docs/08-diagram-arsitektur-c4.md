# Diagram Arsitektur Model C4 Sistem Peringatan Dini Banjir IoT

Dokumen ini memvisualisasikan arsitektur **Sistem Peringatan Dini Banjir & Pemantau Laju Kenaikan Muka Air (DAS Air Bengkulu)** secara bertingkat mengikuti standar **C4 Model** (*Context, Container, Component, Deployment*).

---

## Level 1 — System Context Diagram

Menunjukkan interaksi sistem IoT dengan pengguna eksternal dan sistem luar pada lingkungan operasional DAS Air Bengkulu.

```mermaid
flowchart TB
  Warga["Masyarakat Bantaran Sungai<br/><i>[Person]</i><br/>Menerima peringatan visual 3 LED<br/>dan sirene Buzzer lokal"]
  Operator["Operator Pos Pantau / BPBD<br/><i>[Person]</i><br/>Memantau hidrograf, ETA banjir,<br/>dan melakukan Ack peringatan"]
  Admin["Administrator Sistem<br/><i>[Person]</i><br/>Mengelola keamanan, RBAC,<br/>dan kebijakan retensi data"]

  Sys[["Sistem Peringatan Dini Banjir IoT<br/><i>[Software &amp; Hardware System]</i><br/>Node ESP32 + Edge Gateway + FastAPI +<br/>Broker mTLS + Storage + Dashboard SCADA"]]

  Telegram["Telegram Bot API<br/><i>[External System]</i><br/>Saluran notifikasi peringatan<br/>kritis jarak jauh"]

  Sys -->|"Menyalakan LED &amp; Buzzer (0/1000/2000 Hz)"| Warga
  Operator -->|"Memantau dashboard, Ack alert,<br/>kendali buzzer (HTTPS + JWT)"| Sys
  Admin -->|"Kelola retensi data &amp; konfigurasi<br/>(HTTPS + JWT Admin)"| Sys
  Sys -->|"Kirim notifikasi WASPADA / BAHAYA<br/>via HTTPS webhook"| Telegram
```

---

## Level 2 — Container Diagram

Menjelaskan pembagian unit eksekusi (*container*) beserta protokol komunikasi dan penyimpanan antar-layanan.

```mermaid
flowchart LR
  subgraph EdgeNode["Lokasi Lapangan / Pos Pantau"]
    ESP["Firmware ESP32<br/><i>[Arduino C++ / PlatformIO]</i><br/>Akuisisi HY-SRF05/HC-SR04 non-blocking,<br/>hitung laju, kendali 3 LED &amp; Buzzer"]
    GW["Edge Gateway Bridge<br/><i>[Python + SQLite WAL]</i><br/>Baca COM5 / Wokwi :4000, buffer offline<br/>FIFO store-and-forward (:8080)"]
  end

  subgraph CloudVPS["Cloud / VPS Stack (Docker Compose)"]
    NGINX["Nginx Reverse Proxy<br/><i>[Nginx Alpine]</i><br/>Terminasi HTTPS :443 &amp; SSE proxy"]
    MQTT["Eclipse Mosquitto<br/><i>[MQTT Broker v2]</i><br/>MQTTS :8883 (mTLS + ACL)"]
    API["FastAPI Backend<br/><i>[Python / Uvicorn]</i><br/>OpenAPI 3.1, JWT RBAC, AlertEngine,<br/>MQTTSubscriber (:8000)"]
    DASH["Dashboard SCADA Web<br/><i>[HTML/Tailwind/Canvas JS]</i><br/>Visualisasi real-time, CSV, simulator"]
    SQLITE[("SQLite WAL<br/><i>[Local DB]</i><br/>telemetry, hourly_agg, alerts")]
    INFLUX[("InfluxDB v2<br/><i>[Time-Series DB]</i><br/>30d Raw + Flux 365d Hourly")]
    GRAF["Grafana<br/><i>[Visualization]</i><br/>Dashboard analitik historis (/grafana/)"]
  end

  ESP -->|"USB Serial 115200 baud / JSON"| GW
  ESP -.->|"Wi-Fi MQTTS / HTTPS Fallback"| MQTT
  GW -->|"MQTT QoS 1 (TLS/mTLS)"| MQTT
  GW -->|"HTTP/HTTPS POST + X-Device-API-Key"| API
  MQTT -->|"Subscribe telemetry (+)"| API
  API -->|"Publish command (mute/interval)"| MQTT
  MQTT -->|"Command JSON"| ESP
  API --> SQLITE
  API --> INFLUX
  INFLUX --> GRAF
  NGINX --> API
  NGINX --> DASH
  NGINX --> GRAF
  DASH -->|"REST JSON / SSE (:8000 &amp; :8080)"| API
```

---

## Level 3 — Component Diagram (FastAPI Backend Container)

Memerinci modul internal di dalam kontainer `backend_api/app/`.

```mermaid
flowchart TB
  subgraph FastAPIApp["Container: FastAPI Backend (backend_api/app/)"]
    MAIN["main.py<br/><i>[API Router &amp; SSE]</i><br/>13 endpoint OpenAPI 3.1, /health,<br/>dashboard serving, RBAC guard"]
    AUTH["auth.py<br/><i>[Security Module]</i><br/>JWT HS256, PBKDF2-SHA256,<br/>RBAC &amp; X-Device-API-Key check"]
    SCHEMAS["schemas.py<br/><i>[Validation Layer]</i><br/>Pydantic v2 schema (TelemetryIn,<br/>AlertOut, CommandIn, Summary)"]
    ALERT["alerting.py<br/><i>[Alert Engine]</i><br/>Evaluasi WASPADA/BAHAYA/Laju,<br/>Cooldown 60s, Telegram dispatch"]
    SUB["mqtt_subscriber.py<br/><i>[MQTT Client Worker]</i><br/>Subscribe topic &amp; publish remote<br/>command ke broker Mosquitto"]
    STORE["storage.py<br/><i>[Repository Layer]</i><br/>InfluxDB v2 writer + SQLite WAL,<br/>agregasi, ETA &amp; retensi 30d/365d"]
  end

  MAIN --> AUTH
  MAIN --> SCHEMAS
  MAIN --> ALERT
  MAIN --> STORE
  MAIN --> SUB
  SUB --> SCHEMAS
  SUB --> ALERT
  SUB --> STORE
  ALERT --> STORE
```

---

## Level 4 — Deployment Diagram

Memetakan topologi penyebaran fisik antara perangkat mikrokontroler, gateway tepi, dan server kontainer produksi.

```mermaid
flowchart TB
  subgraph Node["Hardware Node: DOIT ESP32 DevKit V1 (30-Pin)"]
    HW["Breadboard 830-Titik<br/>• HY-SRF05/HC-SR04 (TRIG D5, ECHO D18 + 1kΩ/2kΩ)<br/>• 3x LED Indikator (D25, D26, D27 + 220Ω)<br/>• Passive Buzzer (D33)"]
  end

  subgraph EdgeHost["Edge Host / Laptop Pos Pantau (Windows / Linux)"]
    USB["USB-SERIAL CH340 (COM5, 115200 baud)"]
    PYGW["wokwi_bridge.py + edge_buffer.db (SQLite)"]
  end

  subgraph VPS["Cloud / VPS Server (Docker Compose Network)"]
    C1["nginx (:80 / :443 HTTPS)"]
    C2["mosquitto (:8883 MQTTS mTLS + acl.conf)"]
    C3["backend-api (:8000 FastAPI Uvicorn)"]
    C4["influxdb (:8086) + grafana (:3000)"]
  end

  HW -->|"Kabel USB Data"| USB
  USB --> PYGW
  PYGW -->|"Internet (MQTTS :8883 / HTTPS :443)"| VPS
  C1 --> C3
  C1 --> C4
  C2 <--> C3
  C3 --> C4
```
