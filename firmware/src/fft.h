// fft.h
//
// Small self-contained radix-2 float FFT (forward only). Replaces the
// arduinoFFT dependency: features must match anc_core/features.py
// exactly, and a vendored 60-line FFT can be tested natively
// (tools/compare_native.py) while a third-party library's API/version
// cannot be verified without the toolchain.
//
// Twiddles are precomputed once for FFT_MAX_N; smaller sizes (128)
// reuse the table with a stride.

#pragma once
#include <math.h>
#include <stddef.h>
#include <stdint.h>

#define FFT_MAX_N 8192

namespace rv {

struct FftTables {
    float cosv[FFT_MAX_N / 2];
    float sinv[FFT_MAX_N / 2];
    bool ready;
};

inline FftTables& fft_tables() {
    static FftTables t = {{0}, {0}, false};
    if (!t.ready) {
        for (int i = 0; i < FFT_MAX_N / 2; i++) {
            double a = 2.0 * M_PI * (double)i / (double)FFT_MAX_N;
            t.cosv[i] = (float)cos(a);
            t.sinv[i] = (float)sin(a);
        }
        t.ready = true;
    }
    return t;
}

// In-place forward complex FFT, n a power of two <= FFT_MAX_N.
inline void fft_forward(float* re, float* im, int n) {
    const FftTables& t = fft_tables();

    for (int i = 1, j = 0; i < n; i++) {          // bit-reversal permutation
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            float tr = re[i]; re[i] = re[j]; re[j] = tr;
            float ti = im[i]; im[i] = im[j]; im[j] = ti;
        }
    }

    for (int len = 2; len <= n; len <<= 1) {
        const int half = len >> 1;
        const int step = FFT_MAX_N / len;
        for (int i = 0; i < n; i += len) {
            for (int j = 0; j < half; j++) {
                const float wr = t.cosv[j * step];
                const float wi = -t.sinv[j * step];   // e^{-j...}
                const int a = i + j, b = a + half;
                const float xr = re[b] * wr - im[b] * wi;
                const float xi = re[b] * wi + im[b] * wr;
                re[b] = re[a] - xr;  im[b] = im[a] - xi;
                re[a] += xr;         im[a] += xi;
            }
        }
    }
}

}  // namespace rv
