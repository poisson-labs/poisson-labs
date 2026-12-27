"""The port `poisson demo` found free is taken before its server has it.

Two demos started in the same second, each in a home of its own, both find the usual port free,
and one of them gets it. The other looks once more and starts on a free port, as it does when the
port was taken before it looked: the demo has no flag for a port, and a person who ran it with
nothing installed has no `poisson up --port` to type.
"""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path
from typing import Any

import kd_demo as kd
import kd_look as lk
import pytest
from test_kd_look_stays import cached_python

stages = kd.make_fixture()

HOME_REFUSED = "poisson up: the home folder could not be written: /home/dana/.poisson/lab"
#: Put before the demo's own watcher on its import path. Each time the command starts the server
#: is written down. Before the first, another program takes the port the server is about to; or,
#: told so, that start is refused for a reason that is not the port, or another command of the same
#: home starts the home's server first.
BETWEEN = """
import os, sys
spy = {spy!r}
with open(spy, encoding="utf-8") as f:
    exec(compile(f.read(), spy, "exec"), {{"__name__": "spy", "__file__": spy}})
if "demo" in getattr(sys, "orig_argv", []):
    import json, socket, subprocess
    run, others, starts = subprocess.run, [], []
    def _run(argv, *a, **k):
        if list(argv)[1:4] == ["-m", "poisson_labs", "up"]:
            starts.append(list(argv)[4:])
            with open({starts!r}, "w", encoding="utf-8") as f:
                json.dump(starts, f)
            if len(starts) == 1 and {same_home!r}:
                run(argv, *a, **k)
                return subprocess.CompletedProcess(argv, 1, None, b"poisson up: this home's server is already running\\n")
            if len(starts) == 1 and {refused!r}:
                return subprocess.CompletedProcess(argv, 1, None, ({refused!r} + "\\n").encode())
            if len(starts) == 1:
                other = socket.socket()
                other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                other.bind(("127.0.0.1", int(argv[5]) if "--port" in argv else {port}))
                other.listen(1)
                others.append(other)
        return run(argv, *a, **k)
    subprocess.run = _run
"""


def between(stage: Any, refused: str = "", same_home: bool = False) -> tuple[dict[str, str], Path]:
    """The demo's environment with that in it, and the file its starts are written in."""
    folder = stage.tmp / "between"
    folder.mkdir()
    starts = folder / "starts.json"
    (folder / "sitecustomize.py").write_text(
        BETWEEN.format(spy=str(lk.SPY / "sitecustomize.py"), starts=str(starts), port=stage.port, refused=refused,
                       same_home=same_home), encoding="utf-8")
    env = stage.env()
    env["PYTHONPATH"] = os.pathsep.join([str(folder), env["PYTHONPATH"]])
    return env, starts


@pytest.mark.parametrize("usual", ["free", "taken"])
def test_a_port_taken_between_the_look_and_the_start_does_not_stop_the_demo(stages: Any, story_demo: Any, usual: str) -> None:
    """The usual port, found free, is taken before the server has it; or, with the usual one taken
    already, the free one found in its place is. The demo runs its six steps on another and says so."""
    stage = stages(story_demo)
    env, starts = between(stage)
    with socket.socket() as other:
        if usual == "taken":
            other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind(("127.0.0.1", stage.port))
            other.listen(1)
        code, shown = stage.run("--no-open", env=env)
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.text[-2500:]
    address, port, _, _ = shown.address()
    first, second = json.loads(starts.read_text(encoding="utf-8"))
    assert first == [] if usual == "free" else first[0] == "--port"
    assert second == ["--port", str(port)] and port != stage.port and second != first
    said = " ".join(" ".join(shown.opening).split())
    assert f"Port {stage.port} is in use by another program on this machine, so the dashboard is on port {port} this time." in said, said
    assert "poisson up --port" not in shown.text and "could not be started" not in shown.text
    stage.port = port                                   # the server this run left up, for the stage to stop
    assert stage.page(address)[0] == 200


@pytest.mark.parametrize("ran", ["installed", "through uvx"])
def test_a_server_of_the_same_home_started_in_between_is_used_as_it_is(stages: Any, story_demo: Any, tmp_path: Path, ran: str) -> None:
    """The port is held by the home's own server, which another command started: the demo runs on
    it, does not call it another program, and leaves it running, also when run with nothing
    installed, where a server the demo itself started ends with it."""
    python, more = cached_python(tmp_path) if ran == "through uvx" else (None, {})
    stage = stages(story_demo, python=python, more_path=list(more.values()))
    env, starts = between(stage, same_home=True)
    code, shown = stage.run("--no-open", env=env)
    assert code == 0 and shown.address()[1] == stage.port, shown.text[-2500:]
    assert json.loads(starts.read_text(encoding="utf-8")) == [[]], "a second server was started"
    assert "is in use by another program" not in " ".join(shown.text.split())
    assert stage.page(shown.address()[0])[0] == 200, "the demo stopped a server it had not started"


def test_a_start_refused_for_another_reason_is_not_made_again(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    env, starts = between(stage, refused=HOME_REFUSED)
    code, shown = stage.run("--no-open", env=env)
    assert code == 1 and HOME_REFUSED in " ".join(shown.text.split()), shown.text[-1500:]
    assert json.loads(starts.read_text(encoding="utf-8")) == [[]]
