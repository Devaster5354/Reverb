// ml_models.h
//
// PLACEHOLDER -- replace this whole file with the one written by
// ml/train_models.py after training on real recordings.
//
// With all-zero weights every class scores equally, classify() returns
// class 0 (quiet), and the gate therefore NEVER opens: the controller
// stays off until a trained model is flashed. That is the safe default.
//
// Feature order MUST match anc_core/config.py FEATURE_NAMES:
//   dominant_freq_hz, spectral_flatness, periodicity_score,
//   band_energy_ratio, rms_level, modulation_index
// Weights act on RAW features (scaling is folded in at training time).

#pragma once
#include <math.h>
#include "config.h"
#include "anc_features.h"

static const char* const NOISE_CLASS_NAMES[NUM_NOISE_CLASSES] = {
    "quiet", "hvac_hum", "traffic", "machinery", "voice"
};

static const float LOGREG_WEIGHTS[NUM_NOISE_CLASSES][NUM_ML_FEATURES] = {
    {0, 0, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0},
    {0, 0, 0, 0, 0, 0}
};
static const float LOGREG_BIAS[NUM_NOISE_CLASSES] = {0, 0, 0, 0, 0};

// Linear regression: expected PERCENT cancelled from
// [dominant_freq_hz, rms_level, one-hot class...].
#define REGRESSOR_N_INPUTS (2 + NUM_NOISE_CLASSES)
static const float REGRESSOR_WEIGHTS[REGRESSOR_N_INPUTS] = {0, 0, 0, 0, 0, 0, 0};
static const float REGRESSOR_BIAS = 0.0f;

struct ClassificationResult {
    int class_id;
    float confidence;
};

inline ClassificationResult classify(const MlFeatures& f) {
    const float x[NUM_ML_FEATURES] = {
        f.dominant_freq_hz, f.spectral_flatness, f.periodicity_score,
        f.band_energy_ratio, f.rms_level, f.modulation_index};

    float logits[NUM_NOISE_CLASSES];
    float max_logit = -1e30f;
    for (int c = 0; c < NUM_NOISE_CLASSES; c++) {
        float z = LOGREG_BIAS[c];
        for (int k = 0; k < NUM_ML_FEATURES; k++) z += LOGREG_WEIGHTS[c][k] * x[k];
        logits[c] = z;
        if (z > max_logit) max_logit = z;
    }
    float sum = 0.0f, e[NUM_NOISE_CLASSES];
    for (int c = 0; c < NUM_NOISE_CLASSES; c++) { e[c] = expf(logits[c] - max_logit); sum += e[c]; }

    ClassificationResult r = {0, 0.0f};
    for (int c = 0; c < NUM_NOISE_CLASSES; c++) {
        const float p = e[c] / (sum + 1e-9f);
        if (p > r.confidence) { r.confidence = p; r.class_id = c; }
    }
    return r;
}

inline float predict_expected_percent(const MlFeatures& f, int class_id) {
    float x[REGRESSOR_N_INPUTS] = {0};
    x[0] = f.dominant_freq_hz;
    x[1] = f.rms_level;
    if (class_id >= 0 && class_id < NUM_NOISE_CLASSES) x[2 + class_id] = 1.0f;
    float y = REGRESSOR_BIAS;
    for (int k = 0; k < REGRESSOR_N_INPUTS; k++) y += REGRESSOR_WEIGHTS[k] * x[k];
    return y;
}
