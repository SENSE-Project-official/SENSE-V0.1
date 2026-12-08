const uint8_t MIC_PIN = A0;

#include <Sound_Monitor_K10_inferencing.h>

#ifndef STM32U585xx
#define STM32U585xx
#endif
#include <stm32u5xx.h>

#define CAPTURE_MS 1000UL
#define CAP_BUF_SAMPLES 46000
#define ADC_MID 2048.0f
#define ADC_TO_INT16 32.0f

static int16_t capBuf[CAP_BUF_SAMPLES];
static size_t capN = 0;
static float capBias = 2048.0f;
static uint32_t capRate = 44100;
static uint32_t capElapsedUs = 0;
static bool adcFastOk = false;

static uint16_t adcFastRead() {
  ADC1->ISR = ADC_ISR_EOC | ADC_ISR_OVR;
  ADC1->CR |= ADC_CR_ADSTART;
  uint32_t guard = 0;
  while (!(ADC1->ISR & ADC_ISR_EOC)) {
    if (++guard > 8000000UL) return 0xFFFF;
  }
  return (uint16_t)(ADC1->DR & 0x0FFF);
}

static bool initAdcFast() {
  Serial.print("ADC1 CFGR1=");
  Serial.print(ADC1->CFGR1, HEX);
  Serial.print(" CFGR2=");
  Serial.print(ADC1->CFGR2, HEX);
  Serial.print(" SMPR1=");
  Serial.print(ADC1->SMPR1, HEX);
  Serial.print(" CCR=");
  Serial.print(ADC12_COMMON->CCR, HEX);
  Serial.print(" RCC.CCIPR2=");
  Serial.println(RCC->CCIPR2, HEX);

  ADC1->IER = 0;
  ADC1->CFGR2 &= ~(ADC_CFGR2_OVSR_Msk | ADC_CFGR2_OVSS_Msk |
                   ADC_CFGR2_ROVSE_Msk | ADC_CFGR2_JOVSE_Msk);
  ADC1->SMPR1 = 0;
  ADC1->SQR1 = (9U << ADC_SQR1_SQ1_Pos);

  uint32_t t0 = micros();
  uint32_t n = 0;
  for (n = 0; n < 2000; n++) {
    if (adcFastRead() == 0xFFFF) {
      Serial.print("ADC diretto: EOC timeout, ISR=");
      Serial.println(ADC1->ISR, HEX);
      return false;
    }
  }
  uint32_t dt = micros() - t0;
  if (dt == 0) dt = 1;
  float hz = 1000000.0f * (float)n / (float)dt;
  Serial.print("ADC1 diretto (SMP=2.5cyc): ");
  Serial.print(hz, 0);
  Serial.println(" Hz");
  return hz >= 40000.0f;
}

static int micGet(size_t offset, size_t length, float *out_ptr) {
  if (capN < 2) {
    for (size_t i = 0; i < length; i++) out_ptr[i] = 0.0f;
    return 0;
  }
  const double step = (double)(capN - 1) / (double)(EI_CLASSIFIER_RAW_SAMPLE_COUNT - 1);
  for (size_t i = 0; i < length; i++) {
    double p = (double)(offset + i) * step;
    size_t j = (size_t)p;
    float a;
    float b;
    if (j >= capN - 1) {
      a = (float)capBuf[capN - 1] - capBias;
      b = a;
      p = (double)(capN - 1);
    } else {
      a = (float)capBuf[j] - capBias;
      b = (float)capBuf[j + 1] - capBias;
    }
    float f = (float)(p - (double)j);
    float y = (a + (b - a) * f) * ADC_TO_INT16;
    if (y > 32767.0f) y = 32767.0f;
    if (y < -32768.0f) y = -32768.0f;
    out_ptr[i] = y;
  }
  return 0;
}

static float measureAnalogHz() {
  const uint16_t n = 1000;
  uint32_t t0 = micros();
  for (uint16_t i = 0; i < n; i++) analogRead(MIC_PIN);
  uint32_t dt = micros() - t0;
  if (dt == 0) dt = 1;
  return 1000000.0f * (float)n / (float)dt;
}

