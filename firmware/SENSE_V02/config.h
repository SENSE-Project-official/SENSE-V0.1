#pragma once

#include <Arduino.h>

#define FW_VERSION "0.2.1-bench"

#define PIN_BTN_UP 2
#define PIN_BTN_DN 3
#define PIN_BTN_ENT 4
#define PIN_SPK 5
#define PIN_HAP_TRIG 9
#define PIN_MIC A0
#define PIN_VBAT A1

#define HAS_VBAT_JUMP 0
#define HAS_TCA_MUX 0

#define TCA_ADDR 0x70
#define CH_OLED 0
#define CH_IMU 1
#define CH_SHT 2
#define CH_SGP 3
#define CH_HAP 4

#define OLED_ADDR 0x3C
#define LSM6DSO_ADDR 0x6A
#define SHT41_ADDR 0x44
#define SGP41_ADDR 0x59
#define DRV2605_ADDR 0x5A

#define ADC_MAX 1023.0f
#define ADC_VREF 3.3f
#define VBAT_DIV 2.0f

#define MIC_SAMPLES 200
#define MIC_SCALE 12.0f

#define UI_PERIOD_MS 100
#define DEMO_IDLE_MS 10000
#define DEMO_PAGE_MS 5000
#define SHT_PERIOD_MS 500
#define SGP_PERIOD_MS 1000
#define IMU_PERIOD_MS 50
#define MIC_PERIOD_MS 100
#define VBAT_PERIOD_MS 2000
#define SGP_WARMUP_MS 10000

#define BTN_DEBOUNCE_MS 25
#define BTN_LONG_MS 700
#define BTN_REPEAT_DELAY_MS 400
#define BTN_REPEAT_MS 300

#define HAP_LIBRARY_LRA 6
#define HAP_FX_CLICK 1

#define BEEP_FREQ 3000
#define BEEP_MS 18

#define NTP_SERVER "pool.ntp.org"
#define NTP_PORT_LOCAL 8888
#define NTP_RETRY_MS 60000UL
#define NTP_TIMEOUT_MS 1500UL
#define TZ_OFFSET_MIN 60
