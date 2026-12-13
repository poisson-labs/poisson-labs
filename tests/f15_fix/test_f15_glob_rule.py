"""The fix plan reads a scenario's `files` patterns by the one rule: each matched whole against a
changed file's path from the setup file's folder.

    a pattern with no `/`   matches in that folder only
    `?`                     one character, never a `/`
    `[...]`                 one character of the class
    a pattern ending in `/` everything under that folder

A working tree that differs from the old commit in a file a pattern matches is `setup_changed`;
one that differs only in files no pattern matches is planned. `*` and `**` are held beside these
in `test_f15_scenario_files.py`.
"""

from __future__ import annotations

from typing import Any

import pytest

from test_f15_scenario_files import FILES, HOWS, changed, declared, delete, edit, ready, setup_changed

pytestmark = [pytest.mark.server, pytest.mark.git]

#: The frozen files, and three at the top of the folder beside the setup file.
MORE = {**FILES, "refunds.toml": "# at the top\n", "notes.md": "# notes at the top\n", "scenarios/order.toml": "# no s\n"}


@pytest.mark.parametrize("how", HOWS)
def test_a_pattern_with_no_slash_matches_a_file_beside_the_setup_file(worlds: Any, how: str) -> None:
    world = worlds(scenario_files=MORE, declares={"refund-simple": ["refunds.toml"]}, after_load=edit("refunds.toml", how))
    assert declared(world.folder) == {"refund-simple": ["refunds.toml"]} and "refunds.toml" in changed(world)
    setup_changed(world)


@pytest.mark.parametrize("pattern", ["refunds.toml", "*.toml"])
@pytest.mark.parametrize("path", ["scenarios/refunds.toml", "scenarios/deep/orders.toml"])
def test_a_pattern_with_no_slash_never_matches_further_down(worlds: Any, pattern: str, path: str) -> None:
    """Anchored at the setup file's folder: a file of that name, or of that ending, in a folder
    below is not matched."""
    world = worlds(scenario_files=MORE, declares={"refund-simple": [pattern]}, after_load=edit(path, "committed since"))
    assert path in changed(world)
    ready(world)


def test_a_star_with_no_slash_matches_the_files_beside_the_setup_file(worlds: Any) -> None:
    world = worlds(scenario_files=MORE, declares={"refund-simple": ["*.md"]}, after_load=edit("notes.md"))
    setup_changed(world)


@pytest.mark.parametrize("how", HOWS)
def test_a_question_mark_matches_one_character(worlds: Any, how: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": ["scenarios/order?.toml"]},
                   after_load=edit("scenarios/orders.toml", how))
    setup_changed(world)


@pytest.mark.parametrize("pattern, path", [("scenarios/order?.toml", "scenarios/order.toml"),
                                           ("scenarios/orders?.toml", "scenarios/orders.toml"),
                                           ("scenarios?orders.toml", "scenarios/orders.toml"),
                                           ("scenarios/?/orders.toml", "scenarios/deep/orders.toml")],
                         ids=["not-none", "not-none-at-the-end", "not-a-slash", "not-several"])
def test_a_question_mark_matches_neither_nothing_nor_a_slash_nor_two(worlds: Any, pattern: str, path: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": [pattern]}, after_load=edit(path, "staged"))
    assert path in changed(world)
    ready(world)


@pytest.mark.parametrize("path", ["scenarios/orders.toml", "scenarios/notes.toml"])
def test_a_character_class_matches_one_character_of_it(worlds: Any, path: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": ["scenarios/[n-o]*.toml"]}, after_load=edit(path))
    setup_changed(world)


@pytest.mark.parametrize("pattern", ["scenarios/[n-o]*.toml", "scenarios/[!r]*.toml", "scenarios[/]refunds.toml"],
                         ids=["a-range", "a-class-turned-round", "never-a-slash"])
def test_a_character_class_matches_no_character_outside_it(worlds: Any, pattern: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": [pattern]}, after_load=edit("scenarios/refunds.toml", "committed since"))
    assert "scenarios/refunds.toml" in changed(world)
    ready(world)


@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("path", ["scenarios/orders.toml", "scenarios/README.md", "scenarios/deep/deeper/orders.toml"])
def test_a_pattern_that_ends_in_a_slash_covers_everything_under_that_folder(worlds: Any, path: str, how: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": ["scenarios/"]}, after_load=edit(path, how))
    assert path in changed(world)
    setup_changed(world)


def test_a_file_deleted_under_a_folder_a_pattern_covers(worlds: Any) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": ["scenarios/deep/"]},
                   after_load=delete("scenarios/deep/deeper/orders.toml", "staged"))
    setup_changed(world)


@pytest.mark.parametrize("pattern, path", [("scenarios/deep/", "scenarios/orders.toml"), ("scenarios/", "refunds.toml"),
                                           ("deep/", "scenarios/deep/orders.toml")],
                         ids=["the-folder-above", "the-top", "a-folder-of-that-name-further-down"])
def test_a_pattern_that_ends_in_a_slash_covers_nothing_outside_that_folder(worlds: Any, pattern: str, path: str) -> None:
    world = worlds(scenario_files=MORE, declares={"order-status": [pattern]}, after_load=edit(path, "committed since"))
    assert path in changed(world)
    ready(world)
