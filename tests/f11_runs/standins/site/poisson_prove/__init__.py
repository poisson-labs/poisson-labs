"""A stand-in for the `poisson_prove` package, for F11's tests: the names the open harness and
the lab use, and no more. `Episode`, `chaos.position`, `store.config_hash`, `store.Store` with
`read` and `manifest`. It runs no model. Put first on the import path in place of Prove.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

STAND_IN = True
__version__ = "0.5.0+standin"


@dataclass
class Episode:
    """What a rollout returns (Prove's `episode.py`: `outcome`, `t`, `horizon`, `meta`)."""
    outcome: str
    t: float
    horizon: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)
