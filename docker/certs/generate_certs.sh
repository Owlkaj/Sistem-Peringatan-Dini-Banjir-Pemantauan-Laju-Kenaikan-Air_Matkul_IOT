#!/usr/bin/env bash
set -euo pipefail

CERT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$CERT_DIR"

openssl genrsa -out ca.key 2048
openssl req -x509 -new -nodes -key ca.key -sha256 -days 1825 \
  -subj "/C=ID/ST=Bengkulu/L=Bengkulu/O=UNIB-IoT-Kel05/CN=UNIB-IoT-Root-CA" \
  -out ca.crt

cat > server_ext.cnf <<'EOF'
[req]
default_bits = 2048
prompt = no
default_md = sha256
distinguished_name = dn
req_extensions = req_ext

[dn]
C = ID
ST = Bengkulu
L = Bengkulu
O = UNIB-IoT-Kel05
CN = mosquitto

[req_ext]
subjectAltName = @alt_names

[alt_names]
DNS.1 = mosquitto
DNS.2 = localhost
DNS.3 = nginx
IP.1 = 127.0.0.1
EOF

openssl genrsa -out server.key 2048
openssl req -new -key server.key -config server_ext.cnf -out server.csr
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out server.crt -days 825 -sha256 -extensions req_ext -extfile server_ext.cnf

for CLIENT_NAME in client-esp32 client-gateway client-backend; do
  openssl genrsa -out "${CLIENT_NAME}.key" 2048
  openssl req -new -key "${CLIENT_NAME}.key" \
    -subj "/C=ID/ST=Bengkulu/O=UNIB-IoT-Kel05/CN=${CLIENT_NAME}" \
    -out "${CLIENT_NAME}.csr"
  openssl x509 -req -in "${CLIENT_NAME}.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out "${CLIENT_NAME}.crt" -days 825 -sha256
done

rm -f server_ext.cnf ./*.csr
chmod 600 ./*.key
echo "[CERTS] Sertifikat TLS & mTLS berhasil dibuat di ${CERT_DIR}"
