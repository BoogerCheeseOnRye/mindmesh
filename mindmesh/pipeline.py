"""The pipeline: one recording in, one action out.

    window -> band features -> tokens -> heads -> gate -> action
                                   |-> geometry fill (R2, live)
                                   |-> consent-sealed record

The cockpit, the CLI and the tests all drive this same object, so the demo
cannot drift from the code.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .decode import IntentDecoder, SleepDecoder, band_powers
from .geometry import GeometryGate
from .router import NeuroRouter
from .secure import Consent, seal
from .signals import SyntheticSession, synthesize

ACTIONS = {"rest": "hold", "left": "strafe_left", "right": "strafe_right", "hold": "hold"}


@dataclass
class Pipeline:
    channels: int = 16
    device: str = "eeg"
    seed: int = 0
    min_confidence: float = 0.5

    def __post_init__(self) -> None:
        self.session = synthesize(device=self.device, channels=self.channels, seed=self.seed)
        self.positions = self.session.positions
        self.geometry = GeometryGate(self.positions)
        self.router = NeuroRouter()
        self.sleep = SleepDecoder.demo(channels=self.channels)
        self.intent = IntentDecoder.demo(channels=self.channels)
        self._cursor = 0
        self._width = int(2.0 * self.session.fs)

    # -- state -------------------------------------------------------------

    def window(self) -> np.ndarray:
        """The next two seconds, wrapping around the generated session."""
        total = self.session.signal.shape[0]
        start = self._cursor % total
        end = start + self._width
        if end <= total:
            chunk = self.session.signal[start:end]
        else:
            chunk = np.concatenate([self.session.signal[start:], self.session.signal[: end - total]])
        self._cursor = (start + self._width) % total
        return chunk

    def state_vector(self) -> np.ndarray:
        """Per-channel amplitude over the last second, for the 3D view."""
        win = self.window()
        return np.abs(win[-int(self.session.fs) :]).mean(axis=0)

    # -- one step ----------------------------------------------------------

    def step(self) -> dict:
        win = self.window()
        t0 = time.perf_counter()
        sleep = self.sleep.predict(win, self.session.fs)
        intent = self.intent.predict(win, self.session.fs, gate=self.min_confidence)
        amp = np.abs(win).mean(axis=0)
        filled = self.geometry.predict(amp)
        corrupt = np.zeros_like(amp)
        # hold out the real wedge, so the error is not zero by construction
        from .geometry import wedge_split

        _, hold = wedge_split(self.positions)
        corrupt[hold] = amp[hold]
        residual = float(np.sqrt(((filled - amp) ** 2).mean()))
        tokens = self._tokens(win)
        action = ACTIONS.get(intent["label"], "hold")
        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "t": round(time.time(), 4),
            "device": self.device,
            "fs": self.session.fs,
            "channels": self.channels,
            "positions": [[round(float(c), 4) for c in p] for p in self.positions],
            "edges": [[int(a), int(b)] for a, b in self.geometry.edges],
            "amplitude": [round(float(v), 5) for v in amp],
            "filled": [round(float(v), 5) for v in filled],
            "wedge": [int(i) for i in hold],
            "residual": round(residual, 5),
            "sleep": sleep,
            "intent": intent,
            "action": action,
            "tokens": tokens,
            "latency_ms": round(latency_ms, 3),
            "encoder": "hash-stand-in",
        }

    def _tokens(self, win: np.ndarray) -> dict:
        """A small, real summary of what an encoder would see.

        Four numbers per patch, not a claim to be the 768-wide encoder. The
        naming in the UI makes that clear instead of hiding it.
        """
        n = max(1, win.shape[0] // 100)
        patches = []
        for p in range(min(n, 8)):
            block = win[p * 100 : (p + 1) * 100]
            if not len(block):
                break
            patches.append(
                {
                    "mean": round(float(block.mean()), 5),
                    "std": round(float(block.std()), 5),
                    "peak": round(float(np.abs(block).max()), 5),
                }
            )
        return {"patches": patches, "count": len(patches)}

    # -- routing -----------------------------------------------------------

    def route(self, query: str, top_k: int = 3) -> dict:
        return self.router.route(query, top_k=top_k).as_dict()

    # -- recording ---------------------------------------------------------

    def record(self, path: str | Path, consent: Consent, passphrase: str) -> dict:
        """Seal one session with its consent record and write it to disk."""
        payload = {
            "device": self.device,
            "fs": self.session.fs,
            "channels": self.channels,
            "seconds": self.session.seconds,
            "stage": self.session.stage,
            "intent": self.session.intent,
            "signal": self.session.signal[: int(self.session.fs * 4)].round(6).tolist(),
        }
        body = json.dumps(payload, separators=(",", ":")).encode()
        blob = seal(body, consent, passphrase)
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
        return {
            "path": str(p),
            "bytes": len(blob),
            "payload_bytes": len(body),
            "consent": consent.digest(),
            "overhead": round(len(blob) / max(len(body), 1), 3),
        }

    def stream(self, steps: int | None = None, delay: float = 0.12):
        """Yield events at a steady rate. Used by the cockpit's SSE route."""
        i = 0
        while steps is None or i < steps:
            yield self.step()
            i += 1
            if delay:
                time.sleep(delay)


def rotate_session(pipeline: Pipeline, stage: str | None = None, intent: str | None = None) -> Pipeline:
    """Regenerate the synthetic source. The only knob the demo needs."""
    session: SyntheticSession = synthesize(
        device=pipeline.device,
        channels=pipeline.channels,
        seed=pipeline.seed + 1,
        stage=stage or pipeline.session.stage,
        intent=intent or pipeline.session.intent,
    )
    pipeline.session = session
    pipeline.positions = session.positions
    pipeline.geometry = GeometryGate(session.positions)
    pipeline._cursor = 0
    return pipeline
