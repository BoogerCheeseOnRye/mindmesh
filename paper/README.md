# The paper

Two copies of one preprint, with the same numbers:

- `arxiv.html` — the readable page, served at
  <https://boogercheeseonrye.github.io/mindmesh/paper/arxiv.html>
- `main.tex` — the source, for a real submission

## Build the PDF

```bash
cd paper
pdflatex main.tex
pdflatex main.tex     # twice, for the references
```

`main.pdf` is not committed. It is a build product, and a PDF in git goes stale
the moment a number changes. The HTML page is the copy that stays in step,
because it is text and it diffs.

## Where the numbers come from

Every table is `python -m mindmesh bench`, which writes `docs/bench.json`. The
bench prints a note under each block that says what the data is, and the paper
repeats it: generated signals, encoder-shaped random weights, one seed.

If a number changes, change it in both files in the same commit. The HTML page and
the LaTeX source disagreeing is worse than a missing table.

## Sections

1. Abstract
2. Why one stack
3. System: six stages, one object
4. Method: the held-out wedge, the metric, three probes, two controls
5. Results: four tables from one bench run
6. What did not work
7. Limits
8. Reproducibility
9. References

## Author

BoogerCheeseOnRye, ORCID
[0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376). MIT code, CC BY-NC
4.0 weights.