static bool capture1s() {
  const uint32_t interval = 1000000UL / capRate;
  const uint32_t dur = CAPTURE_MS * 1000UL;
  size_t n = 0;
  uint64_t sum = 0;
  uint32_t t0 = micros();
  uint32_t next = t0;
  for (;;) {
    uint32_t now = micros();
    if ((uint32_t)(now - t0) >= dur) break;
    if (n >= CAP_BUF_SAMPLES) break;
    if ((int32_t)(now - next) < 0) continue;
    uint16_t s;
    if (adcFastOk) {
      s = adcFastRead();
      if (s == 0xFFFF) s = (uint16_t)analogRead(MIC_PIN) << 2;
    } else {
      s = (uint16_t)analogRead(MIC_PIN) << 2;
    }
    capBuf[n++] = (int16_t)s;
    sum += s;
    next += interval;
  }
  capElapsedUs = micros() - t0;
  capN = n;
  capBias = n ? (float)((double)sum / (double)n) : ADC_MID;
  return n > 1000;
}

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 4000) {}
  analogReadResolution(10);

  Serial.println();
  Serial.println("== SENSE: prova MAX9814 + modello AI locale ==");
  Serial.print("Modello: Edge Impulse '");
  Serial.print(EI_CLASSIFIER_PROJECT_NAME);
  Serial.println("'");
  Serial.print("Classi:  ");
  for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
    Serial.print(ei_classifier_inferencing_categories[i]);
    if (i + 1 < EI_CLASSIFIER_LABEL_COUNT) Serial.print(", ");
  }
  Serial.println();
  Serial.print("Finestra: ");
  Serial.print(EI_CLASSIFIER_RAW_SAMPLE_COUNT);
  Serial.print(" campioni @ ");
  Serial.print(EI_CLASSIFIER_FREQUENCY);
  Serial.println(" Hz (1 s)");
  Serial.print("Input NN: ");
  Serial.print(EI_CLASSIFIER_NN_INPUT_FRAME_SIZE);
  Serial.print(" byte int8, soglia ");
  Serial.println(EI_CLASSIFIER_THRESHOLD, 2);

  float maxHz = measureAnalogHz();
  Serial.print("analogRead (driver Zephyr): ");
  Serial.print(maxHz, 0);
  Serial.println(" Hz");

  adcFastOk = initAdcFast();
  if (!adcFastOk) {
    Serial.println("ADC diretto non disponibile, uso analogRead");
  }

  float want = adcFastOk ? (float)EI_CLASSIFIER_FREQUENCY : maxHz * 0.95f;
  if (want > (float)EI_CLASSIFIER_FREQUENCY) want = (float)EI_CLASSIFIER_FREQUENCY;
  if (want > (float)(CAP_BUF_SAMPLES - 2000)) want = (float)(CAP_BUF_SAMPLES - 2000);
  capRate = (uint32_t)want;
  if (capRate < 2000) capRate = 2000;

  Serial.print("Cattura: ");
  Serial.print(capRate);
  Serial.print(" Hz");
  if (capRate < EI_CLASSIFIER_FREQUENCY) {
    Serial.print(" -> upsample a ");
    Serial.print(EI_CLASSIFIER_FREQUENCY);
  }
  Serial.println(" Hz");
  Serial.println("Parla o fai suoni nel microfono: una finestra ogni ~1,2 s");
  Serial.println();
}

void loop() {
  if (!capture1s()) {
    Serial.println("ERR: cattura vuota");
    delay(500);
    return;
  }

  signal_t signal;
  signal.total_length = EI_CLASSIFIER_RAW_SAMPLE_COUNT;
  signal.get_data = &micGet;
  ei_impulse_result_t result = {0};

  uint32_t t0 = millis();
  EI_IMPULSE_ERROR res = run_classifier(&signal, &result, false);
  uint32_t dt = millis() - t0;

  if (res != EI_IMPULSE_OK) {
    Serial.print("ERR run_classifier: ");
    Serial.println((int)res);
    delay(500);
    return;
  }

  float hz = (float)capN * 1000000.0f / (float)(capElapsedUs ? capElapsedUs : 1);
  Serial.print("[finestra ");
  Serial.print(adcFastOk ? "diretto" : "zephyr");
  Serial.print("] ");
  Serial.print(capN);
  Serial.print(" camp @ ");
  Serial.print(hz, 0);
  Serial.print(" Hz | totale ");
  Serial.print(dt);
  Serial.print(" ms (DSP ");
  Serial.print(result.timing.dsp);
  Serial.print(" + NN ");
  Serial.print(result.timing.classification);
  Serial.println(" ms)");

  size_t top = 0;
  for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
    if (result.classification[i].value > result.classification[top].value) top = i;
  }
  for (size_t i = 0; i < EI_CLASSIFIER_LABEL_COUNT; i++) {
    Serial.print("  ");
    Serial.print(result.classification[i].label);
    Serial.print(": ");
    Serial.print((int)(result.classification[i].value * 100.0f + 0.5f));
    Serial.println("%");
  }

  float conf = result.classification[top].value;
  if (conf >= EI_CLASSIFIER_THRESHOLD) {
    Serial.print(">>> RISPOSTA: ");
    Serial.print(result.classification[top].label);
    Serial.print(" (");
    Serial.print((int)(conf * 100.0f + 0.5f));
    Serial.println("%)");
  } else {
    Serial.println("--- nessuna risposta, confidenza sotto soglia ---");
  }
  Serial.println();
  delay(150);
}
