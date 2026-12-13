"""A plan of a later kind is answered with `says`, `record` and `recording`, like the others.

A smoke, a baseline and a comparison carry three lines of their own: `says`, the plan's fixed
lines; `record`, the request's `record` answered back; `recording`, the job whose tapes a replay
plays. A stored plan of a later kind (`fix`, `experiment`, `pin`, `board`) was answered as
stored, without them, so a client read two shapes of plan.

Such a plan is now answered with the three keys, each with the value a plan made now gets when
it asks for none of them: `[]`, `false`, `null`. The stored plan and its file are not changed.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from f0_support import Lab, q

LATER = ("fix", "experiment", "pin", "board")
ADDED = {"says": [], "record": False, "recording": None}
#: An experiment plan's request, as the shared contract tests send it.
EXPERIMENT = {"kind": "experiment", "arms": {"b": {"kind": "model", "model": "gpt-4.1-mini"}}, "max_mde": "0.1",
              "where": "this_machine", "cap_usd": "5.00"}


def _stored(kind: str) -> dict[str, Any]:
    """A plan of the kind as it is stored: its own keys, and none of the three."""
    return {"schema": "poisson.api.plan/1", "id": "pln_made_up", "name": f"cs-agents-{kind}-1", "system": "cs-agents", "kind": kind,
            "ready": False, kind: {"made_up": True}}


@pytest.mark.parametrize("kind", LATER)
def test_a_stored_plan_of_a_later_kind_is_answered_with_the_three_keys(kind: str) -> None:
    from poisson_labs.server import _calls as calls

    stored = _stored(kind)
    before = json.dumps(stored)
    served = calls.plan_served(stored)
    assert {key: served[key] for key in ADDED} == ADDED, served
    assert list(served)[: len(stored)] == list(stored), "the three keys are not added after the plan's own"
    assert {key: served[key] for key in stored} == stored
    assert json.dumps(stored) == before and not set(ADDED) & set(stored), "the stored plan was changed"


@pytest.mark.parametrize("kind", LATER)
def test_a_plan_of_a_later_kind_that_has_the_keys_is_answered_as_it_is(kind: str) -> None:
    from poisson_labs.server import _calls as calls

    stored = {**_stored(kind), "says": ["a line of its own"], "record": True, "recording": "cs-agents-base-1"}
    assert calls.plan_served(stored) == stored


def test_an_experiment_plan_is_answered_with_the_three_keys_on_every_call(lab: Lab) -> None:
    """Made (O20), read (O22) and listed (O21), an experiment plan carries the three keys, and
    its file does not."""
    made = lab.api.post(f"/systems/{lab.s}/plans", EXPERIMENT).must_be(201).json
    assert made["kind"] == "experiment"
    read = lab.api.get(f"/plans/{q(made['name'])}").must_be(200).json
    (listed,) = [one for one in lab.api.items(f"/systems/{lab.s}/plans") if one["name"] == made["name"]]
    for where, plan in (("O20", made), ("O22", read), ("O21", listed)):
        assert {key: plan.get(key, "absent") for key in ADDED} == ADDED, (where, {key: plan.get(key, "absent") for key in ADDED})
    assert {k: v for k, v in read.items() if k != "schema"} == {k: v for k, v in listed.items() if k != "schema"}
    on_disk = json.loads((lab.backend.home / "plans" / f"{made['name']}.json").read_text(encoding="utf-8"))
    assert not set(ADDED) & set(on_disk.get("plan", on_disk)), "the plan's file was given the keys"
