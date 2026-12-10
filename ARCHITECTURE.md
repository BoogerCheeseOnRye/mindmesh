[project](README.md) | [cockpit](index.html) | [paper](paper/arxiv.html) | [documents](docs/index.html)

# Architecture

Six stages, one object. The pipeline step returns a plain dict, and the CLI, the
tests and the browser all read that dict. Nothing downstream re-derives a number
the pipeline already computed.

```
recording --> signals --> decode --> geometry --> router --> seal
                 |          |           |                        |
                 |          |           +--> cockpit (SSE)      +--> ledger (hash-chained)
                 |          +--> tokens (encoder or hash stand-in)
                 +--> sealed record (consent-bound)
```

## Shapes

| object | shape | notes |
|---|---|---|
| session signal | samples by channels | 200 Hz EEG and MEG, 500 iEEG, 5 fNIRS, 1 fMRI |
| window | 400 by 16 | two seconds at 200 Hz |
| band features | channels by 5 by 2 | log absolute and log relative power |
| encoder tokens | channels by patches by 768 | the real model; the stand-in keeps the width |
| envelope | windows by channels | 0.2 s RMS, the geometry input |
| sealed record | bytes | magic, header JSON, body and tag |
| catalogue | JSON | tools with name, description, triggers, boost, runs_on |
| ledger | JSON Lines | one entry per event, each holding the hash before it |

## Contracts

- **Encoder.** The loader returns a processor and an encoder. The call stays in
  one module, so no other file imports the optional package.
- **Head.** Two calls, fit and predict. Swapping in a torch head means matching
  those two, and nothing else.
- **Exporter.** The record call takes a path, a consent object and a phrase. The
  consent object is canonical JSON and is the associated data of the tag, so one
  changed field fails the check.
- **Router.** The same text returns the same tools in the same order. No network,
  no model, no key. The tools come from `mindmesh/catalogue.json`, checked at
  import: unique names, non-empty descriptions, regexes that compile, and demo
  queries that expect a tool in the file.
- **Ledger.** One JSON object per line, and each line holds the hash of the line
  before it. Appending never rewrites a line. `verify()` recomputes the chain
  and returns a report instead of raising, so a checker can print the problems.
  The payload never enters the log, only its SHA-256.

## Decisions

**Squared correlation, not variance explained.** A held-out channel's level
depends on contact impedance and gain. Scoring level lets one quiet channel
dominate the mean. Squared correlation asks whether the predicted trace follows
the real one.

**Wedge rotations.** Four channels in one sector is a tiny test set. Rotating the
wedge and averaging over 14 channel-rotations made the order stable. Each
rotation gets its own fit.

**One readout across channels.** The probe fits one map, so a held-out channel is
a new position, not a new model. Per-channel constants are excluded: they fit
observed channels and say nothing about held-out ones.

**No fake crypto.** The cipher is plain Python and is checked against the RFC
vector in the tests. It is not constant-time and not for bulk data; it is here so
the format opens with nothing installed.

**Standard library server.** One process, one thread per request, SSE. No node
build step, and the cockpit is a static folder you can serve anywhere.

## Extending it

1. **Real encoder.** Install the optional extra, replace the token builder with
   the encoder call, cache per session.
2. **Real data.** Point the session object at Meta's processor output.
3. **Action sink.** Subscribe to the stream and forward the action to a simulator
   or a socket. The gate already refuses low confidence.
4. **Hybrid KEM.** The header names its algorithm; add one beside it.
5. **Real weights.** The compress command reports bytes and cosine on any state
   dict.

## Static host

The site lives at the repository root, because Pages serves it from there. The
page tries the health route; without an API it loads the snapshot, a recording
made from the same pipeline, and marks itself as a recorded replay. Nothing on
the page re-implements a measurement.

---

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
