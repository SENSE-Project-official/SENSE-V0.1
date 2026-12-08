#include <Wire.h>
#include <U8g2lib.h>
#include <math.h>
#include <string.h>
#include "config.h"
#include <Arduino_RouterBridge.h>
#include "sense_logo_48x48.h"
#include <Adafruit_SHT4x.h>
#include <Adafruit_LSM6DSOX.h>
#include <Adafruit_SGP41.h>
#include <Adafruit_DRV2605.h>

#define USE_SH1106 0

#if USE_SH1106
U8G2_SH1106_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);
#else
U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);
#endif

Adafruit_SHT4x sht4;
Adafruit_LSM6DSOX lsm;
Adafruit_SGP41 sgp;
Adafruit_DRV2605 drv;

struct {
  bool oled = false;
  bool sht = false;
  bool lsm = false;
  bool sgp = false;
  bool hap = false;
} devs;

struct {
  float t = NAN;
  float rh = NAN;
  float ax = 0, ay = 0, az = 0;
  uint16_t voc = 0, nox = 0;
  bool noxReady = false;
  float rms = 0;
  float vbat = NAN;
} data;

enum Page : uint8_t { PG_HOME, PG_ENV, PG_IMU, PG_MIC, PG_SYS, PG_COUNT };
Page page = PG_HOME;

enum Ev : uint8_t { EV_NONE, EV_UP, EV_DN, EV_ENT, EV_ESC };

struct Task {
  uint32_t last;
  uint16_t period;
};
Task tSht = {0, SHT_PERIOD_MS};
Task tSgp = {0, SGP_PERIOD_MS};
Task tImu = {0, IMU_PERIOD_MS};
Task tMic = {0, MIC_PERIOD_MS};
Task tVbat = {0, VBAT_PERIOD_MS};
Task tUi = {0, UI_PERIOD_MS};

uint32_t bootMs = 0;
static float micBias = ADC_MAX / 2.0f;

static uint32_t lastInputMs = 0;
static uint32_t lastDemoMs = 0;
static uint8_t transFrame = 0;
static uint32_t nextLook = 0;
static uint32_t nextBlink = 0;
static uint32_t blinkEnd = 0;
static int8_t lookX = 0;
static int8_t lookY = 0;
static bool blinkOn = false;
static uint8_t micHist[24] = {0};
static int16_t ballX = 30;
static int16_t ballY = 44;
static int8_t ballDx = 2;
static int8_t ballDy = -5;
static int16_t tiltX = 0;
static int16_t tiltY = 0;

BridgeUDP<2048> Udp(Bridge);

static uint32_t ntpEpoch = 0;
static uint32_t ntpSyncMs = 0;
static bool netOk = false;
static bool modelOk = false;   // stato backend AI: settare a true quando online
static bool ntpReady = false;
static uint32_t ntpRetryBeginMs = 0;
static bool ntpWaiting = false;
static uint32_t ntpSentMs = 0;
static uint32_t ntpNextMs = 0;

#define PLAY_BUF_N 65536
#define PLAY_US 125
#define UDP_POLL_MS 16
static uint32_t nextUdpMs = 0;
static uint32_t micMuteMs = 0;
static uint8_t playBuf[PLAY_BUF_N];
static volatile uint32_t playLen = 0;
static volatile bool playPending = false;

#define MIC_WIN 256
static uint8_t micPcm[MIC_WIN];
static uint16_t micN = 0;
static uint32_t micAcc = 0;
static uint32_t micAccN = 0;
static uint32_t nextMicUs = 0;
static bool vadIn = false;
static uint32_t vadSilMs = 0;
static uint32_t rmsDbgUntil = 0;
static uint32_t micWinMs = 0;

static uint32_t aiAliveMs = 0;

// --- debug heartbeat: mostra dove si blocca il loop ---
static volatile char dbgStage = 'I';
static volatile char dbgLast = 'I';
static uint32_t dbgHbMs = 0;
static uint32_t dbgHbN = 0;
static void dbgMark(char c);
static uint32_t dbgPrintMs = 0;

static bool setChannel(uint8_t ch) {
#if !HAS_TCA_MUX
  (void)ch;
  return true;
#else
  Wire.beginTransmission(TCA_ADDR);
  Wire.write((uint8_t)(1u << ch));
  return Wire.endTransmission() == 0;
#endif
}

