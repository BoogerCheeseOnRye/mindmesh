"""Deterministic tool router, carried over from ToolRx.

No model, no network, no key. A request is embedded with feature hashing, each
tool description is embedded the same way, and the cosine decides. Regex
boosts handle the cases a bag of words cannot. The result is auditable: the
same text always picks the same tool.

ToolRx measured this and then corrected its own claim: routing cost is linear
in catalogue size, roughly 7 ms for 50 tools on an Atom, not sub-millisecond.
The numbers this module prints are measured here, on this machine.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass, field

DIM = 4096
_WORD = re.compile(r"[a-z0-9_]+")


def _tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower().replace("-", " ").replace("/", " "))


def embed(text: str, dim: int = DIM) -> "list[float]":
    """Feature hashing with a signed hash, L2 normalised."""
    vec = [0.0] * dim
    toks = _tokens(text)
    if not toks:
        return vec
    for tok in toks:
        h = hashlib.blake2b(tok.encode(), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        sign = 1.0 if h[4] & 1 else -1.0
        vec[idx] += sign
    for a, b in zip(toks, toks[1:]):
        h = hashlib.blake2b(f"{a}_{b}".encode(), digest_size=8).digest()
        idx = int.from_bytes(h[:4], "little") % dim
        vec[idx] += 0.5 * (1.0 if h[4] & 1 else -1.0)
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: "list[float]", b: "list[float]") -> float:
    return sum(x * y for x, y in zip(a, b))


@dataclass
class Tool:
    name: str
    description: str
    triggers: tuple[str, ...] = ()
    boost: str | None = None
    boost_weight: float = 0.25
    runs_on: str = "cpu"

    def document(self) -> str:
        return " ".join([self.name.replace("_", " "), self.description, " ".join(self.triggers)])


# The catalogue is the BCI surface: what a cockpit, a clinician tool or an
# agent can ask this stack to do.
TOOLS: tuple[Tool, ...] = (
    Tool(
        "embed_recording",
        "Turn a brain recording into encoder tokens for any downstream head.",
        ("embed", "tokens", "features", "encode", "eeg", "meg"),
        boost=r"\b(embed|tokeni[sz]e|features?)\b",
    ),
    Tool(
        "decode_sleep",
        "Classify the current sleep stage: wake, light, deep or rem.",
        ("sleep", "stage", "night", "hypnogram", "wake", "rem", "deep"),
        boost=r"\b(sleep|stage|hypnogram|rem)\b",
    ),
    Tool(
        "decode_intent",
        "Decode a motor intent (rest, left, right) for a control loop.",
        ("intent", "motor", "imagery", "left", "right", "control", "cursor"),
        boost=r"\b(intent|imagery|cursor|control)\b",
    ),
    Tool(
        "reconstruct_channels",
        "Fill channels from their neighbours with the geometry probe, and report R2.",
        ("reconstruct", "fill", "missing", "bad channel", "inpaint", "wedge"),
        boost=r"\b(reconstruct|inpaint|missing|bad)\b",
    ),
    Tool(
        "denoise_recording",
        "Reduce 1/f noise and line noise before embedding.",
        ("denoise", "noise", "clean", "filter", "artifact"),
        boost=r"\b(denoise|artifact|noise)\b",
    ),
    Tool(
        "compress_encoder",
        "Compress encoder weights to ternary or sparse for a small on-device model and report the ratio and fidelity.",
        (
            "compress",
            "quantise",
            "quantize",
            "ternary",
            "prune",
            "size",
            "small",
            "phone",
            "mobile",
            "memory",
            "on device",
        ),
        boost=r"\b(compress|quantis|quantiz|prune|ternary|small|phone|mobile|memory|bytes)\b",
    ),
    Tool(
        "export_consent",
        "Seal a recording with its consent record so it can only be opened for that purpose.",
        ("consent", "seal", "encrypt", "privacy", "export", "share", "gdpr"),
        boost=r"\b(consent|seal|encrypt|privacy|export)\b",
    ),
    Tool(
        "calibrate_session",
        "Run a short calibration and report per-channel signal quality.",
        ("calibrate", "setup", "quality", "impedance", "session"),
        boost=r"\b(calibrat|impedance|setup)\b",
    ),
    Tool(
        "stream_cockpit",
        "Open the live 3D cockpit view of the current session.",
        ("cockpit", "view", "visualise", "visualize", "stream", "three d"),
        boost=r"\b(cockpit|visualis|visualiz|stream)\b",
    ),
    Tool(
        "benchmark_geometry",
        "Run the held-out wedge ablation for the channel graph.",
        ("benchmark", "ablation", "wedge", "geometry", "graph", "r2"),
        boost=r"\b(ablation|wedge|benchmark|r2)\b",
    ),
)


# Ten authored queries, used by the bench and the cockpit's recorded replay.
# Each one names the tool a person would expect. Rewrite them and the recall
# number moves; that is the point of keeping them in one place.
DEMO_QUERIES: tuple[tuple[str, str], ...] = (
    ("what sleep stage is this", "decode_sleep"),
    ("fill the bad channel from its neighbours", "reconstruct_channels"),
    ("make the encoder small enough for a phone", "compress_encoder"),
    ("seal this recording and share it", "export_consent"),
    ("open the 3d cockpit view", "stream_cockpit"),
    ("run the wedge ablation and report r2", "benchmark_geometry"),
    ("turn the recording into tokens", "embed_recording"),
    ("which way is the cursor going", "decode_intent"),
    ("clean up line noise first", "denoise_recording"),
    ("check impedance before we start", "calibrate_session"),
)


@dataclass
class RouteResult:
    query: str
    selected: list[tuple[str, float]]
    confidence: float
    margin: float
    latency_micros: float
    catalog_size: int

    def as_dict(self) -> dict:
        return {
            "query": self.query,
            "selected": [{"tool": n, "score": round(s, 4)} for n, s in self.selected],
            "confidence": round(self.confidence, 4),
            "margin": round(self.margin, 4),
            "latency_micros": round(self.latency_micros, 1),
            "catalog_size": self.catalog_size,
        }


@dataclass
class NeuroRouter:
    """Pick the few tools that matter, offline, in a few hundred microseconds."""

    tools: tuple[Tool, ...] = TOOLS
    top_k: int = 3
    _vecs: dict[str, list[float]] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._vecs = {t.name: embed(t.document()) for t in self.tools}

    def route(self, query: str, top_k: int | None = None) -> RouteResult:
        k = max(1, min(top_k or self.top_k, len(self.tools)))
        start = time.perf_counter()
        qv = embed(query)
        scored: list[tuple[str, float]] = []
        for tool in self.tools:
            score = cosine(qv, self._vecs[tool.name])
            if tool.boost:
                hits = len(re.findall(tool.boost, query.lower()))
                if hits:
                    score += tool.boost_weight * min(hits, 2)
            scored.append((tool.name, score))
        scored.sort(key=lambda p: (-p[1], p[0]))
        chosen = scored[:k]
        latency = (time.perf_counter() - start) * 1e6
        conf = chosen[0][1] if chosen else 0.0
        margin = (chosen[0][1] - chosen[1][1]) if len(chosen) > 1 else conf
        return RouteResult(
            query=query,
            selected=chosen,
            confidence=max(0.0, conf),
            margin=max(0.0, margin),
            latency_micros=latency,
            catalog_size=len(self.tools),
        )

    def route_many(self, queries: list[str]) -> list[RouteResult]:
        return [self.route(q) for q in queries]
