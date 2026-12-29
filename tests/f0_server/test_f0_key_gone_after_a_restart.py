"""A key that only the server started before had is named when that server is started again.

A run is given the keys of the server that starts it. After an upgrade, or for a key of this shell,
the server is stopped and started from the shell the command runs in. A key that was set only where
the old one was started is then gone. The line of the restart names it and says what to do. No
value is read, printed or kept.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from f0_support import Box, said
from test_f0_another_version import MOVED, OLD, STARTED, left_running, source_of, version
from test_f0_key_of_this_shell import box, key_of  # noqa: F401

GONE = " {key} was set only where the old one was started, so no run finds it now. Set it here, then: poisson down, then poisson up."


@pytest.fixture
def old_source(tmp_path: Path) -> Path:
    return source_of(tmp_path / "old", OLD)


def test_up_names_the_key_that_went_with_the_old_server(box: Box, old_source: Path) -> None:  # noqa: F811
    left_running(box, old_source)
    value = box.env.pop(key_of(box))
    done = box.run("up")
    assert done.returncode == 0 and done.stdout.splitlines()[0] == MOVED + GONE.format(key=key_of(box)), said(done)
    assert value not in said(done)
    # What it says to do is what works.
    box.env[key_of(box)] = value
    assert box.run("down").returncode == 0 and box.up().returncode == 0
    keys = box.api().get("/keys").must_be(200).json["keys"]
    assert [one["found"] for one in keys if one["name"] == key_of(box)] == [True]


def test_a_command_that_moves_the_server_names_it_too(box: Box, old_source: Path) -> None:  # noqa: F811
    left_running(box, old_source)
    del box.env[key_of(box)]
    done = subprocess.run([sys.executable, "-c", STARTED], env=box.env, cwd=box.cwd, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    expected = f"the lab's server was still version {OLD}. it now runs {version(box)}." + GONE.format(key=key_of(box)).replace("Set it", "set it")
    assert expected in done.stdout, said(done)


@pytest.mark.parametrize("where", ["this shell", "the folder's .env"])
def test_a_key_the_new_server_finds_is_not_named(box: Box, old_source: Path, where: str) -> None:  # noqa: F811
    left_running(box, old_source)
    if where != "this shell":
        file = Path(box.lab.backend.folder) / ".env"
        file.write_text((file.read_text(encoding="utf-8") if file.is_file() else "") + f"{key_of(box)}={box.env.pop(key_of(box))}\n", encoding="utf-8")
    assert box.run("up").stdout.splitlines()[0] == MOVED


def test_two_keys_are_both_named() -> None:
    from poisson_labs.server import command

    held: list[Any] = [{"name": "A_KEY", "found": False}, {"name": "B_KEY", "found": False}, {"name": "C_KEY", "found": True}]
    kept, command._keys = command._keys, lambda home, port: held
    try:
        assert command.gone(Path("/nowhere"), 1, ["A_KEY", "B_KEY", "C_KEY"]) == \
            " A_KEY and B_KEY were set only where the old one was started, so no run finds them now. Set them here, then: poisson down, then poisson up."
    finally:
        command._keys = kept
