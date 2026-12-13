"""The frozen tests of this folder that the read tools replace, as a pytest plugin.

With the read tools the MCP server lists five tools, four of them clients of the local server;
its instructions string and install's second line change; and the lab has one module that may
import an HTTP client, `poisson_labs.client`. That changes what some of this folder's frozen
tests hold. The frozen files are left as they are. This file lists each frozen test that the
read tools change, with the test that takes its place, and takes the listed tests out of a run.
`test_f6_read_tools.py` holds the replacement tests and loads this file as a pytest plugin, so
the list is in force whenever the folder is run by its path.

The `downstream` tool itself is unchanged: every other frozen test of F6.3 to F6.35 still holds
of it, and the server passes them as they are.
"""

from __future__ import annotations

import pytest

#: Each frozen test the read tools change, by its id under `tests/f6_mcp/`, with what takes its
#: place: a test of `test_f6_read_tools.py`, or one of `tests/f6_read/`.
SUPERSEDED: dict[str, str] = {
    # F6.1: exactly one tool. Now five (F6.76); what F6.1 held of `downstream` still holds.
    "test_f6_server.py::test_f6_1_one_tool_named_downstream_and_no_other": "test_f6_1_five_tools_at_stage_4, and tests/f6_read/test_f6r_server.py::test_f6_76_exactly_five_tools_are_listed",
    "test_f6_server.py::test_f6_1_title_and_the_four_hints": "test_f6_1_downstreams_title_and_the_four_hints_at_stage_4",
    "test_f6_server.py::test_f6_1_description_to_the_character": "test_f6_1_downstreams_description_to_the_character_at_stage_4",
    "test_f6_server.py::test_f6_1_input_schema_is_the_table_of_4_3": "test_f6_1_downstreams_input_schema_is_the_table_of_4_3_at_stage_4",
    "test_f6_server.py::test_f6_1_output_schema_names_the_ten_keys_and_leaves_downstream_to_dwn1": "test_f6_1_downstreams_output_schema_at_stage_4",
    "test_f6_server.py::test_f6_1_a_tool_that_is_not_listed_cannot_be_called": "test_f6_1_a_tool_that_is_not_listed_cannot_be_called_at_stage_4",
    # F6.2: the instructions string changes with the read tools.
    "test_f6_server.py::test_f6_2_name_version_and_instructions": "test_f6_2_name_version_and_instructions_at_stage_4",
    # F6.6: the source imports no HTTP client. Now none but the lab's API client (F6.80).
    "test_f6_server.py::test_f6_6_the_labs_source_imports_no_http_client_and_no_network_module": "test_f6_6_the_labs_source_imports_no_http_client_but_its_api_client, and tests/f6_read/test_f6r_server.py::test_f6_80_the_api_client_is_the_one_module_that_imports_an_http_client",
    # These read the one listed tool's output schema. With five listed they read `downstream`'s.
    "test_f6_result.py::test_f6_10_one_text_block_that_parses_to_the_structured_content": "test_f6_10_one_text_block_that_parses_to_the_structured_content_at_stage_4",
    "test_f6_result.py::test_f6_10_every_result_validates_against_the_published_output_schema": "test_f6_10_every_result_validates_against_the_published_output_schema_at_stage_4",
    "test_f6_result.py::test_f6_10_schema_first_and_the_ten_keys_in_order_all_present": "test_f6_10_schema_first_and_the_ten_keys_in_order_all_present_at_stage_4",
    "test_f6_result.py::test_f6_12_is_error_is_true_only_for_a_bad_request": "test_f6_12_is_error_is_true_only_for_a_bad_request_at_stage_4",
    "test_f6_result.py::test_f6_13_worded_by_names_the_version_and_untrusted_is_the_fixed_sentence": "test_f6_13_worded_by_and_untrusted_at_stage_4",
    # F6.32: install's second line changes with the read tools.
    "test_f6_install.py::test_f6_32_lines_2_and_3_are_the_fixed_lines_to_the_character[claude-code]": "test_f6_32_lines_2_and_3_are_the_fixed_lines_at_stage_4[claude-code]",
    "test_f6_install.py::test_f6_32_lines_2_and_3_are_the_fixed_lines_to_the_character[cursor]": "test_f6_32_lines_2_and_3_are_the_fixed_lines_at_stage_4[cursor]",
    "test_f6_install.py::test_f6_32_lines_2_and_3_are_the_fixed_lines_to_the_character[codex]": "test_f6_32_lines_2_and_3_are_the_fixed_lines_at_stage_4[codex]",
    "test_f6_sandbox.py::test_f6_35_row_1_the_first_install_prints_the_eight_lines_and_writes_one_server": "test_f6_35_row_1_the_first_install_prints_the_eight_lines_at_stage_4",
}

#: The listed tests this run found in the frozen files, and whether it looked at those files.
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
