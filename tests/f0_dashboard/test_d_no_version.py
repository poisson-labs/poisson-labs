"""The page of a finished full run says why the run has no agent version, in the chat's own words,
when a person can do something about it, and says nothing of it otherwise."""

from __future__ import annotations

from typing import Any

import d_support as d
import pytest
from d_support import ROUTES, Dash, Standin

from poisson_labs import words

FILES = ["agent/a.md", "agent/b.md", "agent/c.md", "agent/d.md"]


@pytest.mark.parametrize(("reason", "files", "count"), [
    ("files_not_named", FILES[:1], 1), ("files_not_named", FILES[:2], 2), ("files_not_named", FILES, 25), ("files_not_named", FILES[:3], 3),
    ("version_changed", FILES[:1], 1), ("version_changed", FILES, 4)])
def test_the_line_is_the_chats_own(dash: Dash, standin: Standin, reason: str, files: list[str], count: int) -> None:
    held = standin.get(f"/systems/{d.S}/baseline")
    held["run"].update(agent_version=None, not_versioned=reason, not_versioned_files={"count": count, "first": files})
    line = next(one.text for one in words.baseline(held, {"name": d.S}).lines if one.about == "no_version")
    page = dash.open(ROUTES["P5"], ready="P5")
    assert [d.text_of(one) for one in page.query_selector_all("[data-piece=no-version]")] == [line]


@pytest.mark.parametrize("fields", [{"not_versioned": "files_not_read", "not_versioned_files": None}, {"not_versioned": "not_recorded"}, {}])
def test_no_line_where_there_is_nothing_to_do(dash: Dash, standin: Standin, fields: dict[str, Any]) -> None:
    standin.get(f"/systems/{d.S}/baseline")["run"].update(fields)
    page = dash.open(ROUTES["P5"], ready="P5")
    assert page.query_selector("[data-piece=no-version]") is None


def test_a_full_run_a_newer_one_replaced_says_it_on_its_own_page(dash: Dash, standin: Standin) -> None:
    held = standin.get(f"/systems/{d.S}/baseline")
    name = f"{d.S}-base-9"
    run = {**held["run"], "name": name, "agent_version": None, "not_versioned": "files_not_named",
           "not_versioned_files": {"count": 1, "first": FILES[:1]}}
    standin.one["GET", f"/runs/{name}"] = 200, run
    line = next(one.text for one in words.baseline({**held, "run": run}, {"name": d.S}).lines if one.about == "no_version")
    page = dash.open(f"/{d.S}/runs/{name}", ready="P4")
    assert [d.text_of(one) for one in page.query_selector_all("[data-piece=no-version]")] == [line]
