"""A change keeps its own edit.

The edit a comparison measured is kept with it when it is made. What the folder holds later is
another thing: undone, edited again or committed, the folder's own diff is not that change's. So
the comparison's diff is the one it was made with, whatever the folder holds now, and one that
kept none gives no text for its files. It never gives another edit in its place.

A comparison on the demo also says which of the demo's two versions it ran, so a page says "the
demo's edit" of the comparison that measured it and of no other.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from typing import Any
from urllib.parse import quote as q

import kd_support as s
import pytest

pytestmark = pytest.mark.server


def diff_of(world: Any, name: str) -> list[dict]:
    return world.api.get(f"/comparisons/{q(name)}/diff").must_be(200).json["files"]


def folder_diff(world: Any) -> str:
    """The folder's own diff now, word for word."""
    return subprocess.run(["git", "-C", str(world.folder), "diff", "HEAD"], capture_output=True, text=True, timeout=30).stdout


def changed(text: str) -> list[str]:
    return [line for line in text.splitlines() if line[:1] in "+-" and not line.startswith(("+++", "---"))]


def measured(world: Any) -> tuple[str, str]:
    """The demo laid down and its one edit measured: the comparison's name, and the edit."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    edit = folder_diff(world)
    assert changed(edit), "the demo's edit is not in the folder"
    _, job = world.done("compare")
    return job["result"]["name"], edit


def test_the_edit_a_change_measured_is_its_own_after_it_is_undone(world: Any, fixture_demo: Any) -> None:
    """Undone after it was measured, the edit is still what its comparison's diff gives, line for
    line; and the comparison made after that lists no file, as nothing was changed for it."""
    name, edit = measured(world)
    first = diff_of(world, name)
    assert [one["path"] for one in first] == [fixture_demo.manifest["change"]["file"]]
    assert changed(first[0]["text"]) == changed(edit)
    world.git("checkout", "--", ".")
    assert diff_of(world, name) == first, "the change lost its edit when the folder's was undone"
    _, job = world.done("compare", all=True)
    second = job["result"]["name"]
    assert diff_of(world, name) == first and diff_of(world, second) == []
    assert world.comparison(second)["files"] == []


def test_with_the_edit_undone_a_plain_comparison_runs_every_request_again(world: Any) -> None:
    """`/plan compare` with no option, as the demo's page and the README give it: nothing is
    edited, so no request is left out, it is ready at $0, and it runs to its end."""
    measured(world)
    world.git("checkout", ".")
    plan, _ = world.done("compare")
    assert plan["ready"] and float(plan["estimate_usd"]) == 0 and not plan.get("leaves_out"), plan
    assert len(plan["covers"]) == len(tomllib.loads(world.setup_text())["scenarios"]), plan["covers"]


def test_a_later_edit_is_never_shown_as_an_earlier_changes(world: Any) -> None:
    """Another edit to the same file, made after the comparison: the comparison's diff is its own."""
    name, edit = measured(world)
    path = world.folder / diff_of(world, name)[0]["path"]
    path.write_text(path.read_text(encoding="utf-8") + "\nA LINE WRITTEN AFTERWARDS\n", encoding="utf-8")
    [held] = diff_of(world, name)
    assert "WRITTEN AFTERWARDS" not in held["text"] and changed(held["text"]) == changed(edit)


def test_a_comparison_that_kept_no_edit_gives_none_and_not_the_folders(world: Any) -> None:
    """One made by a version that kept no edit: its files are named, with no text for them, both
    while the folder still holds an edit and after it is undone."""
    name, _ = measured(world)
    record = world.job_folder(name) / "job.json"
    doc = json.loads(record.read_text(encoding="utf-8"))
    assert doc["comparison"].pop("edit"), "no edit is kept with the comparison"
    record.write_text(json.dumps(doc), encoding="utf-8")
    world.backend.restart()
    path = world.folder / world.comparison(name)["files"][0]
    path.write_text(path.read_text(encoding="utf-8") + "\nA LINE WRITTEN AFTERWARDS\n", encoding="utf-8")
    assert diff_of(world, name) == [{"path": world.comparison(name)["files"][0], "text": None}]
    world.git("checkout", "--", ".")
    assert diff_of(world, name) == [{"path": world.comparison(name)["files"][0], "text": None}]


def test_a_comparison_says_which_of_the_demos_versions_it_ran(world: Any) -> None:
    """The one that measured the demo's edit says so. The one made with the edit undone ran the
    demo as it was, and the demo made nothing in it."""
    name, _ = measured(world)
    assert world.comparison(name)["demo"]["side"] == "change"
    world.git("checkout", "--", ".")
    _, job = world.done("compare", all=True)
    assert world.comparison(job["result"]["name"])["demo"]["side"] == "base"
    assert world.comparison(name)["demo"]["side"] == "change"
