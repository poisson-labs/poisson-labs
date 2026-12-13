"""A pull request's check reads a scenario's `files` patterns by the one rule: each matched whole
against a changed file's path from the system's folder.

    a pattern with no `/`   matches in that folder only
    `?`                     one character, never a `/`
    `[...]`                 one character of the class
    a pattern ending in `/` everything under that folder

The system is `cs-billing`, in the folder `billing/` of the checkout, as in
`test_f10_scenario_files.py`, which holds `*` and `**` beside these.
"""

from __future__ import annotations

from typing import Any

import pytest

from test_f10_scenario_files import FOLDER, INSIDE, check, is_setup_changed, lay, not_setup_changed

pytestmark = [pytest.mark.run, pytest.mark.git]

TOOLS = {f"{FOLDER}/agent/tools.py": "# changed\n"}


def edited(path: str) -> dict[str, str | None]:
    return {f"{FOLDER}/{path}": INSIDE[path] + "# edited\n"}


def planned(scene: Any, done: Any) -> None:
    not_setup_changed(done)
    assert len(scene.planned) == 1 and len(scene.started) == 1, done.out[-800:]


def stopped(scene: Any, done: Any) -> None:
    is_setup_changed(done)
    assert scene.planned == [] and scene.started == [], f"a plan was made or started: {scene.backend.asked}"


def test_a_pattern_with_no_slash_matches_a_file_at_the_top_of_the_systems_folder(scenes: Any) -> None:
    scene = lay(scenes, {"order-status": ["*.md"]})
    stopped(scene, check(scene, "add-notes", {f"{FOLDER}/notes.md": "notes beside the setup file\n"}))


@pytest.mark.parametrize("pattern, path", [("*.md", "scenarios/README.md"), ("orders.toml", "scenarios/orders.toml"),
                                           ("*.toml", "scenarios/deep/orders.toml")])
def test_a_pattern_with_no_slash_never_matches_further_down(scenes: Any, pattern: str, path: str) -> None:
    scene = lay(scenes, {"order-status": [pattern]})
    planned(scene, check(scene, "edit-below", {**edited(path), **TOOLS}))


def test_a_pattern_with_no_slash_is_the_systems_folders_not_the_checkouts(scenes: Any) -> None:
    """A file of that name at the checkout's top is outside the system's folder."""
    scene = lay(scenes, {"order-status": ["*.md"]})
    planned(scene, check(scene, "add-top-notes", {"notes.md": "notes at the checkout's top\n", **TOOLS}))


def test_a_question_mark_matches_one_character(scenes: Any) -> None:
    scene = lay(scenes, {"order-status": ["scenarios/order?.toml"]})
    stopped(scene, check(scene, "edit-orders", edited("scenarios/orders.toml")))


@pytest.mark.parametrize("pattern, path", [("scenarios/orders?.toml", "scenarios/orders.toml"),
                                           ("scenarios?orders.toml", "scenarios/orders.toml"),
                                           ("scenarios/?/orders.toml", "scenarios/deep/orders.toml")],
                         ids=["not-none", "not-a-slash", "not-several"])
def test_a_question_mark_matches_neither_nothing_nor_a_slash_nor_two(scenes: Any, pattern: str, path: str) -> None:
    scene = lay(scenes, {"order-status": [pattern]})
    planned(scene, check(scene, "edit-unmatched", {**edited(path), **TOOLS}))


def test_a_character_class_matches_one_character_of_it(scenes: Any) -> None:
    scene = lay(scenes, {"order-status": ["scenarios/[n-o]*.toml"]})
    stopped(scene, check(scene, "edit-orders", edited("scenarios/orders.toml")))


@pytest.mark.parametrize("pattern", ["scenarios/[n-o]*.toml", "scenarios/[!r]*.toml"], ids=["a-range", "a-class-turned-round"])
def test_a_character_class_matches_no_character_outside_it(scenes: Any, pattern: str) -> None:
    scene = lay(scenes, {"order-status": [pattern]})
    planned(scene, check(scene, "edit-refunds", {**edited("scenarios/refunds.toml"), **TOOLS}))


@pytest.mark.parametrize("path", ["scenarios/orders.toml", "scenarios/README.md", "scenarios/deep/orders.toml"])
def test_a_pattern_that_ends_in_a_slash_covers_everything_under_that_folder(scenes: Any, path: str) -> None:
    scene = lay(scenes, {"order-status": ["scenarios/"]})
    stopped(scene, check(scene, "edit-under", edited(path)))


def test_a_file_added_or_deleted_under_a_folder_a_pattern_covers(scenes: Any) -> None:
    scene = lay(scenes, {"order-status": ["scenarios/deep/"]})
    stopped(scene, check(scene, "add-under", {f"{FOLDER}/scenarios/deep/new/returns.toml": 'id = "returns"\n'}))
    again = lay(scenes, {"order-status": ["scenarios/deep/"]})
    stopped(again, check(again, "delete-under", {f"{FOLDER}/scenarios/deep/orders.toml": None}))


@pytest.mark.parametrize("pattern, path", [("scenarios/deep/", "scenarios/orders.toml"), ("deep/", "scenarios/deep/orders.toml"),
                                           ("evals/", "scenarios/orders.toml")],
                         ids=["the-folder-above", "a-folder-of-that-name-further-down", "another-folder"])
def test_a_pattern_that_ends_in_a_slash_covers_nothing_outside_that_folder(scenes: Any, pattern: str, path: str) -> None:
    scene = lay(scenes, {"order-status": [pattern]})
    planned(scene, check(scene, "edit-outside", {**edited(path), **TOOLS}))


def test_a_folder_pattern_of_the_system_does_not_reach_the_checkouts_top(scenes: Any) -> None:
    scene = lay(scenes, {"order-status": ["scenarios/"]})
    planned(scene, check(scene, "edit-top", {"scenarios/unlisted.toml": 'id = "never-listed"\n# edited\n', **TOOLS}))
