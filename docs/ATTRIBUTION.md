[project](../README.md) | [cockpit](../index.html) | [paper](../paper/arxiv.html) | [documents](index.html)

# Attribution and licences

MindMesh is a join of earlier work. This file says exactly what came from
where, so nobody has to guess.

## Meta's Universal Brain Model

- Model: <https://huggingface.co/facebook/universal-brain-base>
- Code: <https://github.com/facebookresearch/universal-brain>, MIT
- Weights: CC BY-NC 4.0, non-commercial use only
- Paper: Banville et al., 2026

MindMesh does not redistribute the weights. Installing the optional extra pulls
Meta's package and downloads the checkpoint from Hugging Face under their
licence. The model card lists clinical use and inferring traits, mental states
or health as out of scope; this repository repeats that limit and adds no
exceptions.

## Earlier repositories by the same author

- **mandala-gnn**, MIT. Kept: the wedge hold-out, RBF distances, angular
  harmonics, the gate, and the rule that an ablation ships with the claim. Its
  lattices are not used.
- **QuantizationQuantizationizer** (The Bat), MIT. Kept: ternary quantisation,
  pruning, bit packing, bytes-on-disk measurement. Rewritten for numpy arrays,
  not copied.
- **SecMesh**, no licence stated. Kept: the consent envelope idea. No code
  copied; the cipher here is a fresh implementation of RFC 8439.
- **toolrx-enterprise**, Business Source License 1.1. The routing **idea** only.
  No code copied, because the licence restricts use.
- **microbot-rl**, no licence stated. The action sink target and the cockpit
  look. Not wired yet.
- **go-void**, MIT. The browser-side rendering approach. Not wired yet.

If any licence in this list is wrong, fix this table first.

## Vendored code

`vendor/three.module.js` is three.js r160, MIT,
<https://github.com/mrdoob/three.js>. It is vendored so the cockpit runs with no
network and no build step.

## Copying caution

ToolRx Enterprise ships under BSL 1.1 with a change date. Reusing its source in
a new, differently-licensed repository is not obviously allowed. Its README
also retracts the sub-millisecond latency claim, so the idea was worth more
than the code. Nothing from that repository is copied here.

---

BoogerCheeseOnRye, ORCID [0009-0003-2158-8376](https://orcid.org/0009-0003-2158-8376).
MIT code, CC BY-NC 4.0 weights.
