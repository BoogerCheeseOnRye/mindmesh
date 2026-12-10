"""Single-shot commands: route, seal, ledger, compress, snapshot, demo."""

from __future__ import annotations

import argparse
import json

import numpy as np


def route(args: argparse.Namespace) -> int:
    from .router import NeuroRouter

    path = getattr(args, "catalogue", None)
    router = NeuroRouter.from_catalogue(path, top_k=args.top_k) if path else NeuroRouter(top_k=args.top_k)
    print(json.dumps(router.route(args.query).as_dict(), indent=2))
    return 0


def ledger(args: argparse.Namespace) -> int:
    from .ledger import Ledger

    log = Ledger(args.path)
    if args.append:
        entry = log.append(
            args.action,
            subject=args.subject,
            purpose=args.purpose,
            consent_digest=args.digest,
            payload_sha256=args.payload_sha256,
            note=args.note,
        )
        print(json.dumps(entry, indent=2))
        return 0
    report = log.verify()
    print(json.dumps({**report, "path": args.path}, indent=2))
    return 0 if report["ok"] else 1


def seal_file(args: argparse.Namespace) -> int:
    from .secure import Consent, open_sealed, peek, seal

    with open(args.path, "rb") as fh:
        data = fh.read()
    consent = Consent(subject=args.subject, purpose=args.purpose)
    blob = seal(data, consent, args.passphrase)
    out = args.out or (args.path + ".sealed")
    with open(out, "wb") as fh:
        fh.write(blob)
    header = peek(blob)
    print(
        json.dumps(
            {
                "in": args.path,
                "out": out,
                "bytes": len(data),
                "sealed_bytes": len(blob),
                "consent_digest": header["consent_digest"],
                "alg": header["alg"],
                "kdf": header["kdf"]["name"],
            },
            indent=2,
        )
    )
    if args.check:
        plain, _ = open_sealed(blob, args.passphrase)
        assert plain == data
        print("reopened: byte-identical")
    return 0


def compress_file(args: argparse.Namespace) -> int:
    from .compress import compress_state, measure

    with np.load(args.path) as npz:
        state = {k: np.asarray(npz[k]) for k in npz.files}
    archive = compress_state(state, mode=args.mode, density=args.density)
    with open(args.out, "wb") as fh:
        fh.write(archive)
    fidelity = measure(state, mode=args.mode, density=args.density)
    print(json.dumps({**fidelity.as_dict(), "out": args.out, "tensors": len(state)}, indent=2))
    return 0


def snapshot(args: argparse.Namespace) -> int:
    from .snapshot import write

    path = write(args.out, channels=args.channels, steps=args.steps)
    print(json.dumps({"out": str(path), "bytes": path.stat().st_size}, indent=2))
    return 0


def demo(args: argparse.Namespace) -> int:
    from .cockpit import serve

    serve(host=args.host, port=args.port, channels=args.channels, device=args.device)
    return 0
