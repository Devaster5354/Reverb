// shared_state.h
//
// Lock-free hand-off between the three tasks. The audio task (core 1,
// highest priority) must NEVER block on a lock held by a slower task:
//   - AudioStats / MlStats : single-writer seqlocks (readers retry)
//   - SampleRing           : single-writer ring buffer, newest-N reads
//   - volatile flags       : single writer each
// (The first firmware drop took a mutex several times per sample.)

#pragma once
#include <Arduino.h>
#include <string.h>
#include "config.h"

struct AudioStats {
    float rms_before, rms_after, attenuation_db, percent_cancelled;
    bool calibrated, fault, anc_active;
    uint32_t guard_trips;
    float block_us_avg, block_us_max;     // CPU time per DMA block (NOT end-to-end latency)
    uint32_t blocks_late, blocks_total;   // blocks whose compute exceeded one block period
    uint8_t mode;                         // 0 normal, 1 baseline cal, 2 secondary cal
};

struct MlStats {
    int class_id;
    float confidence;
    float expected_percent;               // regressor: expected % cancelled
    bool gate_active, fast_trip;
    float speech_ratio, peak_conc;
};

template <typename T>
class SeqLock {
public:
    void write(const T& v) {              // single writer only
        _seq = _seq + 1;
        __sync_synchronize();
        _val = v;
        __sync_synchronize();
        _seq = _seq + 1;
    }
    T read() const {
        T out;
        uint32_t s0, s1;
        do {
            s0 = _seq;
            __sync_synchronize();
            out = _val;
            __sync_synchronize();
            s1 = _seq;
        } while ((s0 & 1u) || s0 != s1);
        return out;
    }
private:
    volatile uint32_t _seq = 0;
    T _val{};
};

// Single-writer ring of float samples. CAP must exceed the largest
// read by a safety margin (the writer keeps advancing during a copy),
// e.g. FEATURE_WINDOW_SAMPLES + 1024.
template <size_t CAP>
class SampleRing {
public:
    void push_block(const float* x, size_t n) {
        size_t p = _pos;
        for (size_t i = 0; i < n; i++) {
            _buf[p] = x[i];
            if (++p == CAP) p = 0;
        }
        _count = (_count + n > CAP) ? CAP : _count + n;
        __sync_synchronize();
        _pos = p;
    }
    // Newest `count` samples, oldest first. False until that many exist.
    bool copy_latest(float* out, size_t count) const {
        if (count > CAP || _count < count) return false;
        __sync_synchronize();
        const size_t p = _pos;
        const size_t start = (p + CAP - count) % CAP;
        const size_t first = (CAP - start < count) ? (CAP - start) : count;
        memcpy(out, &_buf[start], first * sizeof(float));
        if (first < count) memcpy(out + first, &_buf[0], (count - first) * sizeof(float));
        return true;
    }
private:
    float _buf[CAP] = {0};
    volatile size_t _pos = 0;
    volatile size_t _count = 0;
};

constexpr size_t REF_RING_CAP = FEATURE_WINDOW_SAMPLES + 1024;
constexpr size_t WAVE_RING_CAP = 512;

extern SeqLock<AudioStats> g_audio_stats;
extern SeqLock<MlStats> g_ml_stats;
extern SampleRing<REF_RING_CAP> g_ref_ring;
extern SampleRing<WAVE_RING_CAP> g_wave_ref_ring;
extern SampleRing<WAVE_RING_CAP> g_wave_err_ring;

extern volatile bool g_gate_active;        // ml_task  -> audio_task
extern volatile bool g_cmd_baseline;       // telemetry-> audio_task: run baseline calibration
extern volatile bool g_cmd_cal_secondary;  // serial 'c' -> audio_task: PRBS calibration
extern volatile bool g_cmd_clear_fault;    // telemetry-> audio_task
extern float* g_cal_buf;                   // PRBS capture (error-mic samples)
extern volatile uint8_t g_cal_state;       // 0 idle, 1 capturing, 2 ready to stream, 3 out of memory
