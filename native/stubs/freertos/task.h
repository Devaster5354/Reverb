#pragma once
#include "FreeRTOS.h"
typedef void (*TaskFunction_t)(void*);
inline void vTaskDelay(TickType_t) {}
inline TickType_t xTaskGetTickCount() { return 0; }
inline void vTaskDelayUntil(TickType_t*, TickType_t) {}
inline BaseType_t xTaskCreatePinnedToCore(TaskFunction_t, const char*, uint32_t, void*,
                                          UBaseType_t, TaskHandle_t*, BaseType_t) { return 1; }
