"""A plan says that a conversation scenario lacks its persona or goal before it says the cap.

The setup check passes a file whose conversation scenarios hold no `persona` or no `goal` (a person
or an agent may still write them), and accepting runs the same loader check, so such a file is
accepted too. A run of it is refused by the loader. So the plan says it, as `setup_invalid` with
the loader's sentence, ahead of `no_cap` and `setup_unaccepted`: the person learns it before
`poisson approve` asks for the cap. A file whose scenarios hold both still says `no_cap` first.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.server

CONVERSATION = {"turn_target": "agent.app:turn", "horizon": 4, "simuser_model": "gpt-4.1", "customer_version": 1}
OUTCOMES = {"success": "resolved", "failure": ["unresolved"], "default": "unresolved"}
RULES = [{"outcome": "resolved", "when": "result_contains", "value": "reply to:"}]
BARE = [{"id": "order-status", "input": "Where is my order?"}]
WHOLE = [{"id": "order-status", "input": "Where is my order?", "persona": "A shopper.", "goal": "Find the order."}]


def _world(worlds: Any, scenarios: list[dict], cap: float | None) -> Any:
    return worlds(system_options={"conversation": CONVERSATION, "t_unit": "turns", "horizon": 4, "scenarios": scenarios,
                                  "outcomes": OUTCOMES, "rules": RULES, "cap": cap})


def _capless_plan(world: Any) -> dict:
    """A smoke plan asked with no cap of its own, so the file's cap, or its lack, stands."""
    return world.api.post(f"/systems/{world.sys}/plans", {"kind": "smoke", "where": "this_machine"}).must_be(201).json


def _says_scenarios(not_ready: dict) -> bool:
    return not_ready["reason"] == "setup_invalid" and ("persona" in not_ready["sentence"] or "goal" in not_ready["sentence"]) \
        and not_ready["sentence"].startswith("poisson.toml does not run as it stands:")


def test_a_plan_names_the_missing_persona_or_goal_before_the_cap(worlds: Any) -> None:
    world = _world(worlds, BARE, cap=None)
    text = (world.folder / "poisson.toml").read_text(encoding="utf-8")
    assert "persona" not in text and "[cap]\n\n" in text, "the file holds a persona or a cap"
    assert world.api.post("/setup/check", {"system": world.sys, "text": text}).must_be(200).json["problems"] == []
    plan = _capless_plan(world)
    assert plan["ready"] is False and _says_scenarios(plan["not_ready"]), plan["not_ready"]


def test_with_persona_and_goal_the_plan_still_says_the_cap_first(worlds: Any) -> None:
    world = _world(worlds, WHOLE, cap=None)
    plan = _capless_plan(world)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]


def test_an_accepted_file_without_persona_or_goal_is_not_ready_for_its_scenarios(worlds: Any) -> None:
    """With its cap typed and the file accepted as it stands, the plan is still not ready: the
    loader would refuse the run."""
    world = _world(worlds, BARE, cap=5.0)
    plan = world.planned(kind="smoke")
    assert plan["ready"] is False and _says_scenarios(plan["not_ready"]), plan["not_ready"]


def test_accept_takes_such_a_file_as_the_check_does(worlds: Any) -> None:
    """Accepting runs the setup check's loader check, which takes a missing persona or goal as
    given: the file is accepted, and its plan then says what is missing."""
    world = _world(worlds, BARE, cap=5.0)
    text = (world.folder / "poisson.toml").read_text(encoding="utf-8")
    world.api.call("PUT", f"/systems/{world.sys}/setup", json_body={"text": text}).must_be(200)
    assert _says_scenarios(world.planned(kind="smoke")["not_ready"])


def test_a_plan_names_the_missing_persona_or_goal_before_the_file_is_accepted(worlds: Any) -> None:
    """A file with its cap that no person has accepted as it stands says the scenarios first,
    not `setup_unaccepted`: approve would accept it, and the run would then be refused."""
    world = _world(worlds, BARE, cap=5.0)
    file = world.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "# changed since it was accepted\n", encoding="utf-8")
    plan = world.planned(kind="smoke")
    assert plan["ready"] is False and _says_scenarios(plan["not_ready"]), plan["not_ready"]


def test_with_persona_and_goal_an_unaccepted_file_still_says_so(worlds: Any) -> None:
    world = _world(worlds, WHOLE, cap=5.0)
    file = world.folder / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "# changed since it was accepted\n", encoding="utf-8")
    plan = world.planned(kind="smoke")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_unaccepted", plan["not_ready"]
