"""What a test run leaves running is stopped when the run ends, also when it is killed
(`tests/leftovers.py`)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import leftovers
import pytest

SLEEPS = [sys.executable, "-I", "-c", "import time; time.sleep(120)"]
#: A run of its own: it leaves a process in FOLDER, in a session of its own as `poisson up` does,
#: says its id, and waits to be killed.
RUN = """
import subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from leftovers import watching
with watching(Path(sys.argv[2])):
    child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(120)"],
                             cwd=sys.argv[2], start_new_session=True, stdout=subprocess.DEVNULL)
    print(child.pid, flush=True)
    time.sleep(120)
"""


def runs(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_f0_a_server_left_when_the_run_ends_is_stopped_and_said_and_one_elsewhere_is_not(tmp_path: Path) -> None:
    folder, elsewhere = tmp_path / "run", tmp_path / "run-of-another"
    folder.mkdir()
    elsewhere.mkdir()
    with subprocess.Popen(SLEEPS, cwd=elsewhere, start_new_session=True) as other:
        try:
            with pytest.warns(UserWarning, match="left these processes running") as said:
                with leftovers.watching(folder):
                    mine = subprocess.Popen(SLEEPS, cwd=folder, start_new_session=True)
            assert mine.wait(5) == -signal.SIGTERM
            assert str(mine.pid) in str(said[0].message) and str(other.pid) not in str(said[0].message)
            assert other.poll() is None, "a process outside the run's folder was stopped"
        finally:
            other.kill()


def test_f0_a_server_left_by_a_run_that_is_killed_is_stopped(tmp_path: Path) -> None:
    run = subprocess.Popen([sys.executable, "-I", "-c", RUN, str(Path(leftovers.__file__).parent), str(tmp_path)],
                           stdout=subprocess.PIPE, text=True)
    assert run.stdout is not None
    left = int(run.stdout.readline())
    assert runs(left)
    run.kill()
    run.communicate()
    deadline = time.monotonic() + 60
    while runs(left) and time.monotonic() < deadline:
        time.sleep(0.1)
    if runs(left):
        os.kill(left, signal.SIGKILL)
        pytest.fail("the process was still running a minute after its run was killed")
