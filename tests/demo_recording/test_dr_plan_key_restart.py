"""A demo recording's plan keeps the call that made it, so its `Idempotency-Key` answers the same
request after the server starts again, however the request names the system."""

from __future__ import annotations

import json
from typing import Any

import pytest

pytestmark = pytest.mark.server


@pytest.mark.parametrize("named_by", ["id", "name"])
def test_a_recording_plan_made_with_a_key_is_answered_again_after_a_restart(world: Any, named_by: str) -> None:
    """The plan call sent with the system's id (or its name), the server started again, and the
    same request sent again: the plan it made, marked as a replay, and no second plan."""
    world.measure_again()
    system = world.api.get(f"/systems/{world.sys}").must_be(200).json
    path, sent = f"/systems/{system[named_by]}/plans", dict(world.body())
    listed = lambda: sorted(item["name"] for item in world.api.items(f"/systems/{world.sys}/plans"))
    before = listed()
    first = world.api.post(path, sent, key=f"dr-plan-key-{named_by}").must_be(201)
    world.backend.restart()
    again = world.api.post(path, sent, key=f"dr-plan-key-{named_by}")
    assert again.status == 201 and again.json["name"] == first.json["name"], (again.status, again.json)
    assert again.header("Idempotent-Replayed") == "true"
    assert sorted(set(listed()) - set(before)) == [first.json["name"]]


def test_a_recording_plans_file_holds_the_call_that_made_it(world: Any) -> None:
    world.measure_again()
    system = world.api.get(f"/systems/{world.sys}").must_be(200).json
    made = world.api.post(f"/systems/{system['id']}/plans", dict(world.body()), key="dr-plan-key-file").must_be(201).json
    held = json.loads((world.home / "plans" / f"{made['name']}.json").read_text(encoding="utf-8"))
    assert held["call"] == f"/api/v1/systems/{system['id']}/plans", held.get("call")
