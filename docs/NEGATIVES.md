[project](../README.md) | [cockpit](../index.html) | [paper](../paper/arxiv.html) | [documents](index.html)

# What did not work

Kept in the open, because the useful part of an ablation is the line that lost.

## Geometry on a head

`python -m mindmesh bench`, sixteen channels, 0.2 s envelope, four wedge rotations,
fourteen channel-rotations scored, seeds 0 to 2. The table shows seed 0; the last
column is the range over the three seeds. The metric is squared correlation on
the held-out sector.

| probe | r2, seed 0 | range over seeds |
|---|---|---|
| position only | 0.000 | 0.000 to 0.000 |
| position and global mean | 0.209 | 0.098 to 0.218 |
| position, global mean, gated neighbours | **0.260** | 0.238 to 0.341 |

The graph is worth +0.05 r2 over a global mean. That is the whole claim, and it is
a small one.

Two biases did not pay for themselves:

| variant | r2, seed 0 | range over seeds |
|---|---|---|
| full | 0.260 | 0.238 to 0.341 |
| **angles dropped** | **0.373** | 0.373 to 0.435 |
| gate dropped | 0.260 | 0.240 to 0.342 |

- The angular harmonics made it **worse** at this scale, by 0.11 r2. With fourteen
  scored channels and ridge on standardised columns, cos and sin terms multiply
  the same neighbour signal and mostly add variance. The earlier drawing project
  found the opposite: angles were worth six times more there. The difference is
  the data, not the maths, and this repository reports both.
- The RBF gate changed nothing measurable, 0.260 against 0.260. On a
  six-neighbour kNN graph the weights are close to uniform, so the gate cannot
  express much.
- The ablation holds on every seed. An earlier note here said the effect flipped
  sign across seeds; a three-seed sweep shows the opposite. Angles dropped is
  higher on all three, 0.373 to 0.435 against 0.238 to 0.341, so the cost is real
  at this scale and not one unlucky run.

None of this touches real EEG. Synthetic regional sources are a stand-in.

## Things that were tried and reverted

**Raw sample envelope.** The first probe reconstructed the absolute signal at
200 Hz and swung from +0.45 to -6.0 across seeds. A quiet channel with a small
standard deviation and a level error of 1.7 gives a hugely negative score, because
a level offset is not a shape error. Switched to a 0.2 s RMS envelope and squared
correlation.

**Per-target feature columns.** The first pooled readout gave every pair of target
channel and source channel its own column. Columns for held-out targets were never
fit, so they stayed at zero and the prediction was pure noise. Features must mean
the same thing at any position.

**Per-channel intercepts.** Adding a gated edge-bias block as a constant per
channel fit the observed channels beautifully and made held-out predictions
worse, because those constants cannot transfer. Removed.

**Variance-explained score.** Kept for nothing. See the metric note above.

**Rewired graph as the gate control.** Setting every channel as a neighbour of
every other is a different experiment, not a gate ablation. The earlier project
already showed that rewiring ties with the lattice. The control now keeps the kNN
graph and drops the distance weight.

## Open questions

1. Does the geometry gain survive on real EEG? It needs a public dataset with a
   dense montage and a channel drop-out protocol.
2. Do the angular harmonics help when the fit is per region instead of pooled? The
   pooled readout may be what flattens them.
3. Is a compressed encoder still usable for sleep staging? The codec measures
   20.5x at cosine 0.962 on random weights; fidelity on trained weights is
   unknown.
4. Does the consent envelope survive a real key-management flow? It binds a record
   and refuses a relabel. `mindmesh/ledger.py` now writes a hash-chained log of
   each seal or open, but nothing rotates or revokes a key, and the log is not
   notarised: a person who can rewrite the whole file can rebuild the chain.

## Not claimed

- No clinical use. The model card says the same, and for the same reason.
- No benchmark result on real recordings. That needs the real checkpoints and
  their licence.
- No sub-millisecond routing. 1.95 ms p50 for ten tools is what this machine
  measures; cost is linear in catalogue size.
- No post-quantum protection yet. The header reserves the field.

---

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
