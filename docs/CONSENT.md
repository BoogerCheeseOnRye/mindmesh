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
- **No ledger.** Nothing records who opened what. A consent ledger is roadmap
  item 5, and it is not here.
- **No post-quantum protection.** The header names its algorithm so a hybrid
  KEM can be added without changing the container. This release has none.
- **No encryption at rest on device.** The signal lives in memory until it is
  sealed or discarded.
- **No claim of de-identification.** A 16-channel recording can still identify
  a person. Sealing is not anonymising.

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
