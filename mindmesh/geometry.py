"""Geometry-aware channel graph, carried over from mandala-gnn.

mandala-gnn learned on hand-drawn lattices that the useful part was not the
lattice: it was distance (RBF), angle (n-fold harmonics) and a learned gate
that can close an edge. This module applies the same three ideas to electrode
positions, which is the only part of that repo that transfers to brain data.

Everything here is numpy and fits in a millisecond, so it runs on a laptop
next to the encoder.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _pairwise(pos: np.ndarray) -> np.ndarray:
    d = pos[:, None, :] - pos[None, :, :]
    return np.sqrt((d**2).sum(-1))


def build_graph(pos: np.ndarray, k: int = 3) -> np.ndarray:
    """k-nearest-neighbour edges from channel positions, symmetric, no self loops."""
    pos = np.asarray(pos, dtype=np.float64)
    n = pos.shape[0]
    if n < 3:
        raise ValueError("need at least 3 channels to build a graph")
    k = max(1, min(k, n - 1))
    dist = _pairwise(pos)
    np.fill_diagonal(dist, np.inf)
    edges: set[tuple[int, int]] = set()
    for i in range(n):
        for j in np.argsort(dist[i])[:k]:
            a, b = sorted((int(i), int(j)))
            edges.add((a, b))
    return np.asarray(sorted(edges), dtype=np.int64)


def edge_features(pos: np.ndarray, edges: np.ndarray, harmonics: int = 4, rbf: int = 8) -> np.ndarray:
    """Per-edge bias vector: RBF distance, angular harmonics, endpoint radii.

    The harmonics are the brain version of mandala-gnn's n-fold symmetry: a
    sensor cap has rough rings, so cos/sin of a few multiples of the edge
    angle describe where an edge sits on the head. That repo's ablation showed
    the angle term is what carries structure, so it is first-class here and can
    be switched off.
    """
    pos = np.asarray(pos, dtype=np.float64)
    edges = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    if edges.size == 0:
        return np.zeros((0, rbf + 2 * harmonics + 3))

    delta = pos[edges[:, 1]] - pos[edges[:, 0]]
    dist = np.linalg.norm(delta, axis=1)
    angle = np.arctan2(delta[:, 1], delta[:, 0])
    radii = np.stack(
        [np.linalg.norm(pos[edges[:, 0], :2], axis=1), np.linalg.norm(pos[edges[:, 1], :2], axis=1)], 1
    )

    hi = float(dist.max()) if dist.size else 1.0
    centres = np.linspace(0.0, hi + 1e-6, rbf)
    width = max((centres[1] - centres[0]) if rbf > 1 else hi / 8, 1e-4)
    dist_feat = np.exp(-((dist[:, None] - centres[None, :]) ** 2) / (2 * width**2))

    harm = [np.cos(h * angle) for h in range(1, harmonics + 1)]
    harm += [np.sin(h * angle) for h in range(1, harmonics + 1)]
    return np.concatenate([dist_feat, np.stack(harm, 1), radii, dist[:, None]], axis=1)


def wedge_split(pos: np.ndarray, fraction: float = 0.25, start: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Hold out one contiguous angular sector: the mandala-gnn wedge, on a head.

    A random channel split leaks, because a held-out channel's neighbours
    remain. A sector can only be filled by carrying structure across the gap.
    """
    pos = np.asarray(pos, dtype=np.float64)
    angle = np.arctan2(pos[:, 1], pos[:, 0])
    order = np.argsort(angle)
    n_hold = max(1, int(round(len(order) * fraction)))
    if start:
        order = np.roll(order, -start * n_hold)
    hold = np.sort(order[:n_hold])
    keep = np.sort(order[n_hold:])
    return keep, hold


@dataclass
class ProbeResult:
    name: str
    r2: float
    r2_per_channel: np.ndarray
    channels: int


def _ridge_fit(x: np.ndarray, y: np.ndarray, lam: float = 1.0):
    """Ridge on standardised columns, with the scaling kept for prediction.

    Without standardisation the position block (metres) and the amplitude
    block (microvolts) sit five orders of magnitude apart and the solve is
    dominated by whichever column happens to be largest.
    """
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    mu = x.mean(axis=0)
    sd = x.std(axis=0)
    sd[sd < 1e-9] = 1.0
    z = (x - mu) / sd
    zb = np.concatenate([z, np.ones((z.shape[0], 1))], axis=1)
    gram = zb.T @ zb
    reg = lam * np.eye(gram.shape[0])
    reg[-1, -1] = 0.0
    return np.linalg.solve(gram + reg, zb.T @ y), mu, sd


