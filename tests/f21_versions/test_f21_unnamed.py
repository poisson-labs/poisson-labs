"""A run whose agent used a file of the repository that nobody named (AV.76): however the file was
opened, the run has no agent version and says which file, and with the file named it has one.

One world for the file: one run with a scenario for each way to open a file, and the same run
again once the files are named.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_repos import CODE, PROMPT
from f21_world import kept, said

#: Each way, the file it opens as git has it, and the agent's steps. `{out}` is a folder outside
#: the repository.
WAYS = {
    "an import": ("notes/fresh.py", "load notes.fresh"),
    "an import from saved bytecode": ("notes/again.py", "elsewhere notes.again; load notes.again"),
    "open": ("notes/open.txt", "read notes/open.txt"),
    "os.open": ("notes/by-number.txt", "osread notes/by-number.txt"),
    "a database by its path": ("notes/path.db", "db notes/path.db"),
    "a database by an address": ("notes/address.db", "dburi notes/address.db"),
    "a covered link": ("notes/linked.txt", "read desk/link.txt"),
    "a link pointed there later": ("notes/pointed.txt", "read {out}/pointer; point {out}/pointer notes/pointed.txt; read {out}/pointer"),
    "another letter case": ("notes/case.txt", "read notes/CASE.txt"),
    "another accent form": ("notes/caf\u00e9.txt", "read notes/cafe\u0301.txt"),
    "a helper of the judge's": ("judges/helper.py", "load judges.helper"),
    "an open that is refused": ("notes/there.txt", "create notes/there.txt"),
    "a forked child": ("notes/child.txt", "child notes/child.txt"),
}
#: The ways that need a disk that takes one name for another.
NAMES = {"another letter case": ("a", "A"), "another accent form": ("caf\u00e9", "cafe\u0301")}


def _takes(folder: Path, name: str, other: str) -> bool:
    (folder / name).write_text("")
    return (folder / other).exists()


@pytest.fixture(scope="module")
def runs(shared: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    out = tmp_path_factory.mktemp("outside")
    absent = {way for way, names in NAMES.items() if not _takes(out, *names)}
    ways = {way: held for way, held in WAYS.items() if way not in absent}
    ids = {way: f"w{n}" for n, way in enumerate(ways)}

    def judged(doc: dict[str, Any]) -> None:
        doc["rule"].insert(0, {"outcome": "resolved", "when": "custom", "target": "judges.asks:ok"})

    world = shared(steps={ids[way]: steps.format(out=out) for way, (_, steps) in ways.items()}, change=judged, saves=True, files={
        "judges/asks.py": "from judges import helper\n\n\ndef ok(sample):\n    return helper.SAID == 'ok'\n",
        **{path: "SAID = 'ok'\n" if path.endswith(".py") else "" if path.endswith(".db") else "A line.\n" for path, _ in WAYS.values()}})
    (world.top / "desk/link.txt").symlink_to("../notes/linked.txt")
    (out / "pointer").symlink_to(world.top / "desk/words.py")
    world.desk.commit()
    first = world.smoke(*ids.values())
    (out / "pointer").unlink()
    (out / "pointer").symlink_to(world.top / "desk/words.py")
    paths = sorted(path for path, _ in ways.values())
    world.change(lambda doc: doc["depends"][repos.SYSTEM]["paths"].extend(paths))
    yield SimpleNamespace(world=world, first=first, second=world.smoke(*ids.values()), paths=paths, absent=absent)


def test_av_76_a_file_nobody_named_costs_the_version(runs: Any) -> None:
    """AV.76: the run has no version, for that one reason, with every such file and no other."""
    assert said(runs.first) == (None, "files_not_named", {"count": len(runs.paths), "first": runs.paths})
    entry = runs.world.entry(runs.first)
    assert (entry["agent_version"], entry["not_versioned"]) == (None, "files_not_named")


@pytest.mark.parametrize("way", WAYS)
def test_av_76_each_way_to_open_it_is_seen(runs: Any, way: str) -> None:
    """AV.76: the file is among the run's, as git has its name, whichever way it was opened."""
    if way in runs.absent:
        pytest.skip("this disk tells the two names apart")
    _, reason, files = said(runs.first)
    assert reason == "files_not_named" and WAYS[way][0] in files["first"], files
    assert all(name == unicodedata.normalize("NFC", name) for name in files["first"])


def test_av_76_the_same_run_with_the_files_named(runs: Any) -> None:
    """AV.76: once `poisson.toml` names the files, the same run has a version that covers them."""
    held = kept(runs.world, runs.second)
    world = runs.world
    assert held["identity"] == rules.expected(world.top, world.desk.doc, {*CODE, "desk/link.txt", *runs.paths}, (PROMPT,))
