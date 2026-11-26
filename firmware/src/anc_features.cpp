#include "anc_features.h"
#include <math.h>
#include "fft.h"

namespace {

float g_re[FEATURE_WINDOW_SAMPLES];
float g_im[FEATURE_WINDOW_SAMPLES];
float g_ham_main[FEATURE_WINDOW_SAMPLES / 2];     // symmetric: w[i] == w[n-1-i]
float g_ham_fast[FAST_WINDOW_SAMPLES / 2];
bool g_ready = false;

void init_tables() {
    if (g_ready) return;
    for (int i = 0; i < FEATURE_WINDOW_SAMPLES / 2; i++)
        g_ham_main[i] = (float)(0.54 - 0.46 * cos(2.0 * M_PI * i / (FEATURE_WINDOW_SAMPLES - 1)));
    for (int i = 0; i < FAST_WINDOW_SAMPLES / 2; i++)
        g_ham_fast[i] = (float)(0.54 - 0.46 * cos(2.0 * M_PI * i / (FAST_WINDOW_SAMPLES - 1)));
    g_ready = true;
}

inline float ham(const float* half_table, int i, int n) {
    return half_table[i < n / 2 ? i : n - 1 - i];
}

// Energy in ~3-8 Hz of the amplitude envelope / total envelope energy.
float modulation_index(const float* window, int n, int fs) {
    const int SUB = 64;
    const int m = n / SUB;                         // 128 for n = 8192
    float env_mean = 0.0f;
    for (int i = 0; i < m; i++) {
        float acc = 0.0f;
        const float* s = window + i * SUB;
        for (int k = 0; k < SUB; k++) acc += s[k] * s[k];
        g_re[i] = sqrtf(acc / SUB + 1e-12f);
        env_mean += g_re[i];
    }
    env_mean /= m;
    for (int i = 0; i < m; i++) {
        const float w = (float)(0.54 - 0.46 * cos(2.0 * M_PI * i / (m - 1)));
        g_re[i] = (g_re[i] - env_mean) * w;
        g_im[i] = 0.0f;
    }
    rv::fft_forward(g_re, g_im, m);

    const double res = ((double)fs / SUB) / m;
    const int k_lo = (int)ceil(3.0 / res);
    const int k_hi = (int)floor(8.0 / res);
    float band = 0.0f, total = 0.0f;
    for (int k = 1; k < m / 2; k++) {
        const float e = g_re[k] * g_re[k] + g_im[k] * g_im[k];
        total += e;
        if (k >= k_lo && k <= k_hi) band += e;
    }
    return band / (total + 1e-9f);
}

}  // namespace

void compute_features(const float* window, size_t n_in, MlFeatures* out) {
    const int n = FEATURE_WINDOW_SAMPLES;
    if ((int)n_in != n || !out) return;
    init_tables();
    const int half = n / 2;
    const float fs = (float)SAMPLE_RATE_HZ;

    float sq = 0.0f;
    for (int i = 0; i < n; i++) {
        g_re[i] = window[i] * ham(g_ham_main, i, n);
        g_im[i] = 0.0f;
        sq += window[i] * window[i];
    }
    rv::fft_forward(g_re, g_im, n);

    // ---- spectral features over bins 1 .. N/2-1 ----
    float peak = -1.0f, sum = 0.0f, sum_log = 0.0f, low = 0.0f, mid = 0.0f;
    int peak_bin = 1;
    for (int k = 1; k < half; k++) {
        const float m = sqrtf(g_re[k] * g_re[k] + g_im[k] * g_im[k]) + 1e-9f;
        if (m > peak) { peak = m; peak_bin = k; }
        sum += m;
        sum_log += logf(m);
        const float f = k * fs / n;
        if (f < 200.0f)      low += m * m;
        else if (f < 800.0f) mid += m * m;
    }
    const float count = (float)(half - 1);
    out->dominant_freq_hz = peak_bin * fs / n;
    out->spectral_flatness = expf(sum_log / count) / (sum / count + 1e-9f);
    out->band_energy_ratio = low / (low + mid + 1e-9f);

    // ---- periodicity: autocorrelation via the power spectrum ----
    // power is real and even, so a forward FFT of it equals n * the
    // (circular) autocorrelation of the windowed signal.
    for (int k = 0; k <= half; k++) {
        const float p = g_re[k] * g_re[k] + g_im[k] * g_im[k];
        g_re[k] = p;
        g_im[k] = 0.0f;
        if (k > 0 && k < half) { g_re[n - k] = p; g_im[n - k] = 0.0f; }
    }
    rv::fft_forward(g_re, g_im, n);
    const int min_lag = SAMPLE_RATE_HZ / 500;
    int max_lag = SAMPLE_RATE_HZ / 30;
    if (max_lag > n / 2) max_lag = n / 2;
    float best = g_re[min_lag];
    for (int lag = min_lag + 1; lag < max_lag; lag++)
        if (g_re[lag] > best) best = g_re[lag];
    const float pc = best / (g_re[0] + 1e-12f * n);
    out->periodicity_score = pc > 0.0f ? pc : 0.0f;

    out->rms_level = sqrtf(sq / n);
    out->modulation_index = modulation_index(window, n, SAMPLE_RATE_HZ);
}

void compute_fast_features(const float* window, size_t n_in, FastFeatures* out) {
    const int n = FAST_WINDOW_SAMPLES;
    if ((int)n_in != n || !out) return;
    init_tables();
    const int half = n / 2;
    const float fs = (float)SAMPLE_RATE_HZ;

    for (int i = 0; i < n; i++) {
        g_re[i] = window[i] * ham(g_ham_fast, i, n);
        g_im[i] = 0.0f;
    }
    rv::fft_forward(g_re, g_im, n);

    float total = 0.0f, band = 0.0f, band_peak = 0.0f;
    for (int k = 1; k < half; k++) {
        const float p = g_re[k] * g_re[k] + g_im[k] * g_im[k];
        total += p;
        const float f = k * fs / n;
        if (f >= 300.0f && f <= 3400.0f) {
            band += p;
            if (p > band_peak) band_peak = p;
        }
    }
    out->speech_ratio = band / (total + 1e-12f);
    out->peak_conc = band > 0.0f ? band_peak / (band + 1e-12f) : 1.0f;
}
