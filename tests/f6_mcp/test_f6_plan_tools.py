"""The MCP server's read-tools tests, as the plan tools change them.

Each test here takes the place of one `f6_plan_tools.py` lists and takes out of the run, holding
what it held beyond the change to the tool list: the server's name and version beside the plan
tools' instructions, and the names that start or stop something answering nothing. The plan
tools' own tool list and string are held by `tests/f6_plan/`.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from f6_support import SERVER_NAME, Box, lab_version

pytest_plugins = ("f6_plan_tools",)

#: The plan tools' instructions string, read from `tests/f6_plan/`'s own test support
#: (`INSTRUCTIONS`), so the two folders cannot drift apart. Read from its source, not imported:
#: that module brings the plan tests' world with it.
_PLAN_SUPPORT = Path(__file__).resolve().parents[1] / "f6_plan" / "f6p_support.py"


def stage_6_instructions() -> str:
    tree = ast.parse(_PLAN_SUPPORT.read_text(encoding="utf-8"))
    (value,) = [node.value for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "INSTRUCTIONS" for t in node.targets)]
    held = ast.literal_eval(value)
    assert isinstance(held, str) and held
    return held


def test_f6_stage_6_every_listed_test_is_still_in_the_frozen_files() -> None:
    """A listed test that has gone from the frozen files, or been renamed, is a list to mend."""
    from f6_plan_tools import FOUND, LOOKED, SUPERSEDED  # here, so pytest loads it as a plugin first

    files = {name.split("::")[0] for name in SUPERSEDED}
    if not files <= LOOKED:
        pytest.skip("the frozen files were not part of this run")
    assert set(SUPERSEDED) - FOUND == set()
    assert len(SUPERSEDED) == 3


def test_f6_1_a_tool_that_is_not_listed_cannot_be_called_at_stage_6(box: Box) -> None:
    """No tool starts, stops or approves anything, and `history` is not served: the read-tools
    test, less `plan` and `job`, which are now listed."""
    box.setup()

    async def talk(client: Any) -> list[str]:
        answered_to = []
        for name in ("history", "start", "approve", "stop"):
            try:
                result = await client.call_tool(name, {})
            except Exception:
                continue
            if not result.is_error:
                answered_to.append(name)
        return answered_to

    assert box.serve(talk) == []
    assert box.calls("answer") == []


def test_f6_2_name_version_and_instructions_at_stage_6(box: Box) -> None:
    """F6.2 with the plan tools: the server's name and the lab's version as before, and the plan
    tools' instructions string (F6.39)."""
    box.setup()

    async def talk(client: Any) -> tuple[str, str, str | None]:
        return client.server_info.name, client.server_info.version, client.instructions

    name, version, instructions = box.serve(talk)
    assert name == SERVER_NAME
    assert version == lab_version()
    assert instructions == stage_6_instructions()
