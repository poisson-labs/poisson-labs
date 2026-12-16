"""An experiment's plan keeps the call that made it, so its `Idempotency-Key` answers the same
request after the server starts again, however the request names the system."""

from __future__ import annotations

import json

import pytest

from f16_support import ExLab, body, q


@pytest.mark.parametrize("named_by", ["id", "name"])
def test_an_experiment_plan_made_with_a_key_is_answered_again_after_a_restart(lab: ExLab, named_by: str) -> None:
    """The plan call sent with the system's id (or its name), the server started again, and the
    same request sent again: the plan it made, marked as a replay, and no second plan."""
    system = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    path = f"/systems/{q(system[named_by])}/plans"
    before = lab.plans()
    first = lab.api.post(path, body(), key=f"f16-plan-key-{named_by}").must_be(201)
    lab.backend.restart()
    again = lab.api.post(path, body(), key=f"f16-plan-key-{named_by}")
    assert again.status == 201 and again.json["name"] == first.json["name"], (again.status, again.json)
    assert again.header("Idempotent-Replayed") == "true"
    assert sorted(set(lab.plans()) - set(before)) == [first.json["name"]]


def test_an_experiment_plans_file_holds_the_call_that_made_it(lab: ExLab) -> None:
    system = lab.api.get(f"/systems/{lab.s}").must_be(200).json
    made = lab.api.post(f"/systems/{q(system['id'])}/plans", body(), key="f16-plan-key-file").must_be(201).json
    held = json.loads((lab.home / "plans" / f"{made['name']}.json").read_text(encoding="utf-8"))
    assert held["call"] == f"/api/v1/systems/{system['id']}/plans", held.get("call")
