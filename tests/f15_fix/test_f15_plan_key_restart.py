"""A fix plan keeps the call that made it, so its `Idempotency-Key` answers the same request
after the server starts again, however the request names the system."""

from __future__ import annotations

from typing import Any

import pytest

from f15_support import SELECTING, q

pytestmark = pytest.mark.server

BODY = {"kind": "fix", "failing_from": SELECTING, "max_mde": "0.10", "cap_usd": "5.00"}


def _plans(world: Any) -> list[str]:
    return sorted(item["name"] for item in world.api.items(f"/systems/{world.s}/plans"))


@pytest.mark.parametrize("named_by", ["id", "name"])
def test_a_fix_plan_made_with_a_key_is_answered_again_after_a_restart(world: Any, named_by: str) -> None:
    """The plan call sent with the system's id (or its name), the server started again, and the
    same request sent again: the plan it made, marked as a replay, and no second plan."""
    system = world.api.get(f"/systems/{world.s}").must_be(200).json
    path = f"/systems/{q(system[named_by])}/plans"
    before = _plans(world)
    first = world.api.post(path, BODY, key=f"f15-plan-key-{named_by}").must_be(201)
    world.backend.restart()
    again = world.api.post(path, BODY, key=f"f15-plan-key-{named_by}")
    assert again.status == 201 and again.json["name"] == first.json["name"], (again.status, again.json)
    assert again.header("Idempotent-Replayed") == "true"
    assert sorted(set(_plans(world)) - set(before)) == [first.json["name"]]


def test_a_fix_plans_file_holds_the_call_that_made_it(world: Any) -> None:
    import json

    system = world.api.get(f"/systems/{world.s}").must_be(200).json
    made = world.api.post(f"/systems/{q(system['id'])}/plans", BODY, key="f15-plan-key-file").must_be(201).json
    held = json.loads((world.home / "plans" / f"{made['name']}.json").read_text(encoding="utf-8"))
    assert held["call"] == f"/api/v1/systems/{system['id']}/plans", held.get("call")


def test_a_fix_plans_key_is_refused_on_another_call_after_a_restart(world: Any) -> None:
    system = world.api.get(f"/systems/{world.s}").must_be(200).json
    made = world.api.post(f"/systems/{q(system['id'])}/plans", BODY, key="f15-plan-key-other").must_be(201).json
    world.backend.restart()
    world.api.post(f"/plans/{q(made['name'])}/start", {}, key="f15-plan-key-other").must_be_error(409, "refused", "key_reused")
