"""A journey's machine folder is removed only once every program started from its environment has
ended.

Journeys C, D and F each lay journey A's snapshot back on a machine at the same folder, so each
removes the folder the journey before it ran in. The lab's server and the programs its jobs start
keep writing under the machine's home for a moment after the server is told to stop; a removal
that runs while one of them writes finds a folder that is not empty and fails, and the next
journey with it. Nothing here runs a journey: the writer below stands in for a program of the
machine's environment that has not yet ended.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import jn_machine as m

#: A program of the machine's environment that writes new files under the machine's home for a
#: while after it is started, then ends of itself, as a stopping server's last writes do.
WRITER = """
import os, sys, time
home, seconds = sys.argv[1], float(sys.argv[2])
end = time.monotonic() + seconds
n = 0
while time.monotonic() < end:
    folder = os.path.join(home, "jobs", str(n % 7))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"line-{n}.json"), "w") as out:
        out.write("{}")
    n += 1
"""


def _machine_folder(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "m"
    (root / "env" / "bin").mkdir(parents=True)
    (root / "home").mkdir()
    python = root / "env" / "bin" / "python"
    python.symlink_to(sys.executable)
    return root, python


def _start_writer(root: Path, python: Path, seconds: float) -> subprocess.Popen[bytes]:
    child = subprocess.Popen([str(python), "-c", WRITER, str(root / "home"), str(seconds)],  # noqa: S603
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while not (root / "home" / "jobs").exists():
        assert child.poll() is None and time.monotonic() < deadline, "the writer did not start"
        time.sleep(0.01)
    return child


def test_a_machine_folder_is_removed_after_the_programs_of_its_environment_end(tmp_path: Path) -> None:
    root, python = _machine_folder(tmp_path)
    child = _start_writer(root, python, 3.0)
    try:
        left = m.remove_machine(root)
        assert child.poll() is not None, "the folder was removed while a program of its environment still ran"
        assert not root.exists()
        assert left == [], f"a program had to be stopped: {left}"
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(10)


def test_a_program_that_does_not_end_is_stopped_before_the_folder_is_removed(tmp_path: Path) -> None:
    root, python = _machine_folder(tmp_path)
    child = _start_writer(root, python, 600.0)
    try:
        left = m.remove_machine(root, seconds=2.0)
        assert child.wait(10) is not None and not root.exists()
        assert [line for line in left if str(child.pid) in line.split()[:1]], left
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(10)


def test_only_the_programs_of_that_machines_environment_are_waited_for(tmp_path: Path) -> None:
    root, python = _machine_folder(tmp_path)
    other, other_python = _machine_folder(tmp_path / "other")
    child = _start_writer(other, other_python, 600.0)
    try:
        began = time.monotonic()
        assert m.remove_machine(root, seconds=30.0) == []
        assert time.monotonic() - began < 20 and not root.exists()
        assert child.poll() is None, "a program of another machine was stopped"
    finally:
        child.kill()
        child.wait(10)
    assert os.path.isdir(other / "home")
