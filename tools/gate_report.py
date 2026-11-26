"""
gate_report.py

Measures the voice gate on synthetic signals and prints the numbers
quoted in docs/Integration_plan.md:
  - fast-veto statistics per class
  - reaction time: voice onset -> ANC paused, and voice end -> resumed
    (with and without the fast veto)
  - how often the gate pauses during steady cancel-class noise
  - held-out accuracy of the bootstrap classifier

CAVEAT: "voice" here is modulated noise, not speech. Every number is
for synthetic signals; real recordings will differ.

Usage: python tools/gate_report.py [--seeds 5]
"""

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from anc_core import config as C                                      # noqa: E402
from anc_core.classifier import bootstrap_classifier                  # noqa: E402
from anc_core.features import compute_fast_features, compute_features  # noqa: E402
from anc_core.runner import make_classify_fn, run_gate                # noqa: E402
from anc_core.signals import GENERATORS, build_mixed_signal           # noqa: E402

FS = C.SAMPLE_RATE_HZ


def first_true(arr, start):
    idx = np.flatnonzero(arr[start:])
    return None if len(idx) == 0 else int(idx[0])


def reaction(plan, seed, clf, use_fast):
    x, truth, _ = build_mixed_signal(FS, plan, seed=seed)
    g = run_gate(x, make_classify_fn(clf, FS), FS, use_fast=use_fast)
    b = np.cumsum([0] + [int(round(d * FS)) for _, d in plan])
    vi = [i for i, (n, _) in enumerate(plan) if n == "voice"][0]
    v_on, v_off = b[vi], b[vi + 1]
    pause = first_true(~g["gate_active"], v_on)
    resume = first_true(g["gate_active"], v_off)
    return (None if pause is None else 1000.0 * pause / FS,
            None if resume is None else 1000.0 * resume / FS)


def summarize(vals):
    v = [a for a in vals if a is not None]
    if not v:
        return "never"
    return f"{np.mean(v):6.0f} ms  (min {np.min(v):.0f}, max {np.max(v):.0f}, n={len(v)}/{len(vals)})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    args = ap.parse_args()
    clf = bootstrap_classifier(FS)

    print("== classifier, held-out synthetic clips (rows = true class) ==")
    rng = np.random.default_rng(321)
    conf = np.zeros((5, 5), int)
    for ci, name in enumerate(C.CLASS_NAMES):
        for _ in range(40):
            clip = GENERATORS[name](1.0, FS, rng)[:C.FEATURE_WINDOW_SAMPLES]
            conf[ci, clf.classify(compute_features(clip, FS))[0]] += 1
    print(conf, f"\naccuracy {np.trace(conf)/conf.sum()*100:.1f}%  (synthetic-on-synthetic: shows the "
          "generators are separable, says nothing about real audio)")

    print("\n== fast veto per class (ratio > %.2f and peak-conc < %.2f) ==" %
          (C.FAST_TRIP_RATIO, C.FAST_TRIP_MAX_PEAK))
    for name in C.CLASS_NAMES:
        trips = tot = 0
        for s in range(20):
            x = GENERATORS[name](1.0, FS, np.random.default_rng(900 + s))
            for st in range(0, len(x) - C.FAST_WINDOW_SAMPLES, 2500):
                r, c = compute_fast_features(x[st:st + C.FAST_WINDOW_SAMPLES], FS)
                tot += 1
                trips += (r > C.FAST_TRIP_RATIO and c < C.FAST_TRIP_MAX_PEAK)
        print(f"  {name:10s} tripped {100*trips/tot:5.1f}% of 64 ms windows")
    t = np.arange(C.FAST_WINDOW_SAMPLES) / FS
    trips = 0
    bases = np.arange(150, 801, 25)
    for base in bases:
        w = np.sin(2 * np.pi * base * t) + 0.3 * np.sin(2 * np.pi * 2 * base * t)
        r, c = compute_fast_features(w, FS)
        trips += (r > C.FAST_TRIP_RATIO and c < C.FAST_TRIP_MAX_PEAK)
    print(f"  pure machinery tones 150-800 Hz: {trips} of {len(bases)} tripped")

    print("\n== reaction time (hum -> voice -> hum), mean over %d seeds ==" % args.seeds)
    plan = [("hvac_hum", 3.0), ("voice", 1.5), ("hvac_hum", 3.0)]
    for label, use_fast in (("fast veto + slow confirm (as designed)", True),
                            ("slow classifier only (no fast veto)  ", False)):
        res = [reaction(plan, s, clf, use_fast) for s in range(args.seeds)]
        print(f"  {label}: voice onset -> ANC paused:  {summarize([r[0] for r in res])}")
        print(f"  {'':38s}  voice end    -> ANC resumed: {summarize([r[1] for r in res])}")

    print("\n== gate pauses during steady cancel-class noise (after 1.5 s lock-in) ==")
    for name in ("hvac_hum", "traffic", "machinery"):
        paused = []
        for s in range(args.seeds):
            x, _, _ = build_mixed_signal(FS, [(name, 5.0)], seed=s)
            g = run_gate(x, make_classify_fn(clf, FS), FS)
            paused.append(100 * np.mean(~g["gate_active"][int(1.5 * FS):]))
        print(f"  {name:10s} gate inactive {np.mean(paused):5.1f}% of the time")


if __name__ == "__main__":
    main()
