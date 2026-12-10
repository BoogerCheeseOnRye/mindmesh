"""Measurements and the fast self test.

Every table is computed in the run that prints it. Nothing is cached from a
different machine, and each block carries a note that says what the data is.
"""

from __future__ import annotations

import argparse
import json

import numpy as np


def geometry_table(channels: int = 16, seed: int = 0) -> dict:
    from .geometry import reconstruct_wedge
    from .signals import envelope, synthesize

    session = synthesize(channels=channels, seconds=30.0, seed=seed)
    x = envelope(session.signal, session.fs)
    rows = {}
    scored = 0
    for name, kwargs in (
        ("full", {}),
        ("no_angles", {"use_angles": False}),
        ("no_gate", {"use_gate": False}),
    ):
        probes = reconstruct_wedge(x, session.positions, rotations=4, **kwargs)
        rows[name] = {p.name: round(p.r2, 4) for p in probes}
        scored = probes[0].channels
    return {
        "device": session.device,
        "channels": channels,
        "fit": "envelope, 0.2 s windows",
        "metric": "squared correlation with the real trace",
        "scored": scored,
        "r2": rows,
        "note": "synthetic regional sources, 4 wedge positions, one seed",
    }


def compression_table() -> dict:
    from .compress import measure, synthetic_encoder_state

    state = synthetic_encoder_state()
    rows = {}
    for mode in ("ternary", "sparse", "lossless"):
        f = measure(state, mode=mode)
        rows[mode] = {
            "bits_per_weight": round(f.bits_per_weight, 3),
            "ratio": round(f.ratio, 2),
            "cosine": round(f.cosine, 4),
            "params": f.params,
        }
    return {"rows": rows, "note": "encoder-shaped random weights, not Meta's checkpoint"}


def router_table() -> dict:
    from .router import DEMO_QUERIES, TOOLS, NeuroRouter

    cases = list(DEMO_QUERIES)
    router = NeuroRouter()
    hits = 0
    lat = []
    misses = []
    for query, expected in cases:
        result = router.route(query)
        names = [n for n, _ in result.selected]
        hits += int(expected in names)
        if expected not in names:
            misses.append({"query": query, "expected": expected, "got": names})
        lat.append(result.latency_micros)
    return {
        "catalog": len(TOOLS),
        "recall_at_3": round(hits / len(cases), 3),
        "latency_p50_us": round(float(np.median(lat)), 1),
        "latency_max_us": round(float(np.max(lat)), 1),
        "misses": misses,
        "note": "ten authored queries; recall on your own traffic will differ",
    }


def payload() -> dict:
    from .decode import evaluate

    return {
        "geometry": geometry_table(),
        "compression": compression_table(),
        "decoders": [evaluate("sleep"), evaluate("intent")],
        "router": router_table(),
    }


def cmd_bench(args: argparse.Namespace) -> int:
    data = payload()
    if args.json:
        print(json.dumps(data, indent=2))
        return 0

    g = data["geometry"]["r2"]["full"]
    print("\nchannel geometry, held-out 4-channel sector")
    print(f"  position  R2 {g['position']:+.3f}")
    print(f"  global    R2 {g['global']:+.3f}")
    print(f"  geometry  R2 {g['geometry']:+.3f}")
    print(
        "  ablation  "
        + "  ".join(f"{k} {v['geometry']:+.3f}" for k, v in data["geometry"]["r2"].items())
    )

    params = data["compression"]["rows"]["ternary"]["params"]
    print(f"\nweight compression, {params:,}-parameter encoder-shaped state")
    for mode, row in data["compression"]["rows"].items():
        print(
            f"  {mode:<9} {row['ratio']:>6.2f}x  {row['bits_per_weight']:>5.2f} bits/w  cos {row['cosine']:.4f}"
        )

    print("\ndecoders, generated sessions split by seed")
    for d in data["decoders"]:
        print(f"  {d['kind']:<7} acc {d['accuracy']:.3f}  chance {d['chance']:.3f}")

    r = data["router"]
    print(
        f"\nrouter    recall@3 {r['recall_at_3']:.2f}  p50 {r['latency_p50_us']} us  "
        f"max {r['latency_max_us']} us  over {r['catalog']} tools"
    )
    for m in r["misses"]:
        print(f"  miss: {m['query']!r} -> {m['got']}")
    print("\n" + data["compression"]["note"] + "; " + data["geometry"]["note"])
    print()
    return 0


def cmd_selftest(args: argparse.Namespace) -> int:
    """Fast checks that need no pytest. Exit 0 means every line passed."""
    from .compress import compress_state, decompress_state, synthetic_encoder_state
    from .decode import evaluate
    from .geometry import reconstruct_wedge
    from .router import NeuroRouter
    from .secure import Consent, open_sealed, seal
    from .signals import envelope, synthesize

    checks: list[tuple[str, bool, str]] = []

    blob = seal(b"brain", Consent("s1", "research"), "pw")
    checks.append(("seal roundtrip", open_sealed(blob, "pw")[0] == b"brain", ""))
    tampered = bytearray(blob)
    tampered[-1] ^= 0x01
    try:
        open_sealed(bytes(tampered), "pw")
        checks.append(("tamper rejected", False, "tag accepted"))
    except ValueError:
        checks.append(("tamper rejected", True, ""))

    state = synthetic_encoder_state(width=32, layers=2)
    arch = compress_state(state, mode="ternary")
    back = decompress_state(arch)
    same = all(back[k].shape == state[k].shape for k in state)
    checks.append(("compress roundtrip", same, f"{len(arch)} bytes"))

    session = synthesize(channels=16, seconds=30.0, seed=1)
    probes = reconstruct_wedge(envelope(session.signal, session.fs), session.positions, rotations=2)
    r2 = {p.name: round(p.r2, 3) for p in probes}
    checks.append(("geometry beats global", r2["geometry"] >= r2["global"], f"{r2}"))

    route = NeuroRouter().route("what sleep stage is this")
    checks.append(("router picks sleep", route.selected[0][0] == "decode_sleep", route.selected[0][0]))

    acc = evaluate("intent", per_class=12)["accuracy"]
    checks.append(("intent head above chance", acc > 1 / 3, f"{acc:.2f}"))

    failed = 0
    for name, ok, detail in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
        failed += int(not ok)
    print(f"\n{len(checks) - failed}/{len(checks)} passed")
    return 0 if failed == 0 else 1
