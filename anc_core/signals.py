"""
signals.py

Synthetic test-signal generators for each noise class, used to
bootstrap a classifier when no real recordings exist yet and to build
the mixed multi-segment demo signal. Deliberately simple, parametric
approximations -- good enough to exercise the pipeline and gating
logic, NOT a substitute for training on real duct/mic recordings.
The "voice" class here is modulated noise, not real speech: results
on it say nothing certain about real speech.
"""

import numpy as np
from scipy.signal import butter, sosfiltfilt


def _bandpass(sig, fs, low_hz, high_hz, order=4):
    sos = butter(order, [low_hz, high_hz], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, sig)


def synth_quiet(duration, fs, rng, level=0.02):
    return level * rng.standard_normal(int(duration * fs))


def synth_hvac_hum(duration, fs, rng, level=0.5):
    """Steady tonal hum: 60 Hz fundamental plus harmonics (fan / AC)."""
    t = np.arange(int(duration * fs)) / fs
    sig = (1.0 * np.sin(2 * np.pi * 60 * t)
           + 0.4 * np.sin(2 * np.pi * 120 * t)
           + 0.15 * np.sin(2 * np.pi * 180 * t))
    sig += 0.05 * rng.standard_normal(len(t))
    return level * sig / np.max(np.abs(sig))


def synth_traffic(duration, fs, rng, level=0.5):
    """Broadband low-frequency rumble with slow, non-syllabic drift."""
    n = int(duration * fs)
    rumble = _bandpass(rng.standard_normal(n), fs, 40, 300)
    drift_rate = rng.uniform(0.2, 0.6)  # well below the 3-8 Hz voice band
    t = np.arange(n) / fs
    drift = 0.6 + 0.4 * np.sin(2 * np.pi * drift_rate * t + rng.uniform(0, 2 * np.pi))
    sig = rumble * drift
    return level * sig / (np.max(np.abs(sig)) + 1e-9)


def synth_machinery(duration, fs, rng, level=0.5):
    """A few discrete tones (motor / gear whine), mostly steady."""
    t = np.arange(int(duration * fs)) / fs
    base = rng.uniform(150, 400)
    sig = np.sin(2 * np.pi * base * t) + 0.3 * np.sin(2 * np.pi * 2 * base * t)
    sig += 0.05 * rng.standard_normal(len(t))
    return level * sig / np.max(np.abs(sig))


def synth_voice_like(duration, fs, rng, level=0.5):
    """Speech-shaped stimulus: noise in ~300-3000 Hz modulated by a
    3-5 Hz syllabic envelope with short pauses. NOT real speech."""
    n = int(duration * fs)
    t = np.arange(n) / fs
    carrier = _bandpass(rng.standard_normal(n), fs, 300, 3000)

    syll_rate = rng.uniform(3.0, 5.0)
    envelope = 0.5 + 0.5 * np.sin(2 * np.pi * syll_rate * t + rng.uniform(0, 2 * np.pi))
    envelope = np.clip(envelope, 0.05, 1.0)

    for _ in range(rng.integers(1, 4)):
        gap_start = rng.integers(0, max(1, n - int(0.15 * fs)))
        gap_len = int(rng.uniform(0.05, 0.15) * fs)
        envelope[gap_start:gap_start + gap_len] *= 0.05

    sig = carrier * envelope
    return level * sig / (np.max(np.abs(sig)) + 1e-9)


GENERATORS = {
    "quiet": synth_quiet,
    "hvac_hum": synth_hvac_hum,
    "traffic": synth_traffic,
    "machinery": synth_machinery,
    "voice": synth_voice_like,
}


def build_mixed_signal(fs, segment_plan, seed=42):
    """segment_plan: [(class_name, seconds), ...]
    Returns (signal, ground_truth_class_per_sample, class_names)."""
    rng = np.random.default_rng(seed)
    class_names = list(GENERATORS.keys())
    chunks, labels = [], []
    for class_name, duration in segment_plan:
        chunk = GENERATORS[class_name](duration, fs, rng)
        chunks.append(chunk)
        labels.append(np.full(len(chunk), class_names.index(class_name)))
    return np.concatenate(chunks), np.concatenate(labels), class_names
