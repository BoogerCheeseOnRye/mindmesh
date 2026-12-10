# MindMesh

**One on-device stack from a brain recording to an action.**

Site: <https://boogercheeseonrye.github.io/mindmesh/>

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
- Sleep stage 0.75 accuracy, motor intent 0.89.
- Tool router: 100 % recall@3 on ten queries, 1.95 ms p50.

These are generated signals and random weights. They check the wiring, not
people.

Author: BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
