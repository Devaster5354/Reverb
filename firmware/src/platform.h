// platform.h
//
// Lets the DSP core (dsp_filters, anc_controller, anc_features, gate)
// compile both on the ESP32 and natively on a laptop (see native/), so
// it can be tested against the Python reference without hardware.

#pragma once

#if defined(ARDUINO) || defined(ESP_PLATFORM)
  #include "esp_attr.h"      // IRAM_ATTR: keep hot code in internal RAM
#else
  #define IRAM_ATTR
#endif
