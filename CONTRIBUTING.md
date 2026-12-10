[project](README.md) | [documents](docs/index.html)

# Contributing

Four rules, all about numbers.

1. **A claim ships with its control.** "0.260" means nothing without "0.209
   for a global mean". If the control wins, say so; the result is still useful.
2. **A loss stays in the document.** Failed runs go in
   [docs/NEGATIVES.md](docs/NEGATIVES.md) with the number that killed them.
3. **Nothing runs on one machine only.** The suite passes with no dataset, no
   GPU and no checkpoint. Anything that downloads skips when the data is absent.
4. **The interface says what it is.** A stand-in number is labelled where it is
   shown.

Style: one purpose per module, short sentences, active voice, and the same
navigation line and footer in every document.

MIT for code. The model weights are CC BY-NC 4.0 and are never committed here.
