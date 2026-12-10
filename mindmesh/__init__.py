"""MindMesh: an on-device brain-computer interface stack.

One pipeline from a brain recording to an action:

    recording -> tokens -> geometry -> decode -> route -> act
                     |                    |
                 compress              seal (consent-bound)

The encoder is Meta's Universal Brain Model when installed. Without it,
everything still runs on a deterministic hashed encoder and synthetic
signals, so the repo is testable on any machine with no download.
"""

__version__ = "0.1.0"

from .signals import DEVICE_RATES, SyntheticSession, scalp_layout  # noqa: F401
from .geometry import GeometryGate, build_graph, edge_features, reconstruct_wedge, wedge_split  # noqa: F401
from .compress import compress_state, decompress_state, ternary_quantize  # noqa: F401
from .router import NeuroRouter, TOOLS  # noqa: F401
from .secure import seal, open_sealed, Consent  # noqa: F401
from .ledger import Ledger  # noqa: F401
from .decode import SleepDecoder, IntentDecoder, band_powers  # noqa: F401
from .pipeline import Pipeline  # noqa: F401

__all__ = [
    "DEVICE_RATES",
    "SyntheticSession",
    "scalp_layout",
    "build_graph",
    "edge_features",
    "reconstruct_wedge",
    "GeometryGate",
    "wedge_split",
    "compress_state",
    "decompress_state",
    "ternary_quantize",
    "NeuroRouter",
    "TOOLS",
    "seal",
    "open_sealed",
    "Consent",
    "Ledger",
    "SleepDecoder",
    "IntentDecoder",
    "band_powers",
    "Pipeline",
]
