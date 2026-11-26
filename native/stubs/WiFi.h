#pragma once
#include "Arduino.h"
#define WIFI_STA 1
#define WL_CONNECTED 3
struct IPAddressStub { String toString() const { return String("0.0.0.0"); } };
struct WiFiStub {
    void mode(int) {}
    void begin(const char*, const char*) {}
    int status() { return 0; }
    bool reconnect() { return true; }
    IPAddressStub localIP() { return IPAddressStub(); }
};
static WiFiStub WiFi;
