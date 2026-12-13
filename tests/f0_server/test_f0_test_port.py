"""F0.3a: `POISSON_LAB_TEST_PORT`, the port `poisson up` takes when it is given no `--port`.
It lets a test run keep its servers off 7878, so two runs on one machine do not collide.

Each test runs the command as a child process, with a home folder of its own and a free port.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from conftest import built
from f0_support import Box, answers, free_port, said

VARIABLE = "POISSON_LAB_TEST_PORT"
REFUSED = f"poisson up: {VARIABLE} is not a port from 1 to 65535. nothing was started."


@pytest.fixture
def box(tmp_path: Path) -> Iterator[Box | None]:
    if not built():
        yield None
        return
    made = Box(tmp_path / "box")
    yield made
    made.close()


def address_of(box: Box) -> str:
    return box.address_file.read_text(encoding="utf-8")


def test_f0_3a_up_with_no_port_serves_on_the_test_port(box: Box) -> None:
    port = free_port()
    box.env[VARIABLE] = str(port)
    done = box.up(port=False)
    assert done.returncode == 0, said(done)
    assert address_of(box).splitlines() == [f"http://127.0.0.1:{port}/api/v1"]
    reply = answers(port)
    assert reply is not None and reply.status == 200
    assert f"http://127.0.0.1:{port}/api/v1" in done.stdout


def test_f0_3a_a_command_that_starts_the_server_serves_on_the_test_port(box: Box) -> None:
    """The chat's first run, `init`, `setup`, `approve`, `open` and the MCP tools start the server
    through `poisson up` with no port: the one function they share takes the test port too."""
    port = free_port()
    box.env[VARIABLE] = str(port)
    code = "from poisson_labs.server import client\nlab = client.started('cli')\nprint(lab.port if lab is not None else 'none')"
    done = subprocess.run([sys.executable, "-c", code], cwd=str(box.cwd), env=box.env, capture_output=True, text=True,
                          timeout=90, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, said(done)
    assert done.stdout.strip() == str(port), said(done)
    assert address_of(box).splitlines() == [f"http://127.0.0.1:{port}/api/v1"]


def test_f0_3a_port_wins_over_the_test_port(box: Box) -> None:
    other = free_port()
    box.env[VARIABLE] = str(other)
    done = box.up()
    assert done.returncode == 0, said(done)
    assert address_of(box).splitlines() == [f"http://127.0.0.1:{box.port}/api/v1"]
    assert answers(other) is None


@pytest.mark.parametrize("value", ["0", "65536", "70000", "-1", "eight", "8000x", "80.5", "0x1f90"])
def test_f0_3a_a_test_port_that_is_no_port_is_refused_and_nothing_is_started(box: Box, value: str) -> None:
    box.env[VARIABLE] = value
    done = box.up(port=False)
    assert done.returncode == 1, said(done)
    assert (done.stdout, done.stderr) == ("", REFUSED + "\n")
    assert not box.home.exists() and not box.address_file.exists()


@pytest.mark.parametrize("args", [("--help",), ("up", "--help")])
def test_f0_3a_no_help_names_the_test_port(box: Box, args: tuple[str, ...]) -> None:
    done = box.run(*args)
    assert done.returncode == 0, said(done)
    assert VARIABLE not in said(done) and "TEST_PORT" not in said(done)
