# Panduan Deployment Stack Docker Compose di Cloud / VPS (Ubuntu 22.04 / 24.04)

Panduan ini menjelaskan langkah deployment penuh **Sistem Peringatan Dini Banjir DAS Air Bengkulu** pada VPS berbasis Linux menggunakan Docker Compose, lengkap dengan Mosquitto TLS/mTLS + ACL, InfluxDB v2, FastAPI Backend, Grafana, dan Nginx HTTPS.

---

## 1. Prasyarat Server (VPS)
- OS: Ubuntu 22.04 LTS / 24.04 LTS (minimal 1 vCPU, 2 GB RAM, 20 GB SSD).
- Port Firewall (UFW / Security Group Cloud) yang dibuka:
  - `22/tcp` (SSH)
  - `80/tcp` & `443/tcp` (HTTP -> HTTPS Nginx Reverse Proxy untuk Dashboard & REST API)
  - `8883/tcp` (MQTTS / TLS 1.2+ mTLS untuk node ESP32 & Edge Gateway)

---

## 2. Instalasi Docker Engine & Docker Compose Plugin

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl openssl apache2-utils git
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
newgrp docker
docker compose version
```

---

## 3. Klon Repositori & Konfigurasi Environment

```bash
git clone https://github.com/Owlkaj/Sistem-Peringatan-Dini-Banjir-Pemantauan-Laju-Kenaikan-Air_Matkul_IOT.git iot-banjir
cd iot-banjir/docker
cp .env.example .env
nano .env
```
> **Penting:** Ganti `JWT_SECRET_KEY`, `INFLUXDB_TOKEN`, `DEVICE_API_KEY`, dan `MQTT_PASS` di `.env` sebelum dijalankan di server produksi.

---

## 4. Generate Sertifikat TLS/mTLS & Password Broker Mosquitto

### A. Buat Sertifikat Root CA, Server Broker, dan Klien mTLS
```bash
chmod +x certs/generate_certs.sh
./certs/generate_certs.sh
```

### B. Buat Berkas `passwd` Mosquitto (Sesuai `acl.conf`)
```bash
docker run --rm -v "$(pwd)/mosquitto/config:/mosquitto/config" eclipse-mosquitto:2.0 \
  sh -c "mosquitto_passwd -b -c /mosquitto/config/passwd backend_ingestor 'BackendMqttPass2026!' && \
         mosquitto_passwd -b /mosquitto/config/passwd edge_gateway 'EdgeGatewayPass2026!' && \
         mosquitto_passwd -b /mosquitto/config/passwd esp32_node01 'Esp32NodePass2026!' && \
         mosquitto_passwd -b /mosquitto/config/passwd dashboard_readonly 'ViewerPass2026!'"
```

---

## 5. Jalankan Seluruh Kontainer & Konfigurasi Firewall

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 8883/tcp
sudo ufw --force enable

chmod +x influxdb/init-retention.sh
docker compose up -d --build
docker compose ps
```

---

## 6. Uji Smoke Test Setelah Deployment

1. **Verifikasi Health API via HTTPS:**
   ```bash
   curl -k https://localhost/health
   ```
2. **Verifikasi OpenAPI 3.1 Swagger UI:**
   Buka `https://<IP-VPS>/docs` di browser.
3. **Verifikasi Dashboard Real-Time & Grafana:**
   - Dashboard utama: `https://<IP-VPS>/`
   - Grafana Analytics: `https://<IP-VPS>/grafana/`
4. **Verifikasi Koneksi MQTTS (mTLS):**
   ```bash
   mosquitto_pub -h localhost -p 8883 \
     --cafile certs/ca.crt \
     --cert certs/client-gateway.crt \
     --key certs/client-gateway.key \
     -u edge_gateway -P 'EdgeGatewayPass2026!' \
     -t "unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry" \
     -m '{"jarak_cm":50,"tinggi_air_cm":50,"laju_cm_menit":5,"suhu_c":28.5,"kelembaban_pct":78,"status_code":1,"status":"WASPADA"}'
   ```