def _ridge_predict(model, x: np.ndarray) -> np.ndarray:
    w, mu, sd = model
    z = (np.asarray(x, dtype=np.float64) - mu) / sd
    zb = np.concatenate([z, np.ones((len(z), 1))], axis=1)
    return zb @ w


def _r2_per(y: np.ndarray, yhat: np.ndarray) -> np.ndarray:
    """Squared correlation per channel.

    Not variance explained. Channels differ in level by design (contact
    quality, cortical thickness, amplifier gain), and a level offset should not
    swamp the shape a reconstruction carries. Squared correlation asks the
    only question this probe can answer: does the predicted trace follow the
    real one.
    """
    y = np.asarray(y, dtype=np.float64)
    yhat = np.asarray(yhat, dtype=np.float64)
    yc = y - y.mean(axis=0)
    pc = yhat - yhat.mean(axis=0)
    num = (yc * pc).sum(axis=0)
    den = np.sqrt((yc**2).sum(axis=0) * (pc**2).sum(axis=0))
    out = np.zeros(y.shape[1])
    ok = den > 1e-12
    out[ok] = (num[ok] / den[ok]) ** 2
    return out


def _r2(y: np.ndarray, yhat: np.ndarray) -> float:
    return float(_r2_per(y, yhat).mean())


def _pooled(
    x: np.ndarray,
    targets: np.ndarray,
    sources: np.ndarray,
    gate: np.ndarray,
    angle: np.ndarray,
    plane: np.ndarray,
    glob: np.ndarray,
    mode: str,
    harmonics: tuple[int, ...] = (2, 4),
) -> tuple[np.ndarray, np.ndarray]:
    """One row per (time sample, target channel), target-major.

    The readout is shared across channels, so it must only see features that
    mean the same thing at any position. Raw per-channel constants are left
    out on purpose: they fit the observed channels and say nothing about the
    held-out ones. Everything here is a time-varying neighbour summary or a
    harmonic-weighted neighbour sum, which does transfer.
    """
    n = x.shape[0]
    rows: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    amp = np.abs(x)
    for i in targets:
        parts: list[np.ndarray] = []
        if mode == "position":
            rows.append(np.broadcast_to(plane[i][None, :], (n, plane.shape[1])))
            ys.append(x[:, i])
            continue
        parts.append(glob)
        if mode == "geometry":
            w = gate[i, sources]
            w = w / max(float(w.sum()), 1e-9)
            parts.append((x[:, sources] @ w)[:, None])
            parts.append((amp[:, sources] @ w)[:, None])
            for h in harmonics:
                cs = w * np.cos(h * angle[i, sources])
                sn = w * np.sin(h * angle[i, sources])
                parts.append((x[:, sources] @ cs)[:, None])
                parts.append((x[:, sources] @ sn)[:, None])
        rows.append(np.concatenate(parts, axis=1))
        ys.append(x[:, i])
    return np.concatenate(rows, axis=0), np.concatenate(ys, axis=0)


def geometry_weights(pos: np.ndarray, k: int = 3) -> np.ndarray:
    """Row-normalised RBF gate over the kNN graph."""
    pos = np.asarray(pos, dtype=np.float64)
    dist = _pairwise(pos)
    np.fill_diagonal(dist, np.inf)
    sigma = float(np.median(dist)) or 1.0
    adj = np.zeros_like(dist)
    for a, b in build_graph(pos, k=k):
        adj[a, b] = adj[b, a] = 1.0
    gate = np.exp(-(dist**2) / (2 * sigma**2)) * adj
    return gate / np.maximum(gate.sum(axis=1, keepdims=True), 1e-9)


