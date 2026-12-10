"""The ledger is the only thing that says who opened what. Test the chain."""

from __future__ import annotations

import json

import pytest

from mindmesh.ledger import GENESIS, Ledger, entry_hash
from mindmesh.secure import Consent


def make(tmp_path, count: int = 3) -> Ledger:
    ledger = Ledger(tmp_path / "consent.log")
    for i in range(count):
        ledger.append(
            "open",
            subject=f"s-{i}",
            purpose="research",
            consent_digest=f"digest{i:02d}",
            payload_sha256="ab" * 32,
            at="2026-12-10T00:00:00Z",
        )
    return ledger


def test_chain_links_and_verifies(tmp_path):
    ledger = make(tmp_path)
    report = ledger.verify()
    assert report["ok"], report["problems"]
    assert report["entries"] == 3
    rows = ledger.entries()
    assert rows[0]["prev"] == GENESIS
    assert rows[0]["seq"] == 0
    assert rows[1]["prev"] == rows[0]["hash"]
    assert report["head"] == rows[-1]["hash"]


def test_one_changed_byte_breaks_the_chain_from_that_line(tmp_path):
    ledger = make(tmp_path)
    lines = ledger.path.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[1])
    row["purpose"] = "advertising"
    lines[1] = json.dumps(row, sort_keys=True, separators=(",", ":"))
    ledger.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = ledger.verify()
    assert not report["ok"]
    assert any("entry 1" in p for p in report["problems"])


def test_a_removed_line_is_caught(tmp_path):
    ledger = make(tmp_path, 4)
    lines = ledger.path.read_text(encoding="utf-8").splitlines()
    ledger.path.write_text("\n".join([lines[0], lines[2], lines[3]]) + "\n", encoding="utf-8")
    report = ledger.verify()
    assert not report["ok"]
    assert any("seq" in p for p in report["problems"])


def test_empty_and_missing_ledgers_verify_cleanly(tmp_path):
    ledger = Ledger(tmp_path / "none.log")
    report = ledger.verify()
    assert report == {"ok": True, "entries": 0, "head": GENESIS, "problems": []}
    assert ledger.head() == GENESIS


def test_bad_actions_and_missing_fields_are_refused(tmp_path):
    ledger = Ledger(tmp_path / "l.log")
    with pytest.raises(ValueError):
        ledger.append("delete_everything", subject="s", purpose="research", consent_digest="x")
    with pytest.raises(ValueError):
        ledger.append("open", subject=" ", purpose="research", consent_digest="x")


def test_seal_is_logged_without_the_payload(tmp_path):
    ledger = Ledger(tmp_path / "consent.log")
    consent = Consent(subject="s-1", purpose="research")
    out = ledger.log_seal(consent, b"patient recording bytes", "pw")
    assert out["archive"][:7] == b"MMSEAL1"
    entry = out["entry"]
    assert entry["action"] == "seal"
    assert entry["consent_digest"] == consent.digest()
    assert entry["payload_sha256"] and "patient recording bytes" not in ledger.path.read_text()
    assert entry["hash"] == entry_hash({k: entry[k] for k in entry if k != "hash"})
    assert ledger.verify()["ok"]
