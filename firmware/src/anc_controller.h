// anc_controller.h
//
// Filtered-x LMS controller with divergence guard. Mirrors
// anc_core/pipeline.py (AncPipeline / DivergenceGuard) -- see
// tools/compare_native.py, which runs both on identical input.
//
// Per-sample flow (same two phases as the Python reference):
//   compute_output(ref)  : (optional predictor) -> push the controller
//                          input and filtered-reference windows ->
//                          anti-noise sample
//   adapt(err)           : NLMS update with the measured error mic
// Firmware calls process_sample() which does both. The windows keep
// running while ANC is paused so they are warm when it resumes -- a
// cold window plus a large error otherwise blows the weights up.

#pragma once
#include <stddef.h>
#include <stdint.h>
#include "config.h"
#include "dsp_filters.h"

struct AncParams {
    size_t   fxlms_taps        = FXLMS_TAPS;
    float    fxlms_mu          = FXLMS_MU;
    float    leakage           = LEAKAGE;
    float    eps               = NLMS_EPS;
    size_t   predictor_taps    = PREDICTOR_TAPS;
    size_t   predictor_horizon = PREDICTOR_HORIZON;   // 0 = bypass
    float    predictor_mu      = PREDICTOR_MU;
    bool     use_guard         = true;
    uint32_t hold_samples      = GUARD_HOLD_SAMPLES;
    uint32_t max_trips         = GUARD_MAX_TRIPS;
};

struct AncStatus {
    float    rms_before;          // reference-mic level (EMA)
    float    rms_after;           // error-mic level (EMA)
    float    attenuation_db;      // 20 log10(rms_before / rms_after)
    float    percent_cancelled;   // vs. baseline error level; 0 until calibrated
    bool     calibrated;
    bool     fault;               // guard latched ANC off
    bool     active;
    uint32_t guard_trips;
};

// Trips when the error-to-reference ratio (smoothed ~12 ms) stays above
// GUARD_AMP x the un-cancelled ratio for GUARD_TRIP_SAMPLES: the
// controller is making things worse than doing nothing.
class DivergenceGuard {
public:
    DivergenceGuard() { rearm(); }
    void rearm() { _ref_f = 0.0f; _err_f = 0.0f; _count = 0; }
    bool update(float ref, float err, float uncancelled_ratio);

private:
    float _ref_f, _err_f;
    uint32_t _count;
};

class AncController {
public:
    // secondary_hat must outlive the controller (not copied).
    AncController(const float* secondary_hat, size_t secondary_taps,
                  const AncParams& params = AncParams());
    ~AncController();
    AncController(const AncController&) = delete;
    AncController& operator=(const AncController&) = delete;

    void set_enabled(bool e) { _enabled = e; }
    // Levels measured with ANC OFF (the dashboard's calibrate button).
    void set_baseline(float ref_rms, float err_rms);
    void clear_fault();
    bool active() const { return _enabled && _hold == 0 && !_fault; }

    float compute_output(float ref);
    AncStatus adapt(float err);

    // Firmware entry point: one call per sample pair. Returns the
    // anti-noise sample to play.
    float process_sample(float ref, float err, AncStatus* status);

private:
    void trip();

    AncParams _p;
    LinearPredictor* _predictor;     // null when horizon == 0
    AdaptiveFIR _fxlms;
    FixedFIR _secondary;
    RollingWindow _filtered_ref;
    DivergenceGuard _guard;

    bool _enabled, _was_active, _fault;
    uint32_t _hold, _trips;
    float _last_ref;
    float _rms_before_ema, _rms_after_ema;
    float _baseline_err_rms, _uncancelled_ratio;
};
