# MindMesh

**One on-device stack from a brain recording to an action.**

A recording goes in. Tokens, a decoded state, a routed tool call, a 3D view and a
sealed record come out. The encoder is Meta's Universal Brain Model when you
install it, and a hash stand-in when you do not, so the whole pipeline runs and
tests on a laptop with no download and no hardware.

Site: <https://boogercheeseonrye.github.io/mindmesh/>
Paper: [paper/arxiv.html](paper/arxiv.html)
Documents: [docs/index.html](docs/index.html)
Code: <https://github.com/BoogerCheeseOnRye/mindmesh>

- [The paper](paper/arxiv.html)
- [Documents](docs/index.html)
- [Every number](docs/bench.json)
- [What failed](docs/NEGATIVES.md)
- [Architecture](ARCHITECTURE.md)
- [API](docs/API.md)
- [Consent format](docs/CONSENT.md)

## Quick start

```bash
pip install -e .
python -m mindmesh bench
python -m mindmesh demo
```

The demo serves the cockpit on port 8080. No node, no build step, no data
download: the encoder falls back to a hash stand-in, so the pipeline runs on a
laptop with no hardware.

## Measured

- A held-out channel sector reconstructs at 0.260 r2, against 0.209 for a
  global mean and 0.000 for position alone.
- Ternary weights: 20.5x smaller, 1.56 bits per weight, cosine 0.962.
- Sleep stage 0.75 accuracy (chance 0.25), motor intent 0.89 (chance 0.33).
- Tool router: 1.00 recall@3 on ten queries, 1.95 ms p50.
- Seal: 27 bytes to 381 bytes, digest 2f7e3f64dcf23188.

These are generated signals and random weights. They check the wiring, not
people. The codec numbers are weight-space only: whether a compressed encoder
still decodes is unmeasured, and would need the real checkpoint.

## What is in the box

```
recording --> processor --> encoder tokens --> heads --> gate --> action
                  |              |
                  |              +--> geometry probe (r2, live)
                  |              +--> compress (ternary, sparse)
                  +--> seal (consent-bound archive)
```

| module | from | what was kept |
|---|---|---|
| `geometry.py` | mandala-gnn | wedge hold-out, RBF distances, angular harmonics, the gate, and the rule that an ablation ships with the claim |
| `compress.py` | The Bat | ternary codes, pruning, bit packing, a lossless baseline, fidelity beside the ratio |
| `router.py` | ToolRx | a deterministic hashed router with measured latency |
| `secure.py` | SecMesh | the consent envelope, where the consent record is the associated data of the tag |
| `cockpit.py`, `app.js` | SecMesh, microbot-rl, go-void | the 3D cockpit and a control loop that maps intent to a simulated command |
| `signals.py`, `decode.py` | Mandala | synthetic regional sources, heads trained and scored by seed |

What was dropped: the hand-drawn lattices (their own results said they earned
nothing over random edges), the 51.94x headline (one classifier with a trained
mask), the sub-millisecond routing claim (retracted), and the post-quantum label
(the file format reserves the field, this release has no KEM).

## Library use

```python
from mindmesh import Pipeline, Consent

pipe = Pipeline(channels=16, device="eeg")
event = pipe.step()
print(event["intent"], event["action"])

print(pipe.route("fill the bad channel from its neighbours")["selected"][0])
```

Intent maps to an action: rest holds, left and right strafe, and any confidence
below 0.5 holds. That is the seam for a real sink.

## Limits

- Synthetic signals everywhere. No real recording is bundled.
- The stand-in encoder has no learned knowledge, and the interface says so.
- One seed, sixteen channels. Enough to test the code, not enough to make a
  claim about people.
- Not a medical device, and not for any decision about a person.

## Docs

- [ARCHITECTURE.md](ARCHITECTURE.md) - shapes, contracts, extension points
- [docs/API.md](docs/API.md) - routes and the event dictionary
- [docs/CONSENT.md](docs/CONSENT.md) - the envelope and its limits
- [docs/NEGATIVES.md](docs/NEGATIVES.md) - what lost, with numbers
- [docs/ROADMAP.md](docs/ROADMAP.md) - what comes next
- [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md) - sources and licences
- [CONTRIBUTING.md](CONTRIBUTING.md) - four rules
- [CITATION.cff](CITATION.cff) - how to cite

MIT code. The model weights are Meta's, CC BY-NC 4.0, and are never shipped
here.

Author: BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
