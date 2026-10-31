#include <Arduino.h>
#include <Wire.h>
#include <DHT.h>
#include <ArduinoJson.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// --- KONFIGURASI PIN PERANGKAT KERAS ---
#define PIN_DHT             4
#define TIPE_DHT            DHT22
#define PIN_TRIG            5
#define PIN_ECHO            18
#define PIN_LED_ALERT       2
#define PIN_BUZZER          19
#define PIN_TOMBOL_DARURAT  15

// --- KONFIGURASI LAYAR OLED SSD1306 ---
#define SCREEN_WIDTH        128
#define SCREEN_HEIGHT       64
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);
bool oledTersedia = false;

// --- SAKELAR EKSPERIMEN PRAKTIKUM MINGGU 1 ---
// Ubah ke 0 untuk menguji mode BLOCKING (delay), 1 untuk NON-BLOCKING (millis)
#define MODE_NON_BLOCKING   1

// --- PARAMETER AMBANG BATAS BANJIR (KASUS A: DAS AIR BENGKULU) ---
const float TINGGI_TIANG_SENSOR_CM = 400.0; // Tinggi tiang sensor dari dasar sungai
const float AMBANG_SIAGA_CM        = 200.0; // Tinggi air >= 200 cm: Status WASPADA
const float AMBANG_BANJIR_CM       = 250.0; // Tinggi air >= 250 cm: Status AWAS BANJIR
const float AMBANG_KENAIKAN_CM     = 15.0;  // Anomali Rate-of-Rise: naik >= 15 cm mendadak
const float AMBANG_SUHU_C          = 32.0;  // Ambang suhu sesuai Modul Praktikum 1

DHT dht(PIN_DHT, TIPE_DHT);

// --- VARIABEL STATE & TIMING ---
unsigned long waktuBacaTerakhir    = 0;
unsigned long intervalTelemetriMs  = 2000;  // Normal: 2000 ms, Siaga Cepat: 500 ms
unsigned long nomorPaket           = 0;
bool statusTombolSebelumnya        = HIGH;
bool modeDaruratManual             = false;
float tinggiAirSebelumnyaCm        = -1.0;

// Fungsi membaca jarak sensor ultrasonik HC-SR04 (cm)
float bacaJarakUltrasonikCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  long durasi = pulseIn(PIN_ECHO, HIGH, 30000);
  if (durasi == 0) return TINGGI_TIANG_SENSOR_CM;
  float jarakCm = (durasi * 0.0343) / 2.0;
  if (jarakCm > TINGGI_TIANG_SENSOR_CM) jarakCm = TINGGI_TIANG_SENSOR_CM;
  return jarakCm;
}

// Fungsi menampilkan status pada layar OLED lokal di Pos Pantau
void updateLayarOled(float tinggiAir, float kenaikan, float suhu, float lembap, const char* statusSiaga) {
  if (!oledTersedia) return;
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.println(F("POS PANTAU KELOMPOK 5"));
  display.drawLine(0, 10, 128, 10, SSD1306_WHITE);

  display.setCursor(0, 14);
  display.printf("Tinggi Air: %.1f cm\n", tinggiAir);
  display.printf("Naik (RoR): %+.1f cm\n", kenaikan);
  display.printf("Cuaca     : %.1fC|%.0f%%\n", suhu, lembap);
  display.printf("Interval  : %lu ms\n", intervalTelemetriMs);

  display.setCursor(0, 52);
  display.printf("STATUS: %s", statusSiaga);
  display.display();
}

// Fungsi serialisasi dan pengiriman payload JSON ke Serial Monitor
void kirimTelemetriJson(float tinggiAir, float kenaikanAir, float suhu, float kelembapan,
                        bool anomaliNaik, bool alertBahaya, const char* statusSiaga) {
  JsonDocument doc;
  doc["device_id"]        = "esp32-unib-kel05";
  doc["seq"]              = ++nomorPaket;
  doc["uptime_ms"]        = millis();
  doc["mode"]             = MODE_NON_BLOCKING ? "non-blocking" : "blocking";
  doc["interval_ms"]      = intervalTelemetriMs;
  doc["water_level_cm"]   = serialized(String(tinggiAir, 2));
  doc["rate_of_rise_cm"]  = serialized(String(kenaikanAir, 2));
  doc["temp_c"]           = serialized(String(suhu, 2));
  doc["hum_pct"]          = serialized(String(kelembapan, 2));
  doc["ror_anomaly"]      = anomaliNaik;
  doc["status_siaga"]     = statusSiaga;
  doc["alert"]            = alertBahaya;

  serializeJson(doc, Serial);
  Serial.println();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_ALERT, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_TOMBOL_DARURAT, INPUT_PULLUP);

  dht.begin();

  if (display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    oledTersedia = true;
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 20);
    display.println(F("Simpul Banjir Kel. 5"));
    display.println(F("Inisialisasi..."));
    display.display();
  }

  Serial.println("{\"event\":\"boot\",\"msg\":\"Simpul IoT Banjir Kelompok 5 UNIB Aktif\"}");
}

