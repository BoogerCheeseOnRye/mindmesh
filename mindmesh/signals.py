"""Sensor layouts and signals.

Two sources:

* ``SyntheticSession`` -- deterministic brain-like data for every device the
  Universal Brain Model accepts. No download, no hardware.
* ``load_universal_brain`` -- the real encoder and processor, when
  ``universal-brain`` is installed.

Both return the same window shape, so every other module is source-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np

DEVICE_RATES = {"eeg": 200.0, "meg": 200.0, "ieeg": 500.0, "fnirs": 5.0, "fmri": 1.0}
WINDOW_SECONDS = {"eeg": 8.0, "meg": 8.0, "ieeg": 8.0, "fnirs": 16.0, "fmri": 16.0}

STAGES = ("wake", "light", "deep", "rem")


def scalp_layout(channels: int = 16) -> np.ndarray:
    """Channel positions on a head cap, in metres, as (channels, 3).

    One centre electrode, one ring of six, then the remainder on the outer
    ring. This is a layout, not a 10-20 montage: it exists so the geometry
    code has real angles and distances to work with.
    """
    if channels < 2:
        raise ValueError("need at least 2 channels")
    pos = [np.array([0.0, 0.0, 0.095])]
    inner = min(6, channels - 1)
    for i in range(inner):
        a = 2 * np.pi * i / inner
        pos.append(np.array([0.055 * np.cos(a), 0.055 * np.sin(a), 0.075]))
    outer = channels - len(pos)
    for i in range(outer):
        a = 2 * np.pi * i / max(outer, 1) + 0.13
        pos.append(np.array([0.092 * np.cos(a), 0.092 * np.sin(a), 0.015]))
    return np.asarray(pos[:channels], dtype=np.float64)


def envelope(signal: np.ndarray, fs: float, window: float = 0.2) -> np.ndarray:
    """Root-mean-square amplitude per channel in fixed windows.

    A reconstruction probe wants the slow shape of the signal, not 200
    individual samples. This is the same view a clinician has on a compressed
    display, and it is what the geometry tests use.
    """
    sig = np.asarray(signal, dtype=np.float64)
    n = max(1, int(window * fs))
    blocks = sig.shape[0] // n
    if blocks < 2:
        return np.sqrt((sig**2).mean(axis=0, keepdims=True))
    view = sig[: blocks * n].reshape(blocks, n, sig.shape[1])
    return np.sqrt((view**2).mean(axis=1))


def _band_noise(rng: np.random.Generator, n: int, channels: int, scale: float) -> np.ndarray:
    """1/f noise, one independent trace per channel."""
    white = rng.normal(0.0, 1.0, (n, channels))
    spec = np.fft.rfft(white, axis=0)
    freqs = np.fft.rfftfreq(n, d=1.0 / n)[:, None]
    spec = spec / np.maximum(freqs, 1.0 / n) ** (scale / 2.0)
    out = np.fft.irfft(spec, n=n, axis=0)
    return out / (out.std() + 1e-12)


def _spatial_modes(pos: np.ndarray, modes: int, rng: np.random.Generator):
    """Smooth spatial fields on the cap: a few plane waves with random phase."""
    p = pos - pos.mean(axis=0)
    gains = []
    for _ in range(modes):
        direction = rng.normal(0.0, 1.0, 3)
        direction /= np.linalg.norm(direction) + 1e-12
        k = rng.uniform(12.0, 34.0)
        phase = rng.uniform(0, 2 * np.pi)
        gains.append(np.cos(k * (p @ direction) + phase))
    return np.stack(gains, axis=1)


@dataclass
class SyntheticSession:
    """One multi-channel recording with a known state.

    The state (sleep stage, intent) is generated, so every decoder number in
    this repo is honest about being measured on generated data.
    """

    device: str
    stage: str
    intent: str
    fs: float
    seconds: float
    positions: np.ndarray
    signal: np.ndarray

    @property
    def channels(self) -> int:
        return int(self.signal.shape[1])

    def windows(self, width: float = 2.0, stride: float | None = None) -> np.ndarray:
        """Cut into (windows, samples, channels)."""
        step = stride if stride is not None else width
        n = int(width * self.fs)
        hop = max(1, int(step * self.fs))
        out: list[np.ndarray] = []
        for start in range(0, self.signal.shape[0] - n + 1, hop):
            out.append(self.signal[start : start + n])
        return np.asarray(out)


def synthesize(
    device: str = "eeg",
    stage: str = "wake",
    intent: str = "rest",
    channels: int = 16,
    seconds: float = 16.0,
    seed: int = 0,
) -> SyntheticSession:
    """Generate a recording whose spectrum follows the requested state."""
    if device not in DEVICE_RATES:
        raise ValueError(f"unknown device {device!r}; pick one of {sorted(DEVICE_RATES)}")
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage!r}; pick one of {STAGES}")

    rng = np.random.default_rng(seed)
    fs = DEVICE_RATES[device]
    rate_scale = fs / 200.0
    n = int(seconds * fs)
    t = np.arange(n) / fs
    pos = scalp_layout(channels)
    modes = _spatial_modes(pos, 5, rng)

    table = {
        "wake": {"delta": 0.6, "theta": 0.7, "alpha": 2.2, "beta": 1.1},
        "light": {"delta": 0.9, "theta": 1.7, "alpha": 0.8, "beta": 0.5},
        "deep": {"delta": 2.8, "theta": 0.6, "alpha": 0.3, "beta": 0.2},
        "rem": {"delta": 0.7, "theta": 1.3, "alpha": 0.6, "beta": 0.9},
    }[stage]
    bands = {
        "delta": (1.0, 4.0),
        "theta": (4.0, 8.0),
        "alpha": (8.0, 12.0),
        "beta": (12.0, 26.0),
    }

    sig = np.zeros((n, channels))
    for name, (lo, hi) in bands.items():
        for _ in range(3):
            centre = pos[rng.integers(channels)]
            d2 = ((pos - centre) ** 2).sum(axis=1)
            spread = np.exp(-d2 / (2 * (0.06**2))) * rng.uniform(0.6, 1.4)
            f = rng.uniform(lo, hi) * rate_scale
            phase = rng.uniform(0, 2 * np.pi)
            envelope_ = np.clip(1.0 + modes @ rng.normal(0.0, 0.35, modes.shape[1]), 0.3, 2.0)
            carrier = np.sin(2 * np.pi * f * t + phase)
            sig += table[name] * 0.7 * carrier[:, None] * (spread * envelope_)[None, :]

    if intent in ("left", "right"):
        lateral = np.sign(pos[:, 0])
        keep = 0.35 if intent == "right" else 0.45
        drop = lateral > 0 if intent == "right" else lateral < 0
        sig[:, drop] *= keep

    sig += 0.28 * _band_noise(rng, n, channels, scale=1.0)
    sig += 0.08 * rng.normal(0.0, 1.0, (n, channels))
    if device == "fnirs":
        kern = np.hanning(int(2.0 * fs) + 2)[: int(2.0 * fs)]
        sig = np.apply_along_axis(lambda v: np.convolve(v, kern / kern.sum(), mode="same"), 0, sig)
    if device == "fmri":
        sig = np.apply_along_axis(lambda v: np.convolve(v, [0.25, 0.5, 0.25], mode="same"), 0, sig)

    return SyntheticSession(
        device=device,
        stage=stage,
        intent=intent,
        fs=fs,
        seconds=seconds,
        positions=pos,
        signal=sig.astype(np.float32),
    )


def load_universal_brain(
    device: str = "eeg",
    checkpoint: str = "hf://facebook/universal-brain-base",
    representation: str | None = None,
):
    """Load Meta's processor and encoder.

    Kept in one place so the rest of the repo never imports the optional
    dependency directly. Raises a message you can act on when it is missing.
    """
    try:
        from universal_brain import load_encoder, load_processor  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on the machine
        raise RuntimeError(
            "Meta's encoder is not installed. Run:\n"
            "  pip install 'mindmesh[ubm]'\n"
            "  # or: pip install git+https://github.com/facebookresearch/universal-brain\n"
            "Then keep using hf://facebook/universal-brain-xtiny for CPU."
        ) from exc

    kwargs = {"device": device}
    if representation:
        kwargs["representation"] = representation
    return load_processor(checkpoint, **kwargs), load_encoder(checkpoint, **kwargs)


class HashEncoder:
    """Deterministic stand-in encoder.

    It hashes each (channel, patch) window into a fixed 768-wide vector with
    the same shape as the real encoder's output. It carries no learned
    knowledge. Its only job is to keep the pipeline runnable and testable
    offline, and the cockpit labels it as a stand-in.
    """

    dim = 768
    patch_samples = 100  # 0.5 s at 200 Hz

    def __init__(self, dim: int = 768, patch_samples: int = 100) -> None:
        self.dim = dim
        self.patch_samples = patch_samples

    def __call__(self, windows: np.ndarray) -> np.ndarray:
        win = np.asarray(windows, dtype=np.float64)
        if win.ndim == 2:
            win = win[None, ...]
        n, samples, channels = win.shape
        patches = max(1, samples // self.patch_samples)
        out = np.zeros((n, channels * patches, self.dim), dtype=np.float32)
        idx = 0
        for p in range(patches):
            lo = p * self.patch_samples
            hi = lo + self.patch_samples
            block = win[:, lo:hi, :]
            feats = np.stack(
                [
                    block.mean(axis=1),
                    block.std(axis=1),
                    np.abs(block).max(axis=1),
                    np.abs(np.fft.rfft(block, axis=1)).mean(axis=1),
                ],
                axis=-1,
            )
            for c in range(channels):
                v = feats[:, c, :].ravel()
                rng = np.random.default_rng(abs(hash((p, c))) % (2**32))
                basis = rng.normal(0.0, 1.0, (v.size, self.dim))
                vec = np.tanh(v @ basis / np.sqrt(v.size))
                out[:, idx, :] = vec.astype(np.float32)
                idx += 1
        return out


def available_devices() -> Iterable[str]:
    return tuple(DEVICE_RATES)
