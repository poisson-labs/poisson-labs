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
import tomllib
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
           "ROUTE", "SETUP_SCHEMA", "digests", "entries_to_choose", "files_of", "is_decision_key", "pending", "propose"]


def is_decision_key(key: Any) -> bool:
    return isinstance(key, str) and (key in FIXED_KEYS or (key.startswith("depends.") and len(key) > len("depends.")))


def propose(folder: str | os.PathLike[str], *, entry: str | None = None) -> dict[str, Any]:
    """The proposal: the whole proposed file with its two `# confirm` markers and an empty
    cap, its four blocks each with the lines it would write and the evidence behind them, whether
    the system can be recorded, the names of the keys a run needs (never a value), and whether
    the read was whole. Where several functions fit as the entry, none is proposed, and each is
    an `entry` finding of the first block; `entry` then names the one a person chose, as that
    finding's value, and the proposal is made for it."""
    found = reads.read(folder, entry=entry)
    return {
        "schema": PROPOSAL_SCHEMA,
        "system": found.name,
        "text": render.text(found),
        "blocks": render.blocks(found),
        "recordable": dict(found.recordable),
        "keys": list(found.keys),
        "read": {"whole": found.whole, "stopped": found.stopped, "limit": LIMIT},
    }


def entries_to_choose(proposal: Any) -> list[dict[str, Any]]:
    """The functions a person chooses the entry from: the first block's `entry` findings, where
    there are several and the proposal took none of them. One entry, or none, is no choice."""
    if not isinstance(proposal, dict):
        return []
    first = next((b for b in proposal.get("blocks") or [] if isinstance(b, dict) and b.get("block") == "system"), {})
    found = [f for f in first.get("findings") or []
             if isinstance(f, dict) and f.get("what") == "entry" and isinstance(f.get("value"), str)]
    lines = [one.split(CONFIRM)[0] for one in str(proposal.get("text") or "").splitlines()]
    try:
        held = tomllib.loads("\n".join(lines))
    except (tomllib.TOMLDecodeError, RecursionError):
        return []
    entry, turns = held.get("entry"), held.get("conversation")
    taken = (entry.get("target") if isinstance(entry, dict) else None) or (turns.get("turn_target") if isinstance(turns, dict) else None)
    return found if len(found) > 1 and taken is None else []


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
