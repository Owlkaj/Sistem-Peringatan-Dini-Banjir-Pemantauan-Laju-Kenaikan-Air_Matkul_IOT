#!/bin/bash
set -e

# Buat bucket agregasi per-jam dengan retensi 365 hari (data mentah ditahan 30 hari)
influx bucket create \
  --name banjir_hourly \
  --org "${DOCKER_INFLUXDB_INIT_ORG}" \
  --retention 8760h \
  --token "${DOCKER_INFLUXDB_INIT_ADMIN_TOKEN}" || true

# Buat Flux Downsampling Task otomatis setiap 1 jam
influx task create \
  --org "${DOCKER_INFLUXDB_INIT_ORG}" \
  --token "${DOCKER_INFLUXDB_INIT_ADMIN_TOKEN}" \
  - <<'EOF'
option task = {name: "downsample_hydrology_1h", every: 1h}

from(bucket: "banjir_telemetry")
  |> range(start: -1h)
  |> filter(fn: (r) => r._measurement == "hydrology_telemetry")
  |> aggregateWindow(every: 1h, fn: mean, createEmpty: false)
  |> to(bucket: "banjir_hourly", org: "unib-iot")
EOF