def _probe_once(
    x: np.ndarray,
    pos: np.ndarray,
    fraction: float = 0.25,
    k: int = 3,
    harmonics: int = 4,
    use_angles: bool = True,
    use_gate: bool = True,
    start: int = 0,
) -> list[ProbeResult]:
    """Reconstruct held-out channels from observed ones.

    ``x`` is (samples, channels): amplitudes, band powers, anything per
    channel per time. Three probes are fit on the observed channels and
    scored only on the held-out wedge:

    * ``position`` -- channel positions only. No neighbour data at all.
    * ``global``   -- positions plus the mean of all observed channels.
    * ``geometry`` -- gated neighbours plus the angular edge bias.

    ``use_angles=False`` drops the harmonic block, ``use_gate=False`` makes
    every edge weight one. Those two switches are the mandala-gnn ablation, run
    on a head instead of a drawing.
    """
    x = np.asarray(x, dtype=np.float64)
    pos = np.asarray(pos, dtype=np.float64)
    keep, hold = wedge_split(pos, fraction, start=start)
    edges = build_graph(pos, k=k)
    efeat_all = edge_features(pos, edges, harmonics=harmonics)
    if not use_angles:
        efeat_all = np.concatenate([efeat_all[:, :8], efeat_all[:, -3:]], axis=1)

    efeat = np.zeros((len(pos), len(pos), efeat_all.shape[1]))
    for (a, b), feat in zip(edges, efeat_all):
        efeat[a, b] = efeat[b, a] = feat

    # No gate means uniform weights on the same kNN edges -- the graph stays,
    # only the distance weighting goes. Rewiring the graph would be a
    # different control and mandala-gnn already showed that one ties.
    adj = np.zeros((len(pos), len(pos)))
    for a, b in edges:
        adj[a, b] = adj[b, a] = 1.0
    gate = geometry_weights(pos, k=k) if use_gate else adj

    delta = pos[None, :, :] - pos[:, None, :]
    angle = np.arctan2(delta[..., 1], delta[..., 0])
    harm = (2, 4) if harmonics >= 4 else (1, 2)
    harm = tuple(h for h in harm if h <= harmonics) or (1,)
    if not use_angles:
        harm = ()

    # A held-out channel with no observed neighbour cannot be scored: it has
    # no input at all. Move those back to the observed side and say how many,
    # instead of letting a zero row produce a fake number.
    unsupported = [i for i in hold if gate[i, keep].sum() <= 0]
    if unsupported:
        keep = np.sort(np.concatenate([keep, np.asarray(unsupported, dtype=np.int64)]))
        hold = np.asarray([i for i in hold if i not in set(unsupported)], dtype=np.int64)
    if len(hold) == 0:
        raise ValueError("no held-out channel kept an observed neighbour; widen k")

    plane = np.concatenate([pos, np.linalg.norm(pos[:, :2], axis=1, keepdims=True)], axis=1)
    glob = x[:, keep].mean(axis=1, keepdims=True)
    n = x.shape[0]
    results: list[ProbeResult] = []

    for name in ("position", "global"):
        xk, yk = _pooled(x, keep, keep, gate, angle, plane, glob, name)
        xh, _ = _pooled(x, hold, keep, gate, angle, plane, glob, name)
        pred = _ridge_predict(_ridge_fit(xk, yk), xh).reshape(len(hold), n).T
        results.append(ProbeResult(name, _r2(x[:, hold], pred), _r2_per(x[:, hold], pred), len(hold)))

    xk, yk = _pooled(x, keep, keep, gate, angle, plane, glob, "geometry", harm)
    xh, _ = _pooled(x, hold, keep, gate, angle, plane, glob, "geometry", harm)
    pred = _ridge_predict(_ridge_fit(xk, yk), xh).reshape(len(hold), n).T
    results.append(ProbeResult("geometry", _r2(x[:, hold], pred), _r2_per(x[:, hold], pred), len(hold)))
    return results


def reconstruct_wedge(
    x: np.ndarray,
    pos: np.ndarray,
    fraction: float = 0.25,
    k: int = 3,
    harmonics: int = 4,
    use_angles: bool = True,
    use_gate: bool = True,
    rotations: int = 4,
) -> list[ProbeResult]:
    """Score three probes on held-out channels, averaged over wedge positions.

    One wedge of four channels is a very small test set; rotating the wedge
    moves the held-out sector around the cap and averages over it. Every
    rotation gets its own fit, so no channel is ever scored by a model that
    saw it.
    """
    runs = [
        _probe_once(
            x,
            pos,
            fraction=fraction,
            k=k,
            harmonics=harmonics,
            use_angles=use_angles,
            use_gate=use_gate,
            start=r,
        )
        for r in range(max(1, rotations))
    ]
    out: list[ProbeResult] = []
    for name in [p.name for p in runs[0]]:
        rows = [next(p for p in run if p.name == name) for run in runs]
        per = np.concatenate([r.r2_per_channel for r in rows])
        out.append(
            ProbeResult(name, float(np.mean([r.r2 for r in rows])), per, int(len(per)))
        )
    return out


class GeometryGate:
    """The live version: per-channel neighbour gating for the cockpit."""

    def __init__(self, pos: np.ndarray, k: int = 3) -> None:
        self.pos = np.asarray(pos, dtype=np.float64)
        self.edges = build_graph(self.pos, k=k)
        self.weights_matrix = geometry_weights(self.pos, k=k)

    def weights(self) -> np.ndarray:
        return self.weights_matrix

    def predict(self, x: np.ndarray) -> np.ndarray:
        """One-step neighbour prediction: what the cockpit draws as 'filled in'."""
        return self.weights_matrix @ np.asarray(x, dtype=np.float64)
