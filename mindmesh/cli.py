"""Command line: bench, route, seal, ledger, compress, selftest, snapshot, demo.

    python -m mindmesh bench      # every number measured in this run
    python -m mindmesh selftest   # six fast checks, no pytest
    python -m mindmesh demo       # the 3D cockpit on 127.0.0.1:8080

The work lives in ``mindmesh.bench`` and ``mindmesh.commands``; this file only
parses arguments and calls it.
"""

from __future__ import annotations

import argparse
import sys

from . import commands
from .bench import cmd_bench, cmd_selftest


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mindmesh", description="on-device BCI stack")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("bench", help="measure geometry, compression, decoders and routing")
    b.add_argument("--json", action="store_true")
    b.add_argument("--seeds", type=int, default=3, help="how many seeds each table sweeps (default 3)")
    b.set_defaults(func=cmd_bench)

    r = sub.add_parser("route", help="route one request to the BCI tool catalogue")
    r.add_argument("query")
    r.add_argument("--top-k", type=int, default=3)
    r.add_argument("--catalogue", help="route over another catalogue JSON file")
    r.set_defaults(func=commands.route)

    s = sub.add_parser("seal", help="seal a file with a consent record")
    s.add_argument("path")
    s.add_argument("--subject", default="subject-1")
    s.add_argument("--purpose", default="research")
    s.add_argument("--passphrase", required=True)
    s.add_argument("--out")
    s.add_argument("--check", action="store_true")
    s.set_defaults(func=commands.seal_file)

    lg = sub.add_parser("ledger", help="append to, or verify, the hash-chained consent log")
    lg.add_argument("path", help="the JSON Lines log, created if absent")
    lg.add_argument("--append", action="store_true", help="write one entry instead of verifying")
    lg.add_argument("--action", default="open", choices=("seal", "open", "refuse", "revoke", "export"))
    lg.add_argument("--subject", default="subject-1")
    lg.add_argument("--purpose", default="research")
    lg.add_argument("--digest", default="", help="the consent digest the event concerns")
    lg.add_argument("--payload-sha256", default="", dest="payload_sha256")
    lg.add_argument("--note", default="")
    lg.set_defaults(func=commands.ledger)

    c = sub.add_parser("compress", help="compress an .npz state dict")
    c.add_argument("path")
    c.add_argument("--mode", default="ternary", choices=("ternary", "sparse", "lossless"))
    c.add_argument("--density", type=float, default=0.5)
    c.add_argument("--out", default="model.mmz")
    c.set_defaults(func=commands.compress_file)

    st = sub.add_parser("selftest", help="run the fast checks, no pytest needed")
    st.set_defaults(func=cmd_selftest)

    sn = sub.add_parser("snapshot", help="bake the recorded cockpit run for a static host")
    sn.add_argument("--out", default="snapshot.json")
    sn.add_argument("--channels", type=int, default=16)
    sn.add_argument("--steps", type=int, default=16)
    sn.set_defaults(func=commands.snapshot)

    d = sub.add_parser("demo", help="serve the 3D cockpit")
    d.add_argument("--host", default="127.0.0.1")
    d.add_argument("--port", type=int, default=8080)
    d.add_argument("--channels", type=int, default=16)
    d.add_argument("--device", default="eeg")
    d.set_defaults(func=commands.demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
