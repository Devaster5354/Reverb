#pragma once

// WiFi + WebSocket telemetry. Runs on the low-priority telemetry task only.
void telemetry_init();
void telemetry_loop();     // call often; sends every TELEMETRY_PERIOD_MS
