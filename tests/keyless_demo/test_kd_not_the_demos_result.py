"""The result `poisson demo` shows again is the one that measured the demo's edit.

A comparison made since, while the folder still holds that edit, may be of another commit or
another model, or run live. It was not played on the demo's recorded replies, and it says so, so
its numbers are never told as the demo's. One an earlier version made says nothing, and is told
as before.
"""

from __future__ import annotations

import json
from typing import Any

import kd_support as s
import pytest
from kd_world import PLAIN_KEY
from test_kd_live_edit import OWN_EDIT, own_edit, provider_for

pytestmark = pytest.mark.server


def shown_again(world: Any, side: str | None) -> tuple[str | None, bool]:
    """The comparison `poisson demo`, run again, shows, asked of the server through the lab's own
    client, with the folder's tree at `side`."""
    from poisson_labs.look import _Look
    from poisson_labs.server import client

    lab = client.find("cli", home=world.home)
    assert lab is not None, "the world's server was not found"
    return _Look._own_result(lab, world.sys, world.record()["change_applied_at"], side)


def live(world: Any) -> None:
    provider_for(world)
    world._setenv("OPENAI_API_KEY", PLAIN_KEY)


def test_a_later_comparison_is_not_shown_as_the_demos_while_its_edit_stands(world: Any) -> None:
    """An edit of the person's own is measured live and undone, and then the commit under the
    demo's edit is, live too. The folder holds the demo's edit again, and the demo's result is
    the first of the three."""
    world.lay()
    world.done("baseline")
    _, first = world.done("compare")
    live(world)
    path, _ = OWN_EDIT
    kept = (world.folder / path).read_bytes()
    own_edit(world)
    _, edited = world.run_on(world.sys, "compare", all=True, cap_usd="5.00")
    assert edited["status"] == "done", (edited, world.log(edited["name"]))
    (world.folder / path).write_bytes(kept)
    assert shown_again(world, "change") == (first["result"]["name"], True)
    _, commit = world.run_on(world.sys, "compare", arm={"kind": "ref", "ref": "HEAD"}, all=True, cap_usd="5.00")
    assert commit["status"] == "done", (commit, world.log(commit["name"]))
    assert shown_again(world, "change") == (first["result"]["name"], True)
    assert [world.comparison(job["result"]["name"])["demo"]["side"] for job in (first, edited, commit)] == ["change", "other", "other"]


def test_a_live_comparison_of_an_edit_is_not_shown_as_the_demos_when_the_demo_made_none(world: Any) -> None:
    """The demo stopped after its baseline, and the one comparison there is measured an edit of
    the person's own. It is the first since the demo's edit, and there is no result to show."""
    world.lay()
    world.done("baseline")
    live(world)
    own_edit(world)
    _, job = world.run_on(world.sys, "compare", all=True, cap_usd="5.00")
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert world.comparison(job["result"]["name"])["demo"]["side"] == "other"
    assert shown_again(world, None) == (None, False)


def test_one_an_earlier_version_made_is_told_as_before(world: Any) -> None:
    """Its record names no side. The server gives none, and the first since the edit is the demo's."""
    world.lay()
    world.done("baseline")
    _, first = world.done("compare")
    record = world.job_folder(first["name"]) / "job.json"
    doc = s.read_json(record)
    assert doc["comparison"].pop("demo_side") == "change"
    record.write_text(json.dumps(doc), encoding="utf-8")
    world.backend.restart()
    assert world.comparison(first["result"]["name"])["demo"]["side"] is None
    assert shown_again(world, "change") == shown_again(world, None) == (first["result"]["name"], False)
