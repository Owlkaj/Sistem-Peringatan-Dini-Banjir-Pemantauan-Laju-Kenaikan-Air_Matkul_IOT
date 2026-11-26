# Threat Model STRIDE & Implementasi Keamanan Sistem

Dokumen ini menganalisis ancaman keamanan secara sistematis menggunakan metodologi **STRIDE** (*Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege*) serta memetakan setiap mitigasi ke berkas konfigurasi dan kode sumber aktual pada repositori.

---

## 1. Data Flow Diagram (DFD) & Batas Kepercayaan (*Trust Boundaries*)

```mermaid
flowchart LR
  subgraph TB1["Trust Boundary 1: Perangkat Lapangan & Edge"]
    ESP["ESP32 Multi-Sensor"]
    GW["Edge Gateway (SQLite Buffer)"]
  end

  subgraph TB2["Trust Boundary 2: Jaringan & Transport (TLS/mTLS)"]
    MQTT["Mosquitto Broker (:8883 mTLS)"]
    NGINX["Nginx Reverse Proxy (:443 HTTPS)"]
  end

  subgraph TB3["Trust Boundary 3: Backend & Penyimpanan"]
    API["FastAPI Backend (JWT + RBAC)"]
    DB["InfluxDB v2 & SQLite"]
  end

  OP["Operator / Admin Browser"]

  ESP -->|"MQTTS / API Key"| MQTT
  ESP -->|"Serial / HTTP"| GW
  GW -->|"MQTTS mTLS + ACL"| MQTT
  GW -->|"HTTPS + X-Device-API-Key"| NGINX
  MQTT -->|"MQTTS mTLS"| API
  OP -->|"HTTPS + JWT Bearer"| NGINX
  NGINX --> API
  API --> DB
```

---

## 2. Matriks Threat Model STRIDE & Mitigasi Terimplementasi

| Kategori STRIDE | Komponen / Jalur | Deskripsi Ancaman | Mitigasi Teknis yang Diimplementasikan | Bukti Berkas / Konfigurasi |
| :--- | :--- | :--- | :--- | :--- |
| **S — Spoofing** | Broker MQTT & Backend API | Pihak tak berwenang menyamar menjadi node sensor ESP32 untuk mengirim data banjir palsu atau menyamar menjadi operator. | 1. **Mutual TLS (mTLS)** mewajibkan sertifikat klien (`require_certificate true`) yang ditandatangani Root CA internal.<br/>2. **Username/Password** (`allow_anonymous false`).<br/>3. **JWT (HS256)** untuk pengguna web dan **`X-Device-API-Key`** (`hmac.compare_digest`) untuk perangkat. | [mosquitto.conf](file:///d:/jhk/iot/docker/mosquitto/config/mosquitto.conf)<br/>[generate_certs.ps1](file:///d:/jhk/iot/docker/certs/generate_certs.ps1)<br/>[auth.py](file:///d:/jhk/iot/backend_api/app/auth.py) |
| **T — Tampering** | Payload Telemetri & Data DB | Penyerang memodifikasi angka tinggi air di tengah jalan (*MitM*) atau mengirim payload invalid untuk merusak basis data. | 1. Enkripsi **TLS 1.2+** pada port `8883` (MQTTS) dan `443` (Nginx HTTPS).<br/>2. Validasi skema ketat menggunakan **Pydantic v2** (`TelemetryIn`: rentang `jarak_cm 0..500`, `status_code 0..2`, `Literal["AMAN","WASPADA","BAHAYA"]`). | [nginx/default.conf](file:///d:/jhk/iot/docker/nginx/default.conf)<br/>[schemas.py](file:///d:/jhk/iot/backend_api/app/schemas.py) |
| **R — Repudiation** | Aksi Operator (Ack Alert & Mute Buzzer) | Operator mengklaim tidak pernah membungkam sirene buzzer atau mengonfirmasi peringatan banjir. | Setiap aksi `POST /alerts/{id}/ack` mencatat identitas `acknowledged_by` (diambil dari klaim `sub` token JWT yang terverifikasi) beserta stempel waktu UTC `acknowledged_at` di tabel `alerts`. | [storage.py](file:///d:/jhk/iot/backend_api/app/storage.py)<br/>[main.cpp](file:///d:/jhk/iot/firmware/src/main.cpp) |
| **I — Information Disclosure** | Kredensial, Kunci Privat, & Lalu Lintas Jaringan | Kebocoran kunci privat TLS, *secret key* JWT, token InfluxDB, atau penyadapan data di jaringan publik. | 1. Semua berkas `.env`, `*.key`, `*.crt`, `passwd`, dan `*.db` dikecualikan di `.gitignore`.<br/>2. Password pengguna di-hash dengan **PBKDF2-HMAC-SHA256** (100.000 iterasi + salt unik).<br/>3. Seluruh lalu lintas eksternal lewat HTTPS/MQTTS terenkripsi. | [.gitignore](file:///d:/jhk/iot/.gitignore)<br/>[.env.example](file:///d:/jhk/iot/docker/.env.example)<br/>[auth.py](file:///d:/jhk/iot/backend_api/app/auth.py) |
| **D — Denial of Service (DoS)** | Broker, Database & Alerting | Banjir koneksi/pesan berulang (*alert storm*) atau pertumbuhan tak terbatas tabel raw telemetri sehingga disk VPS penuh. | 1. **Cooldown Deduplikasi Alert** (`ALERT_COOLDOWN_SEC = 60`) mencegah spam notifikasi Telegram & DB.<br/>2. **Kebijakan Retensi & Agregasi** (`raw_days = 30`, `agg_days = 365`) otomatis memangkas data mentah kedaluwarsa.<br/>3. `query limit` dibatasi pada FastAPI (`le=2000`). | [alerting.py](file:///d:/jhk/iot/backend_api/app/alerting.py)<br/>[init-retention.sh](file:///d:/jhk/iot/docker/influxdb/init-retention.sh)<br/>[storage.py](file:///d:/jhk/iot/backend_api/app/storage.py) |
| **E — Elevation of Privilege** | Topik MQTT & Endpoint Administratif | Node sensor lapangan mencoba mengirim perintah `command` ke node lain, atau user `viewer` mencoba menghapus data retensi. | 1. **ACL Broker Mosquitto** menerapkan *least privilege* (`esp32_node01` hanya bisa `write` ke topiknya sendiri & `read` command miliknya).<br/>2. **RBAC** pada FastAPI (`require_roles("admin")` untuk retensi, `require_roles("admin", "operator")` untuk ack/command). | [acl.conf](file:///d:/jhk/iot/docker/mosquitto/config/acl.conf)<br/>[auth.py](file:///d:/jhk/iot/backend_api/app/auth.py)<br/>[main.py](file:///d:/jhk/iot/backend_api/app/main.py) |
