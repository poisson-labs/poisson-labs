"""A pin's check on the code before: it runs with the folder's setup file, and a side that
could not be run is said to be that.

`poisson pin verify` runs the pinned test on the working tree and on the commit the pin names
as its code before, exported into the job's own folder. A `poisson.toml` that was never
committed is common, and the export of such a commit holds none: the folder's own file is
laid there, as the job that recorded the pin laid it. A before side that still could not be
run decides nothing, and the check never reads it as the pin telling the two apart.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

import pytest

import f17_support as f17
import f17_text as text
from f17_support import sim

pytestmark = [pytest.mark.server, pytest.mark.git, pytest.mark.recorder, pytest.mark.wire]

PIN = "cs-agents-pin-1"
NEW_LEAD = "code before could not run"


def _copied(world: Any) -> dict:
    record = world.pinned()
    done = world.copy_in(record)
    assert done.returncode == 0, done.stderr
    world.hosts.clear()
    return record


def _worded(check: dict) -> str:
    return f17.answer_text(importlib.import_module(text.WORDS).pin_check(check))


def _never_committed(worlds: Any) -> Any:
    """A world whose runs ran on a commit that holds no `poisson.toml`: the file is in the
    developer's folder and was never committed."""
    held: dict[str, str] = {}

    def uncommit(built: Path) -> None:
        repo = built / "repo"
        was = f17.git(repo, "rev-parse", "HEAD")
        f17.git(repo, "rm", "-q", "--cached", "poisson.toml")
        f17.git(repo, "commit", "-q", "-m", "the setup file is not committed")
        held["sha"] = f17.git(repo, "rev-parse", "HEAD")
        assert "poisson.toml" not in f17.git(repo, "ls-tree", "--name-only", held["sha"]).splitlines()
        assert (repo / "poisson.toml").is_file()

        def commits(m: dict) -> None:
            for run in m["prove"]["runs"]:
                if isinstance(run.get("commit"), dict) and run["commit"].get("sha") == was:
                    run["commit"]["sha"] = held["sha"]
            if m["prove"]["baseline"]["commit"].get("sha") == was:
                m["prove"]["baseline"]["commit"]["sha"] = held["sha"]

        f17.edit_manifest(built, commits)

    world = worlds(mutate=uncommit)
    world.old_commit = held["sha"]
    return world


def test_a_pin_whose_code_before_holds_no_setup_file_is_run_with_the_folders_own(worlds: Any) -> None:
    """The commit the pin names holds no `poisson.toml`: the before side is run all the same,
    with the folder's file laid in the export, and the old code is told apart by what it asks."""
    world = _never_committed(worlds)
    record = _copied(world)
    assert record["pin"]["before"]["commit"] == world.old_commit
    job = world.verified(PIN)
    assert job["status"] == "done", world.log(job["name"])
    check = job["check"]
    ran = world.checks_run()
    assert len(ran) == 2, f"the code before was not run: {len(ran)} conversations, before = {check['before']}"
    assert check["here"] == {"holds": True, "message": None}
    assert check["before"]["commit"] == world.old_commit and check["before"]["holds"] is False
    assert text.miss(2, "agent", PIN).fullmatch(check["before"]["message"]), check["before"]["message"]
    assert check["lead"] == "tells them apart"
    left = [f for f in f17.files_under(world.job_folder(job["name"])) if f.endswith(".py") or f.endswith("poisson.toml")]
    assert left == [], "the export was not removed"
    assert f17.git(world.folder, "status", "--porcelain", "--", "poisson.toml").startswith("??"), "the folder's file was touched"


def test_a_code_before_that_cannot_be_run_is_said_as_that_and_never_as_told_apart(worlds: Any) -> None:
    """The code at the pin's commit cannot be loaded at all: the before side could not run. The
    check says so, with no `holds` for that side, and the command's exit is not the one kept
    for a pin that tells the two apart."""
    world = worlds(before="raise ImportError('the code before needs something this machine lacks')\n")
    _copied(world)
    job = world.verified(PIN)
    assert job["status"] == "done", world.log(job["name"])
    check = job["check"]
    assert check["here"] == {"holds": True, "message": None}
    assert check["lead"] != "tells them apart", f"a side that could not run was read as told apart: {check['before']}"
    assert check["lead"] == NEW_LEAD
    assert check["before"]["commit"] == world.old_commit and check["before"]["holds"] is None
    assert "could not be run" in check["before"]["message"], check["before"]["message"]
    said = _worded(check)
    assert said.startswith(f"{NEW_LEAD} {PIN}") and "tells them apart" not in said, said
    assert f"on {world.old_commit[:7]}" in said and "could not be run" in said, said
    assert world.pin(PIN).json["verified"] == NEW_LEAD


def test_the_lead_of_a_before_side_with_no_answer_is_not_told_apart() -> None:
    """By the lead's own rule: a before side that names a commit and neither holds nor fails."""
    pins = importlib.import_module("poisson_labs.server._pins")
    here = {"holds": True, "message": None}
    could_not = {"commit": "0f1e2d3c4b5a69788796a5b4c3d2e1f001234567", "holds": None, "message": "The pinned test could not be run on this code."}
    assert pins.lead_of(here, could_not) == NEW_LEAD
    assert pins.lead_of(here, {**could_not, "holds": False}) == "tells them apart"
    assert pins.lead_of(here, {**could_not, "holds": True}) == "does not tell them apart"
    assert pins.lead_of({"holds": False, "message": "x"}, could_not) == "does not hold here"
    assert pins.lead_of(here, None) == "no code before"


def test_verify_exits_1_for_a_before_side_that_could_not_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """`poisson pin verify` exits 0 for a pin that tells the two apart and for nothing else."""
    import types

    pin_cli = importlib.import_module("poisson_labs.pin_cli")
    check = {"pin": PIN, "lead": NEW_LEAD, "here": {"holds": True, "message": None}, "not_run": None,
             "before": {"commit": "0f1e2d3c4b5a69788796a5b4c3d2e1f001234567", "holds": None,
                        "message": "The pinned test could not be run on this code."}}
    lab = types.SimpleNamespace(post=lambda path, body: types.SimpleNamespace(status=202, body={"name": "cs-agents-pin-check-1"}))
    monkeypatch.setattr(pin_cli, "wait_job", lambda lab_, name: {"name": name, "status": "done", "check": check})
    code, lines = pin_cli.verify(lab, PIN, None)
    flat = " ".join(f"{a}{b}" for a, b in lines)
    assert code == 1 and NEW_LEAD in flat and "tells them apart" not in flat, (code, lines)
