"""A new scenario file git does not track yet.

`git diff --name-only <old commit>` names tracked files only, so a file added to the working
tree and never staged is in no diff. The fix plan asks git for those too (the untracked files it
does not ignore), and one a scenario's `files` pattern matches is a scenario file the old commit
never had: the two sides would not simulate the same scenarios, so the plan is `setup_changed`.
An untracked file no pattern matches, or one git ignores, changes nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from f15_support import git
from test_f15_scenario_files import FILES, STAR, TWO_STARS, changed, ready, setup_changed

pytestmark = [pytest.mark.server, pytest.mark.git]


def add(path: str, text: str = "# a file nobody has staged\n") -> Any:
    def change(folder: Path) -> None:
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text(text, encoding="utf-8")
    return change


def untracked(world: Any) -> list[str]:
    return sorted(git(world.folder, "ls-files", "--others", "--exclude-standard").split())


@pytest.mark.parametrize("declares, path", [(STAR, "scenarios/returns.toml"), (TWO_STARS, "scenarios/new/returns.toml"),
                                            ({"order-status": ["scenarios/returns.toml"]}, "scenarios/returns.toml"),
                                            ({"order-status": ["scenarios/"]}, "scenarios/new/notes.md")],
                         ids=["a-star", "two-stars", "its-path", "its-folder"])
def test_an_untracked_file_a_pattern_matches_gives_setup_changed(worlds: Any, declares: dict[str, list[str]], path: str) -> None:
    world = worlds(scenario_files=FILES, declares=declares, after_load=add(path))
    assert path in untracked(world) and path not in changed(world), "the file is tracked, or git ignores it"
    setup_changed(world)


@pytest.mark.parametrize("path", ["scenarios/new/returns.toml", "scenarios/returns.md", "returns.toml", "policies/returns.toml"])
def test_an_untracked_file_no_pattern_matches_is_planned(worlds: Any, path: str) -> None:
    world = worlds(scenario_files=FILES, declares=STAR, after_load=add(path))
    assert path in untracked(world)
    ready(world)


def test_an_untracked_file_git_ignores_is_not_named(worlds: Any) -> None:
    """Git's own answer decides: a file the checkout's exclude list ignores is not among the
    untracked files, whatever pattern would match it."""
    def change(folder: Path) -> None:
        exclude = folder / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(exclude, "a", encoding="utf-8") as handle:
            handle.write("scenarios/local-*.toml\n")
        add("scenarios/local-returns.toml")(folder)

    world = worlds(scenario_files=FILES, declares=STAR, after_load=change)
    assert "scenarios/local-returns.toml" not in untracked(world)
    ready(world)


def test_with_files_on_no_scenario_an_untracked_file_under_scenarios_is_planned(worlds: Any) -> None:
    world = worlds(scenario_files=FILES, declares={}, after_load=add("scenarios/returns.toml"))
    assert "scenarios/returns.toml" in untracked(world)
    ready(world)
