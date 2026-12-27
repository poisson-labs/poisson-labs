"""Where the demo cannot go on, or waits, the screen says so and says the one thing to do.

Stopped or refused, it says that the local server is still running and how to stop it. A folder
with a file of the person's own is told before the run that the demo will stop after it. A folder
this machine did not lay is refused with what to do next. A plan that takes long is waited for
as long as the server is there. Run inside its own folder, the demo calls it "this folder".
"""

from __future__ import annotations

import http.client
import http.server
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import kd_demo as kd
import kd_support as s
import pytest
from test_kd_only_what_was_laid import add, brought_in, changed_before_the_plan

stages = kd.make_fixture()

START_OVER = "Delete the folder and run this again to start from the beginning."
CANNOT_EDIT = "The demo's one edit cannot be made here: the folder holds changes of your own. The demo stops after this run."
NOT_MADE = "The demo's one edit was not made: the folder holds changes of your own."
STILL_PLANNING = "Still making the plan. On a busy machine this can take a few minutes."
SILENT = "The lab's local server stopped answering, so this command stopped."


# ---------------------------------------------------------------- the server that is left running

def test_stopped_with_ctrl_c_it_says_the_server_is_running_and_how_to_stop_it(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    screen.interrupt()
    assert screen.end(90) == 130
    stage.release(1)
    assert stage.server_up() and kd.STILL_UP in screen.flat, screen.text[-1500:]
    stage.down()
    assert not stage.server_up()


def test_with_the_server_gone_it_does_not_say_that_it_is_running(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    stage.down()
    stage.release(1)
    assert screen.end(90) == 1
    assert SILENT in screen.flat and kd.STILL_UP not in screen.flat, screen.text[-1500:]


# ---------------------------------------------------------------- a file of the person's own

def test_with_a_file_of_the_persons_own_it_says_before_the_run_that_it_stops_after_it(stages: Any, story_demo: Any) -> None:
    """Said above the question. With `y` the baseline runs and the demo stops as it said, and
    names no command that fails from where the person is. The folder deleted, as it says, the
    demo runs whole."""
    stage = stages(story_demo)
    screen = changed_before_the_plan(stage, add("notes.txt"))
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    before = " ".join(screen.text.split())
    assert f"{CANNOT_EDIT} {START_OVER}" in before, screen.text[-2500:]
    screen.type("y")
    assert screen.end(240) == 1 and len(stage.jobs()) == 1
    after = screen.shown().flat()[before.rindex("Run it?"):]
    assert f"{NOT_MADE} {START_OVER}" in after and "git apply" not in after, after
    shutil.rmtree(stage.folder())
    code, shown = stage.run("--no-open")
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6] and s.RUN_IT not in shown.text, shown.text[-2500:]


def test_a_file_git_ignores_does_not_stop_the_edit_and_is_not_said_to(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    screen = changed_before_the_plan(stage, add("desk/__pycache__/agent.py"))
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    assert CANNOT_EDIT not in screen.flat, screen.text[-2500:]
    screen.type("")
    screen.end(120)


def test_a_file_finder_left_does_not_stop_the_edit(stages: Any, story_demo: Any) -> None:
    """Finder writes `.DS_Store` in a folder a person opens. It is no change of theirs: the demo
    runs through, asking nothing."""
    stage = stages(story_demo)
    screen = changed_before_the_plan(stage, add(".DS_Store"))
    assert screen.end(240) == 0 and s.RUN_IT not in screen.text and 6 in screen.shown().steps, screen.text[-2500:]


# ---------------------------------------------------------------- a folder that was copied here

def test_a_copied_folder_is_refused_with_what_to_do_and_doing_it_works(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    folder = stage.cwd / story_demo.manifest["system"]
    brought_in(folder, story_demo, None)
    code, shown = stage.run("--no-open")
    assert code == 1 and stage.jobs() == [], shown.text[-2500:]
    assert f"has not been accepted by a person as it stands. {START_OVER}" in shown.flat(), shown.text[-2500:]
    shutil.rmtree(folder)
    code, shown = stage.run("--no-open")
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6] and s.RUN_IT not in shown.text, shown.text[-2500:]


def in_another_home(stage: Any) -> dict[str, str]:
    """What the command is given to run on a lab home that has laid nothing."""
    home = stage.tmp / "another-home"
    home.mkdir(mode=0o700)
    return {"POISSON_LAB_HOME": str(home)}


@pytest.mark.parametrize("inside", [False, True], ids=["beside_the_folder", "in_the_folder"])
def test_a_finished_demo_copied_to_another_home_is_refused_before_a_step_is_said(stages: Any, story_demo: Any, inside: bool) -> None:
    """The copy holds the demo's edit, its records and its runs. On a home that did not lay it
    nothing is said to be done, no step is printed, and the next step is the one that works."""
    stage = stages(story_demo)
    code, _ = stage.run("--no-open")
    assert code == 0
    stage.down()
    there = stage.tmp / "there"
    there.mkdir()
    copy = there / story_demo.manifest["system"]
    shutil.copytree(stage.cwd / story_demo.manifest["system"], copy)
    more = in_another_home(stage)

    def demo(at: Path) -> Any:
        return subprocess.run([sys.executable, "-m", "poisson_labs", "demo", "--no-open"], cwd=at, env=stage.env(**more), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=300)

    try:
        done = demo(copy if inside else there)
        flat = " ".join((done.stdout + done.stderr).split())
        assert done.returncode == 1, flat
        assert f"has not been accepted by a person as it stands. {START_OVER}" in flat and str(copy) in flat, flat
        assert "Already done" not in flat and " of 6" not in flat and "stopped at step" not in flat, flat
        assert "The demo stays in its folder" not in flat and "To see its runs" not in flat, flat
        assert kd.STILL_UP in flat, "the server it started is left running and nothing says so"
        shutil.rmtree(copy)
        done = demo(there)
        assert done.returncode == 0 and copy.is_dir(), done.stdout[-2500:] + done.stderr
    finally:
        subprocess.run([sys.executable, "-m", "poisson_labs", "down"], cwd=there, env=stage.env(**more), stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=60)


# ---------------------------------------------------------------- a plan that takes long

class Server:
    """A server on this machine that answers `POST …/plans` after a wait, or closes unanswered."""

    def __init__(self, wait: float, answers: bool) -> None:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                time.sleep(wait)
                if not answers:
                    return
                body = json.dumps({"code": "refused", "sentence": "No plan."}).encode()
                self.send_response(409)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.port = int(self.http.server_address[1])

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every limit a call is given passes a hundred times as fast, and so does the wait before
    the screen says that the plan is still being made."""
    from poisson_labs import demo_story as story

    init = http.client.HTTPConnection.__init__

    def shorter(self: Any, *args: Any, timeout: Any = None, **more: Any) -> None:
        init(self, *args, timeout=timeout / 100 if isinstance(timeout, (int, float)) else timeout, **more)

    monkeypatch.setattr(http.client.HTTPConnection, "__init__", shorter)
    monkeypatch.setattr(story, "STILL_SECONDS", story.STILL_SECONDS / 100)


def planned(server: Server, tmp_path: Path, capsys: Any) -> tuple[BaseException, str]:
    """The demo's first plan asked of this server: how it ended, and what was printed."""
    from poisson_labs import demo_story as story
    from poisson_labs import look
    from poisson_labs.server import client

    lab = look._Patient(client.Lab(server.port, "t" * 64, "ins_" + "0" * 26, "cli", tmp_path))
    tale = story.Story(story.Screen(False), lab, None, system="airline-support", folder=tmp_path, shown="./airline-support")
    with pytest.raises((story.Stop, look._Refused)) as ended:
        tale.run("baseline", 3)
    return ended.value, " ".join(capsys.readouterr().out.split())


def test_a_plan_is_waited_for_as_long_as_the_server_is_there_and_the_wait_is_said(quick: None, tmp_path: Path, capsys: Any) -> None:
    """The server answers after what would be five minutes: its answer is read, whatever it says."""
    server = Server(3.0, True)
    try:
        ended, said = planned(server, tmp_path, capsys)
    finally:
        server.close()
    assert "No plan." in ended.lines, ended.lines  # type: ignore[attr-defined]
    assert said == STILL_PLANNING, said


def test_a_server_that_goes_while_it_makes_the_plan_is_not_waited_for(quick: None, tmp_path: Path, capsys: Any) -> None:
    server = Server(0.05, False)
    began = time.monotonic()
    try:
        ended, said = planned(server, tmp_path, capsys)
    finally:
        server.close()
    assert SILENT in " ".join(ended.lines) and time.monotonic() - began < 2, ended.lines  # type: ignore[attr-defined]
    assert STILL_PLANNING not in said


def test_a_plan_made_in_good_time_says_nothing_more(tmp_path: Path, capsys: Any) -> None:
    server = Server(0.3, True)
    try:
        _, said = planned(server, tmp_path, capsys)
    finally:
        server.close()
    assert said == ""


# ---------------------------------------------------------------- run inside its own folder

def test_inside_its_own_folder_it_is_this_folder_and_every_command_works_there(stages: Any, story_demo: Any) -> None:
    """Stopped after its first run and gone on with from inside the folder: no line gives a path
    that is not there, and each `Look:` line runs as it is printed."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 2)))
    stage.held(2, screen)
    screen.interrupt()
    screen.end(90)
    stage.release(2)
    folder = stage.folder()
    inside = stage.screen("--no-open", cwd=folder)
    assert inside.end(240) == 0, inside.text[-2500:]
    shown = inside.shown()
    assert sorted(shown.steps) == [1, 2, 3, 4, 5, 6]
    assert f"./{folder.name}" not in shown.text and "this folder" in shown.flat(1) and "from this folder." in shown.flat(6), shown.text
    assert "delete this folder first" in " ".join(" ".join(shown.closing).split()), shown.closing
    looks = [line.split("Look:")[1].strip() for line in shown.lines if "Look:" in line]
    assert len(looks) == 3, looks
    for command in looks:
        done = subprocess.run(shlex.split(command), cwd=folder, capture_output=True, text=True, env={**os.environ, "GIT_PAGER": "cat"})
        assert done.returncode == 0 and done.stdout, (command, done.stderr)
