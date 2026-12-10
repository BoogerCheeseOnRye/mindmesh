"""The site replays a committed snapshot. It must match the code that made it.

If someone changes the pipeline and forgets to run
``python -m mindmesh snapshot``, the page keeps showing old numbers and nothing
fails. These checks fail first.

They compare the committed ``snapshot.json`` with a fresh build from the same
settings. Times and latencies are excluded: they differ on every run by design.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from mindmesh.recording import EVENT_KEYS, build

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "snapshot.json"

pytestmark = pytest.mark.skipif(not SNAPSHOT.exists(), reason="run python -m mindmesh snapshot first")


@pytest.fixture(scope="module")
def pair():
    committed = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    meta = committed["meta"]
    fresh = build(channels=meta["channels"], steps=meta["steps_per_state"])
    return committed, fresh


def test_same_states_and_counts(pair):
    committed, fresh = pair
    assert set(committed["runs"]) == set(fresh["runs"])
    for state, events in committed["runs"].items():
        assert len(events) == len(fresh["runs"][state]), state


def test_events_carry_the_same_numbers(pair):
    committed, fresh = pair
    for state, events in committed["runs"].items():
        for old, new in zip(events, fresh["runs"][state]):
            assert old["amplitude"] == pytest.approx(new["amplitude"], abs=1e-4), state
            assert old["filled"] == pytest.approx(new["filled"], abs=1e-4), state
            assert old["wedge"] == new["wedge"], state
            assert old["action"] == new["action"], state
            for head in ("sleep", "intent"):
                assert old[head]["label"] == new[head]["label"], (state, head)
                assert old[head]["confidence"] == pytest.approx(
                    new[head]["confidence"], abs=2e-3
                ), (state, head)
                for name, value in old[head]["proba"].items():
                    assert value == pytest.approx(new[head]["proba"][name], abs=2e-3)


def test_layout_and_payloads_agree(pair):
    committed, fresh = pair
    assert committed["layout"]["edges"] == fresh["layout"]["edges"]
    old_pos = np.asarray(committed["layout"]["positions"], dtype=float)
    new_pos = np.asarray(fresh["layout"]["positions"], dtype=float)
    assert old_pos.shape == new_pos.shape
    assert np.allclose(old_pos, new_pos, atol=1e-6)
    assert set(committed["routes"]) == set(fresh["routes"])
    assert committed["seal"]["consent_digest"] == fresh["seal"]["consent_digest"]
    modes = [row["mode"] for row in committed["bench"]["compression"]]
    assert modes == [row["mode"] for row in fresh["bench"]["compression"]]
    assert committed["meta"]["encoder"] == fresh["meta"]["encoder"]


def test_event_keys_are_the_ones_the_page_reads(pair):
    committed, _ = pair
    first = next(iter(next(iter(committed["runs"].values()))))
    assert set(first) == set(EVENT_KEYS)
