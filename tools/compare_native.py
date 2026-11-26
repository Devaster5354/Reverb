"""
compare_native.py

Parity test: the firmware DSP core (C++, compiled natively with g++)
versus the Python reference, on identical input.

  - closed-loop controller: steady tonal, pause/resume gating,
    baseline calibration, deliberate divergence (guard must trip
    identically), predictor on
  - feature extraction: all six slow features + both fast features on
    one window per signal class
  - exported classifier: train in Python, export ml_models.h with
    ml/export_utils.py, compile it into the native feature binary, and
    check the C++ class decision matches the Python one

This is the check that would have caught the circular-buffer and
predictor bugs in the first firmware drop. Needs g++ and make.

Usage: python tools/compare_native.py
Exit code 0 = parity within tolerance.
"""

import os
import subprocess
import sys
import tempfile

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "ml"))
from anc_core import config as C                                            # noqa: E402
from anc_core.classifier import bootstrap_classifier                       # noqa: E402
from anc_core.features import compute_fast_features, compute_features      # noqa: E402
from anc_core.pipeline import AncPipeline, Geometry, simulate_closed_loop  # noqa: E402
from anc_core.signals import GENERATORS                                    # noqa: E402

NATIVE = os.path.join(ROOT, "native")
BUILD_DIR = tempfile.mkdtemp(prefix="reverb_native_")   # not in-tree: works on noexec mounts too
FS = C.SAMPLE_RATE_HZ
ok_all = True


def f32(a):
    return np.asarray(a, dtype=np.float32).astype(np.float64)


def build():
    r = subprocess.run(["make", "-C", NATIVE, f"BUILD={BUILD_DIR}"], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout, r.stderr)
        sys.exit("native build failed (need g++ and make)")


def tonal(dur, seed=1):
    t = np.arange(int(dur * FS)) / FS
    rng = np.random.default_rng(seed)
    s = (np.sin(2 * np.pi * 240 * t) + 0.5 * np.sin(2 * np.pi * 480 * t)
         + 0.25 * np.sin(2 * np.pi * 720 * t) + 0.02 * rng.standard_normal(len(t)))
    return 0.4 * s / np.max(np.abs(s))


def run_case(name, x, geom, shat, horizon, enabled, guard=True, baseline=(0.0, 0.0),
             tol_rel=2e-3):
    global ok_all
    x = f32(x)
    shat = f32(shat)
    s_true = f32(geom.secondary_true())
    n = len(x)
    Dp, Lc = geom.primary_delay_samples, geom.latency_samples

    with tempfile.TemporaryDirectory() as tmp:
        case, out = os.path.join(tmp, "case.txt"), os.path.join(tmp, "out.txt")
        with open(case, "w") as fh:
            fh.write(f"{n} {Dp} {Lc} {len(s_true)} {len(shat)} {horizon} {int(guard)} "
                     f"{baseline[0]!r} {baseline[1]!r}\n")
            for arr in (s_true, shat, x):
                fh.write("\n".join(f"{v:.9g}" for v in arr) + "\n")
            fh.write("\n".join(str(int(v)) for v in enabled) + "\n")
        subprocess.run([os.path.join(BUILD_DIR, "anc_native_sim"), case, out], check=True)
        lines = open(out).read().strip().split("\n")
    e_cpp = np.array([float(v) for v in lines[:-1]])
    meta = dict(kv.split("=") for kv in lines[-1][2:].split())

    pipe = AncPipeline(fs=FS, geometry=geom, secondary_path_hat=shat,
                       predictor_horizon=horizon, use_guard=guard)
    if baseline[0] > 0:
        pipe.set_baseline(*baseline)
    e_py, _, d = simulate_closed_loop(x, pipe, geom, enabled=enabled)

    scale = np.sqrt(np.mean(d ** 2)) + 1e-12
    diff = np.sqrt(np.mean((e_cpp - e_py) ** 2)) / scale
    peak = np.max(np.abs(e_cpp - e_py)) / scale
    tail = slice(-FS, None)

    def att(e):
        return 20 * np.log10(np.sqrt(np.mean(d[tail] ** 2)) / (np.sqrt(np.mean(e[tail] ** 2)) + 1e-12))

    trips_match = int(meta["trips"]) == pipe.trips and bool(int(meta["fault"])) == pipe.fault
    good = diff < tol_rel and trips_match
    ok_all &= good
    print(f"{'PASS' if good else 'FAIL'}  {name:34s} rms diff {diff:.2e} of primary, peak {peak:.2e}, "
          f"tail atten C++ {att(e_cpp):6.1f} dB / Py {att(e_py):6.1f} dB, "
          f"trips C++ {meta['trips']} / Py {pipe.trips}")


