#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WebSocketsClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// Konfigurasi Jaringan & Server
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* SERVER_HOST = "host.wokwi.internal";
const uint16_t SERVER_PORT = 8000;
const char* NODE_ID = "esp32-bengkulu-01";

// Definisi Pin Perangkat
#define PIN_DHT         4
#define PIN_POT_WATER   34
#define PIN_PUMP_LED    26
#define PIN_TOMBOL      15

DHT dht(PIN_DHT, DHT22);
WebSocketsClient webSocket;

unsigned long lastTelemetryMs = 0;
unsigned long seqCounter = 0;
bool pumpOn = false;

// Callback WebSocket untuk menerima perintah dari server
void onWebSocketEvent(WStype_t type, uint8_t* payload, size_t length) {
  if (type == WStype_CONNECTED) {
    Serial.println("[WS] Terhubung ke Server FastAPI!");
  } else if (type == WStype_TEXT) {
    JsonDocument doc;
    if (!deserializeJson(doc, payload, length) && strcmp(doc["type"] | "", "ACTUATOR_CMD") == 0) {
      pumpOn = (strcmp(doc["pump_state"] | "OFF", "ON") == 0);
      digitalWrite(PIN_PUMP_LED, pumpOn ? HIGH : LOW);
      
      // Kirim balik ACK ke server
      JsonDocument ack;
      ack["type"] = "ACK";
      ack["node_id"] = NODE_ID;
      String out;
      serializeJson(ack, out);
      webSocket.sendTXT(out);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PUMP_LED, OUTPUT);
  pinMode(PIN_TOMBOL, INPUT_PULLUP);
  
  dht.begin();
  
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("[WiFi] Menghubungkan");
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.println("\n[WiFi] Terhubung!");

  // Inisialisasi WebSocket Client
  webSocket.begin(SERVER_HOST, SERVER_PORT, String("/ws/device/") + NODE_ID);
  webSocket.onEvent(onWebSocketEvent);
  webSocket.setReconnectInterval(3000);
  webSocket.enableHeartbeat(15000, 3000, 2);
}

void loop() {
  // Wajib dipanggil terus menerus secara non-blocking
  webSocket.loop();

  // 1. Logika Tombol Manual Override (GPIO 15)
  static unsigned long lastPress = 0;
  if (digitalRead(PIN_TOMBOL) == LOW && millis() - lastPress > 300) {
    lastPress = millis();
    pumpOn = !pumpOn;
    digitalWrite(PIN_PUMP_LED, pumpOn ? HIGH : LOW);
    Serial.printf("[MANUAL] Tombol ditekan! Status Pompa: %s\n", pumpOn ? "ON" : "OFF");
  }

  // 2. Pengiriman Telemetri Berkala (Setiap 4 Detik)
  if (millis() - lastTelemetryMs >= 4000) {
    lastTelemetryMs = millis();
    seqCounter++;

    float temp = dht.readTemperature(); 
    if (isnan(temp)) temp = 29.5f;
    
    float hum = dht.readHumidity(); 
    if (isnan(hum)) hum = 76.0f;
    
    float waterCm = analogRead(PIN_POT_WATER) / 4095.0f * 250.0f;

    JsonDocument doc;
    doc["node_id"] = NODE_ID;
    doc["seq"] = seqCounter;
    doc["temp_c"] = temp;
    doc["hum_pct"] = hum;
    doc["water_level_cm"] = waterCm;
    doc["pump_state"] = pumpOn ? "ON" : "OFF";

    // Pola Hibrida: Ganjil via HTTP POST, Genap via WebSocket
    if (seqCounter % 2 == 1) {
      HTTPClient http;
      http.begin(String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/v1/telemetry");
      http.addHeader("Content-Type", "application/json");
      http.setTimeout(3000);

      String body;
      serializeJson(doc, body);
      int code = http.POST(body);
      Serial.printf("[HTTP POST #%lu] Kode=%d Payload=%u B\n", seqCounter, code, body.length());
      http.end();
    } else if (webSocket.isConnected()) {
      doc["type"] = "TELEMETRY";
      String body;
      serializeJson(doc, body);
      webSocket.sendTXT(body);
      Serial.printf("[WS SEND #%lu] Terkirim!\n", seqCounter);
    }
  }
}