static bool i2cProbe(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

static bool due(const Task &t, uint32_t now) {
  return now - t.last >= t.period;
}

static void mark(Task &t, uint32_t now) { t.last = now; }

static void beep(uint16_t freq, uint8_t ms) {
  uint32_t half = 500000UL / freq;
  uint32_t t0 = micros();
  while (micros() - t0 < (uint32_t)ms * 1000UL) {
    digitalWrite(PIN_SPK, HIGH);
    delayMicroseconds(half);
    digitalWrite(PIN_SPK, LOW);
    delayMicroseconds(half);
  }
}

static void hapticClick() {
  if (!devs.hap) return;
  setChannel(CH_HAP);
  drv.setWaveform(0, HAP_FX_CLICK);
  drv.setWaveform(1, 0);
  drv.go();
}

static bool scanChannel(uint8_t ch, uint8_t *found, uint8_t maxFound) {
  if (!setChannel(ch)) return 0;
  uint8_t n = 0;
  for (uint8_t a = 0x08; a <= 0x77; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      if (n < maxFound) found[n] = a;
      n++;
    }
  }
  return n;
}

static void initDevices() {
  setChannel(CH_OLED);
  devs.oled = i2cProbe(OLED_ADDR);
  u8g2.begin();

  setChannel(CH_SHT);
  devs.sht = sht4.begin(&Wire);

  setChannel(CH_IMU);
  devs.lsm = lsm.begin_I2C(LSM6DSO_ADDR, &Wire);
  if (devs.lsm) {
    lsm.setAccelRange(LSM6DS_ACCEL_RANGE_2_G);
    lsm.setAccelDataRate(LSM6DS_RATE_104_HZ);
    lsm.setGyroRange(LSM6DS_GYRO_RANGE_250_DPS);
    lsm.setGyroDataRate(LSM6DS_RATE_104_HZ);
  }

  setChannel(CH_SGP);
  devs.sgp = sgp.begin(SGP41_ADDR, &Wire);

  setChannel(CH_HAP);
  devs.hap = drv.begin(&Wire);
  if (devs.hap) {
    drv.setMode(DRV2605_MODE_INTTRIG);
    drv.useLRA();
    drv.selectLibrary(HAP_LIBRARY_LRA);
  }

  data.noxReady = false;
}

static void readSht() {
 dbgMark('C');
  if (!devs.sht) return;
  setChannel(CH_SHT);
  sensors_event_t h, t;
  if (sht4.getEvent(&h, &t)) {
    data.t = t.temperature;
    data.rh = h.relative_humidity;
  }
}

static void readSgp() {
 dbgMark('C');
  if (!devs.sgp) return;
  setChannel(CH_SGP);
  float rh = isnan(data.rh) ? 50.0f : data.rh;
  float tc = isnan(data.t) ? 25.0f : data.t;
  if (millis() - bootMs < SGP_WARMUP_MS) {
    data.noxReady = false;
    uint16_t voc = 0;
    if (sgp.executeConditioning(&voc, rh, tc)) data.voc = voc;
  } else {
    uint16_t voc = 0, nox = 0;
    if (sgp.measureRawSignals(&voc, &nox, rh, tc)) {
      data.voc = voc;
      data.nox = nox;
      data.noxReady = true;
    }
  }
}

static void readImu() {
 dbgMark('C');
  if (!devs.lsm) return;
  setChannel(CH_IMU);
  sensors_event_t a, g, tmp;
  if (lsm.getEvent(&a, &g, &tmp)) {
    data.ax = a.acceleration.x;
    data.ay = a.acceleration.y;
    data.az = a.acceleration.z;
  }
}

static void readVbat() {
#if HAS_VBAT_JUMP
  float sum = 0;
  for (uint8_t i = 0; i < 8; i++) sum += analogRead(PIN_VBAT);
  float v = (sum / 8.0f) * (ADC_VREF / ADC_MAX) * VBAT_DIV;
  data.vbat = (v > 2.8f && v < 4.5f) ? v : NAN;
#else
  data.vbat = NAN;
#endif
}

static const char *fmt1(float v, char *buf, uint8_t n) {
  if (isnan(v)) {
    snprintf(buf, n, "--.-");
    return buf;
  }
  bool neg = v < 0.0f;
  if (neg) v = -v;
  int ip = (int)v;
  int fp = (int)((v - (float)ip) * 10.0f + 0.5f);
  if (fp >= 10) {
    ip++;
    fp = 0;
  }
  snprintf(buf, n, "%s%d.%d", neg ? "-" : "", ip, fp);
  return buf;
}

static uint8_t sensCount() {
  return (devs.sht ? 1 : 0) + (devs.lsm ? 1 : 0) + (devs.sgp ? 1 : 0) +
         (devs.hap ? 1 : 0);
}

