"""What a run measured, written in one place for every kind of job that keeps a run.

    tree           what the code held beyond its commit as the run started, as a digest
                   (`_tools.tree_digest`); a run of an exported commit holds nothing beyond it
    setup_sha256   the digest of the setup file the run loaded
    pinned_date    the one date its conversations ran on
    repos          where each other repository the setup declares stood: `{commit, tree}` by its
                   name, for each that is here and is a checkout
    repeats        for each conversation asked of the run, by its id, how many repeats finished in
                   its emptiest cell: the cells are every combination of the other axes' values

A sweep, a fix check and an experiment each read `at_start` as a run starts and write the run
with `kept`, which cannot be called without it. The rest of a record is the job's to give.

A record says what is known and leaves out what is not: an earlier version's holds fewer keys,
and a missing key is never read as a match. `stands` is the one rule for whether a kept run is
of the code a folder holds now: it needs the commit, the tree, the setup file and the counts.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import _files as files
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire

#: What a run's record says of what it measured, by its keys, in the order they are served.
KEYS = ("tree", "setup_sha256", "pinned_date", "repos", "repeats")
#: The keys without which a record stands for nothing.
NEEDED = ("tree", "setup_sha256", "repeats")


@dataclass(frozen=True)
class Start:
    """What a run is about to measure, read as it starts: its commit, and what the record says
    of the code, the setup file, the date and the other repositories."""

    commit: dict[str, Any] | None
    said: dict[str, Any]


def at_start(folder: Path, setup_file: Path, *, exported: str | None, pinned: str | None) -> Start:
    """Read what a run is about to measure. `folder` is the system's own, `setup_file` the file
    the run will load, and `exported` the commit its code was exported from, or `None` when it
    runs the folder as it stands. The commit and the tree are read together, so that the one is
    never of another moment than the other."""
    if exported is not None:
        commit: dict[str, Any] | None = {"sha": exported, "branch": None, "dirty": False}
        tree: str | None = tools.CLEAN
    else:
        commit = tools.commit(folder)
        tree = tools.tree_digest(folder) if commit is not None else None
    said = {"tree": tree, "setup_sha256": setup_digest(setup_file), "pinned_date": pinned, "repos": other_repos(folder)}
    return Start(commit, {key: value for key, value in said.items() if value is not None})


def setup_digest(setup_file: Path) -> str | None:
    try:
        return hashlib.sha256(setup_file.read_bytes()).hexdigest()
    except OSError:
        return None


def other_repos(folder: Path) -> dict[str, Any] | None:
    """Where each other repository the setup declares stands, by its name, as the registration
    says where it is. One that is not on this machine, or is no checkout with a commit, is not
    named. `None` when there is none to name."""
    try:
        record = setups.read_registration(folder)
    except wire.Refuse:
        return None
    out: dict[str, Any] = {}
    for name, where in sorted(((record or {}).get("repos") or {}).items()):
        if name == (record or {}).get("here"):
            continue
        at = Path(where)
        commit = tools.commit(at) if at.is_dir() else None
        if commit is not None:
            out[name] = {"commit": commit, "tree": tools.tree_digest(at, store=tools.store_of(folder))}
    return out or None


def kept(start: Start, rows: Iterable[Mapping[str, Any]] | None, spec: Path, *, name: str, role: str, prove_run: str, core_sha256: str | None,
         arm: Any, spent_usd: str | None) -> dict[str, Any]:
    """One finished run as its job keeps it. `rows` are the run's conversations as Prove's reader
    gave them, `None` when it could not, and `spec` the sweep file the run was started on."""
    counts = repeats(rows, spec)
    return {"name": name, "role": role, "prove_run": prove_run, "commit": start.commit, "core_sha256": core_sha256, "arm": arm,
            "spent_usd": spent_usd, **start.said, **({} if counts is None else {"repeats": counts})}


def repeats(rows: Iterable[Mapping[str, Any]] | None, spec: Path) -> dict[str, int] | None:
    """How many repeats of each conversation finished in every cell: the count of its emptiest
    one. A conversation with one empty cell has finished none, however many rows it has.
    `None` when the rows or the sweep file cannot be read."""
    from poisson_labs.runs import _spec as specs

    asked = specs.read(spec)
    axes = asked.get("axes") if asked is not None else None
    if rows is None or not isinstance(axes, dict) or "scenario" not in axes:
        return None
    others = {name: [_cell(value) for value in axis["values"]] for name, axis in axes.items() if name != "scenario"}
    held: Counter[tuple[str, ...]] = Counter()
    for row in rows:
        config = row.get("config")
        if isinstance(config, Mapping):
            held[(_cell(config.get("scenario")), *(_cell(config.get(name)) for name in others))] += 1
    cells = list(itertools.product(*others.values()))
    return {one: min((held[(_cell(one), *cell)] for cell in cells), default=0) for one in axes["scenario"]["values"]}


def _cell(value: Any) -> str:
    """An axis value as text, the same for one value however it was read: `1` and `1.0` are one
    number, and `true` is not `1`."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return json.dumps(value, sort_keys=True, default=str)


def stands(run: Any, folder: Path) -> bool:
    """Whether a kept run is of the code the folder holds now: the same commit, nothing else
    beyond it, and the same setup file. A run that lacks any of `NEEDED` stands for nothing, and
    so does one asked about where git cannot say what the folder holds."""
    then = run.get("commit") if isinstance(run, dict) else None
    if not isinstance(then, dict) or not all(run.get(key) for key in NEEDED):
        return False
    now = tools.commit(folder)
    return (now is not None and now["sha"] == then.get("sha") and setup_digest(folder / files.SETUP_NAME) == run["setup_sha256"]
            and tools.tree_digest(folder) == run["tree"])
