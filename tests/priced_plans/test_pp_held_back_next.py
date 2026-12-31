"""`poisson approve NAME` on a plan it can never start says what to do instead.

A plan held back for something in the agent's own code names no next step. Putting it right does
not make that plan ready, so the command says to put it right and plan again. Where the plan waits
for something `poisson approve` looks at again, or names its own step, nothing of that is said.
"""

from __future__ import annotations

from typing import Any

import pytest

import pp_support as pp
from test_pp_capture_missing import installed
from test_pp_words import approve

NEXT = "next       put that right, then poisson, then /plan smoke"


def test_a_plan_the_code_holds_back_ends_on_the_step_that_works(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A), "app": {"fixed_address": "https://llm.fixed.example/v1"}})
    plan = world.planned(kind="smoke")
    assert plan["not_ready"]["reason"] == "cannot_record" and plan["not_ready"]["next"] is None, plan["not_ready"]
    shown = approve(world, plan["name"])
    lines = [line.rstrip() for line in shown.splitlines() if line.strip()]
    assert lines[-1] == NEXT and lines[-2] == f"not ready  {plan['not_ready']['sentence']}", lines[-6:]


def test_a_plan_that_names_its_own_step_or_waits_says_no_other(pair: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    assert NEXT not in approve(pair, pair.planned(kind="baseline")["name"]), "it names the smoke that measures it"
    installed(monkeypatch)
    waits = pair.planned(kind="smoke", scenarios=[pp.A])
    assert waits["not_ready"]["reason"] == "capture_missing" and NEXT not in approve(pair, waits["name"])