void prosesPembacaanSensor() {
  // 1. Akuisisi Sensor Ultrasonik (Tinggi Muka Air & Rate-of-Rise)
  float jarakSensorCm = bacaJarakUltrasonikCm();
  float tinggiAirCm   = TINGGI_TIANG_SENSOR_CM - jarakSensorCm;

  float kenaikanAirCm = 0.0;
  if (tinggiAirSebelumnyaCm >= 0.0) {
    kenaikanAirCm = tinggiAirCm - tinggiAirSebelumnyaCm;
  }
  tinggiAirSebelumnyaCm = tinggiAirCm;

  // 2. Akuisisi Sensor DHT22 (Suhu & Kelembapan)
  float h = dht.readHumidity();
  float t = dht.readTemperature();
  if (isnan(h) || isnan(t)) {
    Serial.println("{\"error\":\"Gagal membaca sensor DHT22\"}");
    return;
  }

  // 3. Evaluasi Logika Anomali & Status Peringatan Dini Banjir
  bool anomaliNaikCepat = (kenaikanAirCm >= AMBANG_KENAIKAN_CM);
  bool bahayaBanjir     = (tinggiAirCm >= AMBANG_BANJIR_CM) || anomaliNaikCepat;
  bool alertUmum        = bahayaBanjir || (t >= AMBANG_SUHU_C) || modeDaruratManual;

  const char* statusSiaga = "AMAN";
  if (bahayaBanjir) {
    statusSiaga = "AWAS BANJIR!";
  } else if (tinggiAirCm >= AMBANG_SIAGA_CM || modeDaruratManual) {
    statusSiaga = "WASPADA";
  }

  // 4. Interval Pengiriman Adaptif: 500 ms saat darurat/anomali, 2000 ms saat normal
  if (bahayaBanjir || modeDaruratManual) {
    intervalTelemetriMs = 500;
  } else {
    intervalTelemetriMs = 2000;
  }

  // 5. Kendali Aktuator Lokal (LED Alert + Buzzer Sirene + Layar OLED)
  digitalWrite(PIN_LED_ALERT, alertUmum ? HIGH : LOW);
  if (bahayaBanjir) {
    tone(PIN_BUZZER, 1000, 200);
  } else {
    noTone(PIN_BUZZER);
  }

  updateLayarOled(tinggiAirCm, kenaikanAirCm, t, h, statusSiaga);
  kirimTelemetriJson(tinggiAirCm, kenaikanAirCm, t, h, anomaliNaikCepat, alertUmum, statusSiaga);
}

void loop() {
  // 1. Pemeriksaan input tombol darurat secara kontinu
  bool statusTombol = digitalRead(PIN_TOMBOL_DARURAT);
  if (statusTombol == LOW && statusTombolSebelumnya == HIGH) {
    modeDaruratManual = !modeDaruratManual;
    intervalTelemetriMs = modeDaruratManual ? 500 : 2000;
    digitalWrite(PIN_LED_ALERT, !digitalRead(PIN_LED_ALERT));

    Serial.printf("{\"event\":\"emergency_button\",\"pressed_at_ms\":%lu,\"mode_siaga_cepat\":%s,\"interval_ms\":%lu}\n",
                  millis(), modeDaruratManual ? "true" : "false", intervalTelemetriMs);
    delay(50);
  }
  statusTombolSebelumnya = statusTombol;

  // 2. Pembacaan sensor berkala: Mode Blocking vs Non-Blocking
#if MODE_NON_BLOCKING == 0
  delay(intervalTelemetriMs); // BLOCKING: CPU berhenti total!
  prosesPembacaanSensor();
#else
  unsigned long sekarang = millis();
  if (sekarang - waktuBacaTerakhir >= intervalTelemetriMs) {
    waktuBacaTerakhir = sekarang;
    prosesPembacaanSensor();
  }
#endif
}