static const char *fmt2(float v, char *buf, uint8_t n) {
  if (isnan(v)) {
    snprintf(buf, n, "--.--");
    return buf;
  }
  bool neg = v < 0.0f;
  if (neg) v = -v;
  int ip = (int)v;
  int fp = (int)((v - (float)ip) * 100.0f + 0.5f);
  if (fp >= 100) {
    ip++;
    fp = 0;
  }
  snprintf(buf, n, "%s%d.%02d", neg ? "-" : "", ip, fp);
  return buf;
}

static void titlePill(const char *t) {
  uint8_t w = (uint8_t)(strlen(t) * 6 + 12);
  u8g2.drawRBox(1, 1, w, 13, 6);
  u8g2.setDrawColor(0);
  u8g2.setFont(u8g2_font_6x12_tf);
  u8g2.drawStr(7, 11, t);
  u8g2.setDrawColor(1);
}

static void drawDots() {
  for (uint8_t i = 0; i < PG_COUNT; i++) {
    u8g2.drawDisc((uint16_t)(100 + i * 6), 8, (i == page) ? 2 : 1);
  }
}

static void drawMascot(int16_t x, int16_t y, uint8_t r, int8_t lx, int8_t ly) {
  u8g2.drawCircle(x, y, r);
  int8_t ex = (int8_t)(r / 2 + 1);
  if (blinkOn) {
    u8g2.drawHLine(x - ex - 2, y - 1, 5);
    u8g2.drawHLine(x + ex - 2, y - 1, 5);
  } else {
    u8g2.drawDisc(x - ex + lx, y - 1 + ly, 2);
    u8g2.drawDisc(x + ex + lx, y - 1 + ly, 2);
  }
}

static void chip(uint8_t x, uint8_t y, uint8_t w, const char *t, bool on) {
  uint8_t tw = (uint8_t)(strlen(t) * 5);
  if (on) {
    u8g2.drawRBox(x, y, w, 11, 5);
    u8g2.setDrawColor(0);
    u8g2.setFont(u8g2_font_5x7_tf);
    u8g2.drawStr(x + (w - tw) / 2, y + 8, t);
    u8g2.setDrawColor(1);
  } else {
    u8g2.drawRFrame(x, y, w, 11, 5);
    u8g2.setFont(u8g2_font_5x7_tf);
    u8g2.drawStr(x + (w - tw) / 2, y + 8, t);
  }
}

static void card(uint8_t x, uint8_t y, const char *label, const char *value) {
  u8g2.drawRFrame(x, y, 62, 23, 5);
  u8g2.setFont(u8g2_font_5x7_tf);
  u8g2.drawStr(x + 5, y + 9, label);
  u8g2.setFont(u8g2_font_7x13_tf);
  u8g2.drawStr(x + 5, y + 21, value);
}

static bool ntpSend() {
  uint8_t pkt[48];
  memset(pkt, 0, sizeof(pkt));
  pkt[0] = 0b11100011;
  pkt[2] = 6;
  pkt[3] = 0xEC;
  pkt[12] = 49;
  pkt[13] = 0x4E;
  pkt[14] = 49;
  pkt[15] = 52;
  if (!Udp.beginPacket(NTP_SERVER, 123)) return false;
  Udp.write(pkt, sizeof(pkt));
  return Udp.endPacket() > 0;
}

static void ntpPoll(uint32_t now) {
  if (!ntpReady || ntpWaiting) return;
  if (now >= ntpNextMs) {
    if (ntpSend()) {
      ntpWaiting = true;
      ntpSentMs = now;
    } else {
      netOk = false;
      ntpNextMs = now + NTP_RETRY_MS;
    }
  }
}

static void ntpOnPacket(const uint8_t *pkt, uint32_t now) {
  uint32_t secs = ((uint32_t)pkt[40] << 24) | ((uint32_t)pkt[41] << 16) |
                  ((uint32_t)pkt[42] << 8) | (uint32_t)pkt[43];
  if (secs > 2208988800UL) {
    ntpEpoch = secs - 2208988800UL;
    ntpSyncMs = now;
    netOk = true;
    Serial.print("NTP ok, epoch=");
    Serial.println(ntpEpoch);
  }
  ntpWaiting = false;
  ntpNextMs = now + NTP_RETRY_MS;
}

static bool sendToServer(const char *magic, const uint8_t *data, uint16_t len) {
  if (!ntpReady) return false;
  dbgMark('U');
  if (!Udp.beginPacket("127.0.0.1", 5005)) return false;
  Udp.write((const uint8_t *)magic, 4);
  if (len && data) Udp.write(data, len);
  return Udp.endPacket() > 0;
}

