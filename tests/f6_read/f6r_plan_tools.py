"""The tests of this folder that the plan tools' tests replace, taken out of a run.

The MCP server lists the four read tools and `setup`, `plan` and `job` (F6.38), its
instructions string speaks of planning too (F6.39), and its `plan` and `job` tools answer. So
four of this folder's tests, which hold the five-tool list, the read-only instructions string
and "nothing runs", no longer hold, and are taken out of a run; `SUPERSEDED` names the tests
that hold each now. F6.80 and F6.82 are held in place in `test_f6r_server.py`, since what they
hold beside the one-client rule still holds of the plan tools' modules. The listed files are
left as they are; `test_f6r_plan_tools.py` loads this file as a pytest plugin, so the list is in
force whenever the folder is run by its path.
"""

from __future__ import annotations

import pytest

_PLAN = "tests/f6_plan/test_f6p_server.py::"

#: Each test of this folder that the plan tools change, by its id under `tests/f6_read/`, with
#: the tests that hold it now.
SUPERSEDED: dict[str, str] = {
    "test_f6r_server.py::test_f6_76_exactly_five_tools_are_listed":
        _PLAN + "test_f6_38_exactly_the_eight_tools_that_work_are_listed",
    "test_f6r_server.py::test_f6_76_a_tool_that_is_not_listed_cannot_be_called":
        "tests/f6_mcp/test_f6_plan_tools.py::test_f6_1_a_tool_that_is_not_listed_cannot_be_called_at_stage_6, and "
        + _PLAN + "test_f6_40_a_session_that_calls_every_tool_every_way_sends_none_of_them",
    "test_f6r_server.py::test_f6_77_the_instructions_string_is_stage_4s_to_the_character":
        "tests/f6_mcp/test_f6_plan_tools.py::test_f6_2_name_version_and_instructions_at_stage_6, and "
        + _PLAN + "test_f6_39_the_instructions_string_is_stage_6s_to_the_character",
    "test_f6r_fixture.py::test_f6_111_row_9_nothing_runs_a_comparison_again":
        _PLAN + "test_f6_40_a_session_that_calls_every_tool_every_way_sends_none_of_them, "
        + _PLAN + "test_f6_40_a_free_smoke_plan_is_still_only_a_plan, and "
        + _PLAN + "test_f6_41_the_servers_own_code_writes_no_file",
}

#: The listed tests this run found, and the files it looked at.
FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f6_read/")
        LOOKED.add(under.split("::")[0])
        if under in SUPERSEDED:
            FOUND.add(under)
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]
