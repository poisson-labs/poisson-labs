"""The open harness: the one rollout every sweep the lab starts runs.

A job's `spec/rollout.py` is one statement, `rollout = build_rollout(<setup path>,
repo=<code folder>)`. The rollout runs one conversation of the setup's entry on a scenario's
input, with the simulated customer the setup names, through the lab's gateway, and decides the
outcome by the setup's rules, in code.

Importing this package loads the standard library alone. Prove, OpenTelemetry and the model
clients are imported when a rollout is built, in the process that runs the conversations.
`poisson_labs.harness.setup` reads a setup file with the standard library alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .lifecycle import Rollout

__all__ = ["build_rollout"]


def build_rollout(setup_path: Path | str, *, repo: Path | str | None = None) -> Rollout:
    """The rollout `(cfg, seed) -> Episode` for the setup file at `setup_path`, its code read
    from `repo` (the folder the file is in when none is given). Building it reads no gateway
    address and imports none of the system's code. The process is prepared once, at its first
    conversation: the network guard, the placeholder keys, the routes to the gateway, the entry
    imported."""
    from . import generic

    return generic.build_rollout(Path(setup_path), repo=Path(repo) if repo is not None else None)
