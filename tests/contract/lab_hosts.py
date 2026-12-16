"""A person's yes to where a setup file's `[[hosts]]` rows send their keys, given for a test.

A plan of a live run is held back until a person has agreed to each row that would send a key
somewhere other than a model provider's own address: a provider's row on any other address,
which in these tests is always a stand-in on this machine, and every tool host's row. At a
terminal that yes is `poisson approve`'s one question. A test that is about something else
gives it here, the way a fixture lays an accepted file: `agree` keeps the agreement where the
lab keeps it, in its home folder, for every such row of the folder's `poisson.toml` as it
stands. `forget` takes it away again, for a test of what happens without one.

Not a test module. It sits beside the loader, which every folder that serves the fixture puts
on its import path, and which is carried whole wherever the loader runs (a team container's
image lane mounts this folder and nothing else of the tests).
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

AT = "2026-11-21T00:00:00Z"


def _setups() -> Any:
    return importlib.import_module("poisson_labs.server._setup")


def asks(text: str) -> list[dict[str, str]]:
    """The rows of a setup text that ask, as an accept takes them back in `agreed_hosts`: what a
    fixture that accepts its file through the API sends with it, as `poisson approve` does."""
    return list(_setups().Setup(text.encode("utf-8")).host_asks())


def agree(home: Path, folder: Path, *, at: str = AT) -> list[dict[str, Any]]:
    """Agree to every row of the folder's setup file that asks, and give what is kept."""
    setups = _setups()
    setup = setups.read(Path(folder))
    asks = setup.host_asks() if setup is not None and setup.table is not None else []
    rows = [{**ask, "at": at, "by": None} for ask in asks]
    Path(home).mkdir(parents=True, exist_ok=True)
    setups.write_hosts_agreed(Path(home), Path(folder), rows)
    return rows


def accept(home: Path, folder: Path, *, at: str = AT) -> None:
    """Accept the folder's setup file as it stands, as a person does at `poisson approve`: the
    lab keeps that in its home folder too, and reads it nowhere else once a system is
    registered. For a fixture that writes the file again under a running server and means it
    accepted; a file laid before the server first reads the system needs none of this."""
    setups = _setups()
    setup = setups.read(Path(folder))
    assert setup is not None, f"no setup file in {folder}"
    Path(home).mkdir(parents=True, exist_ok=True)
    setups.write_setup_accepted(Path(home), Path(folder), setup.sha256, at)


def forget(home: Path, folder: Path) -> None:
    """Take away every agreement kept for the folder."""
    _setups().hosts_agreed_path(Path(home), Path(folder)).unlink(missing_ok=True)
