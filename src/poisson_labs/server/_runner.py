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
    said = tools.git(folder, "log", "-1", "--format=%cI", "--", files.SETUP_NAME)
    if said is None or not said.strip():
        return None
    try:
        when = datetime.fromisoformat(said.strip())
    except ValueError:
        return None
    return wire.utc(when.astimezone(UTC))


def as_committed(folder: Path) -> bool:
    """Whether `poisson.toml` in the working tree is the file of the last commit, byte for byte."""
    said = tools.git(folder, "status", "--porcelain", "--", files.SETUP_NAME)
    return said is not None and not said.strip() and committed_at(folder) is not None


def agree_committed_rows(lab: Any, folder: Path, setup: Any, when: str) -> None:
    """On a runner nobody is there to be asked where a key may be sent, and the home that would
    hold an agreement is new each run: the `[[hosts]]` rows of the committed setup file are
    agreed by its being committed, as the file itself is accepted. Rows already agreed stay as
    they are."""
    stands = setups.hosts_agreed_now(setup, setups.read_hosts_agreed(lab.home, folder))
    fresh = [{**row, "at": when, "by": ACTION} for row in setup.host_asks()
             if not any(setups._same_row(row, held) for held in stands)]
    if fresh:
        setups.write_hosts_agreed(lab.home, folder, [*stands, *fresh])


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
    if when is not None:
        # A committed file is accepted by being committed, at its commit's time. The home is
        # written first: it is what a plan reads, and it is kept where the checkout's
        # `.poisson/lab/` is not the lab's to write.
        setups.write_setup_accepted(lab.home, folder, setup.sha256, when)
        if as_committed(folder):
            agree_committed_rows(lab, folder, setup, when)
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
