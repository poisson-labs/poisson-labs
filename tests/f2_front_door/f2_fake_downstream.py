"""A stand-in for `poisson_labs.downstream` (F7), for F2's tests of `doctor` only.

`doctor` is tested with made-up installed packages (`f2_site/sitecustomize.py`), and the real F7
cannot be imported beside a made-up `poisson_graph.downstream`. So in those tests this module
is what `import poisson_labs.downstream` gives. It holds the two of F7's public names that read
what `doctor` reports, with F7's signatures, and reads the same files F7 does, so a
`doctor` that reads the registration through F7 and one that reads the file itself are shown the
same thing. It writes nothing and words nothing.

Like the real F7, it cannot be imported when `poisson_graph.downstream` is not installed.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import poisson_graph.downstream  # noqa: F401  (as the real F7 imports it)

REGISTRATION_FORMAT: str = "poisson.lab.registration/1"


@dataclass(frozen=True, kw_only=True)
class Registration:
    here: str | None
    repos: Mapping[str, str]
    setup_sha256: str | None
    accepted_at: datetime | None


def find_setup(*, project: os.PathLike[str] | str, setup: os.PathLike[str] | str | None) -> Path | None:
    """The setup file: the one named, or `poisson.toml` in the project folder or the nearest
    folder above it, up to the top of the checkout."""
    if setup is not None:
        given = Path(setup)
        return given if given.is_file() else None
    start = Path(project)
    top = next((at for at in (start, *start.parents) if (at / ".git").exists()), None)
    for at in (start, *start.parents):
        if (at / "poisson.toml").is_file():
            return at / "poisson.toml"
        if top is None or at == top:
            break
    return None


def read_registration(setup: os.PathLike[str] | str) -> Registration | None:
    held = Path(setup).parent / ".poisson" / "lab" / "registration.json"
    if not held.is_file():
        return None
    doc = json.loads(held.read_text(encoding="utf-8"))
    at = doc["accepted_at"]
    return Registration(
        here=doc["here"],
        repos=dict(doc["repos"]),
        setup_sha256=doc["setup_sha256"],
        accepted_at=None if at is None else datetime.fromisoformat(at.replace("Z", "+00:00")),
    )
