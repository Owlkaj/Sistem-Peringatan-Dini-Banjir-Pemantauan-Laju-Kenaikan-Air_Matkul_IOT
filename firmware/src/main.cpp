#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include "config.h"

// Sistem Peringatan Dini Banjir + Pemantau Laju Kenaikan Air (Multi-Sensor Non-Blocking)
// Perangkat: ESP32 + HC-SR04 + DHT22 + 3 LED (Hijau, Kuning, Merah) + Buzzer
// Protokol : MQTT (Pub/Sub + LWT + Remote Command) & HTTP REST Fallback + Serial JSON

DHT dht(DHT_PIN, DHT_TYPE);
WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

// Buffer riwayat 5 sampel untuk menghitung laju kenaikan air (cm/menit)
float rTinggi[JUMLAH_SAMPEL];
unsigned long rWaktu[JUMLAH_SAMPEL];
int terisi = 0;

// Penjadwalan non-blocking berbasis millis()
unsigned long intervalBacaMs     = INTERVAL_BACA_MS;
unsigned long waktuBacaTerakhir  = 0;
unsigned long waktuDhtTerakhir   = 0;
unsigned long waktuMqttCobaLagi  = 0;
unsigned long mqttBackoffMs      = MQTT_RECONNECT_BASE_MS;

// State sensor & aktuator
unsigned long seqPaket = 0;
int status             = 0;     // 0 = AMAN, 1 = WASPADA, 2 = BAHAYA
float suhuC            = 28.5f; // Nilai awal aman sebelum pembacaan DHT22 pertama selesai
float kelembabanPct    = 78.0f;
bool buzzerMuted       = false;

float bacaJarakCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  long durasi = pulseIn(ECHO_PIN, HIGH, 30000);
  if (durasi == 0) return -1.0f;
  return durasi / 58.0f;
}

void updateLED() {
  digitalWrite(LED_HIJAU,  status == 0 ? HIGH : LOW);
  digitalWrite(LED_KUNING, status == 1 ? HIGH : LOW);
  digitalWrite(LED_MERAH,  status == 2 ? HIGH : LOW);
}

void updateBuzzer() {
  static bool sedangBunyi = false;
  static int statusSebelumnya = -1;

  if (buzzerMuted) {
    if (sedangBunyi) {
      noTone(BUZZER_PIN);
      sedangBunyi = false;
    }
    return;
  }

  unsigned long t = millis();
  bool nyala = false;

  if (status == 1) nyala = (t % 2000) < 150; // WASPADA: bip pelan (1000 Hz) tiap 2 detik
  if (status == 2) nyala = (t % 400) < 200;  // BAHAYA : bip cepat (2000 Hz) terus-menerus

  if (nyala && (!sedangBunyi || status != statusSebelumnya)) {
    tone(BUZZER_PIN, status == 2 ? 2000 : 1000);
    sedangBunyi = true;
    statusSebelumnya = status;
  } else if (!nyala && sedangBunyi) {
    noTone(BUZZER_PIN);
    sedangBunyi = false;
  }
}

void handleMqttCommand(char* topic, byte* payload, unsigned int length) {
  JsonDocument cmdDoc;
  DeserializationError err = deserializeJson(cmdDoc, payload, length);
  if (err) return;

  const char* cmd = cmdDoc["cmd"] | "";
  if (strcmp(cmd, "mute_buzzer") == 0) {
    buzzerMuted = cmdDoc["value"] | false;
    if (buzzerMuted) noTone(BUZZER_PIN);
  } else if (strcmp(cmd, "set_interval") == 0) {
    unsigned long reqInterval = cmdDoc["value"] | INTERVAL_BACA_MS;
    if (reqInterval >= 500 && reqInterval <= 10000) {
      intervalBacaMs = reqInterval;
    }
  } else if (strcmp(cmd, "reset_alarm") == 0) {
    buzzerMuted = false;
  }
}

void kelolaKoneksiJaringanNonBlocking() {
#if ENABLE_WIFI_NETWORK
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }

  if (mqttClient.connected()) {
    mqttClient.loop();
    return;
  }

  unsigned long sekarang = millis();
  if (sekarang - waktuMqttCobaLagi >= mqttBackoffMs) {
    waktuMqttCobaLagi = sekarang;

    JsonDocument lwtDoc;
    lwtDoc["device_id"] = DEVICE_ID;
    lwtDoc["online"] = false;
    String lwtPayload;
    serializeJson(lwtDoc, lwtPayload);

    bool ok = false;
    if (strlen(MQTT_USER) > 0) {
      ok = mqttClient.connect(DEVICE_ID, MQTT_USER, MQTT_PASS, TOPIC_STATUS, 1, true, lwtPayload.c_str());
    } else {
      ok = mqttClient.connect(DEVICE_ID, TOPIC_STATUS, 1, true, lwtPayload.c_str());
    }

    if (ok) {
      mqttBackoffMs = MQTT_RECONNECT_BASE_MS;
      JsonDocument onlineDoc;
      onlineDoc["device_id"] = DEVICE_ID;
      onlineDoc["online"] = true;
      String onlinePayload;
      serializeJson(onlineDoc, onlinePayload);
      mqttClient.publish(TOPIC_STATUS, onlinePayload.c_str(), true);
      mqttClient.subscribe(TOPIC_COMMAND);
    } else {
      // Exponential backoff non-blocking hingga maksimum 30 detik
      mqttBackoffMs = min(mqttBackoffMs * 2, MQTT_RECONNECT_MAX_MS);
    }
  }
#endif
}

