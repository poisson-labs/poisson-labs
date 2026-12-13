"""The frozen tests of F2 that the one install replaces, each with the test that takes its place.

The one install adds the five tool words, the tool lines of `doctor` and the keys of `version
--json`. The frozen files are left as they are. This file lists each replaced test and takes the
listed tests out of a run; the `test_f2_one_install_*.py` modules load it as a pytest plugin, so
the list is in force whenever the folder is run by its path. `test_f2_one_install_amended.py`
holds the tests that take their place.
"""

from __future__ import annotations

import importlib

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> None:
    """Every one-install test starts by importing the lab's tested-with table
    (`poisson_labs._tested`), inside the test's own call, so that without it each one is a plain
    failure with one reason: the module is missing. That holds for the tests of what the lab
    never does too."""
    if pyfuncitem.module.__name__.startswith("test_f2_one_install"):
        importlib.import_module("poisson_labs._tested")

_HERE = "test_f2_one_install_amended.py::"

#: Each frozen test the one install replaces, by its id under `tests/f2_front_door/`, with what
#: takes its place. The frozen files are left as they are; the listed tests are taken out of a run.
SUPERSEDED: dict[str, str] = {
    # the first words, with the five tool words among them (F2.1, F2.3, `test_f2_up_down.py`)
    "test_f2_tree.py::test_f2_1_the_tree_is_version_doctor_mcp_and_mcp_install_with_section_3s_flags":
        _HERE + "test_f2_1_the_tree_is_the_tree_as_built_and_the_five_tool_words",
    "test_f2_up_down.py::test_f2_s3_up_and_down_are_in_the_tree_with_their_flags":
        _HERE + "test_f2_s3_up_and_down_are_still_in_the_tree_with_their_flags",
    "test_f2_up_down.py::test_f2_s3_the_line_for_a_word_outside_the_tree_names_the_five_first_words[frobnicate]":
        _HERE + "test_f2_s3_the_line_for_a_word_outside_the_tree_names_every_first_word",
    "test_f2_up_down.py::test_f2_s3_the_line_for_a_word_outside_the_tree_names_the_five_first_words[login]":
        _HERE + "test_f2_s3_the_line_for_a_word_outside_the_tree_names_every_first_word",
    "test_f2_up_down.py::test_f2_s3_the_line_for_a_word_outside_the_tree_names_the_five_first_words[serve]":
        _HERE + "test_f2_s3_the_line_for_a_word_outside_the_tree_names_every_first_word",
    "test_f2_up_down.py::test_f2_s3_a_word_that_is_not_shown_gets_the_same_five":
        _HERE + "test_f2_s3_a_word_that_is_not_shown_gets_the_same_words",
    # `doctor --json`'s 22 fields (F2.16, `test_f2_up_down.py`)
    "test_f2_doctor.py::test_f2_16_every_fact_of_the_screen_is_a_field":
        _HERE + "test_f2_16_every_fact_of_the_screen_is_a_field_at_stage_5",
    "test_f2_doctor.py::test_f2_16_what_is_not_known_is_null":
        _HERE + "test_f2_16_what_is_not_known_is_null_at_stage_5",
    "test_f2_up_down.py::test_f2_s3_doctor_json_has_19_fields_with_server_among_them":
        _HERE + "test_f2_s3_doctor_json_has_22_fields_with_server_after_git",
    # `version --json`'s ten keys (F2.9)
    "test_f2_version.py::test_f2_9_json_is_one_document_with_schema_first_and_the_five_keys":
        _HERE + "test_f2_9_json_is_one_document_with_schema_first_and_the_ten_keys",
    # the programs `doctor` starts (F2.13, F2.20, `test_f2_up_down.py`)
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[an empty folder-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[an empty folder---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a setup file and nothing else-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a setup file and nothing else---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a setup file that is not TOML-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a setup file that is not TOML---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[accepted, with no repo name-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[accepted, with no repo name---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[accepted and changed since-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[accepted and changed since---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a record and no accept-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a record and no accept---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a repo whose folder is gone-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[a repo whose folder is gone---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[recorded runs and no record-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[recorded runs and no record---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[one coding agent-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[one coding agent---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed, with no git-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed, with no git---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed, with an old git-the screen]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_doctor.py::test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell[installed, with an old git---json]":
        _HERE + "test_f2_13_doctor_starts_git_version_and_the_five_version_commands_with_no_shell",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[everything installed-poisson doctor]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[everything installed-poisson doctor --json]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[everything installed-poisson doctor --dir .]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[nothing installed-poisson doctor]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[nothing installed-poisson doctor --json]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_output.py::test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection[nothing installed-poisson doctor --dir .]":
        _HERE + "test_f2_20_doctor_starts_git_version_and_the_version_commands_and_opens_no_connection",
    "test_f2_up_down.py::test_f2_s3_with_no_address_file_doctor_opens_no_connection_and_starts_only_git":
        _HERE + "test_f2_s3_with_no_address_file_doctor_opens_no_connection_and_starts_git_and_the_version_commands",
    # the screen's lines
    "test_f2_doctor_and_help.py::test_f2b_8_with_no_setup_file_the_lines_about_it_are_left_out":
        _HERE + "test_f2b_8_with_no_setup_file_the_lines_about_it_are_left_out_at_stage_5",
    "test_f2_up_down.py::test_f2_s3_the_ready_screen_has_twelve_lines":
        _HERE + "test_f2_s3_the_ready_screen_has_seventeen_lines",
    # the tests of the lab's record of the checkout, as built
    "test_f2_doctor_and_help.py::test_f2b_7_a_record_of_a_newer_version_is_not_ready[through F7 as built]":
        _HERE + "test_f2b_7_a_record_of_a_newer_version_is_not_ready_in_the_installers_form",
    "test_f2_doctor_and_help.py::test_f2b_7_with_f7_not_importable_doctor_still_reads_the_record":
        _HERE + "test_f2b_7_with_f7_not_importable_doctor_still_reads_the_record_at_stage_5",
    "test_f2_doctor_and_help.py::test_f2b_7_as_built_doctor_reads_the_record_through_f7":
        _HERE + "test_f2b_7_as_built_doctor_reads_the_record_through_f7_at_stage_5",
}

FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f2_front_door/")
        LOOKED.add(under.split("::")[0])
        if under in SUPERSEDED:
            FOUND.add(under)
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]
