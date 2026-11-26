"""
latency_sweep.py

Regenerates the performance tables in docs/Integration_plan.md from
the Python reference model: how cancellation depends on loop latency,
reference-mic spacing, sample rate, and secondary-path accuracy.

Conditions: 5 s runs, attenuation measured over the last 2 s, mic
self-noise ~ -42 dB, exactly-known secondary path unless stated,
ideal speaker/mics, single seed (a few dB run-to-run variation --
read the SHAPE, not the decimals). Hardware will be worse.

Usage:
    python tools/latency_sweep.py                 # everything (several minutes; 48 kHz is slow)
    python tools/latency_sweep.py --quick         # shorter runs, fewer points
    python tools/latency_sweep.py --tables A      # one table: A scenarios, B latency sweep,
                                                  #            C secondary-path error, D predictor
    python tools/latency_sweep.py --tables A --scen ABC    # only some scenarios of table A
Results are merged into exports/csv/latency_sweep.csv, so partial runs add up.
"""

import argparse
import csv
import os
import sys

import numpy as np
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from anc_core import config as C                                         # noqa: E402
from anc_core.pipeline import AncPipeline, Geometry, simulate_closed_loop  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def tonal(fs, dur, rng, f0=240.0):
    t = np.arange(int(dur * fs)) / fs
    s = (np.sin(2 * np.pi * f0 * t) + 0.5 * np.sin(2 * np.pi * 2 * f0 * t)
         + 0.25 * np.sin(2 * np.pi * 3 * f0 * t) + 0.02 * rng.standard_normal(len(t)))
    return 0.4 * s / np.max(np.abs(s))


def band(fs, dur, rng, lo=150, hi=500):
    sos = butter(4, [lo, hi], btype="band", fs=fs, output="sos")
    s = sosfiltfilt(sos, rng.standard_normal(int(dur * fs)))
    return 0.4 * s / np.max(np.abs(s))


def run(fs, lat_ms, spacing, dur, guard=True, shat_extra_delay=0, horizon=0, seed=1):
    scale = fs / C.SAMPLE_RATE_HZ
    g = Geometry(fs=fs, loop_latency_ms=lat_ms, ref_to_speaker_m=spacing)
    shat_taps = int(C.SECONDARY_PATH_TAPS * scale)
    shat = g.secondary_hat(shat_taps)
    if shat_extra_delay:
        shat = np.concatenate([np.zeros(shat_extra_delay), shat])[:shat_taps]
    out = []
    for sig in (tonal, band):
        x = sig(fs, dur, np.random.default_rng(seed))
        p = AncPipeline(fs=fs, fxlms_taps=int(C.FXLMS_TAPS * scale), geometry=g,
                        secondary_path_hat=shat, use_guard=guard, predictor_horizon=horizon)
        e, _, d = simulate_closed_loop(x, p, g, ref_noise_rms=0.003, err_noise_rms=0.003)
        tail = slice(-int(2 * fs), None) if dur > 3 else slice(-int(fs), None)
        out.append(20 * np.log10(np.sqrt(np.mean(d[tail] ** 2)) /
                                 (np.sqrt(np.mean(e[tail] ** 2)) + 1e-12)))
    return g.budget_ms, out, p


