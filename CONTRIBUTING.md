[project](README.md) | [cockpit](index.html) | [paper](paper/arxiv.html) | [documents](docs/index.html)

# Contributing

Small repository, four rules. They exist because the hard part is not code, it is
not fooling yourself about a number.

## 1. A claim ships with its control

If you add a measurement, add the baseline that makes it meaningful in the same
change. "0.260" means nothing without "0.209 for a global mean". If the control
wins, say so in the pull request. The result is still useful, and it is more
useful when the loss is written down.

## 2. A loss stays in the document

Negative results go in [docs/NEGATIVES.md](docs/NEGATIVES.md) with the number that
killed them. Do not delete a failed experiment line because a later run worked.
The ablation that lost is often the only evidence that the winner is worth its
complexity.

## 3. Nothing runs on my machine only

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
python -m pytest -q           # 27 checks, no network, no data
python -m mindmesh selftest   # six checks, no pytest
```

The suite must pass with no dataset, no GPU and no Meta checkpoint. Anything that
needs a download goes behind an optional marker and skips when the data is
absent.

## 4. The interface says what it is

If a number comes from a stand-in, the place that shows it says so. The cockpit
prints `encoder: hash-stand-in`. The bench prints its caveat under the table. The
paper repeats the caveat beside the numbers. Keep that habit for anything new.

## Style

- Python 3.10 and newer. Standard library first, numpy when the maths needs it.
- One purpose per module. The tests import modules, never the CLI.
- Docstrings say what the code cannot show: the shape, the unit, the trap.
- Prose: short sentences, active voice, no adjective that a number could replace.
- Every document starts with the same navigation line and ends with the same
  footer. See [docs/index.html](docs/index.html).

## Tests

- Unit checks live in `tests/test_core.py`, snapshot checks in
  `tests/test_snapshot.py`.
- The crypto has a published vector: RFC 8439 section 2.8.2. Keep it.
- The server test starts a real server on port 0 and calls the routes over HTTP.
- A new decoder or codec needs a test that fails when the result is noise, not
  only a test that the code runs.

## Commits

One change per commit. The message says why, not what. No generated file in a
commit unless a document cites it, which is why `docs/bench.json` and
`snapshot.json` are in git and `main.pdf` is not.

## Licence

MIT for code. The Universal Brain Model weights are CC BY-NC 4.0 and must not be
committed, mirrored or repackaged here. Contributions are accepted under MIT.

BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
