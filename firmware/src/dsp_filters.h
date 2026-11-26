// dsp_filters.h
//
// FIR building blocks for the ANC controller, mirrored tap-for-tap by
// anc_core/dsp.py (checked by tools/compare_native.py).
//
// RollingWindow uses the "double write" trick: every sample is written
// to two mirrored positions of a 2n-long buffer, so the last n samples
// are ALWAYS one contiguous, oldest-first slice. The tap sums become
// plain linear dot products -- no circular-index math and no per-tap
// branch -- which is friendlier to the compiler and a drop-in fit for
// esp-dsp's contiguous dot-product / FIR routines if you adopt them
// later (not used here: their exact API could not be verified without
// the toolchain).

#pragma once
#include <stddef.h>
#include "platform.h"

class RollingWindow {
public:
    explicit RollingWindow(size_t n);
    ~RollingWindow();
    RollingWindow(const RollingWindow&) = delete;
    RollingWindow& operator=(const RollingWindow&) = delete;

    void push(float x);
    void clear();

    // Contiguous, oldest-first view of the last n samples (newest is
    // the last element). Valid until the next push().
    const float* window() const { return _buf + _idx; }
    size_t size() const { return _n; }

private:
    size_t _n;
    float* _buf;      // length 2*n
    size_t _idx;      // next write position == start of the window
};

// Fixed FIR; coeffs[0] multiplies the newest sample. Coefficients are
// NOT copied -- the array must outlive the filter.
class FixedFIR {
public:
    FixedFIR(const float* coeffs, size_t n_taps);
    float process(float x);
    void clear() { _history.clear(); }

private:
    const float* _coeffs;
    size_t _n_taps;
    RollingWindow _history;
};

// Energy-normalised (NLMS) adaptive FIR; weights[0] multiplies the
// newest sample. `eps` floors the normalisation so a cold (all-zero)
// window cannot produce a giant update.
class AdaptiveFIR {
public:
    AdaptiveFIR(size_t n_taps, float mu, float leakage, float eps);
    ~AdaptiveFIR();
    AdaptiveFIR(const AdaptiveFIR&) = delete;
    AdaptiveFIR& operator=(const AdaptiveFIR&) = delete;

    void push(float x) { _history.push(x); }
    float output() const;
    float filter(float x) { push(x); return output(); }

    // ref_window: contiguous, oldest-first, length n_taps
    // (RollingWindow::window()).
    void adapt(float error, const float* ref_window);
    void reset();

    size_t taps() const { return _n_taps; }
    const float* weights() const { return _weights; }

private:
    size_t _n_taps;
    float _mu, _leakage, _eps;
    float* _weights;
    RollingWindow _history;
};

// H-step-ahead NLMS linear predictor (see anc_core/dsp.py). step(x)
// takes the newest sample x(n) and returns an estimate of x(n+H).
class LinearPredictor {
public:
    LinearPredictor(size_t n_taps, size_t horizon, float mu, float eps);
    ~LinearPredictor();
    LinearPredictor(const LinearPredictor&) = delete;
    LinearPredictor& operator=(const LinearPredictor&) = delete;

    float step(float x);

private:
    size_t _p, _h;
    float _mu, _eps;
    float* _weights;
    RollingWindow _history;
};
