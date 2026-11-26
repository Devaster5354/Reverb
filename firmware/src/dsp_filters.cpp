#include "dsp_filters.h"
#include <string.h>

// ---------------- RollingWindow ----------------

RollingWindow::RollingWindow(size_t n) : _n(n), _idx(0) {
    _buf = new float[2 * n]();
}

RollingWindow::~RollingWindow() { delete[] _buf; }

void IRAM_ATTR RollingWindow::push(float x) {
    _buf[_idx] = x;
    _buf[_idx + _n] = x;
    if (++_idx == _n) _idx = 0;
}

void RollingWindow::clear() {
    memset(_buf, 0, 2 * _n * sizeof(float));
    _idx = 0;
}

// ---------------- FixedFIR ----------------

FixedFIR::FixedFIR(const float* coeffs, size_t n_taps)
    : _coeffs(coeffs), _n_taps(n_taps), _history(n_taps) {}

float IRAM_ATTR FixedFIR::process(float x) {
    _history.push(x);
    const float* w = _history.window();          // oldest-first
    float acc = 0.0f;
    for (size_t k = 0; k < _n_taps; k++) {
        acc += _coeffs[k] * w[_n_taps - 1 - k];
    }
    return acc;
}

// ---------------- AdaptiveFIR ----------------

AdaptiveFIR::AdaptiveFIR(size_t n_taps, float mu, float leakage, float eps)
    : _n_taps(n_taps), _mu(mu), _leakage(leakage), _eps(eps), _history(n_taps) {
    _weights = new float[n_taps]();
}

AdaptiveFIR::~AdaptiveFIR() { delete[] _weights; }

float IRAM_ATTR AdaptiveFIR::output() const {
    const float* w = _history.window();
    float acc = 0.0f;
    for (size_t k = 0; k < _n_taps; k++) {
        acc += _weights[k] * w[_n_taps - 1 - k];
    }
    return acc;
}

void IRAM_ATTR AdaptiveFIR::adapt(float error, const float* ref_window) {
    float energy = _eps;
    for (size_t k = 0; k < _n_taps; k++) {
        const float r = ref_window[_n_taps - 1 - k];
        energy += r * r;
    }
    const float step = _mu / energy;
    const float keep = 1.0f - _leakage;
    for (size_t k = 0; k < _n_taps; k++) {
        const float r = ref_window[_n_taps - 1 - k];
        _weights[k] = keep * _weights[k] + step * error * r;
    }
}

void AdaptiveFIR::reset() {
    memset(_weights, 0, _n_taps * sizeof(float));
    _history.clear();
}

// ---------------- LinearPredictor ----------------

LinearPredictor::LinearPredictor(size_t n_taps, size_t horizon, float mu, float eps)
    : _p(n_taps), _h(horizon), _mu(mu), _eps(eps), _history(n_taps + horizon) {
    _weights = new float[n_taps]();
}

LinearPredictor::~LinearPredictor() { delete[] _weights; }

float IRAM_ATTR LinearPredictor::step(float x) {
    _history.push(x);
    const float* win = _history.window();        // oldest-first, length P+H

    // Score the prediction of x(n) made H samples ago, from the window
    // ending at x(n-H) == win[0 .. P-1].
    float pred_old = 0.0f, energy = _eps;
    for (size_t k = 0; k < _p; k++) {
        const float r = win[_p - 1 - k];
        pred_old += _weights[k] * r;
        energy += r * r;
    }
    const float err = x - pred_old;
    const float g = (_mu / energy) * err;
    for (size_t k = 0; k < _p; k++) _weights[k] += g * win[_p - 1 - k];

    // New prediction of x(n+H) from the newest P samples == win[H .. H+P-1].
    float out = 0.0f;
    for (size_t k = 0; k < _p; k++) out += _weights[k] * win[_h + _p - 1 - k];
    return out;
}
