#include <Arduino.h>

// Sistem Peringatan Dini Banjir + Pemantau Laju Kenaikan Air
// Perangkat: ESP32 + HC-SR04 + 3 LED (Hijau, Kuning, Merah) + Buzzer

const int TRIG_PIN   = 5;
const int ECHO_PIN   = 18;
const int LED_HIJAU  = 25;
const int LED_KUNING = 26;
const int LED_MERAH  = 27;
const int BUZZER_PIN = 33;

// ---- Pengaturan Rentang Status Ketinggian Air ----
// Tinggi tiang sensor dari dasar sungai = 100.0 cm
// Rumus: Tinggi Air = TINGGI_SENSOR_CM - Jarak Sensor
//
// Pembagian Rentang Status yang Tegas:
// 1. AMAN    (LED Hijau)  : Tinggi Air  0.0 - 39.9 cm  (Jarak Sensor > 60.0 cm)
// 2. WASPADA (LED Kuning) : Tinggi Air 40.0 - 69.9 cm  (Jarak Sensor 30.1 - 60.0 cm)
// 3. BAHAYA  (LED Merah)  : Tinggi Air 70.0 - 100.0 cm (Jarak Sensor <= 30.0 cm)
const float TINGGI_SENSOR_CM    = 100.0;
const float BATAS_WASPADA_CM    = 40.0;  // Mulai WASPADA saat Tinggi Air >= 40.0 cm
const float BATAS_BAHAYA_CM     = 70.0;  // Mulai BAHAYA  saat Tinggi Air >= 70.0 cm
const float LAJU_CEPAT_CM_MENIT = 30.0;  // Ambang informasi kenaikan air cepat (cm/menit)

const unsigned long INTERVAL_BACA_MS = 1000;
const int JUMLAH_SAMPEL = 5; // Laju dihitung dari 5 pembacaan terakhir

float rTinggi[JUMLAH_SAMPEL];
unsigned long rWaktu[JUMLAH_SAMPEL];
int terisi = 0;
unsigned long waktuBacaTerakhir = 0;
int status = 0; // 0 = AMAN, 1 = WASPADA, 2 = BAHAYA

float bacaJarakCm() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  long durasi = pulseIn(ECHO_PIN, HIGH, 30000);
  if (durasi == 0) return -1.0; // Tidak ada pantulan
  return durasi / 58.0;         // Konversi standar HC-SR04 (presisi dengan slider Wokwi)
}

void updateLED() {
  digitalWrite(LED_HIJAU,  status == 0 ? HIGH : LOW);
  digitalWrite(LED_KUNING, status == 1 ? HIGH : LOW);
  digitalWrite(LED_MERAH,  status == 2 ? HIGH : LOW);
}

void updateBuzzer() {
  static bool sedangBunyi = false;
  static int statusSebelumnya = -1;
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

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  pinMode(LED_HIJAU, OUTPUT);
  pinMode(LED_KUNING, OUTPUT);
  pinMode(LED_MERAH, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);

  updateLED();

  Serial.println("================================================================");
  Serial.println("  SISTEM PERINGATAN DINI BANJIR & PEMANTAU LAJU KENAIKAN AIR");
  Serial.println("================================================================");
  Serial.println("Tinggi Tiang Sensor : 100.0 cm dari dasar sungai");
  Serial.println("Panduan Rentang Status (Tinggi Air / Jarak Sensor HC-SR04):");
  Serial.println("  [AMAN]    LED Hijau  : Tinggi  0.0 - 39.9 cm (Jarak > 60.0 cm)");
  Serial.println("  [WASPADA] LED Kuning : Tinggi 40.0 - 69.9 cm (Jarak 30.1 - 60.0 cm)");
  Serial.println("  [BAHAYA]  LED Merah  : Tinggi >= 70.0 cm     (Jarak <= 30.0 cm)");
  Serial.println("================================================================");
}

void loop() {
  if (millis() - waktuBacaTerakhir >= INTERVAL_BACA_MS) {
    waktuBacaTerakhir = millis();

    float jarak = bacaJarakCm();
    if (jarak >= 0) {
      float tinggi = TINGGI_SENSOR_CM - jarak;
      if (tinggi < 0) tinggi = 0;

      // Simpan ke riwayat 5 sampel terakhir
      for (int i = 0; i < JUMLAH_SAMPEL - 1; i++) {
        rTinggi[i] = rTinggi[i + 1];
        rWaktu[i]  = rWaktu[i + 1];
      }
      rTinggi[JUMLAH_SAMPEL - 1] = tinggi;
      rWaktu[JUMLAH_SAMPEL - 1]  = millis();
      if (terisi < JUMLAH_SAMPEL) terisi++;

      // Hitung laju kenaikan air (cm/menit)
      float laju = 0;
      if (terisi >= 2) {
        int awal = JUMLAH_SAMPEL - terisi;
        float dtMenit = (rWaktu[JUMLAH_SAMPEL - 1] - rWaktu[awal]) / 60000.0;
        if (dtMenit > 0) {
          laju = (rTinggi[JUMLAH_SAMPEL - 1] - rTinggi[awal]) / dtMenit;
        }
      }

      // Tentukan status berdasarkan rentang tinggi air secara tegas & konsisten
      if (tinggi >= BATAS_BAHAYA_CM) {
        status = 2; // BAHAYA  (>= 70.0 cm)
      } else if (tinggi >= BATAS_WASPADA_CM) {
        status = 1; // WASPADA (40.0 - 69.9 cm)
      } else {
        status = 0; // AMAN    (0.0 - 39.9 cm)
      }

      const char* teksStatus[] = {
        "AMAN    [0.0 - 39.9 cm]",
        "WASPADA [40.0 - 69.9 cm]",
        "BAHAYA  [>= 70.0 cm]"
      };

      const char* infoLaju = "STABIL";
      if (laju >= LAJU_CEPAT_CM_MENIT) infoLaju = "NAIK CEPAT!";
      else if (laju > 0.5) infoLaju = "NAIK";
      else if (laju < -0.5) infoLaju = "SURUT";

      Serial.printf("Jarak: %5.1f cm | Tinggi Air: %5.1f cm | Laju: %6.1f cm/mnt (%s) | Status: %s\n",
                    jarak, tinggi, laju, infoLaju, teksStatus[status]);

      updateLED();
    } else {
      Serial.println("Sensor tidak membaca pantulan");
    }
  }
  updateBuzzer();
}
