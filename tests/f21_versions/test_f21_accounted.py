"""What a run's agent may open and still have a version (AV.77): the files the version covers, what
the run is measured with, what the lab's own tools write, what git does not list, and what is not
opened to be read.

One world for the file, and one run with a scenario for each.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_repos import CODE, PROMPT, put
from f21_world import kept, said

STEPS = {
    "a covered file": "read desk/table.csv",
    "a prompt file": f"read {PROMPT}",
    "the setup file": "read poisson.toml",
    "a judge's module, before the judge": f"read {repos.JUDGE}",
    "a judge's module, after it": f"load judges.tone; read {repos.JUDGE}",
    "a scenario's own file": f"read {repos.CASES['one']}",
    "a scenario's own file, once more": f"read {repos.CASES['one']}",
    "the lab's own folder": "read .poisson/lab/registration.json",
    "the Prove store": "read prove-runs/notes.txt",
    "Break's output folder": "read hunts/found.json",
    "a database in memory": "memory",
    "a file git ignores": "read ignored/secret.txt",
    "a file only written to": f"log {repos.NOBODYS}",
    "a file the run made": "make made/out.txt",
    "a file outside the repository": "read {out}/outside.txt",
    "a folder listed": "ls notes",
    "a file only looked for": "exists notes/readme.txt; exists notes/none.txt",
}


@pytest.fixture(scope="module")
def run(shared: Any, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    out = tmp_path_factory.mktemp("outside")
    (out / "outside.txt").write_text("Outside.\n")

    def judged(doc: dict[str, Any]) -> None:
        doc["rule"].insert(0, {"outcome": "resolved", "when": "custom", "target": "judges.tone:ok"})
        doc["scenarios"][0]["files"] = [repos.CASES["one"]]

    ids = {what: f"w{n}" for n, what in enumerate(STEPS)}
    world = shared(store="prove-runs", change=judged, steps={ids[what]: steps.format(out=out) for what, steps in STEPS.items()},
                   files={"desk/table.csv": "a,b\n", "hunts/found.json": "{}\n", "break.toml": '[output]\nfolder = "hunts"\n',
                          "prove-runs/notes.txt": "Kept beside the runs.\n"})
    for path in (".poisson/lab/registration.json", "prove-runs/notes.txt"):
        repos.git(world.top, "add", "-f", path)
    world.desk.commit()
    put(world.top, "ignored/secret.txt", "Git does not list this.\n")
    record = world.smoke(*ids.values())
    yield SimpleNamespace(world=world, record=record)


@pytest.mark.parametrize("what", STEPS)
def test_av_77_none_of_these_costs_the_version(run: Any, what: str) -> None:
    """AV.77: the run that did all of these has a version."""
    _, reason, files = said(run.record)
    for word in STEPS[what].split("; "):
        path = word.partition(" ")[2]
        if word.startswith(("read ", "make ")):
            assert files is None or path not in files["first"], f"{what} took the version away: {files}"
    kept(run.world, run.record)
    assert reason is None


def test_av_77_the_run_did_open_them(run: Any) -> None:
    """AV.77: the agent did read each file it was asked to, and the version is of the files it was
    given, not of what it wrote."""
    read = {line["path"] for line in run.world.saw("read") if line["bytes"]}
    asked = {word.partition(" ")[2] for steps in STEPS.values() for word in steps.split("; ") if word.startswith("read ")}
    assert {path for path in asked if "{out}" not in path} <= read
    world = run.world
    held = kept(world, run.record)
    assert held["identity"] == rules.expected(world.top, world.desk.doc, (*CODE, "desk/table.csv"), (PROMPT,))
    assert (world.top / "made/out.txt").is_file()
