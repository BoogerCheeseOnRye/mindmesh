[project](README.md) | [documents](docs/index.html)

# Contributing

Four rules, all about numbers.

1. **A claim ships with its control.** "0.260" means nothing without "0.209
   for a global mean". If the control wins, say so; the result is still useful.
2. **A loss stays in the document.** Failed runs go in
   [docs/NEGATIVES.md](docs/NEGATIVES.md) with the number that killed them.
3. **Nothing runs on one machine only.** The suite passes with no dataset, no
   GPU and no checkpoint. Anything that downloads skips when the data is absent.
4. **The interface says what it is.** If a number comes from a stand-in, the
   place that shows it says so. The cockpit prints the encoder name; the bench
   prints its caveat under the table.

## Style

- Python 3.10 and newer. Standard library first, numpy when the maths needs it.
- One purpose per module. The tests import modules, never the CLI.
- Docstrings say what the code cannot show: the shape, the unit, the trap.
- Short sentences, active voice, no adjective that a number could replace.
- Every document starts with the same navigation line and ends with the same
  footer. See [docs/index.html](docs/index.html).

## Commits

One change per commit. The message says why, not what. No generated file in a
commit unless a document cites it.

MIT for code. The model weights are CC BY-NC 4.0 and are never committed here.
