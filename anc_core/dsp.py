"""
dsp.py

Adaptive/fixed FIR building blocks and the k-step predictor, mirrored
tap-for-tap in firmware/src/dsp_filters.cpp.

RollingWindow uses the "double write" trick: every sample is written
to two mirrored positions of a 2n-long buffer, so the last n samples
are always one contiguous slice -- no circular-index math or per-tap
branch in the dot products (see firmware/src/dsp_filters.h).
"""

import numpy as np
from scipy.signal import firwin

from . import config as C


class RollingWindow:
    """Push a sample, read back the last n samples contiguously,
    oldest first (newest = last element)."""

    def __init__(self, n: int):
        self.n = n
        self.buf = np.zeros(2 * n)
        self.idx = 0  # next write position

    def push(self, x: float):
        self.buf[self.idx] = x
        self.buf[self.idx + self.n] = x
        self.idx = (self.idx + 1) % self.n

    def window(self) -> np.ndarray:
        # idx already points one past the newest sample, so the n
        # samples starting at idx in the mirrored buffer are the last
        # n samples in chronological order.
        return self.buf[self.idx:self.idx + self.n]

    def clear(self):
        self.buf[:] = 0.0
        self.idx = 0


class FixedFIR:
    """Fixed FIR; coeffs[0] multiplies the newest sample."""

    def __init__(self, coeffs):
        self.coeffs = np.asarray(coeffs, dtype=float)
        self.n_taps = len(self.coeffs)
        self.history = RollingWindow(self.n_taps)

    def process(self, x: float) -> float:
        self.history.push(x)
        return float(np.dot(self.coeffs, self.history.window()[::-1]))


class AdaptiveFIR:
    """Energy-normalized (NLMS-style) adaptive FIR; weights[0]
    multiplies the newest sample.

    eps floors the normalisation. Without it, enabling the controller
    while its (filtered-)reference window is still cold gives
    mu*e*x/(~0) -- a giant weight update and an instant blow-up. That
    bug existed in the first firmware drop."""

    def __init__(self, n_taps: int, mu: float, leakage: float = 0.0,
                 eps: float = C.NLMS_EPS):
        self.n_taps = n_taps
        self.mu = mu
        self.leakage = leakage
        self.eps = eps
        self.weights = np.zeros(n_taps)
        self.history = RollingWindow(n_taps)

    def push(self, x: float):
        self.history.push(x)

    def output(self) -> float:
        return float(np.dot(self.weights, self.history.window()[::-1]))

    def filter(self, x: float) -> float:
        self.push(x)
        return self.output()

    def adapt(self, error: float, ref_window: np.ndarray):
        """ref_window: contiguous, oldest-first, length n_taps."""
        r = ref_window[::-1]
        energy = float(np.dot(r, r)) + self.eps
        step = self.mu / energy
        self.weights = (1.0 - self.leakage) * self.weights + step * error * r

    def reset(self):
        self.weights[:] = 0.0
        self.history.clear()


class LinearPredictor:
    """H-step-ahead linear predictor (NLMS).

    step(x) consumes the newest sample x(n) and returns an estimate of
    x(n+H). Weights are trained on the prediction made H samples ago,
    once the real sample it was predicting arrives. Default horizon in
    this project is 0 (bypassed): in simulation it did not help for
    these signals (see tools/latency_sweep.py).
    """

    def __init__(self, n_taps: int, horizon: int, mu: float):
        assert horizon >= 1
        self.n_taps = n_taps
        self.horizon = horizon
        self.mu = mu
        self.weights = np.zeros(n_taps)
        self.history = RollingWindow(n_taps + horizon)

    def step(self, x: float) -> float:
        P, H = self.n_taps, self.horizon
        self.history.push(x)
        win = self.history.window()          # oldest-first, length P+H

        old = win[0:P][::-1]                 # window ending at x(n-H)
        err = x - float(np.dot(self.weights, old))
        energy = float(np.dot(old, old)) + C.NLMS_EPS
        self.weights = self.weights + (self.mu / energy) * err * old

        new = win[H:H + P][::-1]             # newest P samples
        return float(np.dot(self.weights, new))


def secondary_path_duct_model(fs, speaker_to_error_m=0.2,
                              speed_of_sound=343.0, reflection_coeff=0.3):
    """Python port of matlab/secondary_path_duct_model.m: propagation
    delay from the anti-noise speaker to the error mic, plus one
    reflection off the open end, smoothed by a speaker-response kernel.

    The length passed here is speaker -> error mic ONLY. It is not the
    whole duct, and not the reference-mic -> speaker head start that
    governs causality."""

    delay_samples = int(round((speaker_to_error_m / speed_of_sound) * fs))
    reflection_delay = int(round(2 * (speaker_to_error_m / speed_of_sound) * fs))
    reflection_delay = max(reflection_delay, delay_samples + 1)

    S = np.zeros(reflection_delay + 1)
    S[delay_samples] = 1.0
    S[reflection_delay] += reflection_coeff

    speaker_kernel = firwin(9, 0.35)  # matches MATLAB's fir1(8, 0.35)
    S = np.convolve(S, speaker_kernel)
    return S / (np.max(np.abs(S)) + 1e-12)
