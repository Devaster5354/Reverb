"""
features.py

Feature extraction, mirrored EXACTLY by firmware/src/anc_features.cpp
(tools/compare_native.py checks the two agree). If you change a
definition here, change it there, or any model trained on these
features means nothing on the microcontroller.

Slow features (8192-sample / 512 ms window):
    dominant_freq_hz, spectral_flatness, periodicity_score,
    band_energy_ratio, rms_level, modulation_index
Fast features (1024-sample / 64 ms window, used only by the fast
voice veto): speech_band_ratio, speech_peak_concentration

periodicity_score uses an FFT-based (Wiener-Khinchin) autocorrelation
of the Hamming-windowed signal. A direct autocorrelation over 8192
samples x ~500 lags is ~4 M multiply-accumulates per call -- far too
slow for a 20-40 ms task on the ESP32-S3.
"""

import math

import numpy as np

from .config import (CLASS_NAMES, CLASS_QUIET, CLASS_VOICE,  # noqa: F401
                     FAST_WINDOW_SAMPLES, FEATURE_NAMES,       # noqa: F401
                     FEATURE_WINDOW_SAMPLES, SAMPLE_RATE_HZ)   # noqa: F401

SPEECH_LOW_HZ = 300.0
SPEECH_HIGH_HZ = 3400.0
MOD_SUBFRAME = 64
MOD_LOW_HZ = 3.0
MOD_HIGH_HZ = 8.0


def compute_modulation_index(window, fs):
    """Energy in the ~3-8 Hz syllabic-rate band of the amplitude
    envelope, relative to total envelope modulation energy. Steady
    machine noise has an almost flat envelope; speech has a modulation
    peak around 4-5 Hz. Frequency resolution is ~1.95 Hz/bin for 8192
    samples at 16 kHz. Known limitation: machinery that cycles at
    3-8 Hz can look voice-like on this feature alone, hence it is one
    of six."""
    m = len(window) // MOD_SUBFRAME
    frames = np.asarray(window[:m * MOD_SUBFRAME]).reshape(m, MOD_SUBFRAME)
    env = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    env = (env - np.mean(env)) * np.hamming(m)

    E = np.abs(np.fft.rfft(env))
    res = (fs / MOD_SUBFRAME) / m
    k_lo = int(math.ceil(MOD_LOW_HZ / res))
    k_hi = int(math.floor(MOD_HIGH_HZ / res))
    band = float(np.sum(E[k_lo:k_hi + 1] ** 2))
    total = float(np.sum(E[1:m // 2] ** 2)) + 1e-9
    return band / total


def compute_features(window, fs=SAMPLE_RATE_HZ) -> dict:
    window = np.asarray(window, dtype=float)
    n = len(window)
    half = n // 2

    X = np.fft.rfft(window * np.hamming(n))
    mag_full = np.abs(X)
    m = mag_full[1:half] + 1e-9                       # bins 1 .. N/2-1
    freqs = np.arange(1, half) * fs / n

    dominant_freq_hz = float(freqs[int(np.argmax(m))])
    spectral_flatness = float(np.exp(np.mean(np.log(m))) / (np.mean(m) + 1e-9))

    low = float(np.sum(m[freqs < 200.0] ** 2))
    mid = float(np.sum(m[(freqs >= 200.0) & (freqs < 800.0)] ** 2))
    band_energy_ratio = low / (low + mid + 1e-9)

    ac = np.fft.irfft(mag_full ** 2, n)
    min_lag, max_lag = fs // 500, min(fs // 30, n // 2)
    periodicity = float(max(np.max(ac[min_lag:max_lag]) / (ac[0] + 1e-12), 0.0))

    return {
        "dominant_freq_hz": dominant_freq_hz,
        "spectral_flatness": spectral_flatness,
        "periodicity_score": periodicity,
        "band_energy_ratio": float(band_energy_ratio),
        "rms_level": float(np.sqrt(np.mean(window ** 2))),
        "modulation_index": float(compute_modulation_index(window, fs)),
    }


def compute_fast_features(window, fs=SAMPLE_RATE_HZ):
    """(speech_band_ratio, speech_peak_concentration) on a short window.

    ratio : fraction of spectral energy in 300-3400 Hz
    conc  : largest single bin's share of that band's energy.
            Voice spreads energy over many bins (low); a tonal motor
            whine in the same band concentrates it (high) -- this is
            what stops a 350 Hz motor whine from being mistaken for
            speech. Validated on SYNTHETIC signals only."""
    window = np.asarray(window, dtype=float)
    n = len(window)
    half = n // 2
    mag = np.abs(np.fft.rfft(window * np.hamming(n)))
    p = mag[1:half] ** 2
    f = np.arange(1, half) * fs / n
    mask = (f >= SPEECH_LOW_HZ) & (f <= SPEECH_HIGH_HZ)
    band = float(np.sum(p[mask]))
    ratio = band / (float(np.sum(p)) + 1e-12)
    conc = float(np.max(p[mask])) / (band + 1e-12) if mask.any() else 1.0
    return ratio, conc
