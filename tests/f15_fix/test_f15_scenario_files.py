"""A scenario's own files in the fix plan (FP.46; planted mistakes 21 and 22). Markers
`server` and `git`.

A scenario's `files` is a list of glob patterns relative to the setup file's folder: `*` within
one path segment, `**` across segments. A working tree that differs from the old commit in a
file a pattern matches gives `ready: false`, `setup_changed`; nothing else makes a file a
scenario file, not a folder named `scenarios/` and not a `.toml` file beside a declared one.

Each test makes its own world (`f15_support.World`), its scenario files committed with the setup
at the old commit and the patterns written on the scenarios' own tables (`declares`).
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

from f15_support import REASONS, SCENARIOS, git

pytestmark = [pytest.mark.server, pytest.mark.git]

FILES = {"scenarios/refunds.toml": "# refunds\n[refund-simple]\nasks = \"a refund\"\n",
         "scenarios/orders.toml": "# orders\n[order-status]\nasks = \"where is it\"\n",
         "scenarios/deep/orders.toml": "# orders, one folder down\n[order-status]\nasks = \"where is it now\"\n",
         "scenarios/deep/deeper/orders.toml": "# orders, two folders down\n[order-status]\nasks = \"and now\"\n",
         "scenarios/notes.toml": "# notes no scenario declares\n",
         "scenarios/README.md": "What the scenario files hold.\n"}
STAR = {"order-status": ["scenarios/*.toml"]}
TWO_STARS = {"order-status": ["scenarios/**/*.toml"]}
HOWS = ["unstaged", "staged", "committed since"]
AUTHOR = ("-c", "user.name=A Test", "-c", "user.email=test@example.invalid")


def _lay(folder: Path, how: str, message: str, *paths: str) -> None:
    if how != "unstaged":
        git(folder, "add", "-A", "--", *paths)
    if how == "committed since":
        git(folder, *AUTHOR, "commit", "-q", "-m", message)


def edit(path: str, how: str = "unstaged") -> Any:
    def change(folder: Path) -> None:
        file = folder / path
        file.write_text(file.read_text(encoding="utf-8") + "\n# a line the change adds\n", encoding="utf-8")
        _lay(folder, how, "edit a file", path)
    return change


def delete(path: str, how: str = "unstaged") -> Any:
    def change(folder: Path) -> None:
        (folder / path).unlink()
        _lay(folder, how, "delete a file", path)
    return change


def rename(path: str, to: str, how: str = "unstaged") -> Any:
    def change(folder: Path) -> None:
        (folder / to).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).rename(folder / to)
        _lay(folder, how, "rename a file", path, to)
    return change


def declared(folder: Path) -> dict[str, list[str]]:
    rows = tomllib.loads((folder / "poisson.toml").read_text(encoding="utf-8"))["scenarios"]
    assert isinstance(rows, list) and [row["id"] for row in rows] == list(SCENARIOS)
    return {row["id"]: row["files"] for row in rows if "files" in row}


def changed(world: Any) -> list[str]:
    """What the working tree differs from the old commit in, every name, a rename's old one too."""
    return sorted(git(world.folder, "diff", "--name-only", "--no-renames", world.head).split())


def setup_changed(world: Any) -> dict:
    plan = world.planned()
    assert plan["ready"] is False, "a change to a scenario's file was planned"
    assert plan["not_ready"]["reason"] == "setup_changed", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == REASONS["setup_changed"]
    assert plan["job"] is None and plan["fix"]["old_commit"]["sha"] == world.head
    assert world.sweeps(dry_run=False) == []
    assert world.start(plan["name"]).is_error(409, "refused", "not_ready")
    return plan


def ready(world: Any) -> dict:
    plan = world.planned()
    assert plan["ready"] is True, plan["not_ready"]
    return plan


# ---------------------------------------------------------------- FP.46: `*` within one segment

