"""The read-tools tests of this folder that the plan tools replace, as a pytest plugin.

With the plan tools the MCP server lists the read tools and `setup`, `plan` and `job` (F6.38),
and its instructions string changes (F6.39). So three of `test_f6_read_tools.py`'s tests, which
hold the five-tool list and its string, cannot hold, and they are taken out of a run. The frozen
files are left as they are; this file lists each test taken out with what holds it now, and
`test_f6_plan_tools.py` loads it as a pytest plugin, so the list is in force whenever the folder
is run by its path.
"""

from __future__ import annotations

import pytest

#: Each read-tools test of this folder that the plan tools change, by its id under
#: `tests/f6_mcp/`, with what holds it now: a test of `test_f6_plan_tools.py`, or one of
#: `tests/f6_plan/`.
SUPERSEDED: dict[str, str] = {
    "test_f6_read_tools.py::test_f6_1_five_tools_at_stage_4":
        "tests/f6_plan/test_f6p_server.py::test_f6_38_exactly_the_eight_tools_that_work_are_listed",
    "test_f6_read_tools.py::test_f6_1_a_tool_that_is_not_listed_cannot_be_called_at_stage_4":
        "test_f6_1_a_tool_that_is_not_listed_cannot_be_called_at_stage_6, and "
        "tests/f6_plan/test_f6p_server.py::test_f6_40_a_session_that_calls_every_tool_every_way_sends_none_of_them",
    "test_f6_read_tools.py::test_f6_2_name_version_and_instructions_at_stage_4":
        "test_f6_2_name_version_and_instructions_at_stage_6, and "
        "tests/f6_plan/test_f6p_server.py::test_f6_39_the_instructions_string_is_stage_6s_to_the_character",
}

#: The listed tests this run found, and the files it looked at.
FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f6_mcp/")
        LOOKED.add(under.split("::")[0])
        if under in SUPERSEDED:
            FOUND.add(under)
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]
