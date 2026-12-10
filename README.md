# MindMesh

**One on-device stack from a brain recording to an action.**

A recording goes in. Tokens, a decoded state, a routed tool call, a 3D view and a
sealed record come out. The encoder is Meta's
[Universal Brain Model](https://huggingface.co/facebook/universal-brain-base)
when you install it, and a hash stand-in when you do not, so the whole pipeline
runs and tests on a laptop with no download and no hardware.

**Site:** <https://boogercheeseonrye.github.io/mindmesh/>

**Paper:** [paper/arxiv.html](paper/arxiv.html)

**Documents:** [docs/index.html](docs/index.html)

**Code:** <https://github.com/BoogerCheeseOnRye/mindmesh>

**Package:** <https://pypi.org/project/mindmesh-bci/> - `pip install mindmesh-bci`,
then `import mindmesh`

![the sensor field: 16 electrodes, graph edges, held-out wedge](docs/field.svg)

This repository joins seven earlier projects. It is not a rewrite of them, and
each module says which one it came from and what was kept.

## Start here

| if you want to | go to |
|---|---|
| install it | `pip install mindmesh-bci`, then `import mindmesh`; the package page is [PyPI](https://pypi.org/project/mindmesh-bci/) |
| see it run | [the cockpit](https://boogercheeseonrye.github.io/mindmesh/), which replays a recording, or `python -m mindmesh demo` for the live server |
| read the result | [the paper](paper/arxiv.html), one page, with the negative results |
| read every number on one page | [docs/results.html](https://boogercheeseonrye.github.io/mindmesh/docs/results.html), built from the bench |
| read every number as data | [docs/bench.json](docs/bench.json), written by the bench |
| know what failed | [docs/NEGATIVES.md](docs/NEGATIVES.md) |
| use it as a library | [ARCHITECTURE.md](ARCHITECTURE.md) and [docs/API.md](docs/API.md) |
| understand the consent format | [docs/CONSENT.md](docs/CONSENT.md) |
| change something | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Quick start

```bash
pip install mindmesh-bci        # the distribution is mindmesh-bci; the import is mindmesh
python -m mindmesh selftest     # six checks, no data, no download
```

To work on the repository itself, install the checkout instead:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e .
bash scripts/fetch_vendor.sh    # three.js r160, one file, for the 3D view
python -m mindmesh bench        # every number below, measured here
python -m mindmesh demo         # the cockpit on port 8080
```

On GitHub, **Code > Codespaces > Create** gives the same thing without a local
setup: the container installs the package, runs the self test and opens the
cockpit on port 8080.

No lockfile, no node, no build step. The 3D view uses a vendored `three.js` r160
from `scripts/fetch_vendor.sh`, and falls back to a CDN copy when the vendor file
is absent, so the page still paints on a fresh clone and on Pages.

Meta's encoder is optional. Install the `ubm` extra, then call
`mindmesh.signals.load_universal_brain` with `device="eeg"` and the checkpoint
name. The weights are CC BY-NC 4.0: research and personal use, not commercial.
The code here is MIT. MindMesh never ships the weights.

## Measured, not claimed

`python -m mindmesh bench`. Sixteen channels, three seeds, one machine. Seed 0 is
the headline number; the range over seeds sits beside every table in
[`docs/results.html`](https://boogercheeseonrye.github.io/mindmesh/docs/results.html).

| what | result |
|---|---|
| reconstruct a held-out channel from neighbours | **0.260** r2, against 0.209 for a global mean and 0.000 for position alone. Across seeds 0 to 2 the range is 0.238 to 0.341 |
| ternary encode of an encoder-shaped state | **20.5x**, 1.56 bits per weight, cosine 0.962 |
| sparse encode of the same state | 4.5x |
| fp16 with zlib, the lossless baseline | 2.2x |
| sleep stage head, sessions held out by seed | **0.75** accuracy, chance 0.25 |
| motor intent head | **0.89** accuracy, chance 0.33 |
| deterministic tool routing | **1.00** recall@3 on ten queries, 1.95 ms p50, 2.64 ms max |
| sealed record | 27 bytes to 381 bytes, digest `2f7e3f64dcf23188` |
| ChaCha20-Poly1305 | RFC 8439 section 2.8.2 vector, plus tamper and wrong-purpose rejection |

What those numbers are not:

- The geometry and decoder numbers are on **generated** signals. They check that
  the wiring is right. They are not a result about people, and the repository
  prints that under every table.
- The compression numbers are on **random weights with the encoder's shapes**.
  They measure a codec, not a model. That a compressed encoder still decodes is
  unmeasured, and would need the real checkpoint and a real evaluation.
- The geometry probe scores **squared correlation**, not variance explained.
  Channels differ in level for boring reasons, and a level offset should not
  decide whether a reconstruction carries the trace.
- Dropping the angular terms scores **higher** than keeping them, 0.373 to 0.435
  against 0.238 to 0.341 across the same three seeds. That order holds on every
  seed, so it is a result, not a bad run. It is listed in `docs/NEGATIVES.md`.

## What is in the box

```
recording --> processor --> encoder tokens --> heads --> gate --> action
                  |              |
                  |              +--> geometry probe (r2, live)
                  |              +--> compress (ternary / sparse)
                  +--> seal (consent-bound AEAD)
```

| module | from | what was kept |
|---|---|---|
| `mindmesh/geometry.py` | mandala-gnn | the wedge hold-out, RBF distances, angular harmonics, the gate, and the rule that an ablation ships with the claim |
| `mindmesh/compress.py` | The Bat | ternary codes, magnitude pruning, bit packing, a lossless baseline, bytes-on-disk ratios, fidelity next to the ratio |
| `mindmesh/router.py`, `mindmesh/catalogue.json` | ToolRx | the deterministic hashed router, regex boosts, measured latency, top-k pruning, and the tool surface as data |
| `mindmesh/ledger.py` | SecMesh's open question | an append-only, hash-chained log of each seal and open: one JSON object per line, each holding the hash of the line before it |
| `mindmesh/secure.py` | SecMesh | the envelope, not the label: a consent record is the associated data of the tag, so a packet cannot be relabelled |
| `mindmesh/cockpit.py`, `index.html`, `app.js` | SecMesh, microbot-rl, go-void | the 3D cockpit, vendored three.js, and a control loop that maps intent to a simulated command |
| `mindmesh/signals.py`, `decode.py` | Mandala's ablation discipline | synthetic regional sources, heads trained and scored by seed, numbers printed with their caveat |

What was dropped, and why:

- mandala-gnn's hand-drawn lattices. Its own results said the lattice earned
  nothing over random edges on the same nodes. Only the geometry bias moved.
- The Bat's 51.94x headline. That was one classifier with a trained mask; the
  transformer tops out near 7.5x. Both modes are here, and the small one is the
  default.
- ToolRx's sub-millisecond claim, which that repository already retracted. This
  router prints what it measures.
- SecMesh's post-quantum claim. The file format names its algorithm and its key
  derivation so a hybrid KEM can be added. This release does not pretend to have
  one.

## Use it as a library

```python
from mindmesh import Pipeline, Consent

pipe = Pipeline(channels=16, device="eeg")
event = pipe.step()
print(event["intent"], event["action"])        # left, strafe_left

print(pipe.route("fill the bad channel from its neighbours")["selected"][0])

pipe.record("session.mmz", Consent(subject="s-1", purpose="research"), phrase)

from mindmesh import Ledger

log = Ledger("consent.log")
log.log_seal(Consent("s-1", "research"), b"payload", phrase)
print(log.verify()["ok"])                       # True, unless a line was edited
```

## The control loop

Intent maps to an action: `rest` to `hold`, `left` to `strafe_left`, `right` to
`strafe_right`, with a confidence gate that falls back to `hold`. That is the
seam for a real sink: the MuJoCo plant from microbot-rl or the WebGL2 scene from
go-void can subscribe to the same event stream. The cockpit shows the loop
closing; the actions are printed, not applied.

## The repository

```
mindmesh/          the package: signals, geometry, compress, router, catalogue.json,
                   secure, ledger, decode, pipeline, cockpit, snapshot, recording,
                   bench, cli, commands
tests/             51 checks, no network, no data
index.html         the cockpit page, also the GitHub Pages home
app.js, style.css  the cockpit client, no build step
scripts/           figures.py, fetch_vendor.sh, publish.sh
vendor/            three.js r160, fetched by scripts/fetch_vendor.sh
snapshot.json      the recorded run the static site replays
paper/             arxiv.html, main.tex, README.md
docs/              index.html, results.html, doc.css, bench.json, field.svg,
                   geometry.svg, API.md, CONSENT.md, NEGATIVES.md, ROADMAP.md,
                   ATTRIBUTION.md
.devcontainer/     a Codespaces container: package installed, self test run, cockpit on 8080
.github/workflows/ refresh.yml (rewrites the snapshot, bench and figures), checks.yml
                   (tests on pull requests), publish.yml (manual PyPI release)
```

## Limits

- Synthetic signals everywhere. No real recording is bundled, and none is needed
  to run the repository.
- The encoder stand-in is feature hashing. It has no learned knowledge, and the
  interface says so.
- One seed, sixteen channels, three to four wedge channels per rotation. Enough
  to test the code, not enough for a paper about people.
- The static site replays a recording. It cannot run Python, and the page says so
  in the status line.
- Not a medical device. Not for diagnosis, monitoring or any decision about a
  person.

## Publishing

The repository is public at <https://github.com/BoogerCheeseOnRye/mindmesh>.
Pages serves the root of `main`, so the cockpit is the site home and
`snapshot.json` is what it plays.

To publish a fork or a fresh copy, run `scripts/publish.sh` with a GitHub token
in the environment, then `python -m mindmesh snapshot` to refresh the recorded
run. Keep the token in a secret store, not in a file. To regenerate the snapshot,
the bench file and both figures on GitHub, run the `refresh` workflow by hand.

### PyPI

The package is on PyPI as `mindmesh-bci`, version 0.1.0. The distribution name
carries the `-bci` suffix because `mindmesh` was already taken on PyPI by an
unrelated project. The import name is still `mindmesh`.

`publish.yml` is manual. Raise `version` in `pyproject.toml` first, because PyPI
refuses a version number twice. Then run the workflow by hand. It uploads with
the repository secret `PYPI_API_TOKEN`; an empty secret falls back to a trusted
publisher on PyPI.

The no-secret path is a pending publisher with project `mindmesh-bci`, owner
`BoogerCheeseOnRye`, repository `mindmesh`, workflow `publish.yml`, environment
`pypi`. On 2026-12-10 PyPI answered that publisher with `invalid-publisher`
four times while every field matched, so the first release used the token. That
failure is not explained yet.

## Docs

- [docs/index.html](docs/index.html) - the hub: every document, grouped
- [paper/arxiv.html](paper/arxiv.html) - the preprint, ORCID in the author line
- [ARCHITECTURE.md](ARCHITECTURE.md) - shapes, contracts, extension points
- [docs/API.md](docs/API.md) - the routes and the event dictionary
- [docs/CONSENT.md](docs/CONSENT.md) - the envelope and the ledger, what they bind, what they do not
- [docs/NEGATIVES.md](docs/NEGATIVES.md) - what lost, with numbers
- [docs/ROADMAP.md](docs/ROADMAP.md) - what comes next, in order
- [docs/ATTRIBUTION.md](docs/ATTRIBUTION.md) - every source repository and licence
- [CONTRIBUTING.md](CONTRIBUTING.md) - four rules, all about numbers
- [CITATION.cff](CITATION.cff) - how to cite this work

## Citation

```bibtex
@misc{mindmesh,
  title  = {MindMesh: one on-device path from a brain recording to an action},
  author = {BoogerCheeseOnRye},
  year   = {2026},
  note   = {ORCID 0009-0003-2158-8376},
  url    = {https://github.com/BoogerCheeseOnRye/mindmesh}
}
```

MIT for the code. The Universal Brain Model weights are Meta's, under CC BY-NC
4.0.

Author: BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