bool kirimHttpFallback(const String& jsonPayload) {
#if ENABLE_WIFI_NETWORK && ENABLE_HTTP_FALLBACK
  if (WiFi.status() != WL_CONNECTED) return false;
  HTTPClient http;
  http.setTimeout(1500);
  if (!http.begin(HTTP_INGEST_URL)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-API-Key", DEVICE_API_KEY);
  int code = http.POST(jsonPayload);
  http.end();
  return (code >= 200 && code < 300);
#else
  (void)jsonPayload;
  return false;
#endif
}

void bacaDhtNonBlocking() {
  unsigned long sekarang = millis();
  if (sekarang - waktuDhtTerakhir < INTERVAL_DHT_MS) return;
  waktuDhtTerakhir = sekarang;

  float t = dht.readTemperature();
  float h = dht.readHumidity();
  if (!isnan(t) && !isnan(h)) {
    suhuC = t;
    kelembabanPct = h;
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(LED_HIJAU, OUTPUT);
  pinMode(LED_KUNING, OUTPUT);
  pinMode(LED_MERAH, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);

  dht.begin();
  updateLED();

#if ENABLE_WIFI_NETWORK
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS); // Non-blocking: tidak memakai while(...) delay()
  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setCallback(handleMqttCommand);
  mqttClient.setBufferSize(512);
#endif

  Serial.println("================================================================");
  Serial.println("  SISTEM PERINGATAN DINI BANJIR - MULTI-SENSOR (HC-SR04 + DHT22)");
  Serial.println("================================================================");
  Serial.println("  [AMAN]    LED Hijau  : Tinggi  0.0 - 39.9 cm (Jarak > 60.0 cm)");
  Serial.println("  [WASPADA] LED Kuning : Tinggi 40.0 - 69.9 cm (Jarak 30.1 - 60.0 cm)");
  Serial.println("  [BAHAYA]  LED Merah  : Tinggi >= 70.0 cm     (Jarak <= 30.0 cm)");
  Serial.println("================================================================");
}

void loop() {
  kelolaKoneksiJaringanNonBlocking();
  bacaDhtNonBlocking();

  if (millis() - waktuBacaTerakhir >= intervalBacaMs) {
    waktuBacaTerakhir = millis();

    float jarak = bacaJarakCm();
    if (jarak >= 0.0f) {
      float tinggi = TINGGI_SENSOR_CM - jarak;
      if (tinggi < 0.0f) tinggi = 0.0f;

      for (int i = 0; i < JUMLAH_SAMPEL - 1; i++) {
        rTinggi[i] = rTinggi[i + 1];
        rWaktu[i]  = rWaktu[i + 1];
      }
      rTinggi[JUMLAH_SAMPEL - 1] = tinggi;
      rWaktu[JUMLAH_SAMPEL - 1]  = millis();
      if (terisi < JUMLAH_SAMPEL) terisi++;

      float laju = 0.0f;
      if (terisi >= 2) {
        int awal = JUMLAH_SAMPEL - terisi;
        float dtMenit = (rWaktu[JUMLAH_SAMPEL - 1] - rWaktu[awal]) / 60000.0f;
        if (dtMenit > 0.0f) {
          laju = (rTinggi[JUMLAH_SAMPEL - 1] - rTinggi[awal]) / dtMenit;
        }
      }

      if (tinggi >= BATAS_BAHAYA_CM) {
        status = 2;
      } else if (tinggi >= BATAS_WASPADA_CM) {
        status = 1;
      } else {
        status = 0;
      }

      const char* teksStatus[] = {"AMAN", "WASPADA", "BAHAYA"};
      const char* infoLaju = "STABIL";
      if (laju >= LAJU_CEPAT_CM_MENIT) infoLaju = "NAIK CEPAT!";
      else if (laju > 0.5f) infoLaju = "NAIK";
      else if (laju < -0.5f) infoLaju = "SURUT";

      updateLED();
      seqPaket++;

      const char* protokolAktif = "serial";
      JsonDocument doc;
      doc["device_id"]      = DEVICE_ID;
      doc["location"]       = LOCATION_ID;
      doc["seq"]            = seqPaket;
      doc["uptime_ms"]      = millis();
      doc["jarak_cm"]       = roundf(jarak * 10.0f) / 10.0f;
      doc["tinggi_air_cm"]  = roundf(tinggi * 10.0f) / 10.0f;
      doc["laju_cm_menit"]  = roundf(laju * 10.0f) / 10.0f;
      doc["info_laju"]      = infoLaju;
      doc["suhu_c"]         = roundf(suhuC * 10.0f) / 10.0f;
      doc["kelembaban_pct"] = roundf(kelembabanPct * 10.0f) / 10.0f;
      doc["status_code"]    = status;
      doc["status"]         = teksStatus[status];
      doc["buzzer_muted"]   = buzzerMuted;

      String payload;
      if (mqttClient.connected()) {
        protokolAktif = "mqtt";
      } else if (WiFi.status() == WL_CONNECTED && ENABLE_HTTP_FALLBACK) {
        protokolAktif = "http";
      }
      doc["protocol"] = protokolAktif;
      serializeJson(doc, payload);

      if (mqttClient.connected()) {
        mqttClient.publish(TOPIC_TELEMETRY, payload.c_str());
        if (status >= 1 || laju >= LAJU_CEPAT_CM_MENIT) {
          mqttClient.publish(TOPIC_ALERT, payload.c_str());
        }
      } else if (WiFi.status() == WL_CONNECTED) {
        kirimHttpFallback(payload);
      }

      // Selalu cetak JSON ke Serial agar Wokwi Serial Monitor & Edge Gateway membaca paket
      Serial.println(payload);
    } else {
      Serial.println("{\"error\":\"sensor_timeout\",\"detail\":\"HC-SR04 tidak membaca pantulan\"}");
    }
  }

  updateBuzzer();
}
