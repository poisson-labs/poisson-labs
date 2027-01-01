"""A comparison asks what a change did to the agent, so both of its sides are scored one way.

When `poisson.toml` scores conversations in another way than it did for the baseline, a difference
could come from the scoring. The plan is then not ready, says why, and names the step that gets
there. Nothing runs and nothing is spent. A comment, a cap, a price or the order of the keys is no
change of the scoring, and a baseline that does not say what it was scored with is compared.

Through the local server on F11's fixture system, against F11's stand-in provider and stand-in
Prove. Nothing here calls a model or spends.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f11_system
import lab_hosts
import pytest

SHORT = {"id": "refund-simple", "input": "ask one"}
OTHER = {"id": "order-status", "input": "ask two"}
NEXT = "/plan baseline"
OUTCOMES = "The outcomes in poisson.toml are not the ones the baseline was scored with: {what}. Measure a new baseline first."
RULES = ("The rules in poisson.toml are not the ones the baseline was scored with, so a difference could come from the rules and not "
         "from your agent. Measure a new baseline first.")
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


# --- the rules ------------------------------------------------------------------------------------


@pytest.mark.parametrize("change", [
    first_rule("wrong_refund"),
    lambda text: text.replace('value = "reply to:"', 'value = "reply"'),
    lambda text: text.replace('default = "escalated"', 'default = "wrong_refund"'),
], ids=["a rule added", "a rule edited", "another default"])
def test_rules_that_are_not_the_baselines_hold_a_comparison_back(worlds: Any, change: Callable[[str], str]) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, change)
    held_back(compared(world), RULES)
    world.baseline()
    assert compared(world)["ready"] is True


@pytest.mark.parametrize("arm", [{"kind": "model", "ref": None, "model": "gpt-4.1"}, {"kind": "ref", "ref": "HEAD", "model": None}],
                         ids=["another model", "a commit"])
def test_every_comparison_is_held_to_the_baselines_rules(worlds: Any, arm: dict[str, Any]) -> None:
    world = scored(worlds)
    world.baseline()
    edit(world, first_rule("wrong_refund"))
    held_back(compared(world, arm=arm), RULES)


def test_an_agent_whose_version_is_not_known_is_held_to_its_baselines_rules(worlds: Any) -> None:
    """The agent opens a file no part of the setup names, so its run has no version. What it was
    scored with is known all the same."""
    world = scored(worlds)
    agent = world.folder / "agent" / "app.py"
    (world.folder / "members.json").write_text("{}\n", encoding="utf-8")
    text = agent.read_text(encoding="utf-8")
    agent.write_text(text.replace('    out = act(message)\n', '    open("members.json", encoding="utf-8").read()\n    out = act(message)\n'), encoding="utf-8")
    f11_system.git(world.folder, "add", "-A")
    f11_system.git(world.folder, "commit", "-q", "-m", "the members")
    job = world.baseline()
    assert world.job_file(job["name"])["runs"][0]["not_versioned"] == "files_not_named"
    edit(world, first_rule("wrong_refund"))
    held_back(compared(world), RULES)


def test_the_rules_an_agent_version_was_measured_with_are_its_runs_rules(worlds: Any) -> None:
    """A run can say its rules by its agent version alone, whose digest has the pinned date in it."""
    world = scored(worlds, pin={"date": "2026-03-02"})
    name = world.baseline()["name"]
    held = world.job_file(name)
    run = held["runs"][0]
    assert run.pop("rules") != run["agent_version"]["measured_with"]["rules"]
    (world.job_folder(name) / "job.json").write_text(json.dumps(held), encoding="utf-8")
    world.backend.restart()
    assert compared(world)["ready"] is True
    edit(world, first_rule("wrong_refund"))
    held_back(compared(world), RULES)


def test_the_code_a_rule_calls_is_part_of_the_rule(worlds: Any) -> None:
    world = scored(worlds, rules=[{"outcome": "resolved", "when": "custom", "target": "agent.judge:good"}])
    judge = world.folder / "agent" / "judge.py"
    judge.write_text("def good(sample):\n    return True\n", encoding="utf-8")
    f11_system.git(world.folder, "add", "-A")
    f11_system.git(world.folder, "commit", "-q", "-m", "a judge")
    world.baseline()
    assert compared(world)["ready"] is True
    judge.write_text("def good(sample):\n    return bool(sample.output)\n", encoding="utf-8")
    held_back(compared(world), RULES)
    # The commit still holds the judge the baseline was scored with, and runs it.
    ref = {"kind": "ref", "ref": "HEAD", "model": None}
    assert compared(world, arm=ref)["ready"] is True


def test_a_commit_whose_own_judge_is_another_is_held_back_and_no_baseline_is_asked_for(worlds: Any) -> None:
    """A new baseline would be scored by the judge that is here, so it would not help."""
    world = scored(worlds, rules=[{"outcome": "resolved", "when": "custom", "target": "agent.judge:good"}])
    judge = world.folder / "agent" / "judge.py"
    judge.write_text("def good(sample):\n    return True\n", encoding="utf-8")
    f11_system.git(world.folder, "add", "-A")
    f11_system.git(world.folder, "commit", "-q", "-m", "a judge")
    judge.write_text("def good(sample):\n    return bool(sample.output)\n", encoding="utf-8")
    f11_system.git(world.folder, "commit", "-q", "-a", "-m", "another judge")
    world.baseline()
    assert compared(world)["ready"] is True
    plan = compared(world, arm={"kind": "ref", "ref": "HEAD~1", "model": None})
    assert plan["ready"] is False and plan["not_ready"]["next"] is None
    assert plan["not_ready"]["sentence"] == ("The code a rule calls is not the same at that commit as it was for the baseline, so a difference could "
                                             "come from the rules and not from your agent.")


@pytest.mark.parametrize(("at_the_end", "kept"), [("a" * 64, {"rules": "a" * 64}), ("b" * 64, {}), (None, {})], ids=["the same", "others", "not read"])
def test_a_run_whose_rules_changed_while_it_ran_keeps_none(tmp_path: Path, at_the_end: str | None, kept: dict[str, str]) -> None:
    """Its conversations were scored in two ways, so no comparison is held to either."""
    from poisson_labs.server import _measured as measured

    class Version:
        def at_end(self, rows: Any) -> dict[str, Any]:
            return {}

    start = measured.Start(None, {"rules": "a" * 64}, Version(), lambda: at_the_end)
    assert measured.at_end(start, None, tmp_path).said == kept


def test_a_plan_kept_from_before_is_asked_again(worlds: Any) -> None:
    """A plan that was ready is held to the same checks as a new one when it is read and started."""
    world = scored(worlds)
    name = world.baseline()["name"]
    plan = compared(world)
    assert plan["ready"] is True
    held = world.job_file(name)
    held["runs"][0]["rules"] = "0" * 64
    (world.job_folder(name) / "job.json").write_text(json.dumps(held), encoding="utf-8")
    world.backend.restart()
    held_back(world.api.get(f"/plans/{plan['name']}").must_be(200).json, RULES)
    started = world.start(plan["name"])
    assert started.status != 202 and started.json["sentence"] == RULES


@pytest.mark.parametrize(("change", "sentence"), [
    (first_rule("wrong_refund"), RULES),
    (swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]'), OUTCOMES.format(what="paid_out is new")),
], ids=["a rule added", "an outcome added"])
def test_a_fix_check_is_held_to_its_baselines_scoring(worlds: Any, change: Callable[[str], str], sentence: str) -> None:
    """Its new side is compared with the baseline too."""
    world = scored(worlds, scenarios=[SHORT, {"id": "order-status", "input": "say no"}])
    failing = world.baseline()["result"]["name"]
    edit(world, change)
    base = world.commit("the setup file as it is now")
    agent_changed(world)
    held_back(world.planned(kind="fix", failing_from=failing, base=base, max_mde="0.5"), sentence)


def test_a_pull_requests_check_is_held_back_as_any_other_comparison_is(worlds: Any) -> None:
    """With other rules a verdict could come from the rules, and with other outcomes Prove compares
    nothing. The check ends as pending with this sentence."""
    world = scored(worlds)
    world.baseline()
    check = world.api.with_(client="action")

    def asked() -> dict[str, Any]:
        world.measure({"kind": "compare"})
        plan: dict[str, Any] = check.post(f"/systems/{world.sys}/plans", {"kind": "compare", "where": "this_machine", "cap_usd": "5.00"}).must_be(201).json
        return plan

    assert asked()["ready"] is True, asked()["not_ready"]
    edit(world, first_rule("wrong_refund"))
    held_back(asked(), RULES)
    edit(world, swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]'))
    held_back(asked(), OUTCOMES.format(what="paid_out is new"))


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


def test_the_date_a_run_is_pinned_to_is_no_rule(worlds: Any) -> None:
    world = scored(worlds, pin={"date": "2026-03-02"})
    world.baseline()
    edit(world, swap('date = "2026-03-02"', 'date = "2026-03-03"'))
    plan = compared(world)
    assert plan["ready"] is True, plan["not_ready"]


def test_a_baseline_that_does_not_say_its_rules_is_compared_and_its_outcomes_are_still_known(worlds: Any) -> None:
    """As an earlier version of the lab keeps a baseline: with no word of the rules. The outcomes
    are in the sweep file the job ran."""
    world = scored(worlds)
    name = world.baseline()["name"]
    held = world.job_file(name)
    for key in ("rules", "agent_version", "not_versioned", "not_versioned_files"):
        held["runs"][0].pop(key, None)
    (world.job_folder(name) / "job.json").write_text(json.dumps(held), encoding="utf-8")
    world.backend.restart()
    edit(world, first_rule("wrong_refund"))
    plan = compared(world)
    assert plan["ready"] is True, plan["not_ready"]
    edit(world, swap(FAILURES, 'failure = ["paid_out", "wrong_refund", "escalated"]'))
    held_back(compared(world), OUTCOMES.format(what="paid_out is new"))
