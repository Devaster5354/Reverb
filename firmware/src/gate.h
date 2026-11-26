// gate.h
//
// Fast-pause / slow-confirm ANC gate. Mirrors anc_core/gating.py.
//   fast veto : speech-band energy on a 64 ms window pauses cancellation
//               immediately and holds the pause (VAD-style hangover).
//               Wrongly pausing costs a few ms of uncancelled noise.
//   slow gate : only the full classifier agreeing GATE_HYSTERESIS_COUNT
//               times in a row can turn cancellation ON. Wrongly
//               cancelling someone's voice is the failure worth avoiding.

#pragma once
#include "config.h"

inline bool is_cancel_class(int class_id) {
    return class_id != CLASS_QUIET && class_id != CLASS_VOICE;
}

class TwoTierGate {
public:
    // Call every ML tick.
    void update_fast(float ratio, float peak_conc) {
        if (ratio > FAST_TRIP_RATIO && peak_conc < FAST_TRIP_MAX_PEAK) {
            _fast_hold = FAST_TRIP_HOLD_TICKS;
        } else if (_fast_hold > 0) {
            _fast_hold--;
        }
    }

    // Call every SLOW_CLASSIFY_EVERY-th tick.
    void update_slow(int class_id) {
        if (is_cancel_class(class_id)) { _cancel_streak++; _pass_streak = 0; }
        else                           { _pass_streak++;  _cancel_streak = 0; }

        if (!_slow_gate && _cancel_streak >= GATE_HYSTERESIS_COUNT) _slow_gate = true;
        if (_slow_gate && _pass_streak >= GATE_HYSTERESIS_COUNT)    _slow_gate = false;
    }

    bool fast_trip() const { return _fast_hold > 0; }
    bool slow_gate() const { return _slow_gate; }
    bool active() const { return _slow_gate && !fast_trip(); }

private:
    int  _cancel_streak = 0;
    int  _pass_streak = 0;
    int  _fast_hold = 0;
    bool _slow_gate = false;       // fail-safe: off until the classifier agrees
};
