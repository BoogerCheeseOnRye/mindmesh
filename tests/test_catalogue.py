"""The tool surface is data, so it has to be checked like data."""

from __future__ import annotations

import json

import pytest

from mindmesh.router import (
    CATALOGUE,
    DEMO_QUERIES,
    TOOLS,
    NeuroRouter,
    load_catalogue,
)


def test_shipped_catalogue_loads_and_names_match_the_module():
    assert CATALOGUE.tools == TOOLS
    assert CATALOGUE.demo_queries == DEMO_QUERIES
    assert len(TOOLS) == 10
    assert len({t.name for t in TOOLS}) == 10
    assert all(t.description for t in TOOLS)


def test_shipped_demo_queries_score_full_recall():
    router = NeuroRouter()
    for query, expected in DEMO_QUERIES:
        names = [n for n, _ in router.route(query).selected]
        assert expected in names, query


def test_a_custom_catalogue_routes_over_its_own_tools(tmp_path):
    path = tmp_path / "mine.json"
    path.write_text(
        json.dumps(
            {
                "name": "test-surface",
                "version": 1,
                "tools": [
                    {
                        "name": "check_impedance",
                        "description": "Measure electrode impedance before a session.",
                        "triggers": ["impedance", "electrode", "contact"],
                        "boost": "\\bimpedance\\b",
                    },
                    {
                        "name": "play_tone",
                        "description": "Play a short calibration tone in the headphones.",
                        "triggers": ["tone", "sound", "audio"],
                    },
                ],
                "demo_queries": [{"query": "check the electrode impedance", "expects": "check_impedance"}],
            }
        ),
        encoding="utf-8",
    )
    cat = load_catalogue(path)
    assert cat.name == "test-surface"
    assert cat.names() == ["check_impedance", "play_tone"]
    assert cat.by_name("play_tone").runs_on == "cpu"
    result = NeuroRouter.from_catalogue(path).route("check the electrode impedance")
    assert result.selected[0][0] == "check_impedance"
    assert result.catalog_size == 2


@pytest.mark.parametrize(
    "payload,message",
    [
        ({"tools": []}, "at least one tool"),
        ({"tools": [{"name": "a", "description": "x"}, {"name": "a", "description": "y"}]}, "twice"),
        ({"tools": [{"name": "a"}]}, "description"),
        (
            {"tools": [{"name": "a", "description": "x", "boost": "([unclosed"}]},
            "does not compile",
        ),
        (
            {
                "tools": [{"name": "a", "description": "x"}],
                "demo_queries": [{"query": "hi", "expects": "missing"}],
            },
            "not in the catalogue",
        ),
    ],
)
def test_bad_catalogues_are_refused(tmp_path, payload, message):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        load_catalogue(path)
    assert message in str(exc.value)
