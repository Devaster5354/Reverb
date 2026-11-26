"""
generate_research_plots.py

Regenerates the report figures from REAL pipeline output: MATLAB's
exports/mat/telemetry.mat, or the Python demo's demo_telemetry.mat
(pass --mat). The old version of this file synthesised its own signal
and hardcoded SNR/latency constants; those numbers never came from the
adaptive filter. The room-heatmap and doorway-cross-section figures are
gone: they modelled the free-field room approach this project moved
away from, and a duct has no 2D field to plot.

Usage: python analytics/generate_research_plots.py [--mat path/to/file.mat]
"""

import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np               # noqa: E402
import pandas as pd              # noqa: E402
import scipy.io                  # noqa: E402
from scipy.signal import spectrogram  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PLOTS = os.path.join(ROOT, "exports", "plots")
CSVS = os.path.join(ROOT, "exports", "csv")
DEFAULT_MAT = os.path.join(ROOT, "exports", "mat", "telemetry.mat")


def rms(v):
    return float(np.sqrt(np.mean(np.square(v)))) if len(v) else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mat", default=DEFAULT_MAT)
    ap.add_argument("--settle", type=float, default=2.0)
    args = ap.parse_args()
    if not os.path.exists(args.mat):
        raise SystemExit(f"{args.mat} not found -- run matlab/run_all.m or "
                         f"run_end_to_end_demo.py first (or pass --mat).")
    os.makedirs(PLOTS, exist_ok=True)
    os.makedirs(CSVS, exist_ok=True)

    m = scipy.io.loadmat(args.mat, squeeze_me=True)
    fs = int(m["fs"]) if "fs" in m else 16000
    x = np.asarray(m["x"]).ravel()
    e = np.asarray(m["e"]).ravel()
    d = np.asarray(m["d"]).ravel() if "d" in m else x
    t = np.arange(len(x)) / fs

    gate = (np.asarray(m["gate_active"]).ravel().astype(bool)
            if "gate_active" in m else np.ones(len(x), bool))
    settle = np.arange(len(x)) >= int(args.settle * fs)
    sel = gate & settle if (gate & settle).any() else gate
    rb, ra = rms(d[sel]), rms(e[sel])
    att = 20 * np.log10((rb + 1e-12) / (ra + 1e-12))

    pd.DataFrame({"metric": ["rms_primary", "rms_residual", "attenuation_db"],
                  "value": [rb, ra, att]}).to_csv(os.path.join(CSVS, "anc_metrics.csv"), index=False)

    n3 = min(len(t), 3 * fs)
    plt.figure(figsize=(12, 5))
    plt.plot(t[:n3], d[:n3], label="Primary at error mic")
    plt.plot(t[:n3], e[:n3], label="Residual")
    plt.title("ANC time-domain suppression (first 3 s)")
    plt.xlabel("Time (s)"); plt.ylabel("Amplitude"); plt.grid(True); plt.legend()
    plt.tight_layout(); plt.savefig(os.path.join(PLOTS, "waveform_comparison.png"), dpi=200); plt.close()

    freqs = np.fft.rfftfreq(len(x), 1 / fs)
    for name, sig, title in (("fft_before.png", d, "Spectrum before ANC (primary at error mic)"),
                             ("fft_after.png", e, "Spectrum after ANC (residual)")):
        plt.figure(figsize=(12, 5))
        plt.plot(freqs, np.abs(np.fft.rfft(sig * np.hamming(len(sig)))) / len(sig))
        plt.xlim(0, 1500); plt.title(title); plt.xlabel("Frequency (Hz)"); plt.ylabel("Magnitude")
        plt.grid(True); plt.tight_layout()
        plt.savefig(os.path.join(PLOTS, name), dpi=200); plt.close()

    f, tt, S = spectrogram(x, fs)
    plt.figure(figsize=(12, 6))
    plt.pcolormesh(tt, f, 10 * np.log10(S + 1e-12), shading="gouraud")
    plt.ylim(0, 2000); plt.title("Reference noise spectrogram")
    plt.xlabel("Time (s)"); plt.ylabel("Frequency (Hz)"); plt.colorbar(label="dB")
    plt.tight_layout(); plt.savefig(os.path.join(PLOTS, "spectrogram.png"), dpi=200); plt.close()

    win = int(0.025 * fs)
    conv = [rms(e[i:i + win]) for i in range(0, len(e) - win, win)]
    plt.figure(figsize=(12, 5))
    plt.plot(np.arange(len(conv)) * 0.025, conv, linewidth=2)
    plt.title("Convergence: residual RMS per 25 ms"); plt.xlabel("Time (s)"); plt.ylabel("RMS")
    plt.grid(True); plt.tight_layout(); plt.savefig(os.path.join(PLOTS, "convergence_curve.png"), dpi=200); plt.close()

    plt.figure(figsize=(7, 5))
    plt.bar(["Before ANC", "After ANC"], [rb, ra])
    plt.title(f"RMS while ANC active: {att:.1f} dB attenuation"); plt.ylabel("RMS"); plt.grid(True)
    plt.tight_layout(); plt.savefig(os.path.join(PLOTS, "rms_comparison.png"), dpi=200); plt.close()

    print(f"attenuation {att:.2f} dB (from {os.path.basename(args.mat)}, after {args.settle:.0f} s settling)")
    print(f"figures in {os.path.normpath(PLOTS)}, metrics in {os.path.normpath(CSVS)}")


if __name__ == "__main__":
    main()
