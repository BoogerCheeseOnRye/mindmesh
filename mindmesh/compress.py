"""Weight compression, carried over from The Bat (QuantizationQuantizationizer).

The Bat's measured lesson: ternary weights plus entropy coding are a good
deal on MLPs, codebooks are the safer one on transformers, and most of the
headline ratio claims do not survive a real task. This module keeps the two
honest modes and reports the fidelity that comes with each.

What is kept:

* ternary codes ``{-1, 0, +1}`` with a per-tensor scale,
* magnitude pruning at a target density,
* 2-bit packing and zlib on the code stream,
* an fp16 lossless baseline so a ratio always has a reference,
* cosine similarity and per-tensor error, measured from bytes on disk.

What is not claimed: that a compressed encoder still decodes well. That needs
the real checkpoints and a real evaluation, which needs the licence to use
them. ``bench`` reports the weight-space numbers only.
"""

from __future__ import annotations

import io
import json
import struct
import zlib
from dataclasses import dataclass

import numpy as np

MAGIC = b"MMZ1"
MODES = ("ternary", "sparse", "lossless")


def _pack_ternary(codes: np.ndarray) -> bytes:
    """Four ternary codes per byte (2 bits each, offset by one)."""
    flat = (codes.astype(np.int8) + 1).astype(np.uint8).ravel()
    pad = (-len(flat)) % 4
    if pad:
        flat = np.concatenate([flat, np.zeros(pad, dtype=np.uint8)])
    q = flat.reshape(-1, 4)
    packed = q[:, 0] | (q[:, 1] << 2) | (q[:, 2] << 4) | (q[:, 3] << 6)
    return packed.astype(np.uint8).tobytes()


def _unpack_ternary(blob: bytes, count: int) -> np.ndarray:
    packed = np.frombuffer(blob, dtype=np.uint8)
    q = np.stack([(packed >> s) & 0b11 for s in (0, 2, 4, 6)], axis=1).ravel()[:count]
    return q.astype(np.int8) - 1


def ternary_quantize(w: np.ndarray, density: float = 0.5) -> tuple[np.ndarray, float]:
    """Quantise to {-1, 0, +1}, keeping roughly ``density`` of the weights.

    ``density`` is the share of weights that may be non-zero. The threshold is
    a magnitude quantile, then a single scale per tensor. This is the cheap
    version of The Bat; its per-channel threshold variant is not included
    because it did not rescue the model in that repo's measurements.
    """
    if not 0.0 < density <= 1.0:
        raise ValueError("density must be in (0, 1]")
    flat = np.asarray(w, dtype=np.float32).ravel()
    if flat.size == 0:
        return np.zeros(0, dtype=np.int8), 0.0
    thr = float(np.quantile(np.abs(flat), 1.0 - density))
    mask = np.abs(flat) >= thr
    if not mask.any():
        mask[np.argmax(np.abs(flat))] = True
    scale = float(np.abs(flat[mask]).mean())
    if scale <= 0:
        return np.zeros(flat.size, dtype=np.int8), 0.0
    q = np.clip(np.round(flat / scale), -1, 1).astype(np.int8)
    return np.where(mask, q, 0).astype(np.int8), scale


def _encode_tensor(w: np.ndarray, mode: str, density: float) -> tuple[dict, bytes]:
    w = np.asarray(w, dtype=np.float32)
    head: dict = {"shape": list(w.shape), "n": int(w.size)}
    if mode == "lossless":
        head["fmt"] = "fp16"
        return head, zlib.compress(w.astype(np.float16).tobytes(), 9)

    if mode == "ternary":
        codes, scale = ternary_quantize(w, density)
        head["fmt"] = "ternary"
        head["scale"] = scale
        return head, zlib.compress(_pack_ternary(codes), 9)

    if mode == "sparse":
        flat = w.ravel()
        nz = np.flatnonzero(flat)
        head["fmt"] = "sparse"
        head["count"] = int(nz.size)
        head["n"] = int(w.size)
        if nz.size == 0:
            return head, zlib.compress(b"", 9)
        scale = float(np.abs(flat[nz]).max()) / 127.0 or 1.0
        head["scale"] = scale
        vals = np.clip(np.round(flat[nz] / scale), -127, 127).astype(np.int8)
        pos = nz.astype(np.int64)
        deltas = np.diff(np.concatenate([[0], pos])).astype(np.int32)
        blob = io.BytesIO()
        blob.write(np.int32(pos.size).tobytes())
        blob.write(deltas.tobytes())
        blob.write(vals.tobytes())
        return head, zlib.compress(blob.getvalue(), 9)

    raise ValueError(f"unknown mode {mode!r}; pick one of {MODES}")


