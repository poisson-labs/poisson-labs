"""Setting up a person's own repo into `poisson.toml`, and keeping it current.

Two engines the local server binds:

    propose(folder) -> the proposal, `poisson.lab.proposal/1`
    pending(folder, accepted_sha256) -> the changes the repo's evidence proposes now

and `digests(folder)`, each decision key's evidence digest, which the server writes to
`.poisson/lab/basis.json` when the setup file is saved, when a change is accepted, and when
listing the changes writes the citation-only ones.

The read runs nothing of the repo: Python files are parsed with `ast`, data files are read as data,
and the only program started is `git ls-files`, in a checkout. No model, no key, no network. Every
finding cites `path:line`. Nothing here writes `poisson.toml`: only the server's calls do.
"""

from __future__ import annotations

import os
from typing import Any

from . import _drift as drift
from . import _read as reads
from . import _render as render
from ._drift import BASIS_SCHEMA, MEANING, NEVER_ACCEPTED, NOT_PLACED
from . import _listing as listing
from ._listing import LIMIT
from ._read import ROUTE

PROPOSAL_SCHEMA = "poisson.lab.proposal/1"
SETUP_SCHEMA = render.SCHEMA
CONFIRM = render.CONFIRM
BLOCKS = ("system", "scenarios", "outcomes", "cap")
#: The decision keys: how the system is called, its model, the scenarios, what counts as not
#: resolved, the agent's paths, and one per `[depends]` part. Never the cap.
FIXED_KEYS = ("system.entry", "system.model", "scenarios", "outcomes", "agent.paths")

__all__ = ["BASIS_SCHEMA", "BLOCKS", "CONFIRM", "FIXED_KEYS", "MEANING", "NEVER_ACCEPTED", "NOT_PLACED", "PROPOSAL_SCHEMA",
           "ROUTE", "SETUP_SCHEMA", "digests", "files_of", "is_decision_key", "pending", "propose"]


def is_decision_key(key: Any) -> bool:
    return isinstance(key, str) and (key in FIXED_KEYS or (key.startswith("depends.") and len(key) > len("depends.")))


def propose(folder: str | os.PathLike[str]) -> dict[str, Any]:
    """The proposal: the whole proposed file with its two `# confirm` markers and an empty
    cap, its four blocks each with the lines it would write and the evidence behind them, whether
    the system can be recorded, the names of the keys a run needs (never a value), and whether
    the read was whole."""
    found = reads.read(folder)
    return {
        "schema": PROPOSAL_SCHEMA,
        "system": found.name,
        "text": render.text(found),
        "blocks": render.blocks(found),
        "recordable": dict(found.recordable),
        "keys": list(found.keys),
        "read": {"whole": found.whole, "stopped": found.stopped, "limit": LIMIT},
    }


def pending(folder: str | os.PathLike[str], accepted_sha256: str | None) -> list[dict[str, Any]]:
    """Each change `{key, hunk: {old, new} | None, evidence, alters, citation_only}`."""
    return drift.pending(folder, accepted_sha256)


def files_of(folder: str | os.PathLike[str]) -> list[str]:
    """The folder's files as the read lists them (tracked, and untracked but not ignored; in no
    checkout, the folder walked), each a path from the folder, less any file reached through a
    link that leaves the folder. Nothing is opened."""
    return listing.inside(listing.listing(folder))


def digests(folder: str | os.PathLike[str]) -> dict[str, str]:
    """Each decision key's evidence digest, as the repo is read now."""
    return reads.read(folder).digests()
