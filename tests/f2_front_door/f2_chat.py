"""The frozen tests of F2 that the chat replaces, each with the test that takes its place.

`poisson` typed alone opens the terminal chat, which changes what some of F2's frozen tests
hold. The frozen files are left as they are. This file lists each replaced test with the test
that takes its place, and takes the listed tests out of a run. `test_f2_chat.py` holds the
replacing tests and loads this file as a pytest plugin, so the list is in force whenever the
folder is run by its path.
"""

from __future__ import annotations

import pytest

#: Each frozen test the chat replaces, by its id under `tests/f2_front_door/`, with what takes its
#: place: a test of `test_f2_chat.py`, or one of `tests/f4_chat/` where only a real terminal
#: can show it.
SUPERSEDED: dict[str, str] = {
    # F2.2: what `poisson` alone does
    "test_f2_tree.py::test_f2_2_typed_alone_into_a_pipe_it_prints_the_name_line_and_the_four_commands": "test_f2_2_typed_alone_into_a_pipe_it_prints_the_name_line_and_no_command_list",
    "test_f2_tree.py::test_f2_2_into_a_pipe_there_are_no_bars_and_no_colour": "test_f2_2_into_a_pipe_there_are_no_bars_and_no_colour_at_stage_2",
    "test_f2_tree.py::test_f2_2_on_a_terminal_the_bars_come_first_in_colour": "tests/f4_chat/test_f4_banner.py::test_f4_8_on_a_later_launch_the_banner_is_the_bars_in_cobalt_and_the_name_line, and test_f2_2_with_input_not_a_terminal_there_are_no_bars_even_on_a_terminal",
    "test_f2_tree.py::test_f2_2_on_a_terminal_with_no_color_set_there_are_no_bars": "test_f2_2_on_a_terminal_with_no_color_set_there_are_no_bars_at_stage_2, and tests/f4_chat/test_f4_banner.py::test_f4_8_without_colour_the_bars_are_left_out",
    "test_f2_tree.py::test_f2_2_typed_alone_it_changes_nothing_and_starts_nothing": "test_f2_2_typed_alone_it_writes_only_its_own_state_folder_and_starts_nothing",
    # F2.4: the word "chat" may now be printed
    "test_f2_tree.py::test_f2_4_no_help_text_names_anything_unbuilt[poisson --help]": "test_f2_4_the_help_of_poisson_names_the_chat_and_nothing_unbuilt[--help]",
    "test_f2_tree.py::test_f2_4_no_help_text_names_anything_unbuilt[poisson -h]": "test_f2_4_the_help_of_poisson_names_the_chat_and_nothing_unbuilt[-h]",
    "test_f2_tree.py::test_f2_4_typed_alone_it_names_nothing_unbuilt[into a pipe]": "test_f2_4_typed_alone_it_names_nothing_unbuilt_at_stage_2[into a pipe]",
    "test_f2_tree.py::test_f2_4_typed_alone_it_names_nothing_unbuilt[on a terminal]": "test_f2_4_typed_alone_it_names_nothing_unbuilt_at_stage_2[on a terminal]",
    # `--dir` is now taken by `poisson` alone
    "test_f2_tree.py::test_f2_5_dir_is_not_taken_typed_alone_or_by_version[poisson --dir .]": "test_f2_5_dir_is_taken_typed_alone_at_stage_2",
    "test_f2_output.py::test_f2_18_an_error_is_on_standard_error_and_standard_output_is_empty[--dir typed alone]": "test_f2_18_dir_with_no_value_is_an_error_on_standard_error",
    "test_f2_output.py::test_f2_19_a_wrong_command_line_is_exit_2_for_every_command[--dir typed alone]": "test_f2_19_dir_with_no_value_typed_alone_is_exit_2",
    "test_f2_doctor_and_help.py::test_f2b_3_a_first_word_that_begins_with_a_hyphen_is_an_unknown_option[poisson --dir .]": "test_f2_5_dir_is_taken_typed_alone_at_stage_2",
    # F2.8 and F2.20, typed alone
    "test_f2_tree.py::test_f2_8_on_a_terminal_too": "test_f2_8_on_a_terminal_too_at_stage_2",
    "test_f2_output.py::test_f2_20_no_command_but_doctor_starts_a_program_and_none_opens_a_connection[poisson ]": "test_f2_20_typed_alone_it_starts_no_program_and_needs_no_network, and tests/f4_chat/test_f4_opening.py::test_f4_4_a_stage_2_session_connects_to_nothing_but_this_machine",
    # the tests of `poisson help` and of the bars
    "test_f2_doctor_and_help.py::test_f2b_2_poisson_help_prints_what_poisson_alone_prints[call]": "test_f2b_2_poisson_help_prints_what_poisson_help_flag_prints[call]",
    "test_f2_doctor_and_help.py::test_f2b_2_poisson_help_prints_what_poisson_alone_prints[script]": "test_f2b_2_poisson_help_prints_what_poisson_help_flag_prints[script]",
    "test_f2_doctor_and_help.py::test_f2b_2_poisson_help_prints_what_poisson_alone_prints[module]": "test_f2b_2_poisson_help_prints_what_poisson_help_flag_prints[module]",
    "test_f2_doctor_and_help.py::test_f2b_2_on_a_terminal_too": "test_f2b_2_on_a_terminal_too_at_stage_2",
    "test_f2_doctor_and_help.py::test_f2b_8_into_a_terminal_that_is_not_utf_8_doctor_still_answers": "test_f2b_8_into_a_terminal_that_is_not_utf_8_doctor_and_poisson_alone_still_answer",
    "test_f2_doctor_and_help.py::test_f2b_8_an_empty_no_color_is_not_set": "tests/f4_chat/test_f4_opening.py::test_f4_1_an_empty_no_color_is_not_set",
    "test_f2_doctor_and_help.py::test_f2b_8_the_bars_are_cobalt": "tests/f4_chat/test_f4_banner.py::test_f4_8_on_a_later_launch_the_banner_is_the_bars_in_cobalt_and_the_name_line",
}

#: The listed tests this run found in the frozen files, and whether it looked at those files.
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
