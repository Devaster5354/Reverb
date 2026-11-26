// main.cpp -- Reverb ANC firmware, ESP32-S3
//
//   audio_task  core 1, highest priority: read I2S block -> controller ->
//               write I2S block. Never blocks on a lock.
//   ml_task     core 0: fast voice veto every 20 ms, full classifier every
//               40 ms, two-tier gate.
//   telemetry   core 0, lowest priority: WiFi/WebSocket/OLED/serial.
//
// Serial commands (921600 baud): 'b' baseline calibration, 'c' secondary-path
// calibration (use tools/calibrate_secondary_path.py), 'f' clear fault.

#include <Arduino.h>
#include <math.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_timer.h"

#include "config.h"
#include "shared_state.h"
#include "audio_io.h"
#include "anc_controller.h"
#include "anc_features.h"
#include "gate.h"
#include "ml_models.h"
#include "secondary_path_coeffs.h"
#include "telemetry.h"
#include "display.h"

// ---- shared state definitions ----
SeqLock<AudioStats> g_audio_stats;
SeqLock<MlStats> g_ml_stats;
SampleRing<REF_RING_CAP> g_ref_ring;
SampleRing<WAVE_RING_CAP> g_wave_ref_ring;
SampleRing<WAVE_RING_CAP> g_wave_err_ring;
volatile bool g_gate_active = false;     // fail-safe: off until the classifier agrees
volatile bool g_cmd_baseline = false;
volatile bool g_cmd_cal_secondary = false;
volatile bool g_cmd_clear_fault = false;
float* g_cal_buf = nullptr;
volatile uint8_t g_cal_state = 0;

static AncController g_anc(SECONDARY_PATH_COEFFS, SECONDARY_PATH_TAPS);

enum Mode : uint8_t { MODE_NORMAL = 0, MODE_BASELINE = 1, MODE_SECONDARY = 2 };

// Must match prbs() in tools/calibrate_secondary_path.py exactly.
static uint16_t g_prbs = 0xACE1;
static inline float prbs_next() {
    const uint16_t lsb = g_prbs & 1u;
    g_prbs >>= 1;
    if (lsb) g_prbs ^= 0xB400u;
    return (g_prbs & 1u) ? CAL_AMPLITUDE : -CAL_AMPLITUDE;
}

static inline int32_t to_i2s(float v) {
    if (v > OUT_LIMIT) v = OUT_LIMIT;
    else if (v < -OUT_LIMIT) v = -OUT_LIMIT;
    return (int32_t)(v * 8388607.0f) * 256;      // 24-bit sample, left-justified in 32
}

