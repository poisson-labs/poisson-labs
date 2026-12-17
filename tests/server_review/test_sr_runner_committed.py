"""On a team's runner the setup file is accepted by being committed, and only the committed
file is: the file in the working tree is held to the bytes of the last commit.

The pull request check registers the checkout as the `action` client in a home that is new
each run. A `poisson.toml` a step of the workflow edited after the checkout is not the file
anybody committed, whatever git's index is told to say of it: it is not accepted, and no
`[[hosts]]` row of it is agreed.
"""

from __future__ import annotations

import importlib
import re
import shutil
from pathlib import Path
from typing import Any

import f11_system as system
import lab_hosts
import pp_support as pp

EDIT = "\n# edited by a step of the workflow\n"


def _world(worlds: Any) -> Any:
    return worlds(system_options={"scenarios": pp.scenarios(pp.A)})


def _plan(api: Any, slug: str) -> dict:
    reply = api.post(f"/systems/{slug}/plans", {"where": "this_machine", "kind": "smoke", "scenarios": [pp.A], "cap_usd": "5.00"})
    assert reply.status == 201, (reply.status, reply.json)
    return reply.json


def _reason(plan: dict) -> str | None:
    return (plan.get("not_ready") or {}).get("reason")


def _kept(home: Path, folder: Path) -> list[dict]:
    return importlib.import_module("poisson_labs.server._setup").read_hosts_agreed(home, folder)


def _checkout(world: Any, tmp_path: Path, name: str, *, commit: bool) -> Path:
    """A copy of the system's checkout under another name, which this machine's home knows
    nothing of, as a runner's fresh checkout: its setup file names the new system, and that
    change is committed or left in the working tree."""
    folder = tmp_path / name
    shutil.copytree(world.folder, folder, symlinks=True)
    shutil.rmtree(folder / ".poisson", ignore_errors=True)
    setup = folder / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    renamed = re.sub(rf"(?<![A-Za-z0-9_-]){re.escape(world.sys)}(?![A-Za-z0-9_-])", name, text)
    assert renamed != text, "the system's name is not in its setup file as the test expects"
    setup.write_text(renamed, encoding="utf-8")
    if commit:
        system.git(folder, "add", "poisson.toml")
        system.git(folder, "commit", "-q", "-m", "name the system")
    assert (system.git(folder, "status", "--porcelain", "--", "poisson.toml") == "") is commit
    return folder


def test_on_a_runner_the_committed_file_untouched_is_accepted_at_its_commits_time(worlds: Any, tmp_path: Path) -> None:
    """What holds already: a fresh checkout whose `poisson.toml` is the committed file is
    accepted by the registration, at the time of the commit that last changed it, and its rows
    are agreed."""
    world = _world(worlds)
    folder = _checkout(world, tmp_path, "fresh", commit=True)
    action = world.api.with_(client="action")
    slug = action.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    committed = system.git(folder, "log", "-1", "--format=%cI", "--", "poisson.toml")
    accepted_at = action.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"]
    assert accepted_at is not None and accepted_at[:19] == committed[:19].replace("+00:00", ""), (accepted_at, committed)
    assert _reason(_plan(action, slug)) not in ("setup_unaccepted", "hosts_unagreed")
    assert _kept(world.home, folder) != []


def test_on_a_runner_a_file_edited_after_the_checkout_is_not_accepted(worlds: Any, tmp_path: Path) -> None:
    """A fresh checkout whose `poisson.toml` was changed after the checkout: the registration
    accepts nothing and agrees to nothing, and the check's plan says nobody accepted the file."""
    world = _world(worlds)
    folder = _checkout(world, tmp_path, "edited", commit=False)
    action = world.api.with_(client="action")
    slug = action.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    assert action.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"] is None, "an edited file was accepted as the committed one"
    plan = _plan(action, slug)
    assert plan["ready"] is False and _reason(plan) == "setup_unaccepted", plan.get("not_ready")
    assert _kept(world.home, folder) == []
    # Registered again, as each run of the check does: still nothing.
    assert action.post("/systems", {"dir": str(folder)}).status == 200
    assert _reason(_plan(action, slug)) == "setup_unaccepted" and _kept(world.home, folder) == []


def test_on_a_runner_an_edit_git_is_told_not_to_look_at_is_not_accepted_either(worlds: Any, tmp_path: Path) -> None:
    """The same edit with the index told to assume the file unchanged, so `git status` lists
    nothing: the working tree's bytes are still not the commit's. The file is not accepted, and
    the address its edited row would send a key to is agreed by nobody."""
    world = _world(worlds)
    folder = _checkout(world, tmp_path, "hidden", commit=True)
    setup = folder / "poisson.toml"
    text = setup.read_text(encoding="utf-8")
    moved = text.replace(world.provider.url(), "http://127.0.0.1:9", 1)
    assert moved != text, "the provider's address is not in the setup file as the test expects"
    setup.write_text(moved + EDIT, encoding="utf-8")
    system.git(folder, "update-index", "--assume-unchanged", "poisson.toml")
    assert system.git(folder, "status", "--porcelain") == "", "the test's premise: git status lists no change"
    action = world.api.with_(client="action")
    slug = action.post("/systems", {"dir": str(folder)}).must_be(201).json["name"]
    assert _kept(world.home, folder) == [], "a row of a file nobody committed was agreed"
    assert action.get(f"/systems/{slug}/setup").must_be(200).json["accepted_at"] is None
    assert _reason(_plan(action, slug)) == "setup_unaccepted"


def test_on_a_runner_a_hidden_edit_of_an_accepted_systems_file_agrees_to_no_row(worlds: Any) -> None:
    """A system this home already holds, its agreements gone as on a new runner, its file
    edited and hidden from `git status`: the registration agrees to no row. With the committed
    bytes put back the plan asks about the rows, as it does wherever nobody agreed."""
    world = _world(worlds)
    lab_hosts.forget(world.home, world.folder)
    setup = world.folder / "poisson.toml"
    committed = setup.read_bytes()
    setup.write_bytes(committed + EDIT.encode("utf-8"))
    world.git("update-index", "--assume-unchanged", "poisson.toml")
    assert world.git("status", "--porcelain", "--", "poisson.toml") == ""
    action = world.api.with_(client="action")
    assert action.post("/systems", {"dir": str(world.folder)}).status == 200
    assert _reason(_plan(action, world.sys)) == "setup_unaccepted"
    assert _kept(world.home, world.folder) == []
    setup.write_bytes(committed)
    assert _reason(_plan(action, world.sys)) == "hosts_unagreed"
