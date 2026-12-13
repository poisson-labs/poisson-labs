"""A system on a team's own runner: `actions/checkout` removes every untracked and
ignored file before each run, so nothing the lab keeps for a system the `action` client
registered can live in the checkout.

1. Its Prove store is under the home folder, `<home>/stores/<slug>/`, and the server passes it
   to Prove with `--store` as always.
2. `POST /systems` from the `action` client writes the registration and the run layer afresh
   from the store before it answers, so the downstream layer's "not seen in recorded runs" is
   true on the first question of a run.
3. On a runner the registration's `accepted_at` is the commit time of the last commit that
   changed `poisson.toml`: a setup file is accepted by being committed.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import _files as files
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire

ACTION = "action"


def store(home: Path, slug: str) -> Path:
    return home / "stores" / slug


def load(lab: Any) -> None:
    """At start: every system whose store is under the home folder keeps it there."""
    for slug, folder in lab.folders().items():
        held = store(lab.home, slug)
        if held.is_dir():
            tools.keep_store(folder, held)


def committed_at(folder: Path) -> str | None:
    """The commit time of the last commit that changed `poisson.toml`, in UTC."""
    try:
        ran = tools.run(tools.GIT, ["log", "-1", "--format=%cI", "--", files.SETUP_NAME], folder)
    except wire.Refuse:
        return None
    if ran.code != 0 or not ran.out.strip():
        return None
    try:
        when = datetime.fromisoformat(ran.out.strip())
    except ValueError:
        return None
    return wire.utc(when.astimezone(UTC))


def registered(lab: Any, slug: str, folder: Path) -> None:
    """`POST /systems` from the `action` client: the store under the home, then the registration
    and the run layer written afresh. A folder whose `.poisson/lab/` is not the lab's is left as
    it is."""
    held = store(lab.home, slug)
    held.mkdir(mode=0o700, parents=True, exist_ok=True)
    tools.keep_store(folder, held)
    setup = setups.read(folder)
    if setup is None:
        return
    try:
        record = setups.read_registration(folder)
    except wire.Refuse:
        record = None
    when = committed_at(folder)
    try:
        if when is not None:
            setups.write_registration(folder, record, setup_sha256=setup.sha256, accepted=when)
        else:
            setups.write_registration(folder, record, setup_sha256=setup.sha256)
    except (OSError, wire.Refuse):
        return
    if lab.worker is None:
        return
    from poisson_labs.runs import _spec as specs

    doc = specs.read(folder / files.SETUP_NAME) or {}
    lab.worker._layer(slug, folder, doc, held, lab.now())
