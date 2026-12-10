[project](../README.md) | [cockpit](../index.html) | [paper](../paper/arxiv.html) | [documents](index.html)

# Consent and the sealed record

A record of a brain signal is health data. This page says what the envelope
binds, what it refuses, and what it does not do. It is a format note, not legal
advice and not a compliance claim.

## The rule

The consent record is the associated data of the tag. A packet carries the
consent it was sealed under, and the tag verifies only if that record is
byte-identical. So a packet cannot be re-labelled for another purpose: change
the subject, the purpose or the time, and opening fails.

## Format

```
magic    7 bytes   b"MMSEAL1"
header   u32 length (little endian) + JSON
body     ciphertext + 16-byte Poly1305 tag
```

The header is JSON with sorted keys and no spaces, and holds the version, the
algorithm, the key derivation settings, salt, nonce, the consent object, its
digest and the payload length. The digest is SHA-256 of the canonical consent
object, cut to its first 16 hex characters. The key is scrypt over the user's
phrase and the salt. The body is ChaCha20-Poly1305 with the canonical consent
object as associated data, so a changed purpose fails the tag check.

From Python, `mindmesh.secure.seal` writes an archive and
`mindmesh.secure.open_sealed` reads it back; any change to the consent record
raises a `ValueError`. Salt and nonce are fresh for each archive, so two
archives of the same payload differ. The header is readable without the key,
which is the point: a verifier can compare the consent digest before asking
for anything else.

## What it does

- Binds subject, purpose and time into the tag.
- Refuses a wrong phrase, a flipped bit and a re-labelled purpose, and rejects
  a header whose consent no longer matches its digest.
- Reports the digest, so two parties can compare a record without opening it.
- Opens with nothing installed: the AEAD is implemented here and checked
  against the RFC 8439 vector.

## What it does not

- **No constant-time guarantee.** The implementation is plain Python and can
  leak through timing. Use a vetted library for production.
- **No key management.** No rotation, revocation, escrow or recovery. A lost
  phrase is a lost record.
- **No revocation.** The ledger can log a `revoke` event, and an archive with an
  expired date is your verifier's job to reject. Nothing here enforces either.
- **No post-quantum protection.** The header names its algorithm so a hybrid
  KEM can be added without changing the container. This release has none.
- **No encryption at rest on device.** The signal lives in memory until it is
  sealed or discarded.
- **No claim of de-identification.** A 16-channel recording can still identify
  a person. Sealing is not anonymising.

## The ledger

`mindmesh/ledger.py` answers the other half of the question: not only *was this
opened for that purpose*, but *who opened it, when, and was the log edited*.

One file, one JSON object per line, one chain. Each entry holds `seq`, `prev`,
`at`, `action`, `subject`, `purpose`, `consent_digest`, `payload_sha256`, `note`
and `hash`. The hash is SHA-256 over the previous hash plus the canonical entry,
so changing one byte breaks every hash after it. The payload never enters the
log: only its SHA-256, the purpose and the consent digest.

```bash
python -m mindmesh ledger consent.log --append --action open \
    --subject s-1 --purpose research --digest 2f7e3f64dcf23188
python -m mindmesh ledger consent.log          # verify; exit 1 on a broken chain
```

```python
from mindmesh import Consent, Ledger

log = Ledger("consent.log")
out = log.log_seal(Consent("s-1", "research"), payload, phrase)
log.verify()   # {'ok': True, 'entries': 1, 'head': '8b1f...', 'problems': []}
```

`verify()` recomputes the chain and reports every problem it finds: a gap in
`seq`, a `prev` that does not match, a hash that does not match its content, or
an unknown action. It does not raise on a bad chain; it returns a report, so a
checker can print it.

What the ledger is not: it is not notarised, not anchored anywhere, and a person
who can rewrite the whole file can rebuild the whole chain. It makes a quiet
edit detectable, not impossible. Copy the head hash somewhere else and that
changes.

## Measured

A 27-byte payload becomes 381 bytes: magic 7, length 4, header 327, payload 27,
tag 16. The demo server measures this at `/api/seal`, and the snapshot builder
measures it again. The overhead is a fixed envelope cost, not compression. The
digest in the demo is `2f7e3f64dcf23188`.

## Not claimed

- Not a medical device, not a compliance artefact, not a substitute for a
  consent process run by people.
- The model card for the Universal Brain Model excludes clinical use; this repo
  repeats that limit.

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
