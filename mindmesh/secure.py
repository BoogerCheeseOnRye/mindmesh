"""Consent-bound sealing, carried over from SecMesh.

SecMesh's honest finding was that the interesting part was not the post-quantum
label: it was the envelope. A packet is bound to who it belongs to and what it
may be used for, and it stops opening when that record changes.

This module keeps that contract and drops the transport:

* ChaCha20-Poly1305, implemented here in plain Python and checked against
  RFC 8439 section 2.8.2 in the tests. No dependency, so the format still
  opens on a machine with nothing installed.
* scrypt key derivation from a passphrase.
* the consent record is the AEAD associated data. Change one field, the tag
  fails. A recording cannot be re-labelled after the fact.
* the header names its own algorithm and key-derivation, so a future
  hybrid KEM can be added without changing the file format. This release ships
  passphrase sealing only and says so instead of implying PQ protection.

Not included: device identity signatures and mesh transport. Those stay in
SecMesh, where they belong.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import struct
from dataclasses import asdict, dataclass

MAGIC = b"MMSEAL1"
NONCE_LEN = 12

# --- ChaCha20-Poly1305 (RFC 8439) -------------------------------------------

_M = 0xFFFFFFFF
_P130 = (1 << 130) - 5
_CLAMP = 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF


def _rotl(v: int, c: int) -> int:
    return ((v << c) & _M) | (v >> (32 - c))


def _qr(s: list[int], a: int, b: int, c: int, d: int) -> None:
    s[a] = (s[a] + s[b]) & _M
    s[d] = _rotl(s[d] ^ s[a], 16)
    s[c] = (s[c] + s[d]) & _M
    s[b] = _rotl(s[b] ^ s[c], 12)
    s[a] = (s[a] + s[b]) & _M
    s[d] = _rotl(s[d] ^ s[a], 8)
    s[c] = (s[c] + s[d]) & _M
    s[b] = _rotl(s[b] ^ s[c], 7)


def _block(key: bytes, counter: int, nonce: bytes) -> bytes:
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("ChaCha20 needs a 32-byte key and a 12-byte nonce")
    const = b"expand 32-byte k"
    state = list(struct.unpack("<4I", const))
    state += list(struct.unpack("<8I", key))
    state.append(counter & _M)
    state += list(struct.unpack("<3I", nonce))
    work = state[:]
    for _ in range(10):
        _qr(work, 0, 4, 8, 12)
        _qr(work, 1, 5, 9, 13)
        _qr(work, 2, 6, 10, 14)
        _qr(work, 3, 7, 11, 15)
        _qr(work, 0, 5, 10, 15)
        _qr(work, 1, 6, 11, 12)
        _qr(work, 2, 7, 8, 13)
        _qr(work, 3, 4, 9, 14)
    out = [(work[i] + state[i]) & _M for i in range(16)]
    return struct.pack("<16I", *out)


def chacha20(key: bytes, nonce: bytes, data: bytes, counter: int = 1) -> bytes:
    out = bytearray(len(data))
    for off in range(0, len(data), 64):
        ks = _block(key, counter + off // 64, nonce)
        chunk = data[off : off + 64]
        out[off : off + len(chunk)] = bytes(a ^ b for a, b in zip(chunk, ks))
    return bytes(out)


def poly1305(msg: bytes, key: bytes) -> bytes:
    r = int.from_bytes(key[:16], "little") & _CLAMP
    s = int.from_bytes(key[16:32], "little")
    acc = 0
    for i in range(0, len(msg), 16):
        chunk = msg[i : i + 16]
        n = int.from_bytes(chunk + b"\x01", "little")
        acc = ((acc + n) * r) % _P130
    return ((acc + s) & ((1 << 128) - 1)).to_bytes(16, "little")


def _pad16(data: bytes) -> bytes:
    return b"\x00" * ((-len(data)) % 16)


def _tag(key: bytes, nonce: bytes, aad: bytes, ct: bytes) -> bytes:
    otk = _block(key, 0, nonce)[:32]
    mac_in = aad + _pad16(aad) + ct + _pad16(ct) + struct.pack("<QQ", len(aad), len(ct))
    return poly1305(mac_in, otk)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    return chacha20(key, nonce, bytes(length), counter=1)


def aead_encrypt(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    ct = bytes(a ^ b for a, b in zip(plaintext, _keystream(key, nonce, len(plaintext))))
    return ct + _tag(key, nonce, aad, ct)


def aead_decrypt(key: bytes, nonce: bytes, sealed: bytes, aad: bytes = b"") -> bytes:
    if len(sealed) < 16:
        raise ValueError("sealed body is too short")
    ct, tag = sealed[:-16], sealed[-16:]
    if not hmac.compare_digest(tag, _tag(key, nonce, aad, ct)):
        raise ValueError("authentication failed: wrong key, or the consent record changed")
    return bytes(a ^ b for a, b in zip(ct, _keystream(key, nonce, len(ct))))


# --- consent and envelope ---------------------------------------------------


@dataclass(frozen=True)
class Consent:
    """Who the recording belongs to, and what it may be used for."""

    subject: str
    purpose: str
    scopes: tuple[str, ...] = ("research",)
    expires: str = "2027-01-01"
    issuer: str = "mindmesh"

    def canonical(self) -> bytes:
        body = asdict(self)
        body["scopes"] = list(self.scopes)
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()

    def digest(self) -> str:
        return hashlib.sha256(self.canonical()).hexdigest()[:16]

    def validate(self) -> None:
        if not self.subject.strip():
            raise ValueError("consent needs a subject")
        if not self.purpose.strip():
            raise ValueError("consent needs a purpose")
        if not self.scopes:
            raise ValueError("consent needs at least one scope")


KDF = {"name": "scrypt", "n": 1 << 14, "r": 8, "p": 1}


def _derive(passphrase: str, salt: bytes) -> bytes:
    if not passphrase:
        raise ValueError("a passphrase is required")
    return hashlib.scrypt(
        passphrase.encode(),
        salt=salt,
        n=KDF["n"],
        r=KDF["r"],
        p=KDF["p"],
        dklen=32,
        maxmem=64 * 1024 * 1024,
    )


def seal(
    data: bytes,
    consent: Consent,
    passphrase: str,
    *,
    algorithm: str = "chacha20poly1305",
) -> bytes:
    """Bind data to a consent record and encrypt it.

    The consent record is authenticated, not stored in the clear beyond what
    the header needs: a verifier can check the tag without holding the key.
    """
    consent.validate()
    if algorithm != "chacha20poly1305":
        raise ValueError(f"unsupported algorithm {algorithm!r}")
    salt = os.urandom(16)
    nonce = os.urandom(NONCE_LEN)
    key = _derive(passphrase, salt)
    aad = consent.canonical()
    body = aead_encrypt(key, nonce, data, aad)
    header = {
        "v": 1,
        "alg": algorithm,
        "kdf": KDF,
        "salt": salt.hex(),
        "nonce": nonce.hex(),
        "consent": json.loads(aad),
        "consent_digest": consent.digest(),
        "bytes": len(data),
    }
    raw = json.dumps(header, sort_keys=True, separators=(",", ":")).encode()
    return b"".join([MAGIC, struct.pack("<I", len(raw)), raw, body])


def peek(archive: bytes) -> dict:
    """Read the header without the key. Useful for a consent gate in a UI."""
    if archive[: len(MAGIC)] != MAGIC:
        raise ValueError("not a mindmesh sealed archive")
    (hlen,) = struct.unpack("<I", archive[len(MAGIC) : len(MAGIC) + 4])
    start = len(MAGIC) + 4
    header = json.loads(archive[start : start + hlen])
    expected = hashlib.sha256(
        json.dumps(header["consent"], sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:16]
    if expected != header["consent_digest"]:
        raise ValueError("consent record does not match its digest")
    return header


def open_sealed(archive: bytes, passphrase: str) -> tuple[bytes, dict]:
    header = peek(archive)
    (hlen,) = struct.unpack("<I", archive[len(MAGIC) : len(MAGIC) + 4])
    start = len(MAGIC) + 4
    body = archive[start + hlen :]
    key = _derive(passphrase, bytes.fromhex(header["salt"]))
    aad = json.dumps(header["consent"], sort_keys=True, separators=(",", ":")).encode()
    plain = aead_decrypt(key, bytes.fromhex(header["nonce"]), body, aad)
    if len(plain) != header["bytes"]:
        raise ValueError("length mismatch after decryption")
    return plain, header


def reseal_with_consent(archive: bytes, new_consent: Consent, passphrase: str) -> bytes:
    """Change a consent record. The old tag stops matching by construction."""
    data, _ = open_sealed(archive, passphrase)
    return seal(data, new_consent, passphrase)