static void pollUdp(uint32_t now) {
  if (!ntpReady) return;
  dbgMark('L');
  while (Udp.parsePacket() > 0) {
    uint8_t hdr[4];
    if (Udp.read(hdr, 4) != 4) {
      while (Udp.available()) Udp.read();
      continue;
    }
    if (hdr[0] == 'S' && hdr[1] == 'P' && hdr[2] == 'K') {
      if (hdr[3] == 'S') {
        playLen = 0;
        playPending = false;
      } else if (hdr[3] == 'M') {
        while (Udp.available() && playLen < PLAY_BUF_N) {
          playBuf[playLen++] = (uint8_t)Udp.read();
        }
        while (Udp.available()) Udp.read();
      } else if (hdr[3] == 'F') {
        playPending = true;
      } else if (hdr[3] == 'H') {
        aiAliveMs = now;
      }
    } else {
      uint8_t pkt[48];
      memcpy(pkt, hdr, 4);
      uint8_t got = 4;
      while (got < 48 && Udp.available()) pkt[got++] = (uint8_t)Udp.read();
      while (Udp.available()) Udp.read();
      if (got == 48) ntpOnPacket(pkt, now);
    }
  }
  if (ntpWaiting && now - ntpSentMs >= NTP_TIMEOUT_MS) {
    if (netOk) Serial.println("NTP timeout");
    netOk = false;
    ntpWaiting = false;
    ntpNextMs = now + NTP_RETRY_MS;
  }
}

static void playNow() {
  uint32_t i = 0;
  dbgMark('W');
  // muto il mic per tutta la durata del playback (+eco residuo)
  micMuteMs = millis() + (uint32_t)(playLen * PLAY_US / 1000u) + 800u;
  while (i < playLen) {
    uint8_t s = playBuf[i++];
    uint16_t hi = ((uint16_t)s * 125u) / 255u;
    if (hi) {
      digitalWrite(PIN_SPK, HIGH);
      delayMicroseconds(hi);
    }
    digitalWrite(PIN_SPK, LOW);
    if (125 - hi) delayMicroseconds(125 - hi);
  }
  digitalWrite(PIN_SPK, LOW);
  playLen = 0;
}

static void micTick(uint32_t nowUs) {
  // Campionamento a tempo reale: MASSIMO 1 campione per periodo di 125 Ã‚Âµs
  // mai catturati "in blocco" (comprimere il ritardo deforma l'audio e
  // whisper non capisce nulla). Se il loop ritarda (RPC/I2C/playback), i
  // periodi persi diventano un gap netto: l'asse temporale resta vero.
  const int32_t maxLate = (int32_t)(PLAY_US * 4);  // tollera jitter < 500 Ã‚Âµs
  int32_t late = (int32_t)(nowUs - nextMicUs);
  if (late < 0) return;           // non ÃƒÂ¨ ancora arrivato il periodo
  if (late > maxLate) {
    nextMicUs = nowUs;            // ritardo grosso: salta (gap), niente catch-up
  }
  nextMicUs += PLAY_US;

  int v = analogRead(PIN_MIC);
  float d = (float)v - micBias;
  micAcc += (uint32_t)(d * d);
  micAccN++;
  int s = (int)(d + 128.0f);
  if (micN < MIC_WIN) micPcm[micN++] = (uint8_t)(s < 0 ? 0 : (s > 255 ? 255 : s));

  if (micN == MIC_WIN) {
    if (vadIn) sendToServer("SPMM", micPcm, MIC_WIN);
    micN = 0;
  }

  uint32_t t = millis();
  if (t - micWinMs >= 16 && micAccN > 0) {
    float rms = sqrt((float)micAcc / (float)micAccN) * (ADC_VREF / ADC_MAX);
    micAcc = 0;
    micAccN = 0;
    micWinMs = t;
    bool muted = (int32_t)(t - micMuteMs) < 0;
    if (rmsDbgUntil && (int32_t)(t - rmsDbgUntil) < 0) {
      Serial.print("rms=");
      Serial.print(rms, 4);
      Serial.print(" vad=");
      Serial.print(vadIn ? 1 : 0);
      Serial.print(" mut=");
      Serial.println(muted ? 1 : 0);
    }
    if (!muted && !vadIn && rms > 0.045f) {
      vadIn = true;
      vadSilMs = t;
      bool ok = sendToServer("SPKS", NULL, 0);
      Serial.print("VAD start rms=");
      Serial.print(rms, 3);
      Serial.print(" send=");
      Serial.println(ok ? "ok" : "ko");
    }
    if (vadIn) {
      if (rms > 0.035f) vadSilMs = t;
      if (t - vadSilMs > 700) {
        vadIn = false;
        bool ok = sendToServer("SPME", NULL, 0);
        Serial.print("VAD end send=");
        Serial.println(ok ? "ok" : "ko");
      }
    }
    data.rms = rms;
    uint8_t h = (uint8_t)constrain((int)(rms * MIC_SCALE * 60.0f), 0, 18);
    memmove(micHist, micHist + 1, sizeof(micHist) - 1);
    micHist[sizeof(micHist) - 1] = h;
  }
}

