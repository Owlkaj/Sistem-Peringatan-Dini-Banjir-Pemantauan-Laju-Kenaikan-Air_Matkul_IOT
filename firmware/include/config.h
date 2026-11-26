#ifndef CONFIG_H
#define CONFIG_H

// ---- Identitas Perangkat & Lokasi ----
#define DEVICE_ID   "esp32-unib-kel05-node01"
#define LOCATION_ID "das-air-bengkulu-pos01"

// ---- Pin Perangkat Keras ----
#define TRIG_PIN    5
#define ECHO_PIN    18
#define DHT_PIN     4
#define DHT_TYPE    DHT22
#define LED_HIJAU   25
#define LED_KUNING  26
#define LED_MERAH   27
#define BUZZER_PIN  33

// ---- Ambang Batas Hidrologi & Lingkungan ----
// 1. AMAN    (LED Hijau)  : Tinggi Air  0.0 - 39.9 cm  (Jarak Sensor > 60.0 cm)
// 2. WASPADA (LED Kuning) : Tinggi Air 40.0 - 69.9 cm  (Jarak Sensor 30.1 - 60.0 cm)
// 3. BAHAYA  (LED Merah)  : Tinggi Air 70.0 - 100.0 cm (Jarak Sensor <= 30.0 cm)
static const float TINGGI_SENSOR_CM     = 100.0f;
static const float BATAS_WASPADA_CM     = 40.0f;
static const float BATAS_BAHAYA_CM      = 70.0f;
static const float LAJU_CEPAT_CM_MENIT  = 30.0f;
static const float BATAS_SUHU_TINGGI_C  = 35.0f;

// ---- Parameter Timing & Buffer Non-Blocking ----
static const unsigned long INTERVAL_BACA_MS        = 1000UL;
static const unsigned long INTERVAL_DHT_MS         = 2000UL;
static const int JUMLAH_SAMPEL                     = 5;
static const unsigned long MQTT_RECONNECT_BASE_MS  = 3000UL;
static const unsigned long MQTT_RECONNECT_MAX_MS   = 30000UL;

// ---- Konfigurasi Jaringan (Wi-Fi, MQTT, HTTP REST Fallback) ----
#define ENABLE_WIFI_NETWORK  1
#define WIFI_SSID            "Wokwi-GUEST"
#define WIFI_PASS            ""

#define MQTT_HOST            "broker.hivemq.com"
#define MQTT_PORT            1883
#define MQTT_USER            ""
#define MQTT_PASS            ""

#define TOPIC_TELEMETRY      "unib/iot/kel05/banjir/esp32-unib-kel05-node01/telemetry"
#define TOPIC_ALERT          "unib/iot/kel05/banjir/esp32-unib-kel05-node01/alert"
#define TOPIC_STATUS         "unib/iot/kel05/banjir/esp32-unib-kel05-node01/status"
#define TOPIC_COMMAND        "unib/iot/kel05/banjir/esp32-unib-kel05-node01/command"

#define ENABLE_HTTP_FALLBACK 1
#define HTTP_INGEST_URL      "http://host.wokwi.internal:8000/api/v1/telemetry/ingest"
#define DEVICE_API_KEY       "dev-esp32-kel05-secret-key"

#endif
