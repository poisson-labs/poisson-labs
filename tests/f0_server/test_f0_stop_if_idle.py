"""A server is stopped and started again only when it has no run.

`poisson up`, `poisson approve` and the other commands that start the server for a person stop one
of an earlier version, or one without a key of this shell, and start it again. The server itself says
whether it can stop, in one step with its queue: a run a second terminal started a moment before is
left to go on, and one started a moment after is refused and told so. A command takes away the
address file of the server it stopped, and never that of another that has started since.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from poisson_labs.server import _files as files
from poisson_labs.server import _probe as probe
from poisson_labs.server import command

from f0_support import Lab, answers, said, send, shared_support, until, wait
from test_f0_another_version import LEFT, MOVED, NOW, OLD, boxes, left_running, old_source, source_of, version  # noqa: F401 - two are fixtures

ANSWER = "/_server/stop-if-idle"
STOPPING = "The lab's server is stopping, so nothing was started. Do this again in a moment."


def without_the_answer(folder: Path) -> Path:
    """The source of an earlier lab, whose server does not know the question."""
    source = source_of(folder, OLD)
    server = source / "poisson_labs" / "server"
    real = server.resolve()
    server.unlink()
    server.mkdir()
    for one in real.iterdir():
        if one.name not in ("_http.py", "__pycache__"):
            (server / one.name).symlink_to(one)
    text = (real / "_http.py").read_text(encoding="utf-8")
    (server / "_http.py").write_text(text.replace(ANSWER, "/_server/not-in-this-version"), encoding="utf-8")
    return source


def asked(lab: Lab, path: str = ANSWER) -> Any:
    return send("POST", lab.origin + path, {"X-Poisson-Client": "cli", "Authorization": "Bearer " + lab.backend.token,
                                            "X-Poisson-Contract": "1.1"}, b"")


def slow_run(box: Any, api: Any) -> str:
    """A plan of a run that takes a while, not started."""
    shared_support.baseline_for(api, box.lab.fx, "slow")
    return str(shared_support.plan(api, box.lab.fx, "slow")["name"])


# ------------------------------------------------------------------ the server's own answer

def test_a_server_with_no_job_stops(lab: Lab) -> None:
    done = asked(lab)
    assert done.status == 200 and done.json == {"schema": "poisson.lab.stop/1", "stopped": True, "jobs_stopped": 0}
    until(lambda: answers(int(lab.origin.rsplit(":", 1)[1])) is None)


def test_one_with_a_job_goes_on_with_it(lab: Lab) -> None:
    shared_support.baseline_for(lab.api, lab.fx, "slow")
    job = shared_support.start(lab.api, shared_support.plan(lab.api, lab.fx, "slow")["name"]).must_be(202).json["name"]
    done = asked(lab)
    assert done.status == 409 and done.json == {"schema": "poisson.lab.stop/1", "stopped": False, "jobs_stopped": 0}
    assert wait(lab.api, job)["status"] == "done"
    assert asked(lab).status == 200


@pytest.mark.parametrize("how", ["no token", "the dashboard client word", "a GET"])
def test_it_is_asked_as_the_other_stop_is(lab: Lab, how: str) -> None:
    headers = {"X-Poisson-Client": "dashboard" if how == "the dashboard client word" else "cli", "X-Poisson-Contract": "1.1",
               **({} if how == "no token" else {"Authorization": "Bearer " + lab.backend.token})}
    assert send("GET" if how == "a GET" else "POST", lab.origin + ANSWER, headers, None if how == "a GET" else b"").status >= 400
    assert lab.api.get("/health", token=None).status == 200


def test_a_job_that_arrives_after_that_is_refused_and_nothing_is_made_of_it(lab: Lab) -> None:
    """The server has said that it stops and still answers: a plan is not started, and stays one
    that can be, and no other job is made."""
    plan = shared_support.plan(lab.api, lab.fx, "smoke")["name"]
    before = [one["name"] for one in lab.api.items("/jobs")]
    assert lab.backend._running.lab.worker.close_if_idle() is True
    refused = shared_support.start(lab.api, plan)
    refused.must_be_error(503, "unavailable", "stopping")
    assert refused.json["sentence"] == STOPPING
    lab.api.post(f"/systems/{lab.s}/setup/proposals", {}).must_be_error(503, "unavailable", "stopping")
    assert [one["name"] for one in lab.api.items("/jobs")] == before
    held = lab.api.get(f"/plans/{plan}").must_be(200).json
    assert held["job"] is None and held["ready"] is True


# ------------------------------------------------------------------ a second terminal at the worst moment

def started_first(monkeypatch: pytest.MonkeyPatch, path: str, start: Any) -> None:
    """Call `start` right before this command's call of a stop path leaves for the server."""
    real, done = probe.ask, []

    def ask(port: int, where: str, **more: Any) -> Any:
        if where == path and not done:
            done.append(where)
            start()
        return real(port, where, **more)

    monkeypatch.setattr(probe, "ask", ask)


