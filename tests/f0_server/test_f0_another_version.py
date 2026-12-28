"""After an upgrade the lab's local server is still the one the release before started.

`poisson up`, and each command that starts the server for a person, moves it to the version that is
installed and says so. With a run going on it is left as it is, and the line says what to do when
the run ends. The other version here is this source with another `__version__`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import poisson_labs
from poisson_labs.server import _files as files

from f0_support import Box, Lab, answers, free_port, said, shared_support, wait

OLD = "0.0.9"
NOW = poisson_labs.__version__
MOVED = f"The lab's server was still version {OLD}. It now runs {NOW}."
LEFT = f"The lab's server is still version {OLD} and a run is going on. When the run ends: poisson down, then poisson up."


@pytest.fixture
def boxes(tmp_path: Path) -> Iterator[Any]:
    made: list[Box] = []

    def make(loaded: Lab | None = None) -> Box:
        box = Box(tmp_path / f"box{len(made)}", loaded)
        made.append(box)
        return box

    yield make
    for box in made:
        box.close()


@pytest.fixture
def old_source(tmp_path: Path) -> Path:
    """This source, every file a link, but for the one that says its version."""
    here = Path(poisson_labs.__file__).resolve().parent
    into = tmp_path / "old" / "poisson_labs"
    into.mkdir(parents=True)
    for one in here.iterdir():
        if one.name not in ("__init__.py", "__pycache__"):
            (into / one.name).symlink_to(one)
    text = (here / "__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{NOW}"' in text
    (into / "__init__.py").write_text(text.replace(f'__version__ = "{NOW}"', f'__version__ = "{OLD}"'), encoding="utf-8")
    return into.parent


def left_running(box: Box, old_source: Path) -> str:
    """Start the other version's server for this home, and give when it started."""
    now = box.env["PYTHONPATH"]
    source = str(Path(poisson_labs.__file__).resolve().parents[1])
    box.env["PYTHONPATH"] = os.pathsep.join(str(old_source) if one == source else one for one in now.split(os.pathsep))
    first = box.up()
    box.env["PYTHONPATH"] = now
    assert first.returncode == 0, said(first)
    assert version(box) == OLD
    return str(answers(box.port).json["started_at"])


def version(box: Box, port: int | None = None) -> str:
    return str(box.api(port).get("/contract").must_be(200).json["backend"]["version"])


def test_up_moves_the_server_to_this_version_and_says_so(boxes: Any, old_source: Path) -> None:
    box = boxes()
    left_running(box, old_source)
    token = box.token
    done = box.run("up")
    assert done.returncode == 0, said(done)
    lines = done.stdout.splitlines()
    assert lines[0] == MOVED, said(done)
    assert f"http://127.0.0.1:{box.port}/api/v1" in done.stdout, "the address a person has open is kept"
    assert version(box) == NOW and box.token == token
    again = box.run("up")
    assert again.returncode == 0 and "still version" not in said(again), said(again)


def test_up_at_another_port_moves_it_there(boxes: Any, old_source: Path) -> None:
    box = boxes()
    left_running(box, old_source)
    other = free_port()
    done = box.run("up", "--port", str(other))
    assert done.returncode == 0 and done.stdout.splitlines()[0] == MOVED, said(done)
    assert answers(box.port) is None and version(box, other) == NOW


def test_a_server_with_a_run_going_on_is_left_and_the_line_says_what_to_do(boxes: Any, labs: Any, old_source: Path) -> None:
    box = boxes(labs(serve=False))
    started = left_running(box, old_source)
    api, fx = box.api(), box.lab.fx
    shared_support.baseline_for(api, fx, "slow")
    job = shared_support.start(api, shared_support.plan(api, fx, "slow")["name"]).must_be(202).json["name"]
    done = box.run("up")
    assert done.returncode == 0 and done.stdout.splitlines()[0] == LEFT, said(done)
    assert "dashboard         http" in done.stdout, "the link is given all the same"
    assert version(box) == OLD and answers(box.port).json["started_at"] == started
    ended = wait(api, job)
    assert ended["status"] == "done", "the run went on to its end"
    after = box.run("up")
    assert after.stdout.splitlines()[0] == MOVED and version(box) == NOW, said(after)


def test_a_start_writes_nothing_into_a_checkout(boxes: Any, old_source: Path, tmp_path: Path) -> None:
    """Also not the ignore file of a store that an earlier version left there: a plan sees to that."""
    box = boxes()
    store = tmp_path / "desk"
    (store / "prove-runs").mkdir(parents=True)
    (store / "prove-runs" / "runs.txt").write_text("kept\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(store)], check=True)
    left_running(box, old_source)
    files.write_pointer(box.home, "desk", store, time.time())
    before = sorted(store.rglob("*"))
    assert box.run("up").returncode == 0
    assert version(box) == NOW and sorted(store.rglob("*")) == before


STARTED = """
import json, sys
from poisson_labs.server import client
told = []
lab = client.started("cli", tell=told.append)
print(json.dumps({"told": told, "port": lab.port}))
"""


@pytest.mark.parametrize("going", [False, True])
def test_a_command_that_needs_the_server_moves_it_too(boxes: Any, labs: Any, old_source: Path, going: bool) -> None:
    """`poisson init`, `poisson setup`, `poisson approve` and the others say it in their own line."""
    box = boxes(labs(serve=False) if going else None)
    left_running(box, old_source)
    if going:
        api, fx = box.api(), box.lab.fx
        shared_support.baseline_for(api, fx, "slow")
        shared_support.start(api, shared_support.plan(api, fx, "slow")["name"]).must_be(202)
    done = subprocess.run([sys.executable, "-c", STARTED], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    held = json.loads(done.stdout)
    assert held["port"] == box.port
    if going:
        assert held["told"] == [f"the lab's server is still version {OLD} and a run is going on. when the run ends: poisson down, then poisson up."]
        assert version(box) == OLD
    else:
        assert held["told"] == [f"the lab's server was still version {OLD}. it now runs {NOW}."]
        assert version(box) == NOW


def test_a_server_whose_runs_cannot_be_read_is_left(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import command

    for answer, going in ((None, True), ((500, None), True), ((200, {"items": []}), False),
                          ((200, {"items": [{"status": "done"}, {"status": "queued"}]}), True),
                          ((200, {"items": [{"status": "running"}, {"status": "done"}]}), True),
                          ((200, {"items": [{"status": "failed"}, {"status": "stopped"}]}), False)):
        monkeypatch.setattr(command, "_call", lambda *_, _answer=answer, **__: _answer)
        assert command.run_going(1, "token", "install") is going, answer