// ==================================================================
// AUDIO TASK
// ==================================================================
static void audio_task(void*) {
    int32_t ref_raw[DMA_BUF_LEN], err_raw[DMA_BUF_LEN], out_raw[DMA_BUF_LEN];
    float ref_f[DMA_BUF_LEN], err_f[DMA_BUF_LEN];

    Mode mode = MODE_NORMAL;
    uint32_t base_n = 0, cal_idx = 0;
    double base_ref2 = 0.0, base_err2 = 0.0;
    const uint32_t base_target = (uint32_t)BASELINE_SECONDS * SAMPLE_RATE_HZ;

    AncStatus st = {};
    float block_avg = 0.0f, block_max = 0.0f;
    uint32_t blocks_total = 0, blocks_late = 0, blocks_since_reset = 0;
    const float period_us = 1.0e6f * DMA_BUF_LEN / SAMPLE_RATE_HZ;
    const uint32_t reset_every = SAMPLE_RATE_HZ / DMA_BUF_LEN;     // ~1 s
    bool amp_on = true;
#if LOOPBACK_TEST
    bool lb_armed = true, lb_level = false;
#endif

    audio_io_amp_enable(true);

    for (;;) {
        const size_t n = audio_io_read_block(ref_raw, err_raw, DMA_BUF_LEN);
        const int64_t t0 = esp_timer_get_time();

        // ---- commands, once per block ----
        if (g_cmd_clear_fault) { g_cmd_clear_fault = false; g_anc.clear_fault(); }
        if (mode == MODE_NORMAL && g_cmd_cal_secondary) {
            g_cmd_cal_secondary = false;
            if (g_cal_state == 0) {
                const size_t bytes = (size_t)CAL_SAMPLES * sizeof(float);
                g_cal_buf = (float*)(psramFound() ? ps_malloc(bytes) : malloc(bytes));
                if (g_cal_buf) { cal_idx = 0; g_prbs = 0xACE1; g_cal_state = 1; mode = MODE_SECONDARY; }
                else g_cal_state = 3;                                  // out of memory
            }
        } else if (mode == MODE_NORMAL && g_cmd_baseline) {
            g_cmd_baseline = false;
            base_n = 0; base_ref2 = 0.0; base_err2 = 0.0;
            mode = MODE_BASELINE;
        }

        const bool gate = g_gate_active;
        float blk_ref2 = 0.0f, blk_err2 = 0.0f;

        for (size_t i = 0; i < n; i++) {
            ref_f[i] = (float)(ref_raw[i] >> 8) / 8388608.0f;           // 24-bit -> [-1, 1)
            err_f[i] = (float)(err_raw[i] >> 8) / 8388608.0f;
            float out = 0.0f;

#if LOOPBACK_TEST
            out = ref_f[i] * LOOPBACK_GAIN;
            if (fabsf(ref_f[i]) > 0.2f && lb_armed) { lb_level = !lb_level; digitalWrite(PIN_DEBUG, lb_level); lb_armed = false; }
            if (fabsf(ref_f[i]) < 0.05f) lb_armed = true;
#else
            if (mode == MODE_SECONDARY) {
                out = prbs_next();
                g_cal_buf[cal_idx++] = err_f[i];
                if (cal_idx >= (uint32_t)CAL_SAMPLES) { mode = MODE_NORMAL; g_cal_state = 2; }
            } else if (mode == MODE_BASELINE) {
                g_anc.set_enabled(false);
                out = g_anc.process_sample(ref_f[i], err_f[i], &st);
                blk_ref2 += ref_f[i] * ref_f[i];
                blk_err2 += err_f[i] * err_f[i];
            } else {
                g_anc.set_enabled(gate);
                out = g_anc.process_sample(ref_f[i], err_f[i], &st);
            }
#endif
            out_raw[i] = to_i2s(out);
        }

        if (mode == MODE_BASELINE) {
            base_ref2 += blk_ref2; base_err2 += blk_err2; base_n += (uint32_t)n;
            if (base_n >= base_target) {
                g_anc.set_baseline((float)sqrt(base_ref2 / base_n), (float)sqrt(base_err2 / base_n));
                mode = MODE_NORMAL;
            }
        }

        // Fault latched -> hard-mute the amp; unmute when cleared.
        const bool want_amp = !st.fault;
        if (want_amp != amp_on) { amp_on = want_amp; audio_io_amp_enable(amp_on); }

        g_ref_ring.push_block(ref_f, n);
        g_wave_ref_ring.push_block(ref_f, n);
        g_wave_err_ring.push_block(err_f, n);

        // ---- timing: CPU time spent on this block, before the (blocking) write ----
        const float us = (float)(esp_timer_get_time() - t0);
        block_avg += 0.01f * (us - block_avg);
        if (us > block_max) block_max = us;
        blocks_total++;
        if (us > period_us) blocks_late++;
        if (++blocks_since_reset >= reset_every) { blocks_since_reset = 0; block_max = 0.0f; }

        AudioStats a;
        a.rms_before = st.rms_before;
        a.rms_after = st.rms_after;
        a.attenuation_db = st.attenuation_db;
        a.percent_cancelled = st.percent_cancelled;
        a.calibrated = st.calibrated;
        a.fault = st.fault;
        a.anc_active = st.active;
        a.guard_trips = st.guard_trips;
        a.block_us_avg = block_avg;
        a.block_us_max = block_max;
        a.blocks_late = blocks_late;
        a.blocks_total = blocks_total;
        a.mode = (uint8_t)mode;
        g_audio_stats.write(a);

        audio_io_write_block(out_raw, n);
    }
}