static void serialCmd() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == 'T') {
      uint32_t n = PLAY_BUF_N / 2;
      for (uint32_t i = 0; i < n; i++) {
        playBuf[i] = (uint8_t)(128 + 100 * sin(6.2831853f * 440.0f *
                                                (float)i / (float)PLAY_US / 8000.0f));
      }
      playLen = n;
      Serial.println("TONE");
    } else if (c == 'U') {
      Serial.print("DBG ntpReady=");
      Serial.print(ntpReady ? 1 : 0);
      int bp = Udp.beginPacket("127.0.0.1", 5005);
      Serial.print(" bp=");
      Serial.print(bp);
      if (bp) {
        Udp.write((const uint8_t *)"SPKS", 4);
        int ep = Udp.endPacket();
        Serial.print(" ep=");
        Serial.println(ep);
      } else {
        Serial.println();
      }
    } else if (c == 'R') {
      rmsDbgUntil = millis() + 8000;
      Serial.println("RMS debug 8s");
    } else if (c == 'D') {
      // registrazione di prova 3 s in loop stretto (nessuna RPC/I2C):
      // serve a capire se il problema ASR ÃƒÂ¨ il campionamento o l'audio
      static uint8_t rec[24000];
      const uint32_t n = sizeof(rec);
      Serial.println("REC start (parla ora!)");
      uint32_t nextUs = micros();
      for (uint32_t i = 0; i < n; i++) {
        while ((int32_t)(micros() - nextUs) < 0) {}
        nextUs += PLAY_US;
        int v = analogRead(PIN_MIC);
        int s = (int)((float)v - micBias + 128.0f);
        rec[i] = (uint8_t)(s < 0 ? 0 : (s > 255 ? 255 : s));
      }
      Serial.println("REC done, invio");
      if (sendToServer("SPKS", NULL, 0)) {
        for (uint32_t off = 0; off < n; off += MIC_WIN) {
          sendToServer("SPMM", rec + off, MIC_WIN);
        }
        bool ok = sendToServer("SPME", NULL, 0);
        Serial.print("REC send=");
        Serial.println(ok ? "ok" : "ko");
      }
    }
  }
}

static void fmtClock(char *buf, uint8_t n) {
  if (!netOk || ntpEpoch == 0) {
    snprintf(buf, n, "--:--");
    return;
  }
  uint32_t t = ntpEpoch + (uint32_t)TZ_OFFSET_MIN * 60UL +
               (millis() - ntpSyncMs) / 1000UL;
  snprintf(buf, n, "%02u:%02u", (unsigned)((t / 3600) % 24),
           (unsigned)((t / 60) % 60));
}

static void wifiBars(uint8_t x, uint8_t y, bool on) {
  for (uint8_t i = 0; i < 4; i++) {
    uint8_t h = (uint8_t)(3 + i * 2);
    if (on) {
      u8g2.drawBox((uint8_t)(x + i * 3), (uint8_t)(y + 10 - h), 2, h);
    } else {
      u8g2.drawFrame((uint8_t)(x + i * 3), (uint8_t)(y + 10 - h), 2, h);
    }
  }
}

static void drawBatt(uint8_t x, uint8_t y) {
  u8g2.drawFrame(x, y + 1, 14, 8);
  u8g2.drawBox((uint8_t)(x + 14), (uint8_t)(y + 3), 2, 4);
  if (isnan(data.vbat)) {
    u8g2.drawLine(x + 3, y + 3, x + 10, y + 7);
    u8g2.drawLine(x + 10, y + 3, x + 3, y + 7);
  } else {
    float p = constrain((data.vbat - 3.3f) / 0.9f, 0.0f, 1.0f);
    uint8_t w = (uint8_t)(p * 10.0f + 0.5f);
    if (w > 0) u8g2.drawBox((uint8_t)(x + 2), (uint8_t)(y + 3), w, 4);
  }
}