@pytest.mark.parametrize("before", [ANSWER, "/_server/stop"])
def test_a_run_started_as_the_command_looks_goes_on_to_its_end(boxes: Any, labs: Any, old_source: Path,  # noqa: F811
                                                               monkeypatch: pytest.MonkeyPatch, before: str) -> None:
    """Whichever call is the stop: the run started just before it is in the server's queue."""
    box = boxes(labs(serve=False))
    left_running(box, old_source)
    api = box.api()
    plan, jobs = slow_run(box, api), []
    started_first(monkeypatch, before, lambda: jobs.append(shared_support.start(api, plan).must_be(202).json["name"]))
    assert command.free(box.home, box.port) is True
    ended = command.end_server(box.home, box.port)
    if before == ANSWER:
        assert ended is False and version(box) == OLD
        done = box.run("up")
        assert done.returncode == 0 and done.stdout.splitlines()[0] == LEFT, said(done)
        assert wait(api, jobs[0])["status"] == "done"
        assert box.run("up").stdout.splitlines()[0] == MOVED and version(box) == NOW
    else:
        assert ended is True and jobs == [], "a server that can answer was told to stop all the same"


def test_a_server_that_cannot_say_is_stopped_when_no_job_of_its_goes_on(boxes: Any, labs: Any, tmp_path: Path) -> None:  # noqa: F811
    box = boxes(labs(serve=False))
    left_running(box, without_the_answer(tmp_path / "earlier"))
    api = box.api()
    job = shared_support.start(api, slow_run(box, api)).must_be(202).json["name"]
    assert command.end_server(box.home, box.port) is False
    assert box.run("up").stdout.splitlines()[0] == LEFT
    assert wait(api, job)["status"] == "done"
    assert box.run("up").stdout.splitlines()[0] == MOVED and version(box) == NOW


