"""Prove and Trace are started from the lab's own environment, where one install puts them.

`uv tool install poisson-labs` puts `poisson` alone on `PATH`: the tools it brought are in the
lab's own environment and nowhere a shell looks. The server finds each there first, as
`poisson prove` does, and then on `PATH`. git comes with no install of the lab, so it is found on
`PATH` alone.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import poisson_labs
from poisson_labs import _tools as own
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire

SRC = Path(poisson_labs.__file__).resolve().parent


def command(folder: Path, name: str) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    made = folder / name
    made.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    made.chmod(0o755)
    return str(made)


@pytest.fixture
def places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """The folder of the lab's own environment and the one folder on `PATH`, both empty."""
    environment, path = tmp_path / "environment", tmp_path / "path"
    environment.mkdir()
    path.mkdir()
    monkeypatch.setattr(own, "script_folder", lambda: str(environment))
    monkeypatch.setenv("PATH", str(path))
    return environment, path


@pytest.mark.parametrize("tool", [tools.PROVE, tools.TRACE])
def test_a_tool_beside_the_lab_is_found_with_nothing_on_path(places: tuple[Path, Path], tool: str) -> None:
    made = command(places[0], tool)
    assert tools.find(tool) == made


@pytest.mark.parametrize("tool", [tools.PROVE, tools.TRACE])
def test_the_one_beside_the_lab_is_taken_before_another_on_path(places: tuple[Path, Path], tool: str) -> None:
    """Another install's tool may be another version, on a store it writes otherwise."""
    command(places[1], tool)
    made = command(places[0], tool)
    assert tools.find(tool) == made


@pytest.mark.parametrize("tool", [tools.PROVE, tools.TRACE])
def test_a_tool_only_on_path_is_still_found(places: tuple[Path, Path], tool: str) -> None:
    made = command(places[1], tool)
    assert tools.find(tool) == made


@pytest.mark.parametrize("tool", [tools.PROVE, tools.TRACE])
def test_a_tool_in_neither_place_is_said_to_be_missing(places: tuple[Path, Path], tool: str) -> None:
    with pytest.raises(wire.Refuse) as refused:
        tools.find(tool)
    assert refused.value.reason == tools.MISSING[tool]


def test_git_is_found_on_path_alone(places: tuple[Path, Path]) -> None:
    """The person's own git, never one that lies beside the lab."""
    command(places[0], tools.GIT)
    with pytest.raises(wire.Refuse):
        tools.find(tools.GIT)
    made = command(places[1], tools.GIT)
    assert tools.find(tools.GIT) == made


def test_the_servers_doctor_finds_the_tools_where_a_run_does(lab: Any, places: tuple[Path, Path]) -> None:
    said = {one["name"]: one for one in lab.api.get("/doctor").must_be(200).json["tools"]}
    assert (said["prove"]["ok"], said["trace"]["ok"]) == (False, False)
    command(places[0], tools.PROVE)
    command(places[0], tools.TRACE)
    said = {one["name"]: one for one in lab.api.get("/doctor").must_be(200).json["tools"]}
    assert (said["prove"]["ok"], said["trace"]["ok"]) == (True, True), said
    assert said["prove"]["problem"] is None and said["trace"]["problem"] is None


def test_the_folder_looked_in_is_that_of_the_python_that_runs(tmp_path: Path) -> None:
    """In a process of its own, with no tool on `PATH`: the installed tools are found."""
    code = ("from poisson_labs.server import _tools as tools\n"
            "print(tools.find(tools.PROVE))\nprint(tools.find(tools.TRACE))\n")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONPATH": str(SRC.parent)}
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-1500:]
    folder = os.path.dirname(sys.executable)
    assert done.stdout.split() == [os.path.join(folder, tools.PROVE), os.path.join(folder, tools.TRACE)]


def test_no_other_part_of_the_lab_looks_for_a_tool_by_itself() -> None:
    """One place answers where a tool is. A second look by `PATH` alone would miss it."""
    looks = [f"{path.relative_to(SRC)}:{number}" for path in sorted(SRC.rglob("*.py"))
             for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
             if "which(" in line and any(word in line for word in ("PROVE", "TRACE", "poisson-prove", "poisson-trace"))]
    assert looks == []
