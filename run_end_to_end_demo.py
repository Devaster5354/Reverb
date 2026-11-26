"""
run_end_to_end_demo.py

Runs the whole software stack on a mix of generated signals, with no
hardware and no MATLAB:

  1. builds a mixed signal (quiet, hum, voice, traffic, voice,
     machinery, hum)
  2. loads ml/trained_model.json if you've trained one, otherwise
     bootstraps a classifier from synthetic examples
  3. runs the two-tier voice gate (fast veto + slow confirm)
  4. closed-loop simulation of the duct: FxLMS controller + loop
     latency + secondary path + mic noise + divergence guard
  5. logs exports/csv/segment_log.csv and exports/mat/demo_telemetry.mat

Usage:
    python run_end_to_end_demo.py
    python run_end_to_end_demo.py --duration-scale 0.5     # quicker
    python run_end_to_end_demo.py --ref-to-speaker 0.7     # watch it fail

Runtime: pure-Python reference (clarity over speed); roughly 10-30 s
for the default plan. Real time is the firmware's job.
"""

import argparse
import csv
import os
import time

import numpy as np
import scipy.io

from anc_core import config as C
from anc_core.classifier import TrainedClassifier, bootstrap_classifier
from anc_core.pipeline import AncPipeline, Geometry, simulate_closed_loop
from anc_core.runner import make_classify_fn, run_gate
from anc_core.signals import build_mixed_signal

ROOT = os.path.dirname(os.path.abspath(__file__))
MAT_DIR = os.path.join(ROOT, "exports", "mat")
CSV_DIR = os.path.join(ROOT, "exports", "csv")
MODEL_JSON = os.path.join(ROOT, "ml", "trained_model.json")

PLAN = [("quiet", 1.5), ("hvac_hum", 3.0), ("voice", 1.5), ("traffic", 3.0),
        ("voice", 1.0), ("machinery", 3.0), ("hvac_hum", 2.0)]


