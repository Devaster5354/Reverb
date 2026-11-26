// config.h
//
// Central configuration for the Reverb ANC firmware.
//
// Constants that also exist in anc_core/config.py and matlab/run_all.m
// are checked by `python tools/check_config_sync.py` -- run it before
// flashing. Edit WIFI_SSID / WIFI_PASSWORD and check the pin
// assignments against your wiring and board revision.

#pragma once

// ======================================================
// AUDIO
//
// Latency budget at 16 kHz (see docs/Integration_plan.md):
//   INMP441 internal filter   17.2/fs  = 1.08 ms   (datasheet; 0.36 ms at 48 kHz)
//   input DMA wait            0.5-1 ms  (DMA_BUF_LEN / fs)
//   block compute             0.1-0.4 ms
//   output DMA queue          1-3 ms    (up to DMA_BUF_COUNT * DMA_BUF_LEN / fs)
//   => roughly 2.7-5.5 ms; MEASURE it (LOOPBACK_TEST) before trusting this.
// Required reference-mic -> speaker spacing ~= 0.343 m per ms of latency.
//
// Alternative profiles (change FXLMS_TAPS / SECONDARY_PATH_TAPS with fs,
// update anc_core/config.py + matlab/run_all.m, and re-check compute
// load with the block_us_* telemetry):
//   32 kHz: FXLMS_TAPS 96,  SECONDARY_PATH_TAPS 320, DMA_BUF_LEN 32
//   48 kHz: FXLMS_TAPS 144, SECONDARY_PATH_TAPS 480, DMA_BUF_LEN 48
// ======================================================

#define SAMPLE_RATE_HZ          16000
#define DMA_BUF_LEN             16
#define DMA_BUF_COUNT           3

// ======================================================
// CONTROLLER
// ======================================================

#define FXLMS_TAPS              48
#define FXLMS_MU                0.02f
#define LEAKAGE                 1e-5f
#define NLMS_EPS                1e-3f      // normalisation floor (cold-window blow-up guard)
#define SECONDARY_PATH_TAPS     160        // must cover loop latency + acoustic path
#define PREDICTOR_TAPS          16
#define PREDICTOR_HORIZON       0          // 0 = bypassed (did not help in simulation)
#define PREDICTOR_MU            0.05f

// ---- divergence guard ----
#define GUARD_AMP               1.5f       // trip if error stays > 1.5x un-cancelled level
#define GUARD_MIN_ABS           0.01f
#define GUARD_TRIP_SAMPLES      320
#define GUARD_HOLD_SAMPLES      8000
#define GUARD_MAX_TRIPS         3

// ======================================================
// FEATURES, CLASSIFIER, GATE
// ======================================================

#define FEATURE_WINDOW_SAMPLES  8192       // 512 ms: needed for the 3-8 Hz modulation feature
#define FAST_WINDOW_SAMPLES     1024       // 64 ms
#define ML_TASK_PERIOD_MS       20
#define SLOW_CLASSIFY_EVERY     2          // slow classifier every 2nd tick (40 ms)
#define GATE_HYSTERESIS_COUNT   3          // consecutive agreeing slow reads to resume
#define FAST_TRIP_RATIO         0.35f
#define FAST_TRIP_MAX_PEAK      0.20f
#define FAST_TRIP_HOLD_TICKS    15         // 15 x 20 ms hang time after the last trip
#define NUM_NOISE_CLASSES       5
#define NUM_ML_FEATURES         6

#define CLASS_QUIET      0
#define CLASS_HVAC_HUM   1
#define CLASS_TRAFFIC    2
#define CLASS_MACHINERY  3
#define CLASS_VOICE      4

// ======================================================
// CALIBRATION / TEST MODES
// ======================================================

#define CAL_SAMPLES             32768      // 2 s of PRBS at 16 kHz (= N_SAMPLES in the Python tool)
#define CAL_AMPLITUDE           0.3f       // keep equal to AMPLITUDE in tools/calibrate_secondary_path.py
#define BASELINE_SECONDS        2
#define OUT_LIMIT               0.8f       // hard clamp on the anti-noise sample (speaker/ear safety)
#define SWAP_MIC_CHANNELS       0          // 1 if ref/err arrive swapped on your board

// Set to 1 to copy the reference mic straight to the speaker (gain
// LOOPBACK_GAIN) and toggle PIN_DEBUG on every loud onset. Measure the
// mic -> speaker delay on a scope / recorder: that is your real loop latency.
#define LOOPBACK_TEST           0
#define LOOPBACK_GAIN           0.5f

// ======================================================
// TELEMETRY / DISPLAY
// ======================================================

#define WIFI_SSID               "Galaxy M32 5GC9A4"
#define WIFI_PASSWORD           "password"
#define WEBSOCKET_PORT          81
#define TELEMETRY_PERIOD_MS     200
#define WAVEFORM_POINTS         128

#define OLED_I2C_ADDR           0x3C
#define OLED_WIDTH              128
#define OLED_HEIGHT             64

// ======================================================
// PINS -- ESP32-S3-DevKitC-1 (verify against your board revision;
// these avoid strapping pins, USB (19/20), UART0 (43/44) and the
// octal-PSRAM pins (35-37) of N8R8/N16R8 modules)
// ======================================================

#define PIN_MIC_BCLK            4
#define PIN_MIC_WS              5
#define PIN_MIC_SD              6
#define PIN_AMP_SD              7          // MAX98357A SD_MODE: HIGH = on, LOW = muted
#define PIN_OLED_SDA            8
#define PIN_OLED_SCL            9
#define PIN_SPK_BCLK            15
#define PIN_SPK_WS              16
#define PIN_SPK_DOUT            17
#define PIN_DEBUG               18         // scope trigger for LOOPBACK_TEST

// ======================================================
// FREERTOS
// ======================================================

#define AUDIO_TASK_CORE         1
#define AUDIO_TASK_PRIORITY     24
#define ML_TASK_CORE            0
#define ML_TASK_PRIORITY        10
#define TELEMETRY_TASK_CORE     0
#define TELEMETRY_TASK_PRIORITY 5