static void animTick(uint32_t now) {
  if (now >= nextLook) {
    nextLook = now + 900 + (uint32_t)(now * 131) % 1700;
    lookX = (int8_t)((now / 7) % 3) - 1;
    lookY = (int8_t)((now / 11) % 3) - 1;
  }
  if (blinkOn) {
    if (now >= blinkEnd) {
      blinkOn = false;
      nextBlink = now + 1600 + (uint32_t)(now * 97) % 3200;
    }
  } else if (now >= nextBlink) {
    blinkOn = true;
    blinkEnd = now + 140;
  }

  ballX = (int16_t)(ballX + ballDx);
  if (ballX <= 10) {
    ballX = 10;
    ballDx = 2;
  }
  if (ballX >= 118) {
    ballX = 118;
    ballDx = -2;
  }
  ballDy = (int8_t)(ballDy + 1);
  ballY = (int16_t)(ballY + ballDy);
  if (ballY >= 56) {
    ballY = 56;
    ballDy = -5;
  }
  if (ballY <= 44 && ballDy < 0) {
    ballY = 44;
    ballDy = 0;
  }

  int16_t target = constrain((int16_t)(data.ax * 2.5f), -42, 42);
  tiltY = target;
  tiltX = (int16_t)(tiltX + (tiltY - tiltX) / 4);
}

static void drawBoot(uint32_t now) {
  uint32_t t = now - bootMs;
  int16_t top;
  if (t < 700) {
    top = (int16_t)(-52 + 54.0f * (float)t * (float)t / (700.0f * 700.0f));
  } else if (t < 1050) {
    top = (int16_t)(2.0f + 5.0f * sin(3.14159f * (float)(t - 700) / 350.0f));
  } else {
    top = 2;
  }
  u8g2.drawHLine(28, 56, 72);
  u8g2.drawXBM(40, top, 48, 48, SENSE_LOGO_48x48);
  if (t > 1400) {
    u8g2.setFont(u8g2_font_5x7_tf);
    u8g2.drawStr(57, 63, "SENSE");
  }
}

static void drawHome() {
  char b[16];
  wifiBars(2, 2, netOk);
  u8g2.setFont(u8g2_font_5x7_tf);
  u8g2.drawStr(16, 10, modelOk ? "AI ok" : "AI --");

  unsigned long s = (millis() - bootMs) / 1000;
  if (s < 60) {
    snprintf(b, sizeof(b), "%lus", s);
  } else if (s < 3600) {
    snprintf(b, sizeof(b), "%lum", s / 60);
  } else {
    snprintf(b, sizeof(b), "%luh%02lu", s / 3600, (s / 60) % 60);
  }
  uint8_t uw = u8g2.getStrWidth(b);
  u8g2.drawStr((uint8_t)(126 - uw), 10, b);
  drawBatt((uint8_t)(126 - uw - 17), 1);

  u8g2.drawHLine(0, 13, 128);

  fmtClock(b, sizeof(b));
  u8g2.setFont(u8g2_font_logisoso16_tf);
  u8g2.drawStr((uint8_t)((128 - u8g2.getStrWidth(b)) / 2), 33, b);

  u8g2.setFont(u8g2_font_5x7_tf);
  drawMascot(ballX, ballY, 6, lookX, lookY);
}

static void drawEnv() {
  char b[8];
  char v[12];
  titlePill("AMBIENTE");
  drawDots();
  snprintf(v, sizeof(v), "%s C", fmt1(data.t, b, 8));
  card(2, 16, "TEMP", v);
  snprintf(v, sizeof(v), "%s %%", fmt1(data.rh, b, 8));
  card(66, 16, "UMIDITA", v);
  if (devs.sgp) {
    snprintf(v, sizeof(v), "%u", data.voc);
  } else {
    snprintf(v, sizeof(v), "--");
  }
  card(2, 41, "VOC", v);
  if (data.noxReady) {
    snprintf(v, sizeof(v), "%u", data.nox);
  } else {
    snprintf(v, sizeof(v), "--");
  }
  card(66, 41, "NOX", v);
}

static void drawImu() {
  char a[40];
  char b1[8], b2[8], b3[8];
  titlePill("TILT");
  drawDots();
  if (!devs.lsm) {
    u8g2.setFont(u8g2_font_7x13_tf);
    u8g2.drawStr(14, 38, "sensore assente");
    return;
  }
  int8_t lx = (tiltY > 6) ? 1 : ((tiltY < -6) ? -1 : lookX);
  u8g2.drawHLine(14, 50, 100);
  drawMascot(64 + tiltX, 40, 10, lx, lookY);
  u8g2.setFont(u8g2_font_5x7_tf);
  snprintf(a, sizeof(a), "ax %s ay %s az %s", fmt1(data.ax, b1, 8),
           fmt1(data.ay, b2, 8), fmt1(data.az, b3, 8));
  u8g2.drawStr(2, 61, a);
}

