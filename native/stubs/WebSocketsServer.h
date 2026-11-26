#pragma once
#include "Arduino.h"
typedef enum { WStype_ERROR, WStype_DISCONNECTED, WStype_CONNECTED, WStype_TEXT } WStype_t;
class WebSocketsServer {
public:
    explicit WebSocketsServer(uint16_t) {}
    void begin() {}
    void loop() {}
    void onEvent(void (*)(uint8_t, WStype_t, uint8_t*, size_t)) {}
    bool broadcastTXT(String&) { return true; }
};
