"""The static site replays a recording, so the recording has to be checkable.

If the snapshot builder breaks, the published cockpit breaks silently: the page
still loads, the stream is just empty. These checks fail first.
"""

from __future__ import annotations

import json

from mindmesh.snapshot import STATES, build, normalise


def test_snapshot_has_one_run_per_state_and_a_shared_layout():
    snap = build(channels=8, steps=2)
    assert set(snap["runs"]) == set(STATES)
    assert snap["layout"]["positions"] and snap["layout"]["edges"]
    for state, events in snap["runs"].items():
        assert len(events) == 2, state
        for event in events:
            for key in ("amplitude", "filled", "wedge", "sleep", "intent", "action"):
                assert key in event
            assert len(event["amplitude"]) == 8


def test_snapshot_carries_the_payloads_the_page_needs():
    snap = build(channels=8, steps=1)
    assert snap["meta"]["encoder"] == "hash-stand-in"
    assert len(snap["routes"]) == 10
    first = next(iter(snap["routes"].values()))
    assert first["selected"] and "tool" in first["selected"][0]
    assert snap["bench"]["compression"][0]["ratio"] > 1
    assert snap["seal"]["sealed_bytes"] > snap["seal"]["payload_bytes"]
    json.dumps(snap)


def test_query_keys_match_on_both_sides():
    assert normalise("What sleep stage is this?") == "what sleep stage is this"
    assert normalise("  3D   cockpit ") == "3d cockpit"
