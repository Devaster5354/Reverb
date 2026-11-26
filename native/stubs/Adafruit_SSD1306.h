#pragma once
#include "Wire.h"
#define SSD1306_SWITCHCAPVCC 2
#define SSD1306_WHITE 1
class Adafruit_SSD1306 {
public:
    Adafruit_SSD1306(int, int, WireStub*, int) {}
    bool begin(int, int) { return true; }
    void clearDisplay() {}
    void setTextColor(int) {}
    void setTextSize(int) {}
    void setCursor(int, int) {}
    void print(const char*) {}
    void print(float, int = 2) {}
    void println(const char*) {}
    void println() {}
    void display() {}
};
