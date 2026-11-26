"""
make_demo_dataset.py

Writes SYNTHETIC labelled WAV files into data/<class>/ so the training
pipeline (extract_features -> train_models -> flash) can be exercised
end to end before you have recordings. They are the same parametric
generators the standalone demo uses -- the resulting model is only as
good as these toy signals. Replace data/ with real recordings.

Usage: python tools/make_demo_dataset.py [--clips 6] [--seconds 4]
"""

import argparse
import os
import sys

import numpy as np
from scipy.io import wavfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from anc_core.config import SAMPLE_RATE_HZ  # noqa: E402
from anc_core.signals import GENERATORS     # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", type=int, default=6)
    ap.add_argument("--seconds", type=float, default=4.0)
    ap.add_argument("--out", default=os.path.join(ROOT, "data"))
    args = ap.parse_args()
    for name, gen in GENERATORS.items():
        os.makedirs(os.path.join(args.out, name), exist_ok=True)
        for i in range(args.clips):
            x = gen(args.seconds, SAMPLE_RATE_HZ, np.random.default_rng(1000 * (list(GENERATORS).index(name) + 1) + i))
            wavfile.write(os.path.join(args.out, name, f"synthetic_{i:02d}.wav"),
                          SAMPLE_RATE_HZ, (np.clip(x, -1, 1) * 32767).astype(np.int16))
    print(f"wrote {args.clips} synthetic clips per class under {os.path.normpath(args.out)}")


if __name__ == "__main__":
    main()
