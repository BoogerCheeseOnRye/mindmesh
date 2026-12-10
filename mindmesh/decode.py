"""Decoders: small heads on top of the tokens.

The heads here are deliberately small. A frozen foundation encoder is only
useful if a cheap head on top of it works; that is the claim these decoders
are here to test. They are plain multinomial logistic regression in numpy, so
they train in a second and are easy to beat later.

Every accuracy printed by ``bench`` is measured on generated sessions held out
by seed. It shows the pipeline is wired correctly. It says nothing about a
person, a device or a task, and must not be quoted as if it did.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

BANDS: dict[str, tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 12.0),
    "beta": (12.0, 26.0),
    "gamma": (30.0, 45.0),
}

SLEEP_LABELS = ("wake", "light", "deep", "rem")
INTENT_LABELS = ("rest", "left", "right")


def band_powers(window: np.ndarray, fs: float) -> np.ndarray:
    """Log absolute and log relative power per band per channel.

    Relative power keeps the features comparable when the amplifier gain
    changes, which is the usual reason a decoder that worked yesterday fails
    today. Bands above Nyquist return zeros: fNIRS at 5 Hz has no gamma.
    """
    win = np.asarray(window, dtype=np.float64)
    if win.ndim == 1:
        win = win[:, None]
    win = win - win.mean(axis=0, keepdims=True)
    freqs = np.fft.rfftfreq(win.shape[0], 1.0 / fs)
    spec = np.abs(np.fft.rfft(win, axis=0)) ** 2
    n_ch = win.shape[1]
    abs_feats: list[np.ndarray] = []
    for lo, hi in BANDS.values():
        mask = (freqs >= lo) & (freqs < hi)
        if mask.any():
            abs_feats.append(spec[mask].mean(axis=0))
        else:
            abs_feats.append(np.zeros(n_ch))
    abs_arr = np.stack(abs_feats, axis=0)
    total = abs_arr.sum(axis=0, keepdims=True) + 1e-12
    rel_arr = abs_arr / total
    return np.concatenate([np.log(abs_arr + 1e-12).ravel(), np.log(rel_arr + 1e-6).ravel()])


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


@dataclass
class SoftmaxHead:
    labels: tuple[str, ...]
    l2: float = 1e-3
    epochs: int = 400
    lr: float = 0.6
    seed: int = 0
    weights: np.ndarray | None = field(default=None, repr=False)
    bias: np.ndarray | None = field(default=None, repr=False)
    mean: np.ndarray | None = field(default=None, repr=False)
    std: np.ndarray | None = field(default=None, repr=False)

    def fit(self, x: np.ndarray, y: np.ndarray) -> "SoftmaxHead":
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.int64)
        self.mean = x.mean(axis=0)
        self.std = x.std(axis=0) + 1e-6
        z = (x - self.mean) / self.std
        n, d = z.shape
        k = len(self.labels)
        rng = np.random.default_rng(self.seed)
        w = rng.normal(0.0, 0.01, (d, k))
        b = np.zeros(k)
        onehot = np.eye(k)[y]
        for _ in range(self.epochs):
            p = _softmax(z @ w + b)
            grad = (p - onehot) / n
            w -= self.lr * (z.T @ grad + self.l2 * w)
            b -= self.lr * grad.sum(axis=0)
        self.weights, self.bias = w, b
        return self

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if self.weights is None or self.mean is None or self.std is None:
            raise RuntimeError("head is not fitted")
        z = (np.atleast_2d(x) - self.mean) / self.std
        return _softmax(z @ self.weights + self.bias)

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.predict_proba(x).argmax(axis=1)

    def score(self, x: np.ndarray, y: np.ndarray) -> float:
        return float((self.predict(x) == np.asarray(y)).mean())

    def confusion(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        y = np.asarray(y)
        pred = self.predict(x)
        k = len(self.labels)
        out = np.zeros((k, k), dtype=int)
        for t, p in zip(y, pred):
            out[int(t), int(p)] += 1
        return out


def make_dataset(kind: str, per_class: int = 24, channels: int = 16, seconds: float = 4.0):
    """Sessions for one head, split by seed so test data is unseen."""
    from .signals import synthesize

    labels = SLEEP_LABELS if kind == "sleep" else INTENT_LABELS
    x, y = [], []
    for idx, label in enumerate(labels):
        for rep in range(per_class):
            seed = 1000 * (idx + 1) + rep
            kwargs = {"stage": label} if kind == "sleep" else {"intent": label}
            session = synthesize(channels=channels, seconds=seconds, seed=seed, **kwargs)
            x.append(band_powers(session.signal, session.fs))
            y.append(idx)
    return np.asarray(x), np.asarray(y), labels


def _split(x: np.ndarray, y: np.ndarray, every: int = 4):
    test = np.arange(len(y)) % every == 0
    return x[~test], y[~test], x[test], y[test]


@dataclass
class SleepDecoder:
    head: SoftmaxHead

    @classmethod
    def demo(cls, **kwargs) -> "SleepDecoder":
        x, y, labels = make_dataset("sleep", **kwargs)
        xtr, ytr, _, _ = _split(x, y)
        return cls(SoftmaxHead(labels).fit(xtr, ytr))

    def predict(self, window: np.ndarray, fs: float) -> dict:
        proba = self.head.predict_proba(band_powers(window, fs))[0]
        idx = int(proba.argmax())
        return {
            "label": self.head.labels[idx],
            "confidence": float(proba[idx]),
            "proba": {name: float(p) for name, p in zip(self.head.labels, proba)},
        }


@dataclass
class IntentDecoder:
    head: SoftmaxHead

    @classmethod
    def demo(cls, **kwargs) -> "IntentDecoder":
        x, y, labels = make_dataset("intent", **kwargs)
        xtr, ytr, _, _ = _split(x, y)
        return cls(SoftmaxHead(labels).fit(xtr, ytr))

    def predict(self, window: np.ndarray, fs: float, gate: float = 0.5) -> dict:
        proba = self.head.predict_proba(band_powers(window, fs))[0]
        idx = int(proba.argmax())
        label = self.head.labels[idx]
        if float(proba[idx]) < gate:
            label = "hold"
        return {
            "label": label,
            "confidence": float(proba[idx]),
            "proba": {name: float(p) for name, p in zip(self.head.labels, proba)},
        }


def evaluate(kind: str = "sleep", per_class: int = 24, seeds: int = 1) -> dict:
    """Held-out accuracy and confusion matrix for one head.

    ``seeds`` fits the head that many times with different starting weights and
    reports the range. One initialisation can flatter a head whose margin is
    thin, so the spread belongs next to the score.
    """
    x, y, labels = make_dataset(kind, per_class=per_class)
    xtr, ytr, xte, yte = _split(x, y)
    scores: list[float] = []
    head: SoftmaxHead | None = None
    for seed in range(max(1, int(seeds))):
        head = SoftmaxHead(labels, seed=seed).fit(xtr, ytr)
        scores.append(round(head.score(xte, yte), 4))
    assert head is not None
    return {
        "kind": kind,
        "labels": list(labels),
        "train": int(len(ytr)),
        "test": int(len(yte)),
        "accuracy": scores[0],
        "chance": round(1.0 / len(labels), 4),
        "confusion": head.confusion(xte, yte).tolist(),
        "seeds": len(scores),
        "spread": {
            "min": min(scores),
            "max": max(scores),
            "mean": round(float(sum(scores) / len(scores)), 4),
        },
        "note": "generated sessions, split by seed; not a result on people",
    }
