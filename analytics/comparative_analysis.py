"""
comparative_analysis.py

Cross-checks the MATLAB digital twin against the Python reference: takes
the exact reference signal, primary path, secondary path and parameters
MATLAB used (exports/mat/anc_sim_results.mat, written by matlab/run_all.m),
replays them through anc_core.pipeline, and reports how closely the two
independently written implementations agree. This was an empty stub
before. The C++ firmware is checked against the same Python reference by
tools/compare_native.py, so Python is the common yardstick for all three.

Usage:
    python analytics/comparative_analysis.py
    python analytics/comparative_analysis.py --selftest   # no MATLAB: checks this script only
"""

import argparse
import os
import sys
from collections import deque

import numpy as np
import scipy.io

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from anc_core.dsp import FixedFIR                         # noqa: E402
from anc_core.pipeline import AncPipeline, Geometry, simulate_closed_loop  # noqa: E402
from anc_core import config as C                          # noqa: E402

DEFAULT_MAT = os.path.join(ROOT, "exports", "mat", "anc_sim_results.mat")


def replay(raw):
    fs = int(raw["fs"])
    x = np.asarray(raw["x"], float).ravel()
    d = np.asarray(raw["d"], float).ravel()
    s_true = np.asarray(raw["S_true"], float).ravel()
    s_hat = np.asarray(raw["S_hat"], float).ravel()
    lc = int(raw["latency_samples"])

    pipe = AncPipeline(fs=fs, fxlms_taps=int(raw["L"]), fxlms_mu=float(raw["mu"]),
                       leakage=float(raw["leakage"]), secondary_path_hat=s_hat,
                       use_guard=False)               # MATLAB twin has no guard
    pipe.fxlms.eps = float(raw["eps"])

    plant = FixedFIR(s_true)
    line = deque([0.0] * lc, maxlen=lc) if lc > 0 else None
    e = np.zeros(len(x))
    for i in range(len(x)):
        y = pipe.compute_output(x[i])
        if line is not None:
            delayed = line[0]
            line.append(y)
        else:
            delayed = y
        e[i] = d[i] + plant.process(delayed)
        pipe.adapt(e[i])
    return fs, x, d, e


def make_selftest_file(path):
    """A stand-in for matlab/run_all.m's output, produced by the Python
    simulator itself -- only proves this script's replay loop is wired
    correctly, NOT that MATLAB agrees."""
    geom = Geometry()
    t = np.arange(int(4 * C.SAMPLE_RATE_HZ)) / C.SAMPLE_RATE_HZ
    x = 0.4 * (np.sin(2 * np.pi * 240 * t) + 0.5 * np.sin(2 * np.pi * 480 * t)) / 1.5
    hat = geom.secondary_hat(C.SECONDARY_PATH_TAPS)
    pipe = AncPipeline(geometry=geom, secondary_path_hat=hat, use_guard=False)
    e, _, d = simulate_closed_loop(x, pipe, geom)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scipy.io.savemat(path, {
        "fs": C.SAMPLE_RATE_HZ, "x": x, "d": d, "e": e, "S_true": geom.secondary_true(),
        "S_hat": hat, "latency_samples": geom.latency_samples, "L": C.FXLMS_TAPS,
        "mu": C.FXLMS_MU, "leakage": C.LEAKAGE, "eps": C.NLMS_EPS})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mat", default=DEFAULT_MAT)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--settle", type=float, default=2.0, help="seconds ignored for the attenuation figure")
    args = ap.parse_args()

    if args.selftest:
        args.mat = os.path.join(ROOT, "exports", "mat", "selftest_matlab_stand_in.mat")
        make_selftest_file(args.mat)
    elif not os.path.exists(args.mat):
        sys.exit(f"{args.mat} not found -- run matlab/run_all.m first (or use --selftest)")

    raw = scipy.io.loadmat(args.mat, squeeze_me=True)
    fs, x, d, e_py = replay(raw)
    e_ml = np.asarray(raw["e"], float).ravel()

    k0 = int(args.settle * fs)
    rms = lambda v: float(np.sqrt(np.mean(np.square(v))))          # noqa: E731
    att = lambda e: 20 * np.log10(rms(d[k0:]) / (rms(e[k0:]) + 1e-12))  # noqa: E731

    rel = rms(e_ml - e_py) / (rms(d) + 1e-12)
    corr = float(np.corrcoef(e_ml[k0:], e_py[k0:])[0, 1])

    print("=== MATLAB vs Python (same input, same parameters) ===")
    print(f"MATLAB attenuation after {args.settle:.0f} s: {att(e_ml):6.2f} dB")
    print(f"Python attenuation after {args.settle:.0f} s: {att(e_py):6.2f} dB")
    print(f"difference: {abs(att(e_ml) - att(e_py)):.3f} dB")
    print(f"residual difference (RMS, relative to primary): {rel:.2e}")
    print(f"residual waveform correlation after settling: {corr:.5f}")

    if abs(att(e_ml) - att(e_py)) > 0.5 or rel > 1e-2:
        print("\nDISAGREE. Check that params in matlab/run_all.m match anc_core/config.py "
              "(python tools/check_config_sync.py), then look at the indexing in "
              "matlab/anc_core_simulation.m against anc_core/pipeline.py.")
        sys.exit(1)
    print("\nMATLAB and Python agree.")


if __name__ == "__main__":
    main()