@pytest.mark.parametrize("how", HOWS)
def test_fp_46_a_star_matches_a_file_in_its_own_folder(worlds: Any, how: str) -> None:
    """FP.46: "With `files = ["scenarios/*.toml"]` on one scenario, an edit to
    `scenarios/orders.toml` gives `setup_changed`" (planted mistake 21: the pattern taken as a
    literal name)."""
    world = worlds(scenario_files=FILES, declares=STAR, after_load=edit("scenarios/orders.toml", how))
    assert declared(world.folder) == STAR and "scenarios/orders.toml" in changed(world)
    setup_changed(world)


@pytest.mark.parametrize("path", ["scenarios/refunds.toml", "scenarios/notes.toml"])
def test_fp_46_a_star_matches_every_file_of_that_folder_it_names(worlds: Any, path: str) -> None:
    """A file is a scenario file when any scenario's pattern matches it, whichever scenario
    carries the pattern and whatever the file holds."""
    world = worlds(scenario_files=FILES, declares=STAR, after_load=edit(path))
    setup_changed(world)


@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("path", ["scenarios/deep/orders.toml", "scenarios/deep/deeper/orders.toml"])
def test_fp_46_a_star_does_not_cross_a_folder(worlds: Any, path: str, how: str) -> None:
    """FP.46: "an edit to `scenarios/deep/orders.toml` does not, since `*` does not cross a `/`"
    (planted mistake 22: every file under `scenarios/` taken as a scenario file)."""
    world = worlds(scenario_files=FILES, declares=STAR, after_load=edit(path, how))
    assert path in changed(world)
    ready(world)


def test_fp_46_a_star_matches_within_the_name_only(worlds: Any) -> None:
    """A file of the folder the pattern's name does not match is not a scenario file."""
    world = worlds(scenario_files=FILES, declares=STAR, after_load=edit("scenarios/README.md", "committed since"))
    assert "scenarios/README.md" in changed(world)
    ready(world)


# ---------------------------------------------------------------- FP.46: `**` across segments

@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("path", ["scenarios/orders.toml", "scenarios/deep/orders.toml", "scenarios/deep/deeper/orders.toml"])
def test_fp_46_two_stars_match_across_folders(worlds: Any, path: str, how: str) -> None:
    """FP.46: "With `scenarios/**/*.toml`, both edits give `setup_changed`": no folder between,
    one, and two (planted mistake 21)."""
    world = worlds(scenario_files=FILES, declares=TWO_STARS, after_load=edit(path, how))
    assert declared(world.folder) == TWO_STARS and path in changed(world)
    setup_changed(world)