def rms(v):
    return float(np.sqrt(np.mean(np.square(v)))) if len(v) else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration-scale", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ref-to-speaker", type=float, default=C.REF_TO_SPEAKER_M)
    ap.add_argument("--latency-ms", type=float, default=C.LOOP_LATENCY_MS)
    ap.add_argument("--mic-noise", type=float, default=0.003)
    args = ap.parse_args()

    os.makedirs(MAT_DIR, exist_ok=True)
    os.makedirs(CSV_DIR, exist_ok=True)
    fs = C.SAMPLE_RATE_HZ

    plan = [(n, d * args.duration_scale) for n, d in PLAN]
    x, truth, names = build_mixed_signal(fs, plan, seed=args.seed)
    n = len(x)

    geom = Geometry(ref_to_speaker_m=args.ref_to_speaker, loop_latency_ms=args.latency_ms)
    print("=== Reverb end-to-end software demo ===")
    print(f"{n/fs:.1f} s of audio, {len(plan)} segments")
    print(f"geometry: ref->speaker {geom.ref_to_speaker_m} m (budget {geom.budget_ms:.2f} ms), "
          f"loop latency {geom.loop_latency_ms} ms, causal margin "
          f"{geom.causal_margin_samples()} samples")
    if geom.causal_margin_samples() < 0:
        print("  WARNING: NON-CAUSAL -- broadband cancellation will be poor "
              "(tonal noise can still cancel). Increase --ref-to-speaker.")

    if os.path.exists(MODEL_JSON):
        print(f"classifier: {MODEL_JSON}")
        clf = TrainedClassifier.from_json(MODEL_JSON)
    else:
        print("classifier: bootstrapped from synthetic examples "
              "(train on real recordings with ml/train_models.py)")
        clf = bootstrap_classifier(fs)

    t0 = time.time()
    g = run_gate(x, make_classify_fn(clf, fs), fs)
    print(f"gate pass: {time.time()-t0:.1f}s")

    pipe = AncPipeline(fs=fs, geometry=geom)
    cancel_truth = np.isin(truth, [1, 2, 3])
    Dp = geom.primary_delay_samples
    d_ref = np.concatenate([np.zeros(Dp), x[:n - Dp]])
    if cancel_truth.any():       # stands in for the firmware's 2 s calibration
        pipe.set_baseline(rms(x[cancel_truth]), rms(d_ref[cancel_truth]))

    t0 = time.time()
    e_true, e_meas, d = simulate_closed_loop(
        x, pipe, geom, enabled=g["gate_active"],
        ref_noise_rms=args.mic_noise, err_noise_rms=args.mic_noise)
    el = max(time.time() - t0, 1e-9)
    print(f"closed loop: {el:.1f}s  ({n/el:.0f} samples/s)  "
          f"guard trips={pipe.trips} fault={pipe.fault}")

    csv_path = os.path.join(CSV_DIR, "segment_log.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["segment", "true_class", "seconds", "majority_pred",
                    "pct_gate_active", "atten_whole_segment_db", "atten_while_active_db"])
        pos = 0
        print(f"\n{'seg':>3} {'true':10s} {'sec':>5} {'pred':10s} {'gate%':>6} {'whole seg':>10} {'while active':>13}")
        for i, (name, dur) in enumerate(plan):
            ln = min(int(round(dur * fs)), n - pos)
            sl = slice(pos, pos + ln)
            vals, cnt = np.unique(g["predicted_class"][sl], return_counts=True)
            maj = names[vals[np.argmax(cnt)]]
            act = g["gate_active"][sl]
            a_all = 20 * np.log10((rms(d[sl]) + 1e-9) / (rms(e_true[sl]) + 1e-9))
            if act.any():
                a_act = 20 * np.log10((rms(d[sl][act]) + 1e-9) / (rms(e_true[sl][act]) + 1e-9))
            else:
                a_act = float("nan")
            w.writerow([i, name, f"{dur:.2f}", maj, f"{100*act.mean():.1f}",
                        f"{a_all:.2f}", f"{a_act:.2f}"])
            print(f"{i:>3} {name:10s} {dur:5.1f} {maj:10s} {100*act.mean():6.1f} "
                  f"{a_all:9.1f} dB {a_act:10.1f} dB")
            pos += ln

    act = g["gate_active"]
    overall = 20 * np.log10((rms(d[act]) + 1e-9) / (rms(e_true[act]) + 1e-9)) if act.any() else 0.0
    voice = truth == C.CLASS_VOICE
    leak = 100 * act[voice].mean() if voice.any() else 0.0
    print("\n'whole seg' includes the ~0.3 s before the slow classifier confirms a "
          "noise class (ANC deliberately off); 'while active' does not.")
    print(f"overall attenuation while ANC active: {overall:.1f} dB "
          f"(includes re-convergence after each resume)")
    print(f"ANC active during true-voice samples: {leak:.1f}% (lower is better)")

    conv_win = 400
    convergence = np.array([rms(e_true[max(0, i - conv_win):i + 1]) for i in range(0, n, conv_win)])
    scipy.io.savemat(os.path.join(MAT_DIR, "demo_telemetry.mat"), {
        "fs": fs, "t": np.arange(n) / fs, "x": x, "d": d, "e": e_true,
        "ground_truth_class": truth, "predicted_class": g["predicted_class"],
        "gate_active": act.astype(np.uint8), "fast_trip": g["fast_trip"].astype(np.uint8),
        "confidence": g["confidence"], "convergence": convergence,
        "rms_before": rms(d[act]) if act.any() else rms(d),
        "rms_after": rms(e_true[act]) if act.any() else rms(d),
        "attenuation_db": overall,
        "ref_to_speaker_m": geom.ref_to_speaker_m,
        "loop_latency_ms": geom.loop_latency_ms,
    })
    print(f"wrote {csv_path}\nwrote {os.path.join(MAT_DIR, 'demo_telemetry.mat')}")
    print("\nnext: python dashboard/replay_server.py --mat exports/mat/demo_telemetry.mat")


if __name__ == "__main__":
    main()
