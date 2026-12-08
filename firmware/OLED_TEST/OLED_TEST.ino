#include <U8g2lib.h>
#include <Wire.h>

U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);

#define PIN_SDA A4
#define PIN_SCL A5

static bool oledPresent() {
  Wire.beginTransmission(0x3C);
  return Wire.endTransmission() == 0;
}

static void i2cBusRecover() {
  pinMode(PIN_SDA, INPUT_PULLUP);
  pinMode(PIN_SCL, INPUT_PULLUP);
  delayMicroseconds(10);
  for (int i = 0; i < 9; i++) {
    pinMode(PIN_SCL, OUTPUT);
    digitalWrite(PIN_SCL, LOW);
    delayMicroseconds(10);
    pinMode(PIN_SCL, INPUT_PULLUP);
    delayMicroseconds(10);
  }
  pinMode(PIN_SDA, OUTPUT);
  digitalWrite(PIN_SDA, LOW);
  delayMicroseconds(10);
  pinMode(PIN_SDA, INPUT_PULLUP);
  delayMicroseconds(10);
}

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 4000) {}
  Wire.begin();

  Serial.println();
  Serial.println("== OLED TEST + watchdog ==");
  Serial.print("Scanner I2C: ");
  uint8_t found = 0;
  for (uint8_t a = 0x08; a < 0x78; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.print("0x");
      Serial.print(a, HEX);
      Serial.print(" ");
      found++;
    }
  }
  if (!found) Serial.print("(nessuno)");
  Serial.println();

  if (u8g2.begin()) Serial.println("u8g2.begin: OK");
  else Serial.println("u8g2.begin: FALLITO");
}

uint16_t n = 0;
uint16_t persi = 0;
uint16_t ripristini = 0;
uint32_t lastProbe = 0;
uint32_t lastStat = 0;
uint32_t lastReinit = 0;
bool alive = true;

void loop() {
  u8g2.clearBuffer();
  u8g2.setFont(u8g2_font_6x12_tf);
  u8g2.drawStr(0, 12, "SENSE V02 - OLED OK");
  u8g2.drawFrame(0, 16, 128, 48);
  u8g2.drawStr(4, 30, alive ? "Display funzionante" : "RIPRISTINO...");
  char buf[24];
  snprintf(buf, sizeof(buf), "tick %u persi %u", n, persi);
  u8g2.drawStr(4, 48, buf);
  u8g2.sendBuffer();
  n++;
  delay(300);

  uint32_t now = millis();
  if (now - lastReinit >= 15000) {
    lastReinit = now;
    Serial.println("[reinit forzato + pannello pieno]");
    u8g2.begin();
    u8g2.clearBuffer();
    u8g2.drawBox(0, 0, 128, 64);
    u8g2.sendBuffer();
    delay(800);
  }
  if (now - lastProbe >= 500) {
    lastProbe = now;
    if (!oledPresent()) {
      persi++;
      Serial.print("OLED perso #");
      Serial.print(persi);
      Serial.println(" - bus recovery + re-init");
      i2cBusRecover();
      if (u8g2.begin()) {
        ripristini++;
        alive = true;
        Serial.println("  RIPRISTINATO");
      } else {
        alive = false;
        Serial.println("  ripristino FALLITO");
      }
    }
  }

  if (now - lastStat >= 5000) {
    lastStat = now;
    Serial.print("[stat] alive=");
    Serial.print(alive);
    Serial.print(" persi=");
    Serial.print(persi);
    Serial.print(" ripristini=");
    Serial.println(ripristini);
  }
}
