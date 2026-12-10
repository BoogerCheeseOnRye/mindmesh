"""Write the recorded cockpit run that the static site replays.

    python -m mindmesh snapshot                  # writes snapshot.json
    python -m mindmesh snapshot --out /tmp/s.json

The run itself is built in ``mindmesh.recording``; this module only writes it.
"""

from __future__ import annotations

import json
from pathlib import Path

from .recording import EVENT_KEYS, STATES, STEPS_PER_STATE, build, normalise  # noqa: F401

__all__ = ["EVENT_KEYS", "STATES", "STEPS_PER_STATE", "build", "normalise", "write"]


def write(path: str | Path, channels: int = 16, steps: int = STEPS_PER_STATE) -> Path:
    """Write one compact JSON file and return its path."""
    target = Path(path)
    payload = build(channels=channels, steps=steps)
    target.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return target
