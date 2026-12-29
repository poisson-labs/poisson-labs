"""A comparison asks what a change did to the agent, so both of its sides are scored one way.

When `poisson.toml` scores conversations in another way than it did for the baseline, a difference
could come from the scoring. The plan is then not ready, says why, and names the step that gets
there. Nothing runs and nothing is spent. A comment, a cap, a price or the order of the keys is no
change of the scoring.

Through the local server on F11's fixture system, against F11's stand-in provider and stand-in
Prove. Nothing here calls a model or spends.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import lab_hosts
import pytest

SHORT = {"id": "refund-simple", "input": "ask one"}
OTHER = {"id": "order-status", "input": "ask two"}
NEXT = "/plan baseline"
OUTCOMES = "The outcomes in poisson.toml are not the ones the baseline was scored with: {what}. Measure a new baseline first."
FAILURES = 'failure = ["wrong_refund", "escalated"]'
PAID_OUT = '[[rule]]\noutcome = "{outcome}"\nwhen = "result_contains"\nvalue = "paid"\n\n'


def scored(worlds: Any, **setup: Any) -> Any:
    return worlds(system_options={"instrument": (), "scenarios": [SHORT, OTHER], **setup})


def compared(world: Any, **body: Any) -> dict[str, Any]:
    plan: dict[str, Any] = world.planned(kind="compare", **body)
    return plan


def edit(world: Any, change: Callable[[str], str]) -> None:
    """The person's edit of `poisson.toml`, looked at and accepted by them."""
    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    changed = change(text)
    assert changed != text
    file.write_text(changed, encoding="utf-8")
    world._accept(world.folder.parent, file)
    lab_hosts.accept(world.home, world.folder)


def swap(old: str, new: str) -> Callable[[str], str]:
    def change(text: str) -> str:
        assert text.count(old) == 1, old
        return text.replace(old, new)
    return change


def first_rule(outcome: str) -> Callable[[str], str]:
    return lambda text: text.replace("[[rule]]\n", PAID_OUT.format(outcome=outcome) + "[[rule]]\n", 1)


def agent_changed(world: Any) -> None:
    agent = world.folder / "agent" / "app.py"
    agent.write_text(agent.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")


def held_back(plan: dict[str, Any], sentence: str) -> None:
    assert plan["ready"] is False
    assert (plan["not_ready"]["reason"], plan["not_ready"]["sentence"], plan["not_ready"]["next"]) == ("baseline_differs", sentence, NEXT)


# --- the outcomes ---------------------------------------------------------------------------------


@pytest.mark.parametrize(("declared", "what", "names"), [
    ('failure = ["paid_out", "wrong_refund", "escalated"]', "paid_out is new", ["paid_out"]),
    ('failure = ["paid_out", "wrong_refund", "escalated", "refused"]', "paid_out and refused are new", ["paid_out", "refused"]),
    ('failure = ["escalated"]', "wrong_refund is gone", ["wrong_refund"]),
    ('failure = ["bad_refund", "escalated"]', "bad_refund is new, and wrong_refund is gone", ["bad_refund", "wrong_refund"]),
], ids=["added", "two added", "taken away", "renamed"])
def test_outcomes_that_are_not_the_baselines_hold_a_comparison_back(worlds: Any, declared: str, what: str, names: list[str]) -> None:
    world = scored(worlds)
    world.baseline()
    gone = "wrong_refund" in names
    edit(world, lambda text: swap(FAILURES, declared)(text).replace('outcome = "wrong_refund"', f'outcome = "{names[0] if len(names) == 2 else "escalated"}"')
         if gone else swap(FAILURES, declared)(text))
    agent_changed(world)
    plan = compared(world)
    held_back(plan, OUTCOMES.format(what=what))
    assert plan["not_ready"]["names"] == names


def test_outcomes_in_another_order_are_not_other_outcomes(worlds: Any) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, swap(FAILURES, 'failure = ["escalated", "wrong_refund"]'))
    plan = compared(world)
    assert plan["ready"] is True or not plan["not_ready"]["sentence"].startswith("The outcomes"), plan["not_ready"]


def test_a_comparison_held_back_for_its_outcomes_runs_nothing(worlds: Any) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]'))
    asked, jobs = len(world.provider.got), len(world.api.items("/jobs"))
    plan = compared(world)
    started = world.api.post(f"/plans/{plan['name']}/start", {})
    assert started.status != 202 and started.json["sentence"] == OUTCOMES.format(what="paid_out is new")
    assert (len(world.provider.got), len(world.api.items("/jobs"))) == (asked, jobs)


def test_a_new_baseline_is_the_step_that_gets_there(worlds: Any) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, lambda text: first_rule("paid_out")(swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]')(text)))
    held_back(compared(world), OUTCOMES.format(what="paid_out is new"))
    world.baseline()
    agent_changed(world)
    plan, job = world.compare()
    assert plan["ready"] is True and job["status"] == "done", (plan["not_ready"], world.log(job["name"]))


@pytest.mark.parametrize(("change", "sentence"), [
    (swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]'), OUTCOMES.format(what="paid_out is new")),
], ids=["an outcome added"])
def test_a_fix_check_is_held_to_its_baselines_scoring(worlds: Any, change: Callable[[str], str], sentence: str) -> None:
    """Its new side is compared with the baseline too."""
    world = scored(worlds, scenarios=[SHORT, {"id": "order-status", "input": "say no"}])
    failing = world.baseline()["result"]["name"]
    edit(world, change)
    base = world.commit("the setup file as it is now")
    agent_changed(world)
    held_back(world.planned(kind="fix", failing_from=failing, base=base, max_mde="0.5"), sentence)


# --- what is no change of the scoring -------------------------------------------------------------


@pytest.mark.parametrize("change", [
    lambda text: "# a word on the rules\n" + text,
    swap("usd = 5.0", "usd = 4.0"),
    swap('success = "resolved"\n' + FAILURES, FAILURES + '\nsuccess = "resolved"'),
    swap("replicates = 2", "replicates = 3"),
], ids=["a comment", "a cap", "the order of the keys", "the size"])
def test_an_edit_that_scores_nothing_differently_holds_nothing_back(worlds: Any, change: Callable[[str], str]) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, change)
    plan = compared(world)
    assert plan["ready"] is True, plan["not_ready"]
