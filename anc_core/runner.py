"""
runner.py

Runs the two-tier gate over a signal the way firmware's ml_task does:
every ML tick (20 ms) a fast speech check on the last 64 ms; every
SLOW_CLASSIFY_EVERY-th tick the full classifier on the last 512 ms.

The gate state used for each tick's samples is the state BEFORE that
tick's update -- decisions only affect future samples, as on the
board (where ml_task runs asynchronously to the audio task).
"""

import numpy as np

from . import config as C
from .features import compute_fast_features, compute_features
from .gating import TwoTierGate


def make_classify_fn(classifier, fs=C.SAMPLE_RATE_HZ):
    def classify(window):
        return classifier.classify(compute_features(window, fs))
    return classify


def run_gate(x, classify_fn, fs=C.SAMPLE_RATE_HZ, use_fast=True):
    tick = int(round(fs * C.ML_TASK_PERIOD_MS / 1000.0))
    gate = TwoTierGate()
    buf = np.zeros(C.FEATURE_WINDOW_SAMPLES)
    n = len(x)

    gate_active = np.zeros(n, dtype=bool)
    fast_trip = np.zeros(n, dtype=bool)
    predicted = np.zeros(n, dtype=int)
    confidence = np.zeros(n)
    cur_class, cur_conf = C.CLASS_QUIET, 0.0

    for tick_idx, s in enumerate(range(0, n, tick)):
        e = min(s + tick, n)
        sl = slice(s, e)
        gate_active[sl] = gate.active          # state BEFORE this tick's update
        fast_trip[sl] = gate.fast_trip
        predicted[sl] = cur_class
        confidence[sl] = cur_conf

        buf = np.roll(buf, -(e - s))
        buf[-(e - s):] = x[s:e]

        if use_fast and e >= C.FAST_WINDOW_SAMPLES:
            ratio, conc = compute_fast_features(buf[-C.FAST_WINDOW_SAMPLES:], fs)
            gate.update_fast(ratio, conc)
        if e >= C.FEATURE_WINDOW_SAMPLES and tick_idx % C.SLOW_CLASSIFY_EVERY == 0:
            cur_class, cur_conf = classify_fn(buf)
            gate.update_slow(cur_class)

    return {"gate_active": gate_active, "fast_trip": fast_trip,
            "predicted_class": predicted, "confidence": confidence}
