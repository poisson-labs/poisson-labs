"""`poisson demo`: when the browser is opened, and how the page stays up (KD.67, KD.72).

The browser is the script `BROWSER` names, which writes down each address it is given and when.
An environment in uv's cache is a virtual environment under `<cache>/archive-v0/`, with this
test environment's packages on its import path, as `test_kd_look_stays.py` builds one.
"""

from __future__ import annotations

import os
import subprocess
import sys
import sysconfig
import time
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_look as lk
import kd_support as s

stages = kd.make_fixture()


def page_of(address: str) -> str:
    return address.split("?", 1)[0]


# ================================================================ KD.67

def test_kd_67_the_browser_is_opened_once_after_step_six_on_the_changes_page(story_ran: Any) -> None:
    """KD.67: at a terminal the browser is opened exactly once, on the address the closing
    prints for the change's page, the closing says "(opening in your browser)", and after the
    command has exited the address still answers and the closing says how to stop it."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    opened = stage.opened()
    assert len(opened) == 1 and len(opened[0]["argv"]) == 1, opened
    address = shown.address()[0]
    assert page_of(opened[0]["argv"][0]) == address, (opened, address)
    closing = " ".join(" ".join(shown.closing).split())
    assert kd.OPENING_IT in closing and kd.OPEN_IT not in closing and kd.STILL_UP in closing, closing
    assert story_ran.screen.child.poll() == 0 and stage.server_up() and stage.page(address)[0] == 200


def test_kd_67_the_browser_is_not_opened_before_the_comparison_has_ended(stages: Any, story_demo: Any) -> None:
    """KD.67: the browser has not been opened when the comparison's run is about to start, nor
    while Prove is still in it; when the command ends it was opened once, after the
    comparison's job ended."""
    stage = stages(story_demo)
    screen = stage.screen(env=stage.env(**stage.hold(kd.PLAN_STARTED_AT, 2)))
    stage.held(2, screen)
    assert stage.opened() == [], f"opened before the comparison started: {stage.opened()}"
    stage.looker.hold()
    stage.release(2)
    lk.drain_until(screen, lambda: screen.child.poll() is not None or len(stage.looker.sweeps(dry=False)) >= 2, 120)
    assert screen.child.poll() is None, screen.text[-2500:]
    screen.read_for(1.5)
    assert stage.opened() == [], f"opened while the comparison was running: {stage.opened()}"
    released = time.time()
    stage.looker.release()
    assert screen.end(240) == 0, screen.text[-2500:]
    opened = stage.opened()
    assert len(opened) == 1 and opened[0]["at"] >= released, (opened, released)
    shown = screen.shown()
    assert 6 in shown.steps and page_of(opened[0]["argv"][0]) == shown.address()[0]


def not_opened(stage: Any, shown: kd.Shown) -> None:
    closing = " ".join(" ".join(shown.closing).split())
    assert stage.opened() == [], stage.opened()
    assert kd.OPEN_IT in closing and kd.OPENING_IT not in closing, closing


@pytest.mark.parametrize("case", ["--no-open", "SSH_CONNECTION", "the open fails", "no display"])
def test_kd_67_where_no_browser_can_or_should_open_the_address_is_printed_to_open(stages: Any, story_demo: Any, case: str) -> None:
    """KD.67: with `--no-open`, over SSH (`SSH_CONNECTION` set), when the open call fails, and
    on Linux with neither `DISPLAY` nor `WAYLAND_DISPLAY`, the command runs to exit 0, prints the
    address with "Open it in a browser", and the address answers. Only a failed open may have
    asked the browser at all, and then once. (On a Mac a display is not looked for, so the last
    case opens the browser there.)"""
    stage = stages(story_demo)
    args, env = [], stage.env()
    if case == "--no-open":
        args = ["--no-open"]
    elif case == "SSH_CONNECTION":
        env = stage.env(SSH_CONNECTION="203.0.113.7 50000 203.0.113.8 22")
    elif case == "the open fails":
        stage.opens(False)
    else:
        env = stage.env(display=False)
    code, shown = stage.run(*args, env=env)
    assert code == 0, shown.text[-2500:]
    closing = " ".join(" ".join(shown.closing).split())
    if case == "the open fails":
        assert len(stage.opened()) == 1, stage.opened()
        assert kd.OPEN_IT in closing and kd.OPENING_IT not in closing, closing
    elif case == "no display" and not sys.platform.startswith("linux"):
        assert len(stage.opened()) == 1 and kd.OPENING_IT in closing, (stage.opened(), closing)
    else:
        not_opened(stage, shown)
    assert stage.page(shown.address()[0])[0] == 200


def test_kd_67_with_work_no_browser_is_opened_and_the_folder_is_removed(stages: Any, story_demo: Any) -> None:
    """KD.67: with `--work FOLDER` the demo is a throwaway: the six steps run, no browser is
    opened, and the closing says the folder was removed."""
    stage = stages(story_demo)
    work = stage.tmp / "work"
    code, shown = stage.run("--work", str(work))
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.text[-2500:]
    assert stage.opened() == [] and kd.OPENING_IT not in shown.text
    assert s.REMOVED in shown.text and not os.path.lexists(work)