def compress_state(
    state: dict[str, np.ndarray], mode: str = "ternary", density: float = 0.5
) -> bytes:
    """Pack a state dict into one archive."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; pick one of {MODES}")
    tensors: list[dict] = []
    payload = bytearray()
    for name in sorted(state):
        head, blob = _encode_tensor(state[name], mode, density)
        head["name"] = name
        head["offset"] = len(payload)
        head["bytes"] = len(blob)
        tensors.append(head)
        payload.extend(blob)
    header = {"mode": mode, "density": density, "tensors": tensors, "payload": len(payload)}
    raw = json.dumps(header, separators=(",", ":")).encode()
    return b"".join([MAGIC, struct.pack("<I", len(raw)), raw, bytes(payload)])


def decompress_state(archive: bytes) -> dict[str, np.ndarray]:
    if archive[:4] != MAGIC:
        raise ValueError("not a mindmesh archive")
    (hlen,) = struct.unpack("<I", archive[4:8])
    header = json.loads(archive[8 : 8 + hlen])
    payload = archive[8 + hlen :]
    out: dict[str, np.ndarray] = {}
    for t in header["tensors"]:
        blob = zlib.decompress(payload[t["offset"] : t["offset"] + t["bytes"]])
        shape = tuple(t["shape"])
        n = int(t["n"])
        fmt = t["fmt"]
        if fmt == "fp16":
            arr = np.frombuffer(blob, dtype=np.float16).astype(np.float32)
        elif fmt == "ternary":
            codes = _unpack_ternary(blob, n)
            arr = codes.astype(np.float32) * float(t["scale"])
        elif fmt == "sparse":
            count = int(t["count"])
            if count == 0:
                arr = np.zeros(n, dtype=np.float32)
            else:
                pos_bytes = 4 + 4 * count
                deltas = np.frombuffer(blob[4:pos_bytes], dtype=np.int32)
                vals = np.frombuffer(blob[pos_bytes : pos_bytes + count], dtype=np.int8)
                idx = np.cumsum(deltas) - 1
                arr = np.zeros(n, dtype=np.float32)
                arr[idx] = vals.astype(np.float32) * float(t["scale"])
        else:  # pragma: no cover - header is ours
            raise ValueError(f"unknown tensor format {fmt!r}")
        out[t["name"]] = arr.reshape(shape)
    return out


@dataclass
class Fidelity:
    mode: str
    original_bytes: int
    archive_bytes: int
    params: int
    bits_per_weight: float
    ratio: float
    cosine: float
    rel_error: float

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "archive_bytes": self.archive_bytes,
            "params": self.params,
            "bits_per_weight": round(self.bits_per_weight, 4),
            "ratio": round(self.ratio, 3),
            "cosine": round(self.cosine, 6),
            "rel_error": round(self.rel_error, 6),
        }


def measure(state: dict[str, np.ndarray], mode: str = "ternary", density: float = 0.5) -> Fidelity:
    """Compress, decompress and compare. Every number comes from real bytes."""
    archive = compress_state(state, mode=mode, density=density)
    restored = decompress_state(archive)
    a = np.concatenate([np.asarray(state[k], dtype=np.float32).ravel() for k in sorted(state)])
    b = np.concatenate([np.asarray(restored[k], dtype=np.float32).ravel() for k in sorted(state)])
    denom = float(np.linalg.norm(a) * np.linalg.norm(b)) or 1.0
    cosine = float(a @ b) / denom
    rel = float(np.linalg.norm(a - b) / (np.linalg.norm(a) or 1.0))
    original = sum(np.asarray(v).nbytes for v in state.values())
    params = int(a.size)
    return Fidelity(
        mode=mode,
        original_bytes=original,
        archive_bytes=len(archive),
        params=params,
        bits_per_weight=8.0 * len(archive) / max(params, 1),
        ratio=original / max(len(archive), 1),
        cosine=cosine,
        rel_error=rel,
    )


def synthetic_encoder_state(seed: int = 0, width: int = 128, layers: int = 6) -> dict[str, np.ndarray]:
    """A state dict shaped like the xtiny encoder.

    Random weights with transformer-like scales. It is not a model, it is a
    size and shape to measure a codec against. ``bench`` says so in its output.
    """
    rng = np.random.default_rng(seed)
    state: dict[str, np.ndarray] = {}
    for layer in range(layers):
        state[f"blocks.{layer}.attn.qkv.weight"] = (
            rng.normal(0.0, 0.02, (3 * width, width)).astype(np.float32)
        )
        state[f"blocks.{layer}.attn.proj.weight"] = (
            rng.normal(0.0, 0.02, (width, width)).astype(np.float32)
        )
        state[f"blocks.{layer}.mlp.fc1.weight"] = (
            rng.normal(0.0, 0.02, (4 * width, width)).astype(np.float32)
        )
        state[f"blocks.{layer}.mlp.fc2.weight"] = (
            rng.normal(0.0, 0.02, (width, 4 * width)).astype(np.float32)
        )
        state[f"blocks.{layer}.norm.weight"] = np.ones(width, dtype=np.float32)
        state[f"blocks.{layer}.norm.bias"] = np.zeros(width, dtype=np.float32)
    state["proj.weight"] = rng.normal(0.0, 0.02, (width, width)).astype(np.float32)
    return state
