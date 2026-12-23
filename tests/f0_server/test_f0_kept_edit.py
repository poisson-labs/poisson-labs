"""A change keeps its own edit, on every system: what the comparison's diff gives is what the
working tree held as the change was measured, against the baseline's commit. What the folder
holds later, undone, edited again or committed, changes nothing of it."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from f0_support import Lab, q, run_to_end, shared_support

ADDED = "# a line this change adds"
LATER = "# a line written after the change was measured"


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), "-c", "user.name=A Person", "-c", "user.email=person@example.invalid",
                           "-c", "commit.gpgsign=false", *args], capture_output=True, text=True, timeout=30, check=True).stdout


def folder_of(lab: Lab) -> Path:
    return shared_support.system_folder(lab.backend)


def add(folder: Path, name: str, line: str) -> None:
    path = folder / name
    path.write_text(path.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


def a_file(folder: Path) -> str:
    return next(name for name in git(folder, "ls-files").splitlines() if name.endswith(".py"))


def diff_of(lab: Lab, name: str) -> dict[str, Any]:
    return {one["path"]: one["text"] for one in lab.api.get(f"/comparisons/{q(name)}/diff").must_be(200).json["files"]}


def test_an_edit_undone_edited_again_and_committed_is_still_the_changes(lab: Lab) -> None:
    folder = folder_of(lab)
    shared_support.baseline_for(lab.api, lab.fx)        # a baseline of a commit this folder holds
    name = a_file(folder)
    before = (folder / name).read_bytes()
    add(folder, name, ADDED)
    _, job = run_to_end(lab.api, lab.fx)
    made = job["result"]["name"]
    first = diff_of(lab, made)
    assert f"+{ADDED}" in first[name].splitlines(), first
    (folder / name).write_bytes(before)
    assert diff_of(lab, made) == first
    add(folder, name, LATER)
    assert diff_of(lab, made) == first
    git(folder, "commit", "-qam", "a later edit")
    assert diff_of(lab, made) == first


def test_a_file_that_holds_a_keys_value_is_named_and_its_text_is_not_kept(lab: Lab, monkeypatch: Any) -> None:
    """A key pasted into the code is the person's to take out. The lab makes no second copy."""
    folder = folder_of(lab)
    shared_support.baseline_for(lab.api, lab.fx)        # a baseline of a commit this folder holds
    name = a_file(folder)
    value = "a-planted-key-value-1f0c9e"
    monkeypatch.setenv("PLANTED_API_KEY", value)
    add(folder, name, f"KEY = '{value}'")
    _, job = run_to_end(lab.api, lab.fx)
    made = job["result"]["name"]
    assert diff_of(lab, made) == {name: None}
    held = [p for p in lab.home.rglob("*") if p.is_file() and value.encode() in p.read_bytes()]
    assert held == [], held
