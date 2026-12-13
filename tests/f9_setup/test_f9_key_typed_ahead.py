"""A key typed before the question's key is read is kept (`setup_cli.key`, which `poisson init`,
`poisson setup` and `poisson approve` read their one-key answers with).

`key` puts the terminal in one-key mode after the question is printed. A switch that discards
whatever was typed in between loses a `y` typed the moment `Run it? [y/N]` appears, and the
command waits for another. F14's frozen
`test_tc46_poisson_approve_inside_the_container_…` types exactly that.

Each case types into a pseudo-terminal before the reading process has started, so the key is
always there before the mode is switched.
"""

from __future__ import annotations

import os
import pty
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
READ = "import sys\nfrom poisson_labs import setup_cli\nsys.stderr.write(repr(setup_cli.key({allowed!r})))\n"


def drain(master: int) -> None:
    try:
        while os.read(master, 4096):
            pass
    except OSError:
        return


def read_key(typed: bytes, allowed: str | None = None) -> str:
    master, slave = pty.openpty()
    try:
        os.write(master, typed)
        # A terminal takes what is printed to it: the echo of the typed key is read away, as a
        # screen would, so nothing waits on output that nobody reads.
        threading.Thread(target=drain, args=(master,), daemon=True).start()
        child = subprocess.Popen([sys.executable, "-c", READ.format(allowed=allowed)], stdin=slave, stdout=slave, stderr=subprocess.PIPE,
                                 env={**os.environ, "PYTHONPATH": os.pathsep.join([str(SRC), os.environ.get("PYTHONPATH", "")])})
        try:
            _, said = child.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            pytest.fail("the key typed before the mode switch was discarded: the command is still waiting for one")
        assert child.returncode == 0, said
        return said.decode()
    finally:
        os.close(slave)
        os.close(master)


@pytest.mark.parametrize(("typed", "read"), [(b"y", "'y'"), (b"n", "'n'"), (b"y\r", "'y'"), (b"\r", "'\\n'")],
                         ids=["y", "n", "y-and-enter", "enter"])
def test_a_key_typed_before_the_mode_is_switched_is_read(typed: bytes, read: str) -> None:
    assert read_key(typed) == read


def test_typed_ahead_keys_outside_the_allowed_ones_are_passed_over_and_the_next_is_read() -> None:
    assert read_key(b"xqa", "ad") == "'a'"
