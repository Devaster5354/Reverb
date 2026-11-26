"""
classifier.py

Logistic-regression noise classifier + attenuation regressor, with
feature scaling FOLDED INTO THE WEIGHTS so both firmware and Python
evaluate a plain  softmax(W x + b)  on raw features:

    z = (x - mu) / sigma ;  logits = W z + b
      = (W / sigma) x + (b - W (mu / sigma))

(Features span Hz-scale to 0.01-scale; training on raw values
converges badly.) Used by ml/train_models.py (real recordings) and by
bootstrap_classifier() (synthetic signals, for the standalone demo).
"""

import json

import numpy as np

from . import config as C
from .features import compute_features
from .signals import GENERATORS


def fit_logreg_folded(X, y, class_names):
    """Returns (weights[n_classes, n_features], bias[n_classes]) in RAW
    feature space, rows ordered as class_names."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    scaler = StandardScaler().fit(X)
    model = LogisticRegression(max_iter=5000, C=10.0)
    model.fit(scaler.transform(X), y)

    W = np.zeros((len(class_names), X.shape[1]))
    b = np.zeros(len(class_names))
    for i, name in enumerate(class_names):
        j = list(model.classes_).index(name)
        W[i] = model.coef_[j] / scaler.scale_
        b[i] = model.intercept_[j] - np.sum(model.coef_[j] * scaler.mean_ / scaler.scale_)
    return W, b


class TrainedClassifier:

    def __init__(self, class_names, feature_names, logreg_weights, logreg_bias,
                 regressor_weights=None, regressor_bias=0.0):
        self.class_names = list(class_names)
        self.feature_names = list(feature_names)
        self.W = np.asarray(logreg_weights, dtype=float)
        self.b = np.asarray(logreg_bias, dtype=float)
        n_reg = 2 + len(self.class_names)
        self.reg_w = (np.zeros(n_reg) if regressor_weights is None
                      else np.asarray(regressor_weights, dtype=float))
        self.reg_b = float(regressor_bias)

    @classmethod
    def from_json(cls, path):
        with open(path) as fh:
            d = json.load(fh)
        return cls(d["class_names"], d["feature_names"], d["logreg_weights"],
                   d["logreg_bias"], d["regressor_weights"], d["regressor_bias"])

    def classify(self, feats: dict):
        x = np.array([feats[n] for n in self.feature_names])
        z = self.W @ x + self.b
        z -= z.max()
        p = np.exp(z)
        p /= p.sum()
        i = int(np.argmax(p))
        return i, float(p[i])

    def predict_expected_percent(self, feats: dict, class_id: int) -> float:
        x = np.zeros(2 + len(self.class_names))
        x[0], x[1] = feats["dominant_freq_hz"], feats["rms_level"]
        x[2 + class_id] = 1.0
        return float(self.reg_w @ x + self.reg_b)


def bootstrap_classifier(fs=C.SAMPLE_RATE_HZ, seed=7, clips_per_class=40):
    """Trains on SYNTHETIC examples of each class so the demo runs
    standalone. Accuracy measured on the same generators says nothing
    about real recordings -- replace via ml/train_models.py."""
    rng = np.random.default_rng(seed)
    X, y = [], []
    for name, gen in GENERATORS.items():
        for _ in range(clips_per_class):
            clip = gen(C.FEATURE_WINDOW_SAMPLES / fs * 1.2, fs, rng)
            f = compute_features(clip[:C.FEATURE_WINDOW_SAMPLES], fs)
            X.append([f[k] for k in C.FEATURE_NAMES])
            y.append(name)
    W, b = fit_logreg_folded(np.array(X), np.array(y), C.CLASS_NAMES)
    return TrainedClassifier(C.CLASS_NAMES, C.FEATURE_NAMES, W, b)