static void drawMic() {
  char a[24];
  char b[8];
  titlePill("MIC");
  drawDots();
  for (uint8_t i = 0; i < 24; i++) {
    uint8_t h = micHist[i];
    if (h < 1) h = 1;
    u8g2.drawBox(4 + i * 5, 36 - h, 2, 2 * h + 1);
  }
  u8g2.setFont(u8g2_font_5x7_tf);
  snprintf(a, sizeof(a), "RMS %s V", fmt1(data.rms, b, 8));
  u8g2.drawStr(2, 63, a);
  u8g2.drawStr(78, 63, "ENT=CLICK");
}

static void drawSys() {
  char a[44];
  char v[8];
  titlePill("SISTEMA");
  drawDots();
  u8g2.setFont(u8g2_font_5x7_tf);
  snprintf(a, sizeof(a), "FW %s  up %lus", FW_VERSION,
           (unsigned long)((millis() - bootMs) / 1000));
  u8g2.drawStr(2, 24, a);

  chip(2, 28, 29, "SHT", devs.sht);
  chip(33, 28, 29, "LSM", devs.lsm);
  chip(64, 28, 29, "SGP", devs.sgp);
  chip(95, 28, 29, "HAP", devs.hap);

  chip(2, 42, 40, "OLED", devs.oled);
  chip(46, 42, 40, isnan(data.vbat) ? "BATT --" : "BATT OK",
       !isnan(data.vbat));

  u8g2.setFont(u8g2_font_5x7_tf);
  u8g2.drawStr(2, 60, "ENT: RESCAN I2C");
  u8g2.drawStr(74, 60, "LONG: HOME");
}

static void render() {
 dbgMark('D');
  if (!setChannel(CH_OLED)) return;
  u8g2.clearBuffer();
  uint32_t now = millis();
  if (now - bootMs < 1800) {
    drawBoot(now);
  } else {
    switch (page) {
      case PG_HOME: drawHome(); break;
      case PG_ENV: drawEnv(); break;
      case PG_IMU: drawImu(); break;
      case PG_MIC: drawMic(); break;
      case PG_SYS: drawSys(); break;
      default: break;
    }
  }
  u8g2.sendBuffer();
  if (transFrame) {
    transFrame--;
    u8g2.setDrawColor(2);
    u8g2.drawBox(0, 0, 128, 64);
    u8g2.sendBuffer();
    u8g2.setDrawColor(1);
  }
}

static void rescan() {
  Serial.println("--- I2C scan ---");
  const uint8_t chName[] = {CH_OLED, CH_IMU, CH_SHT, CH_SGP, CH_HAP};
  const char *labels[] = {"OLED", "IMU", "SHT", "SGP", "HAP"};
  for (uint8_t i = 0; i < 5; i++) {
    uint8_t found[8];
    uint8_t n = scanChannel(chName[i], found, 8);
    Serial.print(labels[i]);
    Serial.print(" CH");
    Serial.print(chName[i]);
    Serial.print(": ");
    if (n == 0) {
      Serial.println("vuoto");
    } else {
      for (uint8_t k = 0; k < n && k < 8; k++) {
        Serial.print("0x");
        Serial.print(found[k], HEX);
        Serial.print(' ');
      }
      Serial.println();
    }
  }
  initDevices();
}

static Ev pollButtons() {
  static uint8_t pinState = 0, lastStable = 0;
  static uint32_t lastChange = 0, pressStart = 0, nextRepeat = 0;
  static bool longFired = false;

  uint32_t now = millis();
  uint8_t raw = 0;
  raw |= (digitalRead(PIN_BTN_UP) == LOW) ? 0x1 : 0;
  raw |= (digitalRead(PIN_BTN_DN) == LOW) ? 0x2 : 0;
  raw |= (digitalRead(PIN_BTN_ENT) == LOW) ? 0x4 : 0;

  if (raw != pinState) {
    pinState = raw;
    lastChange = now;
    return EV_NONE;
  }
  if (now - lastChange < BTN_DEBOUNCE_MS) return EV_NONE;

  Ev ev = EV_NONE;
  if (pinState != lastStable) {
    if (pinState) {
      pressStart = now;
      nextRepeat = now + BTN_REPEAT_DELAY_MS;
      longFired = false;
      if (pinState != 0x4) ev = (pinState == 0x1) ? EV_UP : EV_DN;
    } else if (lastStable == 0x4 && !longFired) {
      ev = EV_ENT;
    }
    lastStable = pinState;
    return ev;
  }

  if (pinState == 0x4) {
    if (!longFired && now - pressStart >= BTN_LONG_MS) {
      longFired = true;
      ev = EV_ESC;
    }
  } else if (pinState && now >= nextRepeat) {
    nextRepeat = now + BTN_REPEAT_MS;
    ev = (pinState == 0x1) ? EV_UP : EV_DN;
  }
  return ev;
}

