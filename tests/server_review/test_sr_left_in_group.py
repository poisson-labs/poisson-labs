"""Once a job's Prove has ended, whatever is still running in its process group is ended and
named, whether or not it holds the pipes the job reads Prove's output from.

The stand-in for Prove is a child started as a job starts Prove (a process group of its own, its
output on pipes). It starts one more process, as an agent's own server or tool would be, and
ends. Nothing here calls a model, reads a key or spends.
"""

from __future__ import annotations

import importlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

TOOLS = "poisson_labs.server._tools"

#: Started by the stand-in Prove with none of its pipes: it writes its pid, then lives for
#: `sys.argv[2]` seconds. With `deaf` it takes no interrupt, as a server that handles SIGINT
#: itself does not.
LEFT = r'''
import os, signal, sys, time
if sys.argv[3] == "deaf":
    signal.signal(signal.SIGINT, signal.SIG_IGN)
with open(sys.argv[1] + ".tmp", "w") as out:
    out.write(str(os.getpid()))
os.replace(sys.argv[1] + ".tmp", sys.argv[1])
time.sleep(float(sys.argv[2]))
'''

#: The stand-in Prove: starts the process above with no pipe of its own, waits until it is up,
#: prints one line and ends.
PROVE = r'''
import os, subprocess, sys, time
left, pid_file, seconds, how = sys.argv[1:5]
subprocess.Popen([sys.executable, left, pid_file, seconds, how], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL)
limit = time.monotonic() + 20
while not os.path.exists(pid_file) and time.monotonic() < limit:
    time.sleep(0.02)
print("prove ended")
'''

pytestmark = pytest.mark.skipif(os.name != "posix", reason="a job's process group is a POSIX one")


def alive(pid: int) -> bool:
    """Whether a process still runs: one that has ended and waits to be collected does not."""
    listed = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, check=False)
    return bool(listed.stdout.strip()) and not listed.stdout.strip().startswith("Z")


def prove_with_one_left(tmp_path: Path, seconds: float, how: str) -> tuple[Any, Path]:
    tools = importlib.import_module(TOOLS)
    left, prove, pid_file = tmp_path / "left.py", tmp_path / "prove.py", tmp_path / "left.pid"
    left.write_text(LEFT, encoding="utf-8")
    prove.write_text(PROVE, encoding="utf-8")
    child = subprocess.Popen([sys.executable, str(prove), str(left), str(pid_file), str(seconds), how], preexec_fn=tools.own_group,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return child, pid_file


def end(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def test_a_process_left_in_proves_group_with_none_of_its_pipes_is_ended_and_named(tmp_path: Path) -> None:
    """A process Prove's side started that holds none of Prove's pipes and takes no interrupt
    still runs in Prove's group when Prove ends. The read of Prove's end ends it within the
    time a job gives what outlives Prove, and says so in one line that names it."""
    tools = importlib.import_module(TOOLS)
    child, pid_file = prove_with_one_left(tmp_path, 120, "deaf")
    began = time.monotonic()
    try:
        out, _, said = tools.read_to_end(child)
        took = time.monotonic() - began
        pid = int(pid_file.read_text(encoding="utf-8"))
        still = alive(pid)
    finally:
        if pid_file.is_file():
            end(int(pid_file.read_text(encoding="utf-8")))
    assert out.strip() == b"prove ended", out
    assert not still, f"the process Prove left in its group (pid {pid}) still ran after Prove's end was read; the line was {said!r}"
    assert said is not None and said.startswith("1 process the run started (") and said.endswith("still ran when Prove ended, and was ended."), said
    assert "python" in said.lower(), said
    assert took < tools.PIPE_PATIENCE + 2 * tools.PIPE_END + 5, f"the read of Prove's end took {took:.1f} s"


def test_a_process_that_ends_on_its_own_in_time_is_left_to_and_nothing_is_said(tmp_path: Path) -> None:
    """A process still in Prove's group when Prove ends that ends by itself inside the time a
    job gives is not ended by the job, and the job's log gets no line about it. A Prove that
    left nothing running is read to its end with no line and no wait."""
    tools = importlib.import_module(TOOLS)
    child, pid_file = prove_with_one_left(tmp_path, 1.5, "hears")
    began = time.monotonic()
    try:
        out, _, said = tools.read_to_end(child)
        took = time.monotonic() - began
    finally:
        if pid_file.is_file():
            end(int(pid_file.read_text(encoding="utf-8")))
    assert out.strip() == b"prove ended" and said is None, (out, said)
    assert 1.0 < took < tools.PIPE_PATIENCE, f"the read took {took:.1f} s for a process that ended by itself after 1.5 s"
    alone = subprocess.Popen([sys.executable, "-c", "print('prove ended')"], preexec_fn=tools.own_group, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    began = time.monotonic()
    out, _, said = tools.read_to_end(alone)
    assert out.strip() == b"prove ended" and said is None, (out, said)
    assert time.monotonic() - began < 3, "a Prove that left nothing running was waited on"
