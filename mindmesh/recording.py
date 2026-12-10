"""Bake the recorded cockpit run that the static site replays.

Four sleep stages, 16 steps each, plus the bench, router and seal payloads the
live server returns. Every number comes from the same code the server runs.
"""

from __future__ import annotations

import json
import time

STATES = ("wake", "light", "deep", "rem")
STEPS_PER_STATE = 16
EVENT_KEYS = ("amplitude", "filled", "wedge", "residual", "latency_ms", "sleep", "intent", "action")


def normalise(query: str) -> str:
    """Same key on both sides: lower case, single spaces, no punctuation."""
    out = [c if c.isalnum() or c == " " else " " for c in query.lower()]
    return " ".join("".join(out).split())


def build(channels: int = 16, steps: int = STEPS_PER_STATE) -> dict:
    from .compress import measure, synthetic_encoder_state
    from .pipeline import Pipeline, rotate_session
    from .router import DEMO_QUERIES, NeuroRouter
    from .secure import Consent, peek, seal

    pipe = Pipeline(channels=channels, device="eeg", seed=0)
    layout = None
    runs = {}
    for state in STATES:
        rotate_session(pipe, stage=state)
        events = []
        for _ in range(steps):
            event = pipe.step()
            if layout is None:
                layout = {"positions": event["positions"], "edges": event["edges"]}
            events.append({k: event[k] for k in EVENT_KEYS})
        runs[state] = events

    consent = Consent(subject="demo-volunteer", purpose="research")
    body = json.dumps({"demo": True, "channels": channels}, separators=(",", ":")).encode()
    blob = seal(body, consent, "static-demo-key")
    header = peek(blob)
    router = NeuroRouter()
    weights = synthetic_encoder_state()
    return {
        "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "note": "Recorded from the live pipeline for the static build. Run python -m mindmesh demo for the live stream.",
        "meta": {
            "encoder": "hash-stand-in",
            "device": pipe.device,
            "fs": pipe.session.fs,
            "channels": channels,
            "steps_per_state": steps,
        },
        "layout": layout,
        "runs": runs,
        "routes": {normalise(q): router.route(q).as_dict() for q, _ in DEMO_QUERIES},
        "seal": {
            "consent_digest": header["consent_digest"],
            "subject": header["consent"]["subject"],
            "purpose": header["consent"]["purpose"],
            "payload_bytes": len(body),
            "sealed_bytes": len(blob),
            "overhead": round(len(blob) / len(body), 2),
            "key": "discarded after the response",
        },
        "bench": {
            "compression": [measure(weights, mode=m).as_dict() for m in ("ternary", "sparse", "lossless")],
            "params": sum(int(v.size) for v in weights.values()),
            "note": "synthetic encoder-shaped weights; not Meta's checkpoint",
        },
    }
