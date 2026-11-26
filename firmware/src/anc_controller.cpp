#include "anc_controller.h"
#include <math.h>

static const float A_FAST = 0.005f;
static const float RMS_ALPHA = 0.002f;

bool IRAM_ATTR DivergenceGuard::update(float ref, float err, float uncancelled_ratio) {
    _ref_f += A_FAST * (ref * ref - _ref_f);
    _err_f += A_FAST * (err * err - _err_f);

    const float ratio = sqrtf(_err_f / (_ref_f + 1e-12f));
    const bool bad = (ratio > GUARD_AMP * uncancelled_ratio) &&
                     (sqrtf(_err_f) > GUARD_MIN_ABS);
    _count = bad ? _count + 1 : 0;
    return _count >= GUARD_TRIP_SAMPLES;
}

AncController::AncController(const float* secondary_hat, size_t secondary_taps,
                             const AncParams& params)
    : _p(params),
      _predictor(nullptr),
      _fxlms(params.fxlms_taps, params.fxlms_mu, params.leakage, params.eps),
      _secondary(secondary_hat, secondary_taps),
      _filtered_ref(params.fxlms_taps),
      _enabled(true), _was_active(false), _fault(false),
      _hold(0), _trips(0), _last_ref(0.0f),
      _rms_before_ema(0.0f), _rms_after_ema(0.0f),
      _baseline_err_rms(0.0f), _uncancelled_ratio(1.0f) {
    if (params.predictor_horizon > 0) {
        _predictor = new LinearPredictor(params.predictor_taps, params.predictor_horizon,
                                         params.predictor_mu, params.eps);
    }
}

AncController::~AncController() { delete _predictor; }

void AncController::set_baseline(float ref_rms, float err_rms) {
    _baseline_err_rms = err_rms > 1e-9f ? err_rms : 1e-9f;
    const float denom = ref_rms > 1e-9f ? ref_rms : 1e-9f;
    const float ratio = err_rms / denom;
    _uncancelled_ratio = ratio > 1e-3f ? ratio : 1e-3f;
}

void AncController::clear_fault() {
    _fault = false;
    _trips = 0;
    _hold = 0;
}

float IRAM_ATTR AncController::compute_output(float ref) {
    _last_ref = ref;
    const float r = _predictor ? _predictor->step(ref) : ref;

    // Keep the windows running even while paused (warm on resume).
    _fxlms.push(r);
    _filtered_ref.push(_secondary.process(r));

    const bool act = active();
    if (act && !_was_active && _p.use_guard) _guard.rearm();
    _was_active = act;
    if (!act) return 0.0f;
    return -_fxlms.output();               // negative: destructive interference
}

AncStatus IRAM_ATTR AncController::adapt(float err) {
    if (_was_active) {
        _fxlms.adapt(err, _filtered_ref.window());
        if (_p.use_guard && _guard.update(_last_ref, err, _uncancelled_ratio)) trip();
    }
    if (_hold > 0) _hold--;

    _rms_before_ema += RMS_ALPHA * (_last_ref * _last_ref - _rms_before_ema);
    _rms_after_ema += RMS_ALPHA * (err * err - _rms_after_ema);

    AncStatus s;
    s.rms_before = sqrtf(_rms_before_ema);
    s.rms_after = sqrtf(_rms_after_ema);
    s.attenuation_db = 20.0f * log10f((s.rms_before + 1e-9f) / (s.rms_after + 1e-9f));
    s.calibrated = _baseline_err_rms > 0.0f;
    const float pct = s.calibrated ? (1.0f - s.rms_after / _baseline_err_rms) * 100.0f : 0.0f;
    s.percent_cancelled = pct < 0.0f ? 0.0f : (pct > 100.0f ? 100.0f : pct);
    s.fault = _fault;
    s.active = active();
    s.guard_trips = _trips;
    return s;
}

float IRAM_ATTR AncController::process_sample(float ref, float err, AncStatus* status) {
    const float out = compute_output(ref);
    const AncStatus s = adapt(err);
    if (status) *status = s;
    return out;
}

void AncController::trip() {
    _trips++;
    _fxlms.reset();
    _filtered_ref.clear();
    _secondary.clear();
    _hold = _p.hold_samples;
    if (_trips >= _p.max_trips) _fault = true;
    _guard.rearm();
}
