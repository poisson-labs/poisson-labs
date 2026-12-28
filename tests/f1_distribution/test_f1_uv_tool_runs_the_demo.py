"""The built wheel, installed with `uv tool install` into empty folders, runs the demo to its end.

`uv tool install` puts `poisson` alone on PATH: the tools it brings stay in the environment uv made
for it. The demo runs Prove three times and reads Trace, so it reaches its end only when the lab's
server finds them there.
"""

from __future__ import annotations

import os
import socket
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

import f1_support as s
from f1_support import Env, Lab
from test_f1_one_install_end_to_end import Journey

TOOLS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")


class UvTool(Journey):
    """One install by `uv tool install`, with `poisson` and the system's own programs on PATH."""

    def __init__(self, lab: Lab) -> None:
        super().__init__(lab, "journey-uv-tool-demo")
        self.env = Env(self.folder / "shim", self.env.home)
        self.env.bin.mkdir(parents=True)
        self.tools = self.folder / "tools"
        with socket.socket() as held:
            held.bind(("127.0.0.1", 0))
            port = held.getsockname()[1]
        self.index = {**self.index, "UV_TOOL_DIR": str(self.tools), "UV_TOOL_BIN_DIR": str(self.env.bin),
                      "UV_PYTHON": sys.executable, "POISSON_LAB_TEST_PORT": str(port)}  # fmt: skip

    def inside(self) -> Env:
        return Env(self.tools / s.NAME, self.env.home)

    def environ(self) -> dict[str, str]:
        made = super().environ()
        made["PATH"] = f"{self.env.bin}{os.pathsep}/usr/bin:/bin:/usr/sbin:/sbin"
        return made


@pytest.fixture(scope="module")
def installed(lab: Lab) -> Iterator[UvTool]:
    journey = UvTool(lab)
    done = journey.sh("install", f'"{s.uv()}" tool install poisson-labs')
    assert done.code == 0, str(done)
    yield journey
    journey.sh("down", "poisson down")


def test_poisson_is_on_path_and_no_tool_is(installed: UvTool) -> None:
    assert Path(installed.sh("which", "command -v poisson").out.strip()).parent == installed.env.bin
    for tool in TOOLS:
        assert installed.sh(tool, f"command -v {tool}").code != 0, f"{tool} is on PATH here: this run shows nothing"


def test_the_demo_runs_to_its_end_and_its_result_can_be_asked_about(installed: UvTool) -> None:
    demo = installed.sh("demo", "poisson demo --no-open")
    assert demo.code == 0 and "6 of 6" in demo.out, str(demo)
    assert "on_time_complaint   resolved 31 of 31 before the edit, 0 of 31 after" in demo.out, demo.out[-3000:]
    # `/stats` asks Prove and `/where` asks Trace, each from the environment uv made.
    asked = installed.sh("asked", "printf '/stats\\n/where\\n' | poisson", cwd=installed.empty / "airline-support")
    assert asked.code == 0, str(asked)
    assert "on_time_complaint  100.0 → 0.0 points" in asked.out, asked.out[-3000:]
    assert "31 conversations that did not resolve in on_time_complaint ended at step" in asked.out, asked.out[-3000:]
