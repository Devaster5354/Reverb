"""
check_config_sync.py

Fails (exit 1) if firmware/src/config.h, anc_core/config.py and
matlab/run_all.m disagree on shared constants. Run it before every
flash / commit: the original codebase had MATLAB at mu=0.01 and
firmware at mu=0.02 and nothing noticed.

Usage: python tools/check_config_sync.py
"""

import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from anc_core import config as C  # noqa: E402


def header_defines(path):
    out = {}
    for line in open(path):
        m = re.match(r"\s*#define\s+(\w+)\s+([-+0-9.eE]+)f?\b", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def matlab_params(path):
    out = {}
    for line in open(path):
        m = re.match(r"\s*params\.(\w+)\s*=\s*([-+0-9.eE]+)\s*;", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


def main():
    h = header_defines(os.path.join(ROOT, "firmware", "src", "config.h"))
    m = matlab_params(os.path.join(ROOT, "matlab", "run_all.m"))
    problems = []

    fw_pairs = {
        "SAMPLE_RATE_HZ": C.SAMPLE_RATE_HZ, "FXLMS_TAPS": C.FXLMS_TAPS,
        "FXLMS_MU": C.FXLMS_MU, "LEAKAGE": C.LEAKAGE, "NLMS_EPS": C.NLMS_EPS,
        "SECONDARY_PATH_TAPS": C.SECONDARY_PATH_TAPS,
        "PREDICTOR_TAPS": C.PREDICTOR_TAPS, "PREDICTOR_HORIZON": C.PREDICTOR_HORIZON,
        "PREDICTOR_MU": C.PREDICTOR_MU,
        "FEATURE_WINDOW_SAMPLES": C.FEATURE_WINDOW_SAMPLES,
        "FAST_WINDOW_SAMPLES": C.FAST_WINDOW_SAMPLES,
        "ML_TASK_PERIOD_MS": C.ML_TASK_PERIOD_MS,
        "SLOW_CLASSIFY_EVERY": C.SLOW_CLASSIFY_EVERY,
        "GATE_HYSTERESIS_COUNT": C.GATE_HYSTERESIS_COUNT,
        "FAST_TRIP_RATIO": C.FAST_TRIP_RATIO, "FAST_TRIP_MAX_PEAK": C.FAST_TRIP_MAX_PEAK,
        "FAST_TRIP_HOLD_TICKS": C.FAST_TRIP_HOLD_TICKS,
        "NUM_NOISE_CLASSES": C.NUM_NOISE_CLASSES, "NUM_ML_FEATURES": C.NUM_ML_FEATURES,
        "GUARD_AMP": C.GUARD_AMP, "GUARD_MIN_ABS": C.GUARD_MIN_ABS,
        "GUARD_TRIP_SAMPLES": C.GUARD_TRIP_SAMPLES,
        "GUARD_HOLD_SAMPLES": C.GUARD_HOLD_SAMPLES, "GUARD_MAX_TRIPS": C.GUARD_MAX_TRIPS,
    }
    for name, val in fw_pairs.items():
        if name not in h:
            problems.append(f"config.h is missing {name}")
        elif abs(h[name] - val) > 1e-12 * max(1.0, abs(val)):
            problems.append(f"{name}: config.h={h[name]} anc_core/config.py={val}")

    ml_pairs = {
        "fs": C.SAMPLE_RATE_HZ, "mu": C.FXLMS_MU, "L": C.FXLMS_TAPS,
        "leakage": C.LEAKAGE, "eps": C.NLMS_EPS,
        "secondary_path_taps": C.SECONDARY_PATH_TAPS,
        "ref_to_speaker_m": C.REF_TO_SPEAKER_M,
        "speaker_to_error_m": C.SPEAKER_TO_ERROR_M,
        "loop_latency_ms": C.LOOP_LATENCY_MS, "speed_of_sound": C.SPEED_OF_SOUND,
    }
    for name, val in ml_pairs.items():
        if name not in m:
            problems.append(f"run_all.m is missing params.{name}")
        elif abs(m[name] - val) > 1e-12 * max(1.0, abs(val)):
            problems.append(f"params.{name}: run_all.m={m[name]} anc_core/config.py={val}")

    if problems:
        print("CONFIG OUT OF SYNC:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print(f"config in sync ({len(fw_pairs)} firmware constants, {len(ml_pairs)} MATLAB params checked)")


if __name__ == "__main__":
    main()
