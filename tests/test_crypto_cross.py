"""Cross-check the hand-written cipher against a vetted library.

The cipher in ``mindmesh/secure.py`` is plain Python so a sealed record opens on
a machine with nothing installed. That is a real convenience and a real risk, so
this file checks it against ``cryptography`` in both directions.

    pip install -e '.[crypto-check]'

The tests skip when the library is absent, so the default test run stays
dependency-free.
"""

from __future__ import annotations

import pytest

crypto = pytest.importorskip("cryptography", reason="pip install -e '.[crypto-check]'")

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305  # noqa: E402

from mindmesh.secure import aead_decrypt, aead_encrypt, chacha20  # noqa: E402

KEY = bytes(range(32))
NONCE = bytes(range(12))
AAD = b'{"purpose":"research","subject":"s-1"}'
MESSAGE = b"a 16-channel recording, four seconds, nothing real" * 3


def library_stream(key: bytes, nonce: bytes, length: int, counter: int = 1) -> bytes:
    """ChaCha20 as the library spells it: little-endian counter, then the nonce."""
    alg = algorithms.ChaCha20(key, counter.to_bytes(4, "little") + nonce)
    return Cipher(alg, mode=None).encryptor().update(bytes(length))


def test_keystream_matches_the_library():
    assert chacha20(KEY, NONCE, bytes(64), counter=1) == library_stream(KEY, NONCE, 64)


def test_keystream_matches_at_a_later_counter():
    assert chacha20(KEY, NONCE, bytes(96), counter=4) == library_stream(KEY, NONCE, 96, counter=4)


def test_our_aead_opens_in_the_library():
    sealed = aead_encrypt(KEY, NONCE, MESSAGE, AAD)
    assert ChaCha20Poly1305(KEY).decrypt(NONCE, sealed, AAD) == MESSAGE


def test_the_library_aead_opens_here():
    sealed = ChaCha20Poly1305(KEY).encrypt(NONCE, MESSAGE, AAD)
    assert aead_decrypt(KEY, NONCE, sealed, AAD) == MESSAGE


def test_both_sides_reject_a_changed_consent_record():
    sealed = aead_encrypt(KEY, NONCE, MESSAGE, AAD)
    with pytest.raises(Exception):
        ChaCha20Poly1305(KEY).decrypt(NONCE, sealed, AAD + b" ")
    with pytest.raises(ValueError):
        aead_decrypt(KEY, NONCE, sealed, AAD + b" ")


def test_empty_body_still_authenticates():
    """A zero-length message keeps a tag, and the library accepts it."""
    sealed = aead_encrypt(KEY, NONCE, b"", AAD)
    assert len(sealed) == 16
    assert ChaCha20Poly1305(KEY).decrypt(NONCE, sealed, AAD) == b""