def main():
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--tables", default="ABCD")
    ap.add_argument("--scen", default="ABCDEFG")
    args = ap.parse_args()
    dur = 3.0 if args.quick else 5.0
    rows = []
    tables = args.tables.upper()

    scen = [
        ("A  16 kHz, spacing 0.7 m, latency 4.0 ms", 16000, 4.0, 0.7),
        ("B  16 kHz, spacing 1.7 m, latency 4.0 ms (project default)", 16000, 4.0, 1.7),
        ("C  16 kHz, spacing 1.7 m, latency 2.7 ms (best estimate)", 16000, 2.7, 1.7),
        ("D  16 kHz, spacing 1.7 m, latency 5.5 ms (worst estimate)", 16000, 5.5, 1.7),
        ("E  32 kHz, spacing 0.7 m, latency 2.6 ms", 32000, 2.6, 0.7),
        ("F  48 kHz, spacing 0.7 m, latency 1.9 ms", 48000, 1.9, 0.7),
        ("G  48 kHz, spacing 1.0 m, latency 1.9 ms", 48000, 1.9, 1.0),
    ]
    if "A" in tables:
        print("== A. scenarios (loop latency estimates: see docs/Integration_plan.md) ==")
        print(f"{'scenario':58s} {'budget':>7s} {'tonal':>8s} {'band 150-500':>13s}")
        chosen = [sc for sc in scen if sc[0][0] in args.scen.upper()]
        if args.quick:
            chosen = chosen[:4]
        for name, fs, lat, sp in chosen:
            b, (t, bd), _ = run(fs, lat, sp, dur)
            print(f"{name:58s} {b:5.2f}ms {t:6.1f}dB {bd:11.1f}dB")
            rows.append(["scenario", name, fs, lat, sp, round(b, 2), round(t, 1), round(bd, 1)])

    if "B" in tables:
        print("\n== B. attenuation vs loop latency (16 kHz, spacing 0.7 m -> budget 2.04 ms) ==")
        print(f"{'latency':>8s} {'tonal':>8s} {'band 150-500':>13s}")
        lats = [0.5, 1.5, 2.0, 2.5, 3.5, 5.0] if not args.quick else [1.5, 2.5, 5.0]
        for lat in lats:
            b, (t, bd), _ = run(16000, lat, 0.7, dur)
            print(f"{lat:6.1f}ms {t:6.1f}dB {bd:11.1f}dB")
            rows.append(["latency_sweep", f"lat={lat}", 16000, lat, 0.7, round(b, 2), round(t, 1), round(bd, 1)])

    if "C" in tables:
        print("\n== C. secondary-path estimate late by k samples (tonal), guard off vs on ==")
        print(f"{'k':>3s} {'guard off':>11s} {'guard on':>10s}  {'trips':>5s}")
        for k in ([0, 4, 6, 8, 16] if not args.quick else [0, 8]):
            _, (t_off, _), _ = run(16000, 4.0, 1.7, dur, guard=False, shat_extra_delay=k)
            _, (t_on, _), p = run(16000, 4.0, 1.7, dur, guard=True, shat_extra_delay=k)
            print(f"{k:3d} {t_off:9.1f}dB {t_on:8.1f}dB  {p.trips:5d}{'  FAULT' if p.fault else ''}")
            rows.append(["shat_error", f"k={k}", 16000, 4.0, 1.7, "", round(t_off, 1), round(t_on, 1)])

    if "D" in tables and not args.quick:
        print("\n== D. does the k-step predictor help? (16 kHz, spacing 0.7 m) ==")
        print(f"{'latency':>8s} {'H':>3s} {'tonal':>8s} {'band 150-500':>13s}")
        for lat in (1.5, 2.5, 3.5):
            for h in (0, 4, 8):
                _, (t, bd), _ = run(16000, lat, 0.7, dur, horizon=h)
                print(f"{lat:6.1f}ms {h:3d} {t:6.1f}dB {bd:11.1f}dB")
                rows.append(["predictor", f"lat={lat},H={h}", 16000, lat, 0.7, "", round(t, 1), round(bd, 1)])

    # merge with whatever earlier partial runs wrote, keyed by (table, case)
    out_path = os.path.join(ROOT, "exports", "csv", "latency_sweep.csv")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    merged = {}
    if os.path.exists(out_path):
        with open(out_path, newline="") as fh:
            for r in list(csv.reader(fh))[1:]:
                merged[(r[0], r[1])] = r
    for r in rows:
        merged[(r[0], r[1])] = [str(v) for v in r]
    with open(out_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["table", "case", "fs", "latency_ms", "spacing_m", "budget_ms", "tonal_db", "band_db"])
        w.writerows(merged.values())
    print(f"\nwrote {out_path}")


if __name__ == "__main__":
    main()