def test_fp_46_two_stars_still_hold_the_rest_of_the_pattern(worlds: Any) -> None:
    """`scenarios/**/*.toml` names `.toml` files under `scenarios/`: a file of another name
    there, and a `.toml` file under another folder, are not scenario files."""
    def change(folder: Path) -> None:
        edit("scenarios/README.md")(folder)
        (folder / "policies" / "refunds.md").write_text("changed\n", encoding="utf-8")
        (folder / "agent" / "tools.py").write_text((folder / "agent" / "tools.py").read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")

    world = worlds(scenario_files=FILES, declares=TWO_STARS, after_load=change)
    assert {"scenarios/README.md", "policies/refunds.md", "agent/tools.py"} <= set(changed(world))
    ready(world)


# ---------------------------------------------------------------- FP.46: a deleted file, and a renamed one

@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("declares", [None, STAR, TWO_STARS], ids=["its-path", "a-star", "two-stars"])
def test_fp_46_a_declared_file_deleted_in_the_working_tree(worlds: Any, declares: Any, how: str) -> None:
    """FP.46: "A declared file deleted in the working tree gives `setup_changed`": it is named
    by the diff and matched by its path, whether or not it exists now."""
    world = worlds(scenario_files=FILES, declares=declares, after_load=delete("scenarios/orders.toml", how))
    assert not (world.folder / "scenarios" / "orders.toml").exists() and "scenarios/orders.toml" in changed(world)
    setup_changed(world)


@pytest.mark.parametrize("how", HOWS)
def test_fp_46_a_declared_file_renamed_to_a_name_no_pattern_matches(worlds: Any, how: str) -> None:
    """A file deleted or renamed since the old commit is named by the diff and matched by its
    path, whether or not it exists now. The file leaves for a name no pattern
    matches, its bytes unchanged: its old path is still a scenario's file, and it changed."""
    world = worlds(scenario_files=FILES, declares=None, after_load=rename("scenarios/orders.toml", "notes/order_cards.txt", how))
    assert "scenarios/orders.toml" in changed(world)
    setup_changed(world)


def test_fp_46_an_undeclared_file_deleted_or_renamed_is_planned(worlds: Any) -> None:
    """The other side of the two above: with one file's path declared, deleting or renaming its
    neighbours is no change to a scenario's file."""
    def change(folder: Path) -> None:
        delete("scenarios/notes.toml", "staged")(folder)
        rename("scenarios/deep/orders.toml", "scenarios/deep/order_cards.toml", "staged")(folder)

    world = worlds(scenario_files=FILES, declares={"order-status": ["scenarios/orders.toml"]}, after_load=change)
    assert {"scenarios/notes.toml", "scenarios/deep/orders.toml", "scenarios/deep/order_cards.toml"} <= set(changed(world))
    ready(world)


# ---------------------------------------------------------------- FP.46: files on no scenario

@pytest.mark.parametrize("how", HOWS)
def test_fp_46_with_files_on_no_scenario_a_change_under_scenarios_is_planned(worlds: Any, how: str) -> None:
    """FP.46: "A setup with `files` on no scenario is ready for a working tree that changes only
    files other than `poisson.toml`, `scenarios/` included" (planted mistake 22): tracked files
    under `scenarios/` edited, one deleted, one renamed, one new."""
    def change(folder: Path) -> None:
        for path in ("scenarios/orders.toml", "scenarios/deep/orders.toml", "scenarios/notes.toml"):
            edit(path)(folder)
        (folder / "scenarios" / "refunds.toml").unlink()
        (folder / "scenarios" / "deep" / "deeper" / "orders.toml").rename(folder / "scenarios" / "deep" / "deeper" / "cards.toml")
        (folder / "scenarios" / "new.toml").write_text("# new\n", encoding="utf-8")
        _lay(folder, how, "change the scenarios folder", "scenarios")

    world = worlds(scenario_files=FILES, declares={}, after_load=change)
    assert declared(world.folder) == {}
    assert {"scenarios/orders.toml", "scenarios/deep/orders.toml", "scenarios/notes.toml", "scenarios/refunds.toml",
            "scenarios/deep/deeper/orders.toml"} <= set(changed(world))
    ready(world)


@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("path", ["scenarios/notes.toml", "scenarios/deep/orders.toml", "scenarios/README.md"])
def test_fp_46_a_tracked_file_beside_a_declared_one_is_not_a_scenario_file(worlds: Any, path: str, how: str) -> None:
    """Nothing else makes a file a scenario file: not a folder named `scenarios/`, and not a
    `.toml` file beside a declared one (planted mistake 22). With the two paths of
    FP.10 declared, a committed file beside them is edited."""
    world = worlds(scenario_files=FILES, after_load=edit(path, how))
    assert declared(world.folder) == {"refund-simple": ["scenarios/refunds.toml"], "order-status": ["scenarios/orders.toml"]}
    assert path in changed(world)
    ready(world)


def test_fp_46_a_scenario_with_no_files_has_none_of_its_own(worlds: Any) -> None:
    """A scenario with no `files` key has no files of its own: with the key on
    `refund-simple` alone, the file that would be `order-status`'s by its name is not one."""
    world = worlds(scenario_files=FILES, declares={"refund-simple": ["scenarios/refunds.toml"]},
                   after_load=edit("scenarios/orders.toml", "committed since"))
    assert declared(world.folder) == {"refund-simple": ["scenarios/refunds.toml"]}
    ready(world)


def test_fp_46_a_file_with_a_new_time_and_the_same_bytes_is_not_a_change(worlds: Any) -> None:
    """As FP.10 has it of every file: a matched file written again with the bytes it had is not
    a change, under a pattern as under a path."""
    def change(folder: Path) -> None:
        for path in ("scenarios/orders.toml", "scenarios/deep/orders.toml"):
            (folder / path).write_bytes((folder / path).read_bytes())

    world = worlds(scenario_files=FILES, declares=TWO_STARS, after_load=change)
    ready(world)