static void onEvent(Ev ev) {
  if (ev == EV_NONE) return;
  lastInputMs = millis();
  beep(BEEP_FREQ, BEEP_MS);

  Page before = page;
  switch (ev) {
    case EV_UP:
      page = (Page)((page + PG_COUNT - 1) % PG_COUNT);
      break;
    case EV_DN:
      page = (Page)((page + 1) % PG_COUNT);
      break;
    case EV_ESC:
      page = PG_HOME;
      break;
    case EV_ENT:
      hapticClick();
      if (page == PG_SYS) rescan();
      break;
    default:
      break;
  }
  if (page != before) transFrame = 1;
  render();
}

static bool udpBeginScan() {
 dbgMark('N');
  for (uint16_t p = NTP_PORT_LOCAL; p < NTP_PORT_LOCAL + 32; p++) {
    if (Udp.begin(p)) {
      Serial.print("NTP UDP: ok su porta ");
      Serial.println(p);
      return true;
    }
  }
  Serial.println("NTP UDP: ko su tutte le porte");
  return false;
}

void setup() {
  pinMode(PIN_BTN_UP, INPUT_PULLUP);
  pinMode(PIN_BTN_DN, INPUT_PULLUP);
  pinMode(PIN_BTN_ENT, INPUT_PULLUP);
  pinMode(PIN_SPK, OUTPUT);
  digitalWrite(PIN_SPK, LOW);
#if HAS_VBAT_JUMP
  pinMode(PIN_VBAT, INPUT);
#endif
  analogReadResolution(10);

  Serial.begin(115200);
  while (!Serial && millis() < 2000) {}
  Wire.begin();
  Wire.setClock(400000);

  float bsum = 0;
  for (int i = 0; i < 4000; i++) bsum += analogRead(PIN_MIC);
  micBias = bsum / 4000.0f;
  Serial.print("mic bias=");
  Serial.println(micBias);

  bootMs = millis();
  lastInputMs = bootMs;
  lastDemoMs = bootMs;
  nextLook = bootMs + 600;
  nextBlink = bootMs + 2200;
  rescan();
  render();

  ntpReady = udpBeginScan();
  ntpNextMs = millis() + 1500;
  ntpRetryBeginMs = millis();

  beep(BEEP_FREQ, 60);
  hapticClick();
}

// stampa "ST=c" solo nei punti critici (RPC/I2C/playback), con throttle 200ms:
// l'ultima riga prima del silenzio indica dove si e' bloccato il loop
static void dbgMark(char c) {
  uint32_t t = millis();
  if ((int32_t)(t - dbgPrintMs) >= 0) {
    dbgPrintMs = t + 200;
    dbgStage = c;
    Serial.print("ST=");
    Serial.println(c);
  }
}

void loop() {
  uint32_t now = millis();
  uint32_t nowUs = micros();

  if ((int32_t)(now - dbgHbMs) >= 0) {
    dbgHbMs = now + 2000;
    dbgHbN++;
    Serial.print("HB ");
    Serial.print(dbgHbN);
    Serial.print(" st=");
    Serial.println(dbgStage);
  }

  onEvent(pollButtons());
  if (!ntpReady && (int32_t)(now - ntpRetryBeginMs) >= 0) {
    ntpRetryBeginMs = now + 3000;
    if (udpBeginScan()) ntpNextMs = now + 500;
  }
  if ((int32_t)(now - nextUdpMs) >= 0) {
    nextUdpMs = now + UDP_POLL_MS;
    pollUdp(now);
  }
  ntpPoll(now);
  micTick(nowUs);
  if (playPending) {
    playPending = false;
    playNow();
  }
  serialCmd();
  modelOk = aiAliveMs && (now - aiAliveMs < 30000UL);

  if (due(tSht, now)) { mark(tSht, now); readSht(); }
  if (due(tSgp, now)) { mark(tSgp, now); readSgp(); }
  if (due(tImu, now)) { mark(tImu, now); readImu(); }
  if (due(tVbat, now)) { mark(tVbat, now); readVbat(); }
  if (due(tUi, now)) {
    mark(tUi, now);
    animTick(now);
    if (DEMO_IDLE_MS && now - lastInputMs >= DEMO_IDLE_MS &&
        now - lastDemoMs >= DEMO_PAGE_MS) {
      lastDemoMs = now;
      page = (Page)((page + 1) % PG_COUNT);
      transFrame = 1;
    }
    render();
  }
}
