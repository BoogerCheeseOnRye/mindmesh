"""Deterministic tool router, carried over from ToolRx.

No model, no network, no key. A request is embedded with feature hashing, each
tool description is embedded the same way, and the cosine decides. Regex
boosts handle the cases a bag of words cannot. The result is auditable: the
same text always picks the same tool.

The catalogue is data, not code: ``catalogue.json`` beside this file holds the
tools and the ten authored queries. Edit that file to add a tool, and pass your
own path to ``load_catalogue`` to run a different surface.

ToolRx measured this and then corrected its own claim: routing cost is linear
in catalogue size, roughly 7 ms for 50 tools on an Atom, not sub-millisecond.
The numbers this module prints are measured here, on this machine.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

DIM = 4096
_WORD = re.compile(r"[a-z0-9_]+")
DEFAULT_CATALOGUE = Path(__file__).with_name("catalogue.json")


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
        # word bigrams keep "sleep stage" apart from "stage" and "sleep"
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

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "triggers": list(self.triggers),
            "boost": self.boost,
            "boost_weight": self.boost_weight,
            "runs_on": self.runs_on,
        }


@dataclass(frozen=True)
class Catalogue:
    """One tool surface: the tools, and the queries used to score them."""

    name: str
    version: int
    tools: tuple[Tool, ...]
    demo_queries: tuple[tuple[str, str], ...]

    def names(self) -> list[str]:
        return [t.name for t in self.tools]

    def by_name(self, name: str) -> Tool:
        for tool in self.tools:
            if tool.name == name:
                return tool
        raise KeyError(name)


def load_catalogue(path: str | Path | None = None) -> Catalogue:
    """Read and check a catalogue file.

    Raises ``ValueError`` on anything that would route badly: a duplicate name, a
    regex that does not compile, or a demo query that expects a tool that is not
    in the catalogue.
    """
    source = Path(path) if path is not None else DEFAULT_CATALOGUE
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("catalogue must be a JSON object")

    tools: list[Tool] = []
    names: set[str] = set()
    for i, item in enumerate(raw.get("tools") or []):
        if not isinstance(item, dict):
            raise ValueError(f"tool {i} is not an object")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"tool {i} needs a name")
        if name in names:
            raise ValueError(f"tool {name!r} appears twice")
        names.add(name)
        description = item.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"tool {name!r} needs a description")
        triggers = item.get("triggers") or []
        if not isinstance(triggers, list) or not all(isinstance(t, str) for t in triggers):
            raise ValueError(f"tool {name!r}: triggers must be a list of strings")
        boost = item.get("boost")
        if boost is not None:
            if not isinstance(boost, str):
                raise ValueError(f"tool {name!r}: boost must be a regex string")
            try:
                re.compile(boost)
            except re.error as exc:
                raise ValueError(f"tool {name!r}: boost does not compile: {exc}") from None
        tools.append(
            Tool(
                name=name,
                description=description,
                triggers=tuple(triggers),
                boost=boost,
                boost_weight=float(item.get("boost_weight", 0.25)),
                runs_on=str(item.get("runs_on", "cpu")),
            )
        )
    if not tools:
        raise ValueError("catalogue needs at least one tool")

    queries: list[tuple[str, str]] = []
    for i, item in enumerate(raw.get("demo_queries") or []):
        if not isinstance(item, dict):
            raise ValueError(f"demo query {i} is not an object")
        query, expects = item.get("query"), item.get("expects")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"demo query {i} needs a query")
        if expects not in names:
            raise ValueError(f"demo query {i} expects {expects!r}, which is not in the catalogue")
        queries.append((query, expects))

    return Catalogue(
        name=str(raw.get("name", "catalogue")),
        version=int(raw.get("version", 1)),
        tools=tuple(tools),
        demo_queries=tuple(queries),
    )


CATALOGUE = load_catalogue()
TOOLS: tuple[Tool, ...] = CATALOGUE.tools
DEMO_QUERIES: tuple[tuple[str, str], ...] = CATALOGUE.demo_queries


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

    @classmethod
    def from_catalogue(cls, path: str | Path, top_k: int = 3) -> "NeuroRouter":
        """Route over the tools in another catalogue file."""
        return cls(tools=load_catalogue(path).tools, top_k=top_k)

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