def test_kd_67_run_again_it_shows_the_result_again_and_opens_the_page(stages: Any, story_demo: Any) -> None:
    """KD.67 (run again): where both runs are recorded, a second run of the command runs
    nothing, prints step 6 and the closing again with the same verdict line, and opens the page
    once more, once."""
    stage = stages(story_demo)
    code, first = stage.run()
    assert code == 0 and len(stage.opened()) == 1, first.text[-2500:]
    jobs = stage.jobs()
    code, again = stage.run()
    assert code == 0, again.text[-2500:]
    system = kd.Told(story_demo).system
    assert kd.ALREADY_RUN.format(folder=system) in again.flat(), again.text[-2500:]
    assert sorted(again.steps) == [6] and again.steps[6] == first.steps[6], (sorted(again.steps), again.step(6))
    assert stage.jobs() == jobs and again.address() == first.address()
    assert [page_of(o["argv"][0]) for o in stage.opened()] == [first.address()[0]] * 2, stage.opened()


# ================================================================ KD.72

def cached_python(tmp: Path) -> tuple[str, str]:
    """A Python whose environment sits where uvx keeps the one it makes for a single command
    (`<cache>/archive-v0/<name>`), and this test environment's packages for its import path."""
    prefix = tmp / "uv-cache" / "archive-v0" / "kd0000000000"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(prefix)], check=True, capture_output=True, timeout=120)
    return str(prefix / "bin" / "python"), sysconfig.get_paths()["purelib"]


@pytest.fixture
def through_uvx(stages: Any, story_demo: Any, tmp_path: Path) -> Any:
    python, site = cached_python(tmp_path)
    return stages(story_demo, python=python, more_path=[site])


def test_kd_72_run_from_uvs_cache_it_stays_up_until_ctrl_c_and_leaves_no_server(through_uvx: Any) -> None:
    """KD.72: run by a Python in uv's cache at a terminal, the command does not exit after the
    closing. Its last line is "Dashboard running. Ctrl-C stops it."; the closing does not say
    `poisson down` stops it, and gives the install line; the change page's address answers 200
    while it waits. After Ctrl-C it exits 0 and no server of its own is left: nothing listens on
    its port and no process of the run remains."""
    stage = through_uvx
    screen = stage.screen()
    assert screen.until(kd.FOREGROUND, 240), screen.text[-2500:]
    screen.read_for(2.0)
    assert screen.child.poll() is None, f"the command exited after its closing:\n{screen.text[-1500:]}"
    shown = screen.shown()
    assert [line.strip() for line in shown.lines if line.strip()][-1] == kd.FOREGROUND
    assert kd.STILL_UP not in shown.flat() and "pip install poisson-labs" in shown.flat(), "\n".join(shown.closing)
    address = shown.address()[0]
    assert stage.page(address)[0] == 200 and len(stage.opened()) == 1
    time.sleep(1.0)
    assert screen.child.poll() is None and stage.page(address)[0] == 200
    screen.interrupt()
    assert screen.end(90) == 0, screen.text[-1500:]
    s.until(lambda: not stage.server_up(), 10)
    assert not stage.server_up(), f"a server still listens on {stage.port} after Ctrl-C"
    assert stage.page(address)[0] != 200
    left = [line for line in s.processes_under(str(stage.tmp)) if "poisson_labs" in line]
    assert left == [], left


@pytest.mark.parametrize("case", ["--no-open", "--work", "no terminal"])
def test_kd_72_run_from_uvs_cache_without_a_browser_it_exits_as_an_installed_lab_does(through_uvx: Any, case: str) -> None:
    """KD.72: from uv's cache with `--no-open`, with `--work` or with no terminal, the command
    exits 0 after its closing and does not print the foreground line."""
    stage = through_uvx
    if case == "no terminal":
        done = stage.piped()
        code, text = done.code, done.text
    else:
        args = ["--no-open"] if case == "--no-open" else ["--work", str(stage.tmp / "work")]
        code, shown = stage.run(*args)
        text = shown.text
    assert code == 0, text[-2500:]
    assert kd.FOREGROUND not in text and stage.opened() == []
    assert sorted(kd.Shown(text).steps) == [1, 2, 3, 4, 5, 6]


def test_kd_72_an_installed_lab_exits_after_the_closing_and_the_address_still_answers(story_ran: Any) -> None:
    """KD.72: run by an installed lab, the command exits after the closing, does not print the
    foreground line, names `poisson look` and `poisson init` and the ask "set this repo up" and
    no install line, and the address still answers."""
    shown, stage = story_ran.ok().shown, story_ran.stage
    closing = " ".join(" ".join(shown.closing).split())
    assert kd.FOREGROUND not in story_ran.text and kd.STILL_UP in closing
    assert "poisson look" in closing and "poisson init" in closing and kd.SET_THIS_REPO_UP in closing, closing
    assert "pip install" not in closing and "poisson mcp install" not in closing and "/poisson" not in closing, closing
    assert stage.page(shown.address()[0])[0] == 200
