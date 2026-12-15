"""A second checkout of a system's repo is not that system.

Folder A is a system of the lab. Folder B is a copy of it, with the same `poisson.toml` and so
the same `[system] name`. `poisson up` in B says B is not registered. A coding agent's tools,
started in B, say the same and answer nothing from A's runs: no verdict, no plan, no job.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

LINE = "not registered    another folder is already a system under this poisson.toml's [system] name"
#: The tools that answer for the folder's own system when no `system` is given.
OWN = (("verdict", {}), ("where_runs_die", {}), ("evidence", {"seed": 1}), ("setup", {}), ("setup", {"check": True}), ("plan", {"kind": "baseline"}),
       ("plan", {"kind": "smoke"}), ("job", {}), ("fix_check", {}), ("pins", {}), ("pin", {"from": "airline-compare-1"}))


def tools(world: Any, folder: Path, *calls: tuple[str, Mapping[str, Any]]) -> list[dict]:
    """`poisson mcp` started in `folder` as a coding agent starts it, asked each call in turn."""
    import anyio
    from mcp import Client, StdioServerParameters

    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(folder)],
                                   env=world._chat_environ(), cwd=str(folder))

    async def session() -> list[dict]:
        async with Client(server, read_timeout_seconds=90) as client:
            return [(await client.call_tool(name, dict(given))).structured_content for name, given in calls]

    return anyio.run(session)


@pytest.fixture
def second(world: Any, tmp_path: Path) -> Path:
    """The demo laid down and registered (folder A), and a copy of it elsewhere (folder B)."""
    world.lay()
    copy = tmp_path / "second" / world.folder.name
    copy.parent.mkdir()
    shutil.copytree(world.folder, copy)
    return copy


def test_up_in_the_second_checkout_says_it_is_not_registered(world: Any, second: Path) -> None:
    ran = subprocess.run([sys.executable, "-m", "poisson_labs", "up"], cwd=second, env=world._chat_environ(), capture_output=True,
                         text=True, timeout=120, check=False)
    assert LINE in ran.stdout.splitlines(), ran.stdout + ran.stderr


def test_every_tool_that_answers_for_this_folder_refuses_in_the_second_checkout(world: Any, second: Path) -> None:
    plans = world.api.items(f"/systems/{world.sys}/plans")
    made = tools(world, second, *OWN)
    for (name, given), result in zip(OWN, made, strict=True):
        refusal = result.get("refusal")
        assert result["result"] == "not_here" and isinstance(refusal, dict), (name, given, result)
        assert refusal["reason"] == "name_taken", (name, given, refusal)
        # The line `poisson up` prints there, then what to do about it.
        assert refusal["sentence"].startswith(LINE + ". "), (name, refusal)
        assert "a [system] name of its own" in refusal["sentence"] and "the folder that is registered" in refusal["sentence"]
        assert result.get("answer") is None, (name, result)
    assert world.api.items(f"/systems/{world.sys}/plans") == plans, "a plan was made under the other folder's system"


def test_systems_in_the_second_checkout_says_this_folder_is_none_of_them(world: Any, second: Path) -> None:
    [listed] = tools(world, second, ("systems", {}))
    assert listed["result"] == "answered" and world.folder.name in [one["name"] for one in listed["systems"]["items"]]
    said = [line["sentence"] for line in listed["answer"]["lines"] if line["about"] == "this_folder"]
    assert len(said) == 1 and LINE in said[0] and said[0].startswith("This folder is none of them"), listed["answer"]


def test_the_registered_folder_is_answered_as_before(world: Any, second: Path) -> None:
    listed, planned, setup = tools(world, world.folder, ("systems", {}), ("plan", {"kind": "baseline"}), ("setup", {}))
    assert [line for line in listed["answer"]["lines"] if line["about"] == "this_folder"] == []
    for result in (planned, setup):
        assert (result.get("refusal") or {}).get("reason") != "name_taken", result
    assert planned["result"] in ("planned", "not_ready"), planned
    assert len(world.api.items(f"/systems/{world.sys}/plans")) == 1


def test_a_named_system_is_still_answered_from_another_folder(world: Any, second: Path) -> None:
    """Asking for a system by name is asking for that system, wherever the tool was started."""
    [setup] = tools(world, second, ("setup", {"system": world.folder.name}))
    assert (setup.get("refusal") or {}).get("reason") != "name_taken", setup
