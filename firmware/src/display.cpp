#include "display.h"
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "ml_models.h"

static Adafruit_SSD1306 oled(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);

bool display_init() {
    Wire.begin(PIN_OLED_SDA, PIN_OLED_SCL);
    if (!oled.begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDR)) return false;
    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);
    oled.setCursor(0, 0);
    oled.println("Reverb ANC");
    oled.println("starting...");
    oled.display();
    return true;
}

void display_update(const AudioStats& a, const MlStats& m) {
    const char* state = a.fault ? "FAULT (muted)"
                      : a.mode == 1 ? "calibrating"
                      : a.mode == 2 ? "calibrating S(z)"
                      : a.anc_active ? "ANC ON"
                      : "paused";
    const int cls = (m.class_id >= 0 && m.class_id < NUM_NOISE_CLASSES) ? m.class_id : 0;

    oled.clearDisplay();
    oled.setCursor(0, 0);
    oled.setTextSize(1);
    oled.print("Noise: ");
    oled.println(NOISE_CLASS_NAMES[cls]);
    oled.print("State: ");
    oled.println(state);

    oled.setTextSize(2);
    oled.print(a.attenuation_db, 1);
    oled.println(" dB");

    oled.setTextSize(1);
    if (a.calibrated) {
        oled.print("Cancelled: ");
        oled.print(a.percent_cancelled, 0);
        oled.println("%");
    } else {
        oled.println("Cancelled: (calibrate)");
    }
    oled.print("CPU/blk: ");
    oled.print(a.block_us_avg, 0);
    oled.println(" us");
    oled.display();
}
