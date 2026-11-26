#pragma once
#include "Arduino.h"
class JsonArray { public: template <class T> void add(T) {} };
class JsonVariant {
public:
    template <class T> JsonVariant& operator=(T) { return *this; }
    template <class T> T to() { return T(); }
};
class JsonDocument { public: JsonVariant operator[](const char*) { return JsonVariant(); } };
template <class D> size_t serializeJson(const D&, String&) { return 0; }
