"""The system of a folder, as sending sees it: which it is, and which folder a person's yes is for.

The folder is the real path of the one that holds the `poisson.toml` found, here or above, and the
number the filesystem gives it. It is a system only where one of the local server's own pointers, on
this machine and outside the folder, names that same path; the pointer's name is the system's. So
nothing a cloned or unpacked folder holds can make it another folder's system. The demo's is none:
nothing of the demo is ever sent."""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_labs.cloud._clean import clean

#: What Poisson Cloud takes as a system's id.
_ID = re.compile(r"[A-Za-z0-9._-]{1,80}")
#: Shown where the file names no id.
_NO_ID = "(none)"
CANNOT_TAKE = """Poisson Cloud cannot take this system id: it allows letters, digits, dots, underscores and
dashes, 80 at most. Change [system] id in poisson.toml, once, with your team: it is this
agent's name on every machine."""


@dataclass(frozen=True)
class System:
    """One folder's system.

    name        its name on this machine, which the local server is asked with.
    folder      the folder's real path.
    folder_id   the folder's number on disk, as text.
    file        what its `poisson.toml` holds, or `None` where that cannot be read.
    """

    name: str
    folder: Path
    folder_id: str
    file: dict[str, Any] | None

    def _said(self, key: str) -> str | None:
        table = (self.file or {}).get("system")
        held = table.get(key) if isinstance(table, dict) else None
        return held if isinstance(held, str) else None

    @property
    def id(self) -> str | None:
        """The `[system] id` as the file has it. It is never shown as it is."""
        return self._said("id")

    @property
    def title(self) -> str | None:
        """The `[system] name` as the file has it."""
        return self._said("name")

    @property
    def taken(self) -> bool:
        """Whether Poisson Cloud can take that id."""
        return self.id is not None and _ID.fullmatch(self.id) is not None

    @property
    def send(self) -> bool:
        """Whether the file's `[cloud] send` is on. A send asks the local server too."""
        return self._cloud().get("send") is True

    @property
    def names(self) -> tuple[str, Any]:
        """How the file says tool names are written: `clear`, or `keyed` and the variable their key is in."""
        return ("keyed", self._cloud().get("key_env")) if self._cloud().get("tool_names") == "keyed" else ("clear", None)

    def _cloud(self) -> dict[str, Any]:
        cloud = (self.file or {}).get("cloud")
        return cloud if isinstance(cloud, dict) else {}

    @property
    def shown(self) -> str:
        return clean(self.name)

    @property
    def shown_id(self) -> str:
        return _NO_ID if self.id is None else clean(self.id)

    @property
    def whose(self) -> str:
        """`cs-agents'`, `desk's`."""
        return self.shown + ("'" if self.shown.endswith("s") else "'s")

    def two_lines(self) -> str:
        """What an admin adds the system in Poisson Cloud with."""
        return f"  system id     {self.shown_id}\n  name          {self.shown}"


def here(start: str | None = None) -> System | None:
    """The system of this folder, or of the nearest above up to the top of the checkout. A path is
    walked by its names, as every command that looks for the file does."""
    from poisson_labs import cli

    try:
        setup = cli._find_setup(os.path.abspath(start if start is not None else os.getcwd()))
        return None if setup is None else of(Path(os.path.realpath(setup)).parent)
    except (OSError, ValueError):
        return None


def home() -> Path:
    """The lab's home, by the real path the variable leads to: the very one the local server is found under,
    so that the names it registered, and the system of a folder with them, are looked for nowhere else."""
    from poisson_labs import client

    given = os.environ.get(client.HOME_VARIABLE)
    return Path(os.path.realpath(given)) if given else client.home_folder()


def of(folder: Path) -> System | None:
    """The system this very folder is, by its real path."""
    from poisson_labs import demo

    try:
        name = _registered(home(), folder)
        if name is None or demo.record_path(folder).is_file():
            return None
        number = str(os.stat(folder).st_ino)
    except (OSError, ValueError):
        return None
    try:
        file = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        file = None
    return System(name, folder, number, file)


def _registered(home: Path, folder: Path) -> str | None:
    """The name under which one of the local server's pointers has this folder."""
    for file in sorted(home.joinpath("systems").glob("*.json")):
        try:
            held = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        where = held.get("folder") if isinstance(held, dict) and held.get("schema") == "poisson.lab.system_pointer/1" else None
        if isinstance(where, str) and os.path.isabs(where) and os.path.realpath(where) == str(folder):
            return file.stem
    return None
