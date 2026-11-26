#include "telemetry.h"
#include <Arduino.h>
#include <WiFi.h>
#include <WebSocketsServer.h>
#include <ArduinoJson.h>
#include "config.h"
#include "shared_state.h"
#include "ml_models.h"

static WebSocketsServer ws(WEBSOCKET_PORT);
static uint32_t g_last_wifi_try = 0;

// Dashboard commands (text frames):
//   "calibrate"   -> baseline calibration (ANC off for BASELINE_SECONDS;
//                    noise source must be ON)
//   "clear_fault" -> unlatch the divergence guard and unmute the amp
static void on_ws_event(uint8_t num, WStype_t type, uint8_t* payload, size_t length) {
    (void)num;
    if (type != WStype_TEXT) return;
    String msg = String((const char*)payload);
    (void)length;
    if (msg == "calibrate") {
        g_cmd_baseline = true;
        Serial.println("[telemetry] baseline calibration requested");
    } else if (msg == "clear_fault") {
        g_cmd_clear_fault = true;
        Serial.println("[telemetry] fault clear requested");
    }
}

void telemetry_init() {
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    g_last_wifi_try = millis();

    Serial.print("[telemetry] connecting to WiFi");
    const uint32_t start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
        delay(250);
        Serial.print(".");
    }
    Serial.println();
    if (WiFi.status() == WL_CONNECTED) {
        Serial.print("[telemetry] IP ");
        Serial.println(WiFi.localIP().toString());
    } else {
        Serial.println("[telemetry] not connected yet; will keep retrying");
    }

    ws.begin();
    ws.onEvent(on_ws_event);
}

void telemetry_loop() {
    // Reconnect if the link drops (the first firmware drop tried once at boot).
    if (WiFi.status() != WL_CONNECTED && millis() - g_last_wifi_try > 5000) {
        g_last_wifi_try = millis();
        WiFi.reconnect();
    }

    ws.loop();

    static uint32_t last_send = 0;
    const uint32_t now = millis();
    if (now - last_send < TELEMETRY_PERIOD_MS) return;
    last_send = now;

    const AudioStats a = g_audio_stats.read();
    const MlStats m = g_ml_stats.read();
    const int cls = (m.class_id >= 0 && m.class_id < NUM_NOISE_CLASSES) ? m.class_id : 0;

    JsonDocument doc;
    doc["type"] = "telemetry";
    doc["t_ms"] = now;
    doc["rms_before"] = a.rms_before;
    doc["rms_after"] = a.rms_after;
    doc["attenuation_db"] = a.attenuation_db;
    doc["percent_cancelled"] = a.percent_cancelled;
    doc["calibrated"] = a.calibrated;
    doc["expected_percent"] = m.expected_percent;
    doc["noise_class"] = NOISE_CLASS_NAMES[cls];
    doc["confidence"] = m.confidence;
    doc["anc_gate_active"] = m.gate_active;
    doc["anc_active"] = a.anc_active;
    doc["fast_trip"] = m.fast_trip;
    doc["fault"] = a.fault;
    doc["guard_trips"] = a.guard_trips;
    doc["block_us_avg"] = a.block_us_avg;
    doc["block_us_max"] = a.block_us_max;
    doc["blocks_late"] = a.blocks_late;
    doc["mode"] = a.mode;

    float ref[2 * WAVEFORM_POINTS], err[2 * WAVEFORM_POINTS];
    if (g_wave_ref_ring.copy_latest(ref, 2 * WAVEFORM_POINTS) &&
        g_wave_err_ring.copy_latest(err, 2 * WAVEFORM_POINTS)) {
        JsonArray r = doc["waveform_ref"].to<JsonArray>();
        JsonArray e = doc["waveform_err"].to<JsonArray>();
        for (int i = 0; i < 2 * WAVEFORM_POINTS; i += 2) {   // decimate x2
            r.add(ref[i]);
            e.add(err[i]);
        }
    }

    String payload;
    serializeJson(doc, payload);
    ws.broadcastTXT(payload);
}