def test_a_run_older_than_two_hundred_jobs_is_seen(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jobs that waited behind it and were stopped are newer than the one that runs."""
    jobs = [*({"status": "stopped"} for _ in range(399)), {"status": "running"}]
    paths: list[str] = []

    def call(port: int, method: str, path: str, token: str, install: str) -> tuple[int, Any]:
        paths.append(path)
        at = int(path.partition("cursor=")[2] or 0)
        return 200, {"items": jobs[at:at + 200], "next_cursor": str(at + 200) if at + 200 < len(jobs) else None}

    monkeypatch.setattr(command, "_call", call)
    assert command.run_going(1, "token", "install") is True and len(paths) == 2
    jobs[-1] = {"status": "done"}
    assert command.run_going(1, "token", "install") is False
    monkeypatch.setattr(command, "_call", lambda *_: (200, {"items": [], "next_cursor": "the same"}))
    assert command.run_going(1, "token", "install") is True, "a list with no end says nothing"


# ------------------------------------------------------------------ the address of another server

def test_two_commands_that_move_one_server_leave_one_and_its_address(boxes: Any, old_source: Path) -> None:  # noqa: F811
    box = boxes()
    left_running(box, old_source)
    both = [box.start("up"), box.start("up")]
    told = [child.communicate(timeout=90) for child in both]
    assert [child.returncode for child in both] == [0, 0], told
    assert box.address_file.read_text(encoding="utf-8").strip() == f"http://127.0.0.1:{box.port}/api/v1"
    assert version(box) == NOW and box.run("up").stdout.startswith("local server"), told


@pytest.mark.parametrize("who", ["down", "a command that starts it again"])
def test_the_address_of_a_server_started_since_is_left(boxes: Any, monkeypatch: pytest.MonkeyPatch, who: str) -> None:  # noqa: F811
    """The server has stopped; before this command has tidied up, a second one started another."""
    box = boxes()
    assert box.up().returncode == 0
    monkeypatch.setenv(probe.HOME_VARIABLE, str(box.home))
    real, done = probe.reach, []

    def reach(port: int, path: str, **more: Any) -> Any:
        found = real(port, path, **more)
        if found is None and not done:
            done.append(True)
            assert box.up().returncode == 0
        return found

    monkeypatch.setattr(probe, "reach", reach)
    if who == "down":
        assert command.down() == 0
    else:
        assert command.end_server(box.home, box.port) is True
    assert done and box.address_file.is_file(), "the new server's address was taken away"
    assert answers(box.port) is not None
    assert box.run("down").returncode == 0 and answers(box.port) is None and not box.address_file.exists()


@pytest.fixture
def second_started(boxes: Any, monkeypatch: pytest.MonkeyPatch) -> Any:  # noqa: F811
    """A home whose server stops as it is told to, and is followed at once by a second command's.
    Both say they started at the same time, as two servers of one second do. With the home, every
    look at the server's health since."""
    box, looks, told = boxes(), [], []
    assert box.up().returncode == 0
    monkeypatch.setenv(probe.HOME_VARIABLE, str(box.home))
    real, first = probe.reach, answers(box.port).json["started_at"]

    def reach(port: int, path: str, **more: Any) -> Any:
        found = real(port, path, **more)
        if path in ("/_server/stop", ANSWER) and not told:
            told.append(path)
            assert found[0] == 200, found
            until(lambda: not command.serving(box.home))
            assert box.up().returncode == 0
        elif path == "/api/v1/health" and isinstance(found, tuple) and found[1] is not None:
            looks.extend(told)
            found = found[0], {**found[1], "started_at": first}
        return found

    monkeypatch.setattr(probe, "reach", reach)
    return box, looks


def left_alone(box: Any) -> None:
    assert box.address_file.is_file() and answers(box.port) is not None, "the second server or its address was taken away"


@pytest.mark.parametrize("wait_for", [None, 0.0], ids=["in time", "after the wait"])
def test_a_second_server_of_the_same_second_is_another_one(second_started: Any, monkeypatch: pytest.MonkeyPatch, wait_for: float | None) -> None:
    """Also one that took longer to start than this command waits."""
    box, looks = second_started
    if wait_for is not None:
        monkeypatch.setattr(command, "END_SECONDS", wait_for)
    assert command.end_server(box.home, box.port) is True
    assert len(looks) == 1, "it was waited for"
    left_alone(box)


def test_down_waits_for_no_second_server_of_the_same_second(second_started: Any, capsys: pytest.CaptureFixture[str]) -> None:
    box, looks = second_started
    assert command.down() == 0 and "the local server is stopped" in "".join(capsys.readouterr())
    assert len(looks) <= 2, "the second server was waited for"
    left_alone(box)


def test_a_server_that_still_answers_is_the_same_one(boxes: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """One that said it would stop, and goes on past the wait, did not stop."""
    box = boxes()
    assert box.up().returncode == 0
    monkeypatch.setattr(command, "END_SECONDS", 0.3)
    monkeypatch.setattr(probe, "ask", lambda *_, **__: (200, {"stopped": True}))
    assert command.end_server(box.home, box.port) is False
    left_alone(box)


def test_an_address_goes_only_for_the_port_it_names_and_with_nobody_serving(tmp_path: Path) -> None:
    files.write_address(tmp_path, 7001)
    assert command.clear_address(tmp_path, 7002) is False and probe.read_address(tmp_path) is not None
    holder = subprocess.Popen([sys.executable, "-c", "import sys\nfrom pathlib import Path\nfrom poisson_labs.server import _files\n"
                               "held = _files.take_home(Path(sys.argv[1]))\nprint('held', flush=True)\nsys.stdin.read()\n", str(tmp_path)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        assert command.clear_address(tmp_path, 7001) is False and probe.read_address(tmp_path) is not None
    finally:
        holder.communicate("")
    assert command.clear_address(tmp_path, 7001) is True and probe.read_address(tmp_path) is None


def test_a_command_that_looks_for_an_instant_is_no_server(tmp_path: Path) -> None:
    looking = files.take_home(tmp_path)
    timer = threading.Timer(0.1, files.release_home, [looking])
    timer.start()
    held = files.take_home_to_serve(tmp_path)
    assert held is not files.HELD_ELSEWHERE
    files.release_home(held)
