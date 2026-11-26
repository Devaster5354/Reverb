#pragma once
struct WireStub { bool begin(int, int) { return true; } };
static WireStub Wire;
