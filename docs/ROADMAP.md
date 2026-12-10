[project](../README.md) | [cockpit](../index.html) | [paper](../paper/arxiv.html) | [documents](index.html)

# Roadmap

Ordered by what unblocks the most, not by what looks best in a demo.

## 1. Real encoder, real window (next)

- Swap the hash stand-in for the Universal Brain Model loader, `xtiny` first.
- Cache tokens per session; the encoder is the slow part.
- Verify the token contract: windows by channel-patches, 768 wide.
- Run one official tutorial notebook end to end on a CPU to confirm the
  install, then repeat it with this repo's loader.

**Done when:** the pipeline produces tokens from a real file, and the cockpit
says the encoder name instead of `hash-stand-in`.

## 2. Decode something real

- Pick one public dataset with a permissive licence and a clear target.
- Keep the synthetic path as the CI path; add the real one as an opt-in test
  that skips when the data is absent.
- Report accuracy with the channel count, the window and the split.

**Done when:** one head beats a band-power baseline on real held-out data, or
does not, and the number is in `docs/`.

## 3. Compress the encoder

- Export `xtiny` and `tiny` to `.npz`.
- Run ternary, sparse and lossless; record bytes, bits/weight and cosine.
- Re-run the sleep head on the decompressed weights and report the accuracy
  drop. That is the number that matters; cosine is not.

**Done when:** a phone-sized artifact exists and its task accuracy is measured
beside it.

## 4. Close the control loop

- Send the event action to a sink. Two are already close: `microbot-rl`'s
  MuJoCo plant, `go-void`'s WebGL2 scene.
- Add a latency budget: window, encode, decode, route, act. Print it.
- Add a dead-man switch: any confidence below the gate holds, and the log says
  why.

**Done when:** a person can move something with a real device and the log
shows each stage's share of the delay.

## 5. Consent and transport

- Add the hybrid KEM (X25519 with ML-KEM-768) beside the current algorithm.
- Add device identity signatures, borrowed from SecMesh.
- [x] Add a consent ledger: append-only, one entry per open, hash-chained
  (`mindmesh/ledger.py`, `python -m mindmesh ledger`).
- Test what happens when an expired consent is presented. It must fail. The
  `expires` field is in the record and in the digest; no verifier enforces it
  yet, so this stays open.

**Done when:** an archive sealed for one purpose refuses to open under another,
and the refusal is logged.

## 6. Publish (done for 0.1)

- [x] One public repo with the cockpit as its Pages home.
- [x] A preprint page with the negative results included, ORCID in the author
  line.
- [x] Every number in `docs/bench.json`, written by the bench.
- [ ] Weights of the geometry probe and the heads, under MIT.
- [ ] A public Space for the cockpit, if Docker Spaces are available.

## 7. Real data, in the open

- A drop-out protocol on a public dense montage, written up even if the gain
  does not survive.
- A page that compares the synthetic numbers with the real ones, side by side.

**Done when:** `docs/NEGATIVES.md` either grows a new honest loss or the
geometry claim survives a dataset nobody generated.

## Non-goals

- Training a foundation model. Meta did that; this repo uses it.
- Clinical claims.
- A phone app before the encoder runs in under a second on a phone.

---

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
