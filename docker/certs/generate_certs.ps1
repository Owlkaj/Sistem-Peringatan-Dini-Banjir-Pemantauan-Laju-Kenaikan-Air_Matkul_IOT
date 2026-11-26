$ErrorActionPreference = "Stop"
$env:MSYS_NO_PATHCONV = "1"

$CertDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $CertDir

$OpenSslCmd = Get-Command openssl -ErrorAction SilentlyContinue
if ($OpenSslCmd) {
    $OpenSsl = $OpenSslCmd.Source
} elseif (Test-Path "C:\Program Files\Git\usr\bin\openssl.exe") {
    $OpenSsl = "C:\Program Files\Git\usr\bin\openssl.exe"
} else {
    throw "OpenSSL tidak ditemukan pada PATH maupun Git for Windows."
}

Write-Host "[CERTS] Menggunakan OpenSSL: $OpenSsl"

# 1. Root Certificate Authority (CA)
& $OpenSsl genrsa -out ca.key 2048
& $OpenSsl req -x509 -new -nodes -key ca.key -sha256 -days 1825 -subj "/C=ID/ST=Bengkulu/L=Bengkulu/O=UNIB-IoT-Kel05/CN=UNIB-IoT-Root-CA" -out ca.crt

# 2. Konfigurasi SAN untuk Server Broker (Mosquitto & Nginx)
@"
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
"@ | Set-Content -Path server_ext.cnf -Encoding Ascii

& $OpenSsl genrsa -out server.key 2048
& $OpenSsl req -new -key server.key -config server_ext.cnf -out server.csr
& $OpenSsl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 825 -sha256 -extensions req_ext -extfile server_ext.cnf

# 3. Sertifikat Klien mTLS (ESP32, Edge Gateway, Backend Ingestor)
foreach ($clientName in @("client-esp32", "client-gateway", "client-backend")) {
    & $OpenSsl genrsa -out "$clientName.key" 2048
    & $OpenSsl req -new -key "$clientName.key" -subj "/C=ID/ST=Bengkulu/O=UNIB-IoT-Kel05/CN=$clientName" -out "$clientName.csr"
    & $OpenSsl x509 -req -in "$clientName.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -out "$clientName.crt" -days 825 -sha256
}

Remove-Item -Path server_ext.cnf, *.csr -Force -ErrorAction SilentlyContinue
Write-Host "[CERTS] Selesai membuat CA, server.crt, dan sertifikat klien mTLS di $CertDir"
