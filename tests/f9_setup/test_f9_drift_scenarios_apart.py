"""A new scenario file is placed in a file whose scenario rows and scenario axis are apart.

Poisson writes `[axes.scenario]` straight after the `[[scenarios]]` rows, and the drift check
placed a change of the scenarios only in a file laid out that way. A person's file need not be:
the demo's own has `[outcomes]` and its `[[rule]]` tables between the rows and the axis. There a
new scenario file gave a change with no hunk and "Poisson could not place this change", which
Accept refuses, so the file stayed behind for good.

The change is placed in the file as it stands: one hunk from the first row to the axis, with every
line between them kept to the byte.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import f9_repos as repos

from test_f9_drift import _file, _set_up

HAND = "# kept by hand: the axis sits under the rules here.\n"


def axis_moved_down(text: str) -> str:
    """The same file with `[axes.scenario]` taken from under the rows and put at the file's end,
    under a comment a person wrote."""
    found = re.search(r"(?ms)^\[axes\.scenario\]\n.*?(?=^\[|\Z)", text)
    assert found, "the proposal holds no [axes.scenario] table"
    table = found.group(0).rstrip("\n") + "\n"
    rest = text[:found.start()] + text[found.end():]
    assert re.search(r"(?m)^\[\[scenarios\]\]", rest[:found.start()]), "the rows are not above the axis in the proposal"
    assert re.search(r"(?m)^\[", rest[found.start():]), "the proposal has no table after the axis to stand between them"
    return rest.rstrip("\n") + "\n\n" + HAND + table


def laid_apart(lab: Any, tmp_path: Path) -> tuple[repos.Repo, str]:
    repo = _set_up(lab, tmp_path)
    apart = axis_moved_down(_file(repo))
    lab.accept(repos.SYSTEM, apart).must_be(200)
    assert _file(repo) == apart and lab.changes(repos.SYSTEM)["items"] == [], "the file laid apart is not accepted as it stands"
    return repo, apart


def test_a_new_scenario_file_is_placed_where_the_rows_and_the_axis_are_apart(served, tmp_path: Path) -> None:
    lab = served()
    repo, _ = laid_apart(lab, tmp_path)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    items = lab.changes(repos.SYSTEM)["items"]
    assert len(items) == 1 and items[0]["alters"] == "meaning", items
    hunk = items[0]["hunk"]
    assert isinstance(hunk, str) and hunk.strip(), f"the change is not placed: {items[0]['evidence'][:1]}"
    assert "late-parcel" in hunk
    assert not any("could not place" in str(found.get("value")) for found in items[0]["evidence"])


def test_accept_writes_it_and_keeps_every_line_between_the_rows_and_the_axis(served, tmp_path: Path) -> None:
    lab = served()
    repo, before = laid_apart(lab, tmp_path)
    repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
    item = lab.changes(repos.SYSTEM)["items"][0]
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
    after = _file(repo)
    assert lab.changes(repos.SYSTEM)["items"] == []
    assert HAND in after and after.count("late-parcel") >= 2, "the new scenario is not in a row and in the axis"
    gone = [line for line in before.splitlines() if line not in after.splitlines()]
    assert all("values" in line for line in gone), f"lines outside the scenarios' own changed: {gone}"
    # every line between the last row and the axis, to the byte and in order
    def between(text: str) -> str:
        rows = [m.start() for m in re.finditer(r"(?m)^\[\[scenarios\]\]", text)]
        after_row = rows[-1] + len("[[scenarios]]")
        nxt = re.search(r"(?m)^\[", text[after_row:])
        return text[after_row + nxt.start():text.index("[axes.scenario]")]
    assert between(after) == between(before)


def test_rows_that_are_themselves_apart_are_still_not_placed(served, tmp_path: Path) -> None:
    """Rows with another table among them have no one place for a new row: the change is given
    without a hunk, as before, and Accept refuses it."""
    lab = served()
    repo = _set_up(lab, tmp_path)
    text = _file(repo)
    rows = [m.start() for m in re.finditer(r"(?m)^\[\[scenarios\]\]", text)]
    if len(rows) < 2:
        repo.write("scenarios/more.jsonl", repos.scenario_lines(("late-parcel",)))
        item = lab.changes(repos.SYSTEM)["items"][0]
        lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{item['id']}/accept").must_be(200)
        text = _file(repo)
        rows = [m.start() for m in re.finditer(r"(?m)^\[\[scenarios\]\]", text)]
    assert len(rows) >= 2
    # The table among the rows is one the loader takes (`[pin]`): an unknown table such as
    # `[notes]` would be refused at accept by the loader check.
    split = text[:rows[1]] + "[pin]\ndate = \"2026-11-25\"\n\n" + text[rows[1]:]
    lab.accept(repos.SYSTEM, split).must_be(200)
    repo.write("scenarios/evenmore.jsonl", repos.scenario_lines(("lost-parcel",)))
    items = lab.changes(repos.SYSTEM)["items"]
    assert len(items) == 1 and items[0]["hunk"] is None
    lab.api.post(f"/systems/{repos.SYSTEM}/setup/changes/{items[0]['id']}/accept").must_be_error(409, "refused", "not_placed")
