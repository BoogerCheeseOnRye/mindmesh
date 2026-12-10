[project](../README.md) | [cockpit](../index.html) | [paper](../paper/arxiv.html) | [documents](index.html)

# What did not work

Kept in the open, because the useful part of an ablation is the line that lost.

## Geometry on a head

Sixteen channels, 0.2 s envelope, four wedge rotations, seed 0. The metric is
squared correlation on the held-out sector.

| probe | score |
|---|---|
| position only | 0.000 |
| position and global mean | 0.209 |
| position, global mean, gated neighbours | 0.260 |
| full, angles dropped | 0.373 |
| full, gate dropped | 0.260 |

The graph is worth +0.05 over a global mean. That is the whole claim, and it is
a small one.

- The angular harmonics made it **worse** by 0.11 at this scale. With 14 scored
  channels, cos and sin terms multiply the same neighbour signal and mostly add
  variance. The earlier drawing project found the opposite; the difference is
  the data, not the maths.
- The distance gate changed nothing measurable on a six-neighbour graph. The
  weights are close to uniform there, so the gate cannot express much.
- The harmonic ablation flips sign across seeds, so the honest reading is "no
  effect worth claiming", not "angles hurt".

None of this touches real EEG. Synthetic regional sources are a stand-in.

## Tried and reverted

- **Raw sample envelope.** The first probe reconstructed the absolute signal at
  200 Hz and swung from +0.45 to -6.0 across seeds. Switched to 0.2 s RMS and
  squared correlation.
- **Per-target feature columns.** Columns for held-out targets were never fit,
  so they stayed at zero and the prediction was noise.
- **Per-channel intercepts.** They fit the observed channels and broke the
  held-out ones, because those constants cannot transfer.
- **Rewired graph as the gate control.** That is a different experiment. The
  control keeps the graph and drops the distance weight.

## Open questions

1. Does the gain survive on real EEG, with a channel drop-out protocol?
2. Do the harmonics help when the fit is per region instead of pooled?
3. Is a compressed encoder still usable for sleep staging? Fidelity on trained
   weights is unmeasured.
4. Does the envelope survive a real key-management flow? It binds a record and
   refuses a re-label; it does not rotate keys or hold a ledger.

## Not claimed

- No clinical use. The model card says the same.
- No benchmark result on real recordings.
- No sub-millisecond routing: 1.95 ms p50 for ten tools is what this machine
  measures.

---

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
