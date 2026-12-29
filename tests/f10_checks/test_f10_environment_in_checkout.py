"""A Python environment in the runner's checkout does not end a check, and nothing else gets by.

A workflow may make its environment in the checkout before the check runs. `python -m venv` on
Python 3.11 and 3.12 tells git nothing of the folder it makes, so git lists it. It is no part of
the commit's code and no edit. Whatever else git lists still ends the check before a plan is
made: a new file, a changed one, a deleted one, and a folder that only looks like an environment.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
from test_f10_run import wrong_commit

pytestmark = pytest.mark.git


def environment(at: Path) -> Path:
    """A real environment, as Python 3.11 and 3.12 make one: with no word to git."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(at)], check=True, capture_output=True)
    (at / ".gitignore").unlink(missing_ok=True)          # Python 3.13 writes one
    package = next(at.glob("lib/python*/site-packages")) / "some_package"
    package.mkdir()
    (package / "__init__.py").write_text("VALUE = 1\n", encoding="utf-8")
    return at


def went_on(scene: s.Scene, done: s.Done) -> None:
    last = done.last(s.CONTEXT)
    assert last["description"].startswith("worse: "), (last, done.out[-1500:])
    assert len(scene.started) == 1 and done.code == 0


# ---------------------------------------------------------------- an environment is no edit

@pytest.mark.parametrize("where", [".venv", "env with a space", "tools/python/env"])
def test_an_environment_in_the_checkout_does_not_end_the_check(scene: s.Scene, where: str) -> None:
    environment(scene.runner.ws / where)
    assert s.porcelain(scene.runner.ws), "git does not list the environment, so this shows nothing"
    went_on(scene, scene.run())


def test_two_environments_do_not_end_it_either(scene: s.Scene) -> None:
    environment(scene.runner.ws / ".venv")
    environment(scene.runner.ws / "agent" / "env")
    went_on(scene, scene.run())


def test_an_environment_does_not_end_a_baseline(scene: s.Scene) -> None:
    scene.runner.dispatch("baseline")
    environment(scene.runner.ws / ".venv")
    done = scene.run()
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success" and len(scene.started) == 1, done.out[-1500:]


@pytest.mark.server
def test_on_the_labs_own_server_a_baseline_and_a_check_are_made_beside_an_environment(world: Any) -> None:
    """The whole way: the baseline's run is of the commit with nothing changed, so the check of a
    pull request can use it, and the check ends in a verdict."""
    head = world.branch()
    world.runner.dispatch("baseline")
    environment(world.folder / ".venv")
    done = world.runner.run()
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success", done.out[-1500:]
    world.runner.run_id += 1
    world.runner.pull_request(s.BRANCH)                   # a new job's checkout is cleaned first
    environment(world.folder / ".venv")
    done = world.runner.run(timeout=180)
    assert done.last(s.CONTEXT)["description"].startswith("worse: "), (done.last(s.CONTEXT), done.out[-1500:])
    assert done.last(s.CONTEXT)["sha"] == head


# ---------------------------------------------------------------- anything else is

def new_file(ws: Path) -> None:
    (ws / "agent" / "extra_tools.py").write_text("EXTRA = True\n", encoding="utf-8")


def new_folder(ws: Path) -> None:
    (ws / "more" / "deep").mkdir(parents=True)
    (ws / "more" / "deep" / "tools.py").write_text("EXTRA = True\n", encoding="utf-8")


def changed(ws: Path) -> None:
    file = ws / "agent" / "tools.py"
    file.write_text(file.read_text(encoding="utf-8") + "\nEDITED = True\n", encoding="utf-8")


def deleted(ws: Path) -> None:
    (ws / "agent" / "tools.py").unlink()


def staged(ws: Path) -> None:
    new_file(ws)
    s.git(ws, "add", "agent/extra_tools.py")


def staged_in_one(ws: Path) -> None:
    """A file git was told of is the next commit's, also in an environment."""
    package = next(environment(ws / "env").glob("lib/python*/site-packages")) / "some_package"
    s.git(ws, "add", "-f", (package / "__init__.py").relative_to(ws).as_posix())


def named_as_one(ws: Path) -> None:
    """The name of an environment, and none of what makes one."""
    (ws / "venv" / "lib").mkdir(parents=True)
    (ws / "venv" / "lib" / "tools.py").write_text("EXTRA = True\n", encoding="utf-8")


def marked_as_one(ws: Path) -> None:
    """Python's mark in a folder of source, with no Python in it."""
    (ws / "helpers").mkdir()
    (ws / "helpers" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (ws / "helpers" / "tools.py").write_text("EXTRA = True\n", encoding="utf-8")


def made_over_source(ws: Path) -> None:
    """An environment made in a folder the commit holds files of, and a new file beside those."""
    environment(ws / "agent")
    new_file(ws)


PLANTED: dict[str, Callable[[Path], None]] = {
    "a new source file": new_file, "a new folder of source": new_folder, "a changed file": changed, "a deleted file": deleted,
    "a new file git was told of": staged, "a file of an environment that git was told of": staged_in_one,
    "a folder named as an environment": named_as_one,
    "a folder with only an environment's mark": marked_as_one, "an environment made in a folder of source": made_over_source,
}


@pytest.mark.parametrize("beside", [False, True], ids=["alone", "beside an environment"])
@pytest.mark.parametrize("what", sorted(PLANTED))
def test_anything_else_in_the_checkout_still_ends_the_check(scene: s.Scene, what: str, beside: bool) -> None:
    if beside:
        environment(scene.runner.ws / ".venv")
    PLANTED[what](scene.runner.ws)
    wrong_commit(scene, scene.run())


def test_a_new_file_ends_the_check_where_git_is_set_to_list_none(scene: s.Scene) -> None:
    """`status.showUntrackedFiles` is the machine's own setting; what a check measures is not."""
    s.git(scene.runner.ws, "config", "status.showUntrackedFiles", "no")
    new_file(scene.runner.ws)
    wrong_commit(scene, scene.run())


def test_an_environment_that_holds_a_systems_folder_hides_nothing_of_that_system(scenes: Any) -> None:
    """Two systems, one in a folder that is an environment too: for the other system that folder
    is only an environment, and the new file in it is still the first one's code."""
    scene = scenes(workflow=s.workflow_text(systems=".:billing"))
    ws = scene.runner.ws
    environment(ws / "billing")
    (ws / "billing" / "poisson.toml").write_text((ws / "poisson.toml").read_text(encoding="utf-8").replace('"cs-agents"', '"cs-billing"'),
                                                 encoding="utf-8")
    (ws / "billing" / "tools.py").write_text("EXTRA = True\n", encoding="utf-8")
    done = scene.run()
    assert scene.planned == [] and scene.started == [] and done.code == 1
    assert {one["state"] for one in done.statuses} == {"error"}
