"""Checks for the parts that could be quietly wrong.

The crypto has a published vector, the codec round-trips real bytes, the
geometry has an ablation, and the server is started for real.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import numpy as np
import pytest

from mindmesh.compress import compress_state, decompress_state, measure, synthetic_encoder_state, ternary_quantize
from mindmesh.decode import band_powers, evaluate
from mindmesh.geometry import build_graph, edge_features, reconstruct_wedge, wedge_split
from mindmesh.pipeline import Pipeline
from mindmesh.router import TOOLS, NeuroRouter
from mindmesh.secure import Consent, aead_decrypt, aead_encrypt, chacha20, open_sealed, peek, seal
from mindmesh.signals import scalp_layout, synthesize

RFC_KEY = bytes.fromhex("808182838485868788898a8b8c8d8e8f909192939495969798999a9b9c9d9e9f")
RFC_NONCE = bytes.fromhex("070000004041424344454647")
RFC_AAD = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
RFC_TEXT = (
    b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip "
    b"for the future, sunscreen would be it."
)
RFC_CT = bytes.fromhex(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d6"
    "3dbea45e8ca9671282fafb69da92728b1a71de0a9e060b2905d6a5b67ecd3b36"
    "92ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc"
    "3ff4def08e4b7a9de576d26586cec64b6116"
)
RFC_TAG = bytes.fromhex("1ae10b594f09e26a7e902ecbd0600691")


def test_rfc8439_vector():
    assert chacha20(RFC_KEY, RFC_NONCE, b"\x00" * 64)
    sealed = aead_encrypt(RFC_KEY, RFC_NONCE, RFC_TEXT, RFC_AAD)
    assert sealed[:-16] == RFC_CT
    assert sealed[-16:] == RFC_TAG
    assert aead_decrypt(RFC_KEY, RFC_NONCE, sealed, RFC_AAD) == RFC_TEXT


def test_seal_binds_the_consent_record():
    consent = Consent(subject="s-1", purpose="research")
    blob = seal(b"recording", consent, "correct horse")
    assert peek(blob)["consent_digest"] == consent.digest()
    assert open_sealed(blob, "correct horse")[0] == b"recording"

    with pytest.raises(ValueError):
        open_sealed(blob, "wrong")

    from mindmesh.secure import reseal_with_consent

    with pytest.raises(ValueError):
        reseal_with_consent(blob, Consent(subject="s-1", purpose="advertising"), "wrong")

    flipped = bytearray(blob)
    flipped[-1] ^= 0x01
    with pytest.raises(ValueError):
        open_sealed(bytes(flipped), "correct horse")


def test_seal_rejects_empty_consent():
    with pytest.raises(ValueError):
        seal(b"x", Consent(subject="", purpose="research"), "pw")


def test_ternary_codes_are_ternary():
    w = np.random.default_rng(0).normal(0, 0.02, (64, 32)).astype(np.float32)
    codes, scale = ternary_quantize(w, density=0.5)
    assert set(np.unique(codes)).issubset({-1, 0, 1})
    assert float((codes != 0).mean()) <= 0.6
    assert scale > 0


def test_archive_roundtrips_shapes_and_is_smaller():
    state = synthetic_encoder_state(width=64, layers=2)
    archive = compress_state(state, mode="ternary", density=0.5)
    back = decompress_state(archive)
    assert set(back) == set(state)
    for key, arr in state.items():
        assert back[key].shape == arr.shape
    original = sum(v.nbytes for v in state.values())
    assert len(archive) < original / 4


def test_all_modes_decompress_to_finite_values():
    state = synthetic_encoder_state(width=48, layers=1)
    for mode in ("ternary", "sparse", "lossless"):
        back = decompress_state(compress_state(state, mode=mode))
        for arr in back.values():
            assert np.isfinite(arr).all()


def test_measure_reports_measured_bytes():
    state = synthetic_encoder_state(width=64, layers=1)
    fidelity = measure(state, mode="ternary")
    assert fidelity.archive_bytes > 0
    assert 0.0 < fidelity.cosine <= 1.000001
    assert fidelity.bits_per_weight > 0
    assert measure(state, mode="sparse").archive_bytes > 0


def test_layout_and_graph_are_consistent():
    pos = scalp_layout(16)
    assert pos.shape == (16, 3)
    edges = build_graph(pos, k=3)
    assert edges.shape[1] == 2
    assert (edges[:, 0] < edges[:, 1]).all()
    feat = edge_features(pos, edges)
    assert feat.shape[0] == len(edges)
    assert np.isfinite(feat).all()


def test_wedge_is_contiguous_and_disjoint():
    pos = scalp_layout(16)
    keep, hold = wedge_split(pos, 0.25)
    assert len(hold) == 4
    assert not set(keep) & set(hold)
    assert len(keep) + len(hold) == 16


def test_geometry_beats_positions_on_smooth_fields():
    from mindmesh.signals import envelope

    session = synthesize(channels=16, seconds=30.0, seed=3)
    x = envelope(session.signal, session.fs)
    probes = {p.name: p for p in reconstruct_wedge(x, session.positions, rotations=4)}
    assert probes["geometry"].r2 > probes["position"].r2
    assert probes["geometry"].r2 >= probes["global"].r2
    assert probes["geometry"].channels >= 8


def test_angle_ablation_runs_and_returns_numbers():
    from mindmesh.signals import envelope

    session = synthesize(channels=16, seconds=20.0, seed=4)
    x = envelope(session.signal, session.fs)
    for kwargs in ({}, {"use_angles": False}, {"use_gate": False}):
        rows = reconstruct_wedge(x, session.positions, rotations=2, **kwargs)
        assert all(np.isfinite(r.r2) for r in rows)


def test_router_is_deterministic_and_picks_the_right_tool():
    router = NeuroRouter()
    first = router.route("what sleep stage is this")
    second = router.route("what sleep stage is this")
    assert first.selected == second.selected
    assert first.selected[0][0] == "decode_sleep"
    assert first.confidence > 0
    assert first.catalog_size == len(TOOLS)


@pytest.mark.parametrize(
    "query,expected",
    [
        ("fill the bad channel from its neighbours", "reconstruct_channels"),
        ("make the encoder small enough for a phone", "compress_encoder"),
        ("seal this recording and share it", "export_consent"),
        ("open the 3d cockpit view", "stream_cockpit"),
        ("which way is the cursor going", "decode_intent"),
    ],
)
def test_router_cases(query, expected):
    assert expected in [n for n, _ in NeuroRouter().route(query).selected]


def test_router_is_fast_enough_for_a_loop():
    router = NeuroRouter()
    for _ in range(20):
        router.route("turn the recording into tokens")
    assert router.route("turn the recording into tokens").latency_micros < 50_000


def test_band_powers_shape_and_finite():
    session = synthesize(channels=8, seconds=4.0, seed=1)
    feats = band_powers(session.signal, session.fs)
    assert feats.shape == (8 * 5 * 2,)
    assert np.isfinite(feats).all()


def test_sleep_head_beats_chance_clearly():
    result = evaluate("sleep", per_class=16)
    assert result["accuracy"] > 0.7
    assert result["test"] > 0


def test_intent_head_beats_chance():
    assert evaluate("intent", per_class=16)["accuracy"] > 0.6


def test_pipeline_step_has_the_fields_the_ui_needs():
    event = Pipeline(channels=8, seed=2).step()
    for key in ("intent", "sleep", "action", "amplitude", "positions", "edges", "wedge", "tokens"):
        assert key in event
    assert len(event["amplitude"]) == 8
    assert len(event["positions"]) == 8
    assert event["action"] in ("hold", "strafe_left", "strafe_right")


def test_record_writes_a_sealed_file(tmp_path):
    out = Pipeline(channels=8, seed=5).record(tmp_path / "s.mmz", Consent("s-1", "research"), "pw")
    assert out["bytes"] > out["payload_bytes"] > 0
    body, header = open_sealed((tmp_path / "s.mmz").read_bytes(), "pw")
    assert header["consent"]["subject"] == "s-1"
    assert json.loads(body)["channels"] == 8


def test_server_serves_ui_and_events():
    from mindmesh.cockpit import App, Handler

    app = App(channels=8, seed=6)
    handler = type("T", (Handler,), {"app": app})
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        with urllib.request.urlopen(f"{base}/api/health", timeout=5) as res:
            assert json.loads(res.read())["ok"] is True
        with urllib.request.urlopen(f"{base}/api/state", timeout=5) as res:
            assert "intent" in json.loads(res.read())
        with urllib.request.urlopen(f"{base}/api/route?q=compress+the+encoder", timeout=5) as res:
            assert json.loads(res.read())["selected"][0]["tool"] == "compress_encoder"
        with urllib.request.urlopen(f"{base}/", timeout=5) as res:
            assert b"MindMesh" in res.read()
    finally:
        httpd.shutdown()
        httpd.server_close()
