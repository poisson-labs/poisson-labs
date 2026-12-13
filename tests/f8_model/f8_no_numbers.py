"""The F8 tests that the ban on numbers replaces, for WORD's first rule line.

A model's worded sentence holds no number, and WORD's system text says so: its first rule line
says to use no numbers (F8.27). That changes what seven of F8.20's frozen tests hold: each
compares WORD's text with the earlier rule line. The frozen files are left as they are. This file
lists each frozen test the new rule line changes, with the test that takes its place, and takes
the listed tests out of a run. `test_f8_no_numbers.py` holds the replacement tests and loads this
file as a pytest plugin, so the list is in force whenever the folder is run by its path.

ROUTE's text is unchanged, and each test that took a frozen one's place still holds it as the
frozen test did.
"""

from __future__ import annotations

import pytest

_REQUESTS = "test_f8_calls.py::test_f8_20_the_requests_carry_the_two_texts_with_the_commands_and_f5s_glossary[{p}]"

#: Each frozen test the new rule line changes, by its id under `tests/f8_model/`, with what takes
#: its place in `test_f8_no_numbers.py`.
SUPERSEDED: dict[str, str] = {
    "test_f8_calls.py::test_f8_20_words_system_text_is_section_9_2s_exactly": "test_f8_27_words_system_text_is_stage_4s_exactly",
    "test_f8_calls.py::test_f8_20_the_texts_take_whatever_commands_and_words_they_are_given": "test_f8_27_the_texts_take_whatever_commands_and_words_they_are_given",
    "test_f8_calls.py::test_f8_20_the_texts_take_f5s_own_glossary": "test_f8_27_the_texts_take_f5s_own_glossary",
    **{_REQUESTS.format(p=p): f"test_f8_27_the_requests_carry_the_two_texts_with_the_commands_and_f5s_glossary[{p}]"
       for p in ("ollama", "anthropic", "openai", "url")},
}

#: The listed tests this run found in the frozen files, and whether it looked at those files.
FOUND: set[str] = set()
LOOKED: set[str] = set()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    gone = []
    for item in items:
        _, _, under = item.nodeid.partition("f8_model/")
        LOOKED.add(under.split("::")[0])
        if under in SUPERSEDED:
            FOUND.add(under)
            gone.append(item)
    if gone:
        config.hook.pytest_deselected(items=gone)
        items[:] = [item for item in items if item not in gone]
