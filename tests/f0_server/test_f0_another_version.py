"""After an upgrade the lab's local server is still the one the release before started.

`poisson up`, and each command that starts the server for a person, moves it to the version that is
installed and says so. With a run going on it is left as it is, and the line says what to do when
the run ends. Only a newer lab moves an older server: with two installed on one machine, each would
else take the other's away. The other version here is this source with another `__version__`.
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
#: A server that this version leaves as it is: a later one's, and one whose version has no place in the order.
LEFT_ALONE = ["99.0.0", "0.0.9+ours"]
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


def source_of(folder: Path, version: str) -> Path:
    """This source, every file a link, but for the one that says its version."""
    here = Path(poisson_labs.__file__).resolve().parent
    into = folder / "poisson_labs"
    into.mkdir(parents=True)
    for one in here.iterdir():
        if one.name not in ("__init__.py", "__pycache__"):
            (into / one.name).symlink_to(one)
    text = (here / "__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{NOW}"' in text
    (into / "__init__.py").write_text(text.replace(f'__version__ = "{NOW}"', f'__version__ = "{version}"'), encoding="utf-8")
    return into.parent


@pytest.fixture
def old_source(tmp_path: Path) -> Path:
    return source_of(tmp_path / "old", OLD)


def left_running(box: Box, old_source: Path, is_version: str = OLD) -> str:
    """Start the other version's server for this home, and give when it started."""
    now = box.env["PYTHONPATH"]
    source = str(Path(poisson_labs.__file__).resolve().parents[1])
    box.env["PYTHONPATH"] = os.pathsep.join(str(old_source) if one == source else one for one in now.split(os.pathsep))
    first = box.up()
    box.env["PYTHONPATH"] = now
    assert first.returncode == 0, said(first)
    assert version(box) == is_version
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


@pytest.mark.parametrize("other", LEFT_ALONE)
def test_a_later_labs_server_is_left_and_nothing_is_said_of_it(boxes: Any, tmp_path: Path, other: str) -> None:
    """By `poisson up` and by a command that needs the server: each goes on with the one running."""
    box = boxes()
    started = left_running(box, source_of(tmp_path / "other", other), other)
    time.sleep(1.1)             # `started_at` is to the second: a server started again says another
    done = box.run("up")
    assert done.returncode == 0 and done.stdout.startswith("local server") and done.stderr == "", said(done)
    asked = subprocess.run([sys.executable, "-c", STARTED], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert json.loads(asked.stdout) == {"told": [], "port": box.port}, said(asked)
    assert version(box) == other and answers(box.port).json["started_at"] == started


@pytest.mark.parametrize("other", LEFT_ALONE)
def test_nor_is_it_started_again_for_a_key_of_this_shell(boxes: Any, labs: Any, tmp_path: Path, other: str) -> None:
    box = boxes(labs(serve=False))
    key = "ANOTHER_MODEL_KEY"
    started = left_running(box, source_of(tmp_path / "other", other), other)
    time.sleep(1.1)
    box.env[key] = "PLANTED-another"
    ask = f"from poisson_labs.server import client\nprint(client.with_keys(client.find('cli'), [{key!r}], tell=print).port)\n"
    asked = subprocess.run([sys.executable, "-c", ask], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert asked.stdout == f"{box.port}\n", said(asked)
    assert version(box) == other and answers(box.port).json["started_at"] == started


def test_the_order_of_two_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import command

    monkeypatch.setattr(command, "__version__", "0.1.10")
    assert [one for one in ("0.1.9", "0.1.10rc1", "0.1.10.dev3", "0.0.99", "0.1") if not command.older(one)] == []
    assert [one for one in ("0.1.10", "0.1.11", "0.2", "1.0.0rc1", "0.1.10.post1", "0.1.9+ours", "ours", "", None, 3) if command.older(one)] == []
    monkeypatch.setattr(command, "__version__", "ours")
    assert not command.older("0.1.9")


def test_a_server_whose_runs_cannot_be_read_is_left(monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import command

    for answer, going in ((None, True), ((500, None), True), ((200, {"items": []}), False),
                          ((200, {"items": [{"status": "done"}, {"status": "queued"}]}), True),
                          ((200, {"items": [{"status": "running"}, {"status": "done"}]}), True),
                          ((200, {"items": [{"status": "failed"}, {"status": "stopped"}]}), False)):
        monkeypatch.setattr(command, "_call", lambda *_, _answer=answer, **__: _answer)
        assert command.run_going(1, "token", "install") is going, answer
