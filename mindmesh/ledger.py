"""Append-only consent ledger, hash-chained.

Roadmap item 5 asks for one entry per open, in a log nobody can quietly edit.
Each line is one JSON object. Each entry carries the hash of the entry before it,
and its own hash covers that link, so changing a byte anywhere breaks the chain
from that line to the end.

Standard library only. The log is plain text, so `git diff`, `sha256sum` and a
spreadsheet can all read it. It records that an event happened, not the data.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

GENESIS = "0" * 64
ACTIONS = ("seal", "open", "refuse", "revoke", "export")
FIELDS = (
    "seq",
    "prev",
    "at",
    "action",
    "subject",
    "purpose",
    "consent_digest",
    "payload_sha256",
    "note",
)


def _canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def entry_hash(body: dict) -> str:
    """SHA-256 over the entry without its own hash, prefixed by the previous hash."""
    return hashlib.sha256(body["prev"].encode() + _canonical(body)).hexdigest()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Ledger:
    """One file, one JSON object per line, one chain."""

    def __init__(self, path: str | os.PathLike) -> None:
        self.path = Path(path)

    # -- writing ----------------------------------------------------------

    def append(
        self,
        action: str,
        *,
        subject: str,
        purpose: str,
        consent_digest: str,
        payload_sha256: str = "",
        note: str = "",
        at: str | None = None,
    ) -> dict:
        if action not in ACTIONS:
            raise ValueError(f"unknown action {action!r}; use one of {', '.join(ACTIONS)}")
        if not subject.strip() or not purpose.strip():
            raise ValueError("a ledger entry needs a subject and a purpose")
        last = self.last()
        body = {
            "seq": 0 if last is None else last["seq"] + 1,
            "prev": GENESIS if last is None else last["hash"],
            "at": at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "action": action,
            "subject": subject,
            "purpose": purpose,
            "consent_digest": consent_digest,
            "payload_sha256": payload_sha256,
            "note": note,
        }
        entry = dict(body, hash=entry_hash(body))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
        return entry

    def log_seal(self, consent, payload: bytes, passphrase: str, **kwargs) -> dict:
        """Seal a payload and log it in one call. The data never enters the log."""
        from .secure import seal

        archive = seal(payload, consent, passphrase)
        entry = self.append(
            "seal",
            subject=consent.subject,
            purpose=consent.purpose,
            consent_digest=consent.digest(),
            payload_sha256=_digest(payload),
            **kwargs,
        )
        return {"archive": archive, "entry": entry}

    # -- reading ----------------------------------------------------------

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for number, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {number} is not JSON: {exc}") from None
        return out

    def last(self) -> dict | None:
        rows = self.entries()
        return rows[-1] if rows else None

    def head(self) -> str:
        row = self.last()
        return row["hash"] if row else GENESIS

    def verify(self) -> dict:
        """Recompute the chain. Returns a report; never raises on a bad chain."""
        report = {"ok": True, "entries": 0, "head": GENESIS, "problems": []}
        try:
            rows = self.entries()
        except ValueError as exc:
            report["ok"] = False
            report["problems"].append(str(exc))
            return report

        prev = GENESIS
        for i, row in enumerate(rows):
            missing = [f for f in FIELDS if f not in row] + ([] if "hash" in row else ["hash"])
            if missing:
                report["problems"].append(f"entry {i}: missing {', '.join(missing)}")
                report["ok"] = False
                continue
            body = {f: row[f] for f in FIELDS}
            if row["seq"] != i:
                report["problems"].append(f"entry {i}: seq is {row['seq']}, expected {i}")
                report["ok"] = False
            if row["prev"] != prev:
                report["problems"].append(f"entry {i}: prev does not match the entry before it")
                report["ok"] = False
            if entry_hash(body) != row["hash"]:
                report["problems"].append(f"entry {i}: hash does not match its content")
                report["ok"] = False
            if row["action"] not in ACTIONS:
                report["problems"].append(f"entry {i}: unknown action {row['action']!r}")
                report["ok"] = False
            prev = row["hash"]
        report["entries"] = len(rows)
        report["head"] = prev
        report["ok"] = report["ok"] and not report["problems"]
        return report
