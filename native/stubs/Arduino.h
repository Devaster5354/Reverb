#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define HIGH 1
#define LOW 0
#define OUTPUT 1
inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
inline unsigned long millis() { return 0; }
inline void delay(unsigned long) {}
inline bool psramFound() { return false; }
inline void* ps_malloc(size_t n) { return malloc(n); }

class String {
public:
    String() {}
    String(const char* s) : _s(s) {}
    bool operator==(const char* o) const { return _s == o; }
    const char* c_str() const { return _s; }
private:
    const char* _s = "";
};

struct SerialStub {
    void begin(unsigned long) {}
    size_t print(const char*) { return 0; }
    size_t print(int) { return 0; }
    size_t print(float, int = 2) { return 0; }
    size_t println() { return 0; }
    size_t println(const char*) { return 0; }
    size_t println(const String&) { return 0; }
    size_t println(float, int = 2) { return 0; }
    int printf(const char*, ...) __attribute__((format(printf, 2, 3))) { return 0; }
    int available() { return 0; }
    int read() { return -1; }
    size_t write(const uint8_t*, size_t n) { return n; }
};
static SerialStub Serial;
