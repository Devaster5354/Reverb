// anc_features.h
//
// Feature extraction, mirrored EXACTLY by anc_core/features.py
// (tools/compare_native.py checks parity). Field names equal
// anc_core.config.FEATURE_NAMES: the exported ml_models.h indexes this
// struct by name.
//
// (Named anc_features.h, not features.h: a header called features.h
// shadows glibc's own <features.h> when this directory is on the
// include path, which breaks <math.h> in native builds.)

#pragma once
#include <stddef.h>
#include "config.h"

struct MlFeatures {
    float dominant_freq_hz;
    float spectral_flatness;
    float periodicity_score;
    float band_energy_ratio;
    float rms_level;
    float modulation_index;     // ~3-8 Hz envelope energy: voice vs steady hum
};

struct FastFeatures {
    float speech_ratio;         // energy fraction in 300-3400 Hz
    float peak_conc;            // largest bin's share of that band
};

// window: FEATURE_WINDOW_SAMPLES samples, OLDEST FIRST (chronological).
// Runs on the low-priority ML task; two 8192-point FFTs. Not
// re-entrant (static scratch buffers).
void compute_features(const float* window, size_t n, MlFeatures* out);

// window: FAST_WINDOW_SAMPLES samples, oldest first.
void compute_fast_features(const float* window, size_t n, FastFeatures* out);
