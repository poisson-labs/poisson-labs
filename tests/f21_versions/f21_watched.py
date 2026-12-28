"""One run's version without a server: it is started on a desk as a job starts it, an agent's process
is run under its watch, and it is ended with the rows a test says came back."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import f21_repos as repos
import poisson_labs
from poisson_labs.server import _measured as measured

#: A row whose process says that its list of files is whole, and one of a conversation that ended in an
#: error, which has no word of the harness's.
WHOLE: Mapping[str, Any] = {"meta": {"lab": {"files_seen": True}}}
NO_WORD: Mapping[str, Any] = {"error": True, "meta": {}}

_AGENT = """
import os, sys
{before}
from poisson_labs.harness import seen
seen.start()
sys.path[:0] = {path!r}
import desk.app
seen.entry_from("desk.app")
{code}
"""


class Watched:
    """A run of a desk's folder, or of `commit` in its copy `export`, from its start to its end."""

    def __init__(self, desk: Any, out: Path, *, commit: str | None = None, export: Path | None = None, scenarios: Iterable[str] = ("one",)) -> None:
        self.desk, out = desk, out.resolve()
        values = ", ".join(f'"{one}"' for one in scenarios)
        spec = repos.put(out, "job/spec.toml", f'[axes.scenario]\ntype = "categorical"\nvalues = [{values}]\n')
        self.code = desk.folder if export is None else export / desk.place
        self.version = measured.Version.at_start(desk.folder, desk.folder / "poisson.toml", commit=None if commit is None else {"sha": commit},
                                                 export=export, model=None, spec=spec, watch=out / "job/.watch-run")

    def agent(self, code: str = "", *, before: str = "", path: Iterable[Path] = (), **more: str) -> str:
        """What an agent's process prints that turns the watch on, loads the entry and runs `code`.
        `before` is what ran in it first, and `path` what the setup puts before the folder. Python
        may keep its bytecode, as it does for a person."""
        env = {**os.environ, "PYTHONPATH": str(Path(poisson_labs.__file__).parents[1]), **self.version.environ(), **more}
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        done = subprocess.run([sys.executable, "-c", _AGENT.format(before=before, code=code, path=[*map(str, path), str(self.code)])], cwd=self.desk.top,
                              env=env, capture_output=True, text=True, check=False)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def ended(self, *rows: Mapping[str, Any]) -> tuple[Any, Any, Any]:
        """The digest, the reason there is none, and the files behind it."""
        held = self.version.at_end(list(rows or [WHOLE]))
        version = held["agent_version"]
        return None if version is None else version["digest"], held["not_versioned"], held["not_versioned_files"]


def ran(desk: Any, out: Path, code: str = "", **how: Any) -> tuple[Any, Any, Any]:
    """A whole run of the desk's folder: what its record says once `code` has run in its agent."""
    run = Watched(desk, out)
    said = run.agent(f"{code}\nprint(seen.whole())", **how).splitlines()
    return run.ended(WHOLE if said[-1] == "True" else {"meta": {"lab": {"files_seen": False}}})


def unnamed(*paths: str) -> tuple[Any, Any, Any]:
    """`ended` of a run that opened these files, which nobody named."""
    return None, "files_not_named", {"count": len(paths), "first": sorted(paths)}


__all__ = ["NO_WORD", "WHOLE", "Watched", "ran", "unnamed"]