def run_features(path):
    res = subprocess.run([os.path.join(BUILD_DIR, "features_native"), path],
                         capture_output=True, text=True, check=True).stdout
    out = {}
    for line in res.strip().split("\n"):
        k, v = line.split()
        out[k] = float(v)
    return out


def features_parity():
    global ok_all
    print("\nfeature parity (relative tolerance 2e-3, small absolute floor):")
    names = ["dominant_freq_hz", "spectral_flatness", "periodicity_score", "band_energy_ratio",
             "rms_level", "modulation_index", "speech_ratio", "peak_conc"]
    worst = 0.0
    for cls, gen in GENERATORS.items():
        rng = np.random.default_rng(11)
        w = f32(gen(1.0, FS, rng)[:C.FEATURE_WINDOW_SAMPLES])
        py = compute_features(w, FS)
        pr, pc = compute_fast_features(w[-C.FAST_WINDOW_SAMPLES:], FS)
        py.update({"speech_ratio": pr, "peak_conc": pc})

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "w.f32")
            w.astype("<f4").tofile(path)
            cpp = run_features(path)

        bad = []
        for k in names:
            a, b = cpp[k], py[k]
            err = abs(a - b) / max(abs(b), 1e-3)
            worst = max(worst, err)
            if err > 2e-3:
                bad.append(f"{k}: C++ {a:.6g} vs Py {b:.6g}")
        ok_all &= not bad
        print(f"  {'PASS' if not bad else 'FAIL'}  {cls:10s} " + "; ".join(bad))
    print(f"  worst relative error {worst:.2e}")


def classifier_parity():
    """Export the trained classifier as ml_models.h, compile it in, compare decisions."""
    global ok_all
    from export_utils import export_models_to_header
    print("\nexported-classifier parity (ml_models.h generated by ml/export_utils.py):")
    clf = bootstrap_classifier(FS)
    with tempfile.TemporaryDirectory() as tmp:
        export_models_to_header(os.path.join(tmp, "ml_models.h"), C.CLASS_NAMES, C.FEATURE_NAMES,
                                clf.W, clf.b, np.zeros(2 + C.NUM_NOISE_CLASSES), 0.0,
                                2 + C.NUM_NOISE_CLASSES)
        exe = os.path.join(tmp, "features_trained")
        src = os.path.join(ROOT, "firmware", "src")
        r = subprocess.run(["g++", "-O2", "-std=c++17", f"-I{tmp}", f"-I{src}", "-o", exe,
                            os.path.join(NATIVE, "features_native.cpp"),
                            os.path.join(src, "anc_features.cpp"), "-lm"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stderr)
            ok_all = False
            print("  FAIL  generated ml_models.h does not compile")
            return
        agree = total = 0
        for cls, gen in GENERATORS.items():
            for seed in range(6):
                w = f32(gen(1.0, FS, np.random.default_rng(500 + seed))[:C.FEATURE_WINDOW_SAMPLES])
                py_id, py_conf = clf.classify(compute_features(w, FS))
                path = os.path.join(tmp, "w.f32")
                w.astype("<f4").tofile(path)
                out = subprocess.run([exe, path], capture_output=True, text=True, check=True).stdout
                kv = dict(line.split() for line in out.strip().split("\n"))
                total += 1
                agree += int(kv["class"]) == py_id and abs(float(kv["confidence"]) - py_conf) < 0.02
        good = agree == total
        ok_all &= good
        print(f"  {'PASS' if good else 'FAIL'}  C++ class + confidence match Python on {agree}/{total} windows")


def main():
    build()
    g = Geometry()
    hat = g.secondary_hat(C.SECONDARY_PATH_TAPS)
    print("closed-loop controller parity (C++ float32 vs Python float64):")

    x = tonal(4.0)
    run_case("steady, always on", x, g, hat, 0, np.ones(len(x), int))

    en = np.ones(len(x), int)
    en[:int(0.5 * FS)] = 0
    en[int(2.0 * FS):int(2.3 * FS)] = 0
    run_case("pause / resume (warm windows)", x, g, hat, 0, en)

    run_case("with baseline calibration", x, g, hat, 0, np.ones(len(x), int),
             baseline=(0.28, 0.28))

    late = np.concatenate([np.zeros(10), hat])[:C.SECONDARY_PATH_TAPS]
    run_case("divergence -> guard trips", x, g, late, 0, np.ones(len(x), int), tol_rel=5e-2)

    x2 = tonal(3.0, seed=4)
    run_case("k-step predictor (H=4)", x2, g, hat, 4, np.ones(len(x2), int), tol_rel=1e-2)

    features_parity()
    classifier_parity()
    print("\nALL PARITY CHECKS PASSED" if ok_all else "\nPARITY FAILURES -- see above")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