// ==================================================================
// ML TASK: fast voice veto + slow classifier + gate
// ==================================================================
static void ml_task(void*) {
    static float window[FEATURE_WINDOW_SAMPLES];
    static float fast_win[FAST_WINDOW_SAMPLES];
    TwoTierGate gate;
    MlFeatures feats = {};
    FastFeatures fast = {0.0f, 1.0f};
    ClassificationResult cls = {CLASS_QUIET, 0.0f};
    float expected = 0.0f;
    uint32_t tick = 0;
    TickType_t last = xTaskGetTickCount();

    for (;;) {
        vTaskDelayUntil(&last, pdMS_TO_TICKS(ML_TASK_PERIOD_MS));

        if (g_ref_ring.copy_latest(fast_win, FAST_WINDOW_SAMPLES)) {
            compute_fast_features(fast_win, FAST_WINDOW_SAMPLES, &fast);
            gate.update_fast(fast.speech_ratio, fast.peak_conc);
        }
        if (tick % SLOW_CLASSIFY_EVERY == 0 &&
            g_ref_ring.copy_latest(window, FEATURE_WINDOW_SAMPLES)) {
            compute_features(window, FEATURE_WINDOW_SAMPLES, &feats);
            cls = classify(feats);
            expected = predict_expected_percent(feats, cls.class_id);
            gate.update_slow(cls.class_id);
        }
        tick++;

        g_gate_active = gate.active();

        MlStats m;
        m.class_id = cls.class_id;
        m.confidence = cls.confidence;
        m.expected_percent = expected;
        m.gate_active = gate.active();
        m.fast_trip = gate.fast_trip();
        m.speech_ratio = fast.speech_ratio;
        m.peak_conc = fast.peak_conc;
        g_ml_stats.write(m);

        // Give Core 0's idle task a guaranteed breather after feature/ML work
        vTaskDelay(pdMS_TO_TICKS(5));
        last = xTaskGetTickCount();
    }
}
// ==================================================================
// TELEMETRY TASK: WiFi, WebSocket, OLED, serial commands, calibration dump
// ==================================================================
static void stream_calibration() {
    if (g_cal_state == 3) {
        Serial.println("[cal] out of memory");
        g_cal_state = 0;
        return;
    }
    if (g_cal_state != 2 || !g_cal_buf) return;

    Serial.printf("RVCAL1 N=%u fs=%u\n", (unsigned)CAL_SAMPLES, (unsigned)SAMPLE_RATE_HZ);
    const uint8_t* p = (const uint8_t*)g_cal_buf;
    size_t left = (size_t)CAL_SAMPLES * sizeof(float);
    while (left > 0) {
        const size_t chunk = left > 1024 ? 1024 : left;
        Serial.write(p, chunk);
        p += chunk;
        left -= chunk;
        vTaskDelay(1);
    }
    Serial.print("\nEND\n");
    free(g_cal_buf);
    g_cal_buf = nullptr;
    g_cal_state = 0;
}

static void telemetry_task(void*) {
    telemetry_init();
    display_init();
    uint32_t last_display = 0;

    for (;;) {
        while (Serial.available()) {
            const char c = (char)Serial.read();
            if (c == 'b') g_cmd_baseline = true;
            else if (c == 'c') g_cmd_cal_secondary = true;
            else if (c == 'f') g_cmd_clear_fault = true;
        }
        stream_calibration();

        telemetry_loop();

        if (millis() - last_display > 250) {
            last_display = millis();
            display_update(g_audio_stats.read(), g_ml_stats.read());
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}

void setup() {
    Serial.begin(921600);
    delay(200);
    pinMode(PIN_DEBUG, OUTPUT);

    if (!audio_io_init()) {
        Serial.println("[main] FATAL: audio_io_init() failed");
        while (true) delay(1000);
    }

    xTaskCreatePinnedToCore(audio_task, "audio", 8192, nullptr, AUDIO_TASK_PRIORITY, nullptr, AUDIO_TASK_CORE);
    xTaskCreatePinnedToCore(ml_task, "ml", 16384, nullptr, ML_TASK_PRIORITY, nullptr, ML_TASK_CORE);
    xTaskCreatePinnedToCore(telemetry_task, "telemetry", 8192, nullptr, TELEMETRY_TASK_PRIORITY, nullptr, TELEMETRY_TASK_CORE);
}

void loop() {
    vTaskDelay(pdMS_TO_TICKS(1000));
}
