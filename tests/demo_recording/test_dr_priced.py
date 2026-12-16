"""A recording's plan and the measured price of a conversation (PP.27 to PP.33, for this kind).

A pilot's or a recording's plan is priced from finished conversations of its scenarios on the
same models. Both sides are priced from the same conversations: the change side's patch is a
code change, and a code change does not make a measured conversation stale. With a scenario not
measured the plan is made and is not ready, and what it asks for next is a smoke on the
registered checkout.

Here the measuring smoke is a real one: the fork's agent runs through the gateway against the
scripted provider, and the stand-in Prove makes the rows.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

from test_dr_words import plan_record, row, texts, words

BASIS = re.compile(r"measured: costliest of (\d+) conversations, (\d{4}-\d\d-\d\d), commit ([0-9a-f]{7}|none), job (\S+); prices of table (\S+)")
NOT_MEASURED = "Not priced: {u} of its {k} scenarios have no measured conversation on these models. A smoke of {u} conversations measures them first."
OVER_CAP = re.compile(r"The estimate ~?\$(?P<estimate>\d[\d,]*(?:\.\d+)?) is above the cap \$(?P<cap>\d[\d,]*(?:\.\d+)?)\. Nothing was started\.")
MEASURED_ROW = re.compile(r"costliest of (\d+) conversations, on (\d{4}-\d\d-\d\d); prices of (\d{4}-\d\d-\d\d)")
SMOKE_NEXT = re.compile(r"(?:next\s+)?smoke\s+one conversation of each scenario not measured, then plan again")
KINDS = ["pilot", "recording"]


def dr() -> Any:
    import dr_support

    return dr_support


def planned(world: Any, kind: str, **over: Any) -> dict:
    return world.planned_pilot(**over) if kind == "pilot" else world.planned_recording(**over)


def smoked(world: Any, *scenarios: str) -> dict:
    """A smoke of these scenarios on the registered checkout, run to its end: one finished
    conversation of each."""
    plan, job = world.done("smoke", scenarios=list(scenarios or dr().SCENARIOS))
    lines = world.conversations(job["name"])
    assert sorted(line["scenario"] for line in lines) == sorted(scenarios or dr().SCENARIOS), "the smoke did not run one conversation of each"
    return job


def total(document: dict) -> Decimal:
    return Decimal(str(document["cost"]["total_usd"]))


def rollouts(document: dict) -> int:
    return int(document["plan"]["rollouts"])


# ---------------------------------------------------------------- not measured

@pytest.mark.server
@pytest.mark.parametrize("kind", KINDS)
def test_pp_28_a_recording_plan_with_no_measured_conversation_is_not_ready(world: Any, kind: str) -> None:
    every = list(dr().SCENARIOS)
    plan = planned(world, kind)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None, (plan["estimate_usd"], plan["estimate_source"])
    assert plan["cap_usd"] == dr().CAP
    assert plan["not_ready"]["names"] == every
    assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": every}, "next is not the smoke on the registered checkout"
    assert plan["not_ready"]["sentence"] == NOT_MEASURED.format(u=len(every), k=len(every))
    assert list(plan["measure"]) == ["base", "change"], plan["measure"]
    for side in ("base", "change"):
        block = plan["measure"][side]
        assert block["usd_per_rollout"] is None and block["costliest"] is None and block["unmeasured"] == every, block
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.jobs() == [] and world.ran() == [], "a plan that is not measured started something"


@pytest.mark.server
def test_pp_28_a_plan_that_is_not_measured_still_carries_both_dry_runs(world: Any) -> None:
    plan = world.planned_pilot()
    asked = world.asked(dry=True)
    assert len(asked) == 2, "each side's dry run is not asked exactly once"
    for one in asked:
        assert "--max-cost" not in one["argv"] and not [a for a in one["argv"] if a.startswith("--max-cost")], one["argv"]
    assert set(plan["sides"]) == {"base", "change"}
    assert plan["episodes"] == sum(rollouts(plan["sides"][side]) for side in ("base", "change"))


@pytest.mark.server
def test_pp_28_a_scenario_the_smoke_did_not_run_is_still_not_measured(world: Any) -> None:
    """The first smoke measures one scenario. The plan made again names the other two, in the
    setup's order, and nothing is priced at the measured one's figure. A smoke of those two
    measures the rest, and the plan made again is ready and priced."""
    first, second, third = dr().SCENARIOS
    smoked(world, second)
    plan = world.planned_pilot()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["not_ready"]["names"] == [first, third]
    assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": [first, third]}
    assert plan["not_ready"]["sentence"] == NOT_MEASURED.format(u=2, k=3)
    assert plan["estimate_usd"] is None
    for side in ("base", "change"):
        block = plan["measure"][side]
        assert block["usd_per_rollout"] is None and block["unmeasured"] == [first, third], block
        assert [one["conversations"] for one in block["scenarios"]] == [0, 1, 0], block["scenarios"]
    again = world.post_plan(plan["not_ready"]["next"]).must_be(201).json
    assert again["ready"] is True, again["not_ready"]
    world.wait(world.start(again["name"]).must_be(202).json["name"])
    plan = world.planned_pilot()
    assert plan["ready"] is True and plan["estimate_usd"] is not None, plan["not_ready"]


@pytest.mark.server
def test_pp_27_a_plan_not_measured_says_so_before_a_missing_key(world: Any) -> None:
    world._setenv("OPENAI_API_KEY", None)
    plan = world.planned_pilot()
    assert plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]


@pytest.mark.server
@pytest.mark.parametrize("kind", KINDS)
def test_pp_27_a_measured_recording_plan_missing_a_key_says_key_missing(world: Any, kind: str) -> None:
    """Measured, with the agent's key gone from the server's environment: the plan is not ready,
    `key_missing`, naming the variable, and it cannot be started."""
    smoked(world)
    jobs = [job["name"] for job in world.jobs()]
    world._setenv("OPENAI_API_KEY", None)
    plan = planned(world, kind)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
    assert plan["not_ready"]["names"] == ["OPENAI_API_KEY"]
    assert "OPENAI_API_KEY" in plan["not_ready"]["sentence"], plan["not_ready"]["sentence"]
    assert world.start(plan["name"]).status >= 400
    assert [job["name"] for job in world.jobs()] == jobs, "a plan missing a key started something"


@pytest.mark.server
def test_pp_31_a_recording_plan_with_no_cap_says_so_before_not_measured(world: Any) -> None:
    plan = world.post_plan(world.pilot_body(cap_usd=None)).must_be(201).json
    assert plan["not_ready"]["reason"] == "no_cap" and plan["cap_usd"] is None, plan["not_ready"]
    assert list(plan["measure"]) == ["base", "change"], "the measure blocks are not carried by a plan with no cap"
    assert plan["measure"]["base"]["unmeasured"] == list(dr().SCENARIOS)


# ---------------------------------------------------------------- measured: PP.28, PP.29

@pytest.mark.server
@pytest.mark.parametrize("kind", KINDS)
def test_pp_29_a_measured_recording_plan_is_priced_as_the_two_dry_runs_added(world: Any, kind: str) -> None:
    job = smoked(world)
    plan = planned(world, kind)
    assert plan["ready"] is True, plan["not_ready"]
    base, change = plan["sides"]["base"], plan["sides"]["change"]
    assert Decimal(plan["estimate_usd"]) == total(base) + total(change), "the estimate is not the two dry runs' totals added"
    assert Decimal(plan["estimate_usd"]) > 0
    for side, document in (("base", base), ("change", change)):
        block = plan["measure"][side]
        assert block["unmeasured"] == [] and block["conversations"] == len(dr().SCENARIOS), block
        assert total(document) == Decimal(block["usd_per_rollout"]) * rollouts(document), f"the {side} side is not priced at its measured figure"
        assert block["costliest"]["job"] == job["name"] and block["costliest"]["cost_usd"] == block["usd_per_rollout"], block["costliest"]
    assert plan["measure"]["base"] == plan["measure"]["change"], "the two sides are not measured from the same conversations"
    said = BASIS.fullmatch(plan["estimate_source"] or "")
    assert said, plan["estimate_source"]
    assert int(said[1]) == len(dr().SCENARIOS) and said[4] == job["name"] and len(plan["estimate_source"]) <= 200
    asked = world.asked(dry=True)[-2:]
    assert len(world.asked(dry=True)) == 3, "a side's dry run was asked more than once"      # the smoke's own, then one a side
    for one in asked:
        assert not [a for a in one["argv"] if a.startswith("--max-cost")], one["argv"]


@pytest.mark.server
def test_pp_29_the_figure_is_the_costliest_measured_conversation(world: Any) -> None:
    job = smoked(world)
    lines = world.conversations(job["name"])
    plan = world.planned_pilot()
    block = plan["measure"]["change"]
    per = {one["scenario"]: Decimal(one["costliest_usd"]) for one in block["scenarios"]}
    assert set(per) == {line["scenario"] for line in lines}
    assert Decimal(block["usd_per_rollout"]) == max(per.values())
    assert block["costliest"]["scenario"] in [s for s, cost in per.items() if cost == max(per.values())]


@pytest.mark.server
def test_pp_29_conversations_measured_on_a_later_commit_price_a_plan_at_the_earlier_one(world: Any) -> None:
    """A code change is committed to the registered checkout and the smoke runs there. The plan
    names the earlier commit. Its two sides are both priced from the smoke's conversations, and
    the plan says which commit they ran on."""
    tools = world.folder / "airline" / "tools.py"
    tools.write_text(tools.read_text(encoding="utf-8") + "\n# A later note in the code. Nothing reads it.\n", encoding="utf-8")
    world.git("commit", "-q", "-a", "-m", "a later change to the code")
    later = world.git("rev-parse", "HEAD").strip()
    assert later != world.commit
    job = smoked(world)
    assert {line["commit"] for line in world.conversations(job["name"])} == {later}
    plan = world.planned_pilot()
    assert plan["demo_recording"]["commit"] == world.commit
    assert plan["ready"] is True, plan["not_ready"]
    for side in ("base", "change"):
        assert plan["measure"][side]["unmeasured"] == [] and plan["measure"][side]["costliest"]["commit"] == later, plan["measure"][side]
    assert BASIS.fullmatch(plan["estimate_source"])[3] == later[:7]


@pytest.mark.server
def test_pp_29_a_smoke_on_a_checkout_whose_scenario_has_changed_does_not_measure_the_commits(world: Any) -> None:
    """The checkout's setup gives one scenario another persona than the plan's commit does. A
    smoke there measures the checkout's scenario, not the commit's: the plan at the commit is
    not ready, and its measure still holds that scenario as not measured and the two left alone
    as measured."""
    changed = dr().SCENARIOS[0]
    world.edit_setup('persona = "A traveller whose flight was cancelled this morning."', 'persona = "A traveller in a hurry."')
    world.git("commit", "-q", "-a", "-m", "another persona")
    smoked(world)
    plan = world.planned_pilot()
    assert plan["ready"] is False and plan["estimate_usd"] is None, plan["not_ready"]
    for side in ("base", "change"):
        block = plan["measure"][side]
        assert block["unmeasured"] == [changed] and block["usd_per_rollout"] is None, block
        assert [one["conversations"] for one in block["scenarios"]] == [0, 1, 1], block["scenarios"]


# ---------------------------------------------------------------- the cap: PP.32, PP.33

@pytest.mark.server
def test_pp_33_a_measured_recording_plan_over_its_cap_is_not_ready(world: Any) -> None:
    smoked(world)
    first = world.planned_pilot()
    estimate = Decimal(first["estimate_usd"])
    before = len(world.asked(dry=True))
    under = str(estimate - Decimal("0.000001"))
    plan = world.planned_pilot(cap_usd=under)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "over_cap", plan["not_ready"]
    assert Decimal(plan["estimate_usd"]) == estimate and set(plan["sides"]) == {"base", "change"}, "an over-cap plan does not carry its figures"
    assert plan["measure"]["base"]["usd_per_rollout"] is not None
    said = OVER_CAP.fullmatch(plan["not_ready"]["sentence"])
    assert said, plan["not_ready"]["sentence"]
    assert Decimal(said["estimate"].replace(",", "")) == estimate and Decimal(said["cap"]) == Decimal(under)
    assert "--cap" in (plan["not_ready"]["next"] or ""), plan["not_ready"]
    assert len(world.asked(dry=True)) == before + 2, "a side's dry run was asked again under the cap"
    jobs = [j["name"] for j in world.jobs()]
    world.start(plan["name"]).must_be_error(409, "refused", "over_cap")
    assert [j["name"] for j in world.jobs()] == jobs


@pytest.mark.server
def test_pp_33_a_recording_estimate_equal_to_the_cap_is_ready(world: Any) -> None:
    """An estimate equal to the cap is not over it. Here that cap is below what is held for one
    call to the model, so the plan is held back for that alone (`cap_under_hold`), with its
    figures kept, and never as over its cap."""
    smoked(world)
    first = world.planned_pilot()
    plan = world.planned_pilot(cap_usd=first["estimate_usd"])
    assert Decimal(plan["estimate_usd"]) == Decimal(plan["cap_usd"])
    told = plan["not_ready"] or {}
    assert plan["ready"] is True or (told.get("reason") == "cap_under_hold" and Decimal(told["held_usd"]) > Decimal(plan["cap_usd"])), told
    assert told.get("reason") != "over_cap", told


@pytest.mark.server
def test_pp_32_a_measured_pilot_runs_with_no_max_cost_on_any_command(world: Any) -> None:
    smoked(world)
    plan, job = world.pilot()
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert len(world.side_sweeps(job["name"])) >= 2, "the pilot's two sides did not both run"
    for one in world.asked():
        assert not [a for a in one["argv"] if a.startswith("--max-cost")], one["argv"]
    assert plan["estimate_usd"] is not None


# ---------------------------------------------------------------- the words: PP.30

def block(conversations: int = 12) -> dict:
    scenarios = plan_record()["scenarios"]
    return {"usd_per_rollout": "0.0171", "conversations": conversations,
            "scenarios": [{"scenario": s, "conversations": conversations // len(scenarios), "costliest_usd": "0.0171"} for s in scenarios],
            "costliest": {"job": "airline-support-smoke-2", "side": "new", "scenario": scenarios[1], "seed": 4, "at": "2026-11-29T16:20:05Z",
                          "commit": "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b", "cost_usd": "0.0171"},
            "oldest_at": "2026-11-28T09:00:00Z", "prices_version": "2026-11-20", "unmeasured": []}


@pytest.mark.unit
@pytest.mark.parametrize("pilot", [False, True])
def test_pp_30_a_recording_plans_lines_gain_the_measured_row_after_spent(pilot: bool) -> None:
    plan = plan_record(pilot=pilot, replicates=10 if pilot else 30)
    plan["measure"] = {"base": block(), "change": block()}
    answer = words().plan(plan)
    said = row(answer, "measured")
    assert said is not None, [r.label for r in answer.rows]
    found = MEASURED_ROW.fullmatch(said)
    assert found, said
    assert found[1] == "12" and found[2] == "2026-11-29"
    assert [r.label for r in answer.rows] == ["source", "change", "sides", "design", "can see", "spent", "measured", "records", "then", "calls"]
    for name in ("airline-support-smoke-2", "gpt-4.1", *plan["scenarios"]):
        assert name not in said, f"the measured row names {name}"
    assert row(answer, "spent") == "$0.88 in earlier demo recordings of this system"


@pytest.mark.unit
def test_pp_30_a_recording_plan_with_no_measure_has_no_measured_row() -> None:
    answer = words().plan(plan_record())
    assert row(answer, "measured") is None


@pytest.mark.unit
def test_pp_30_a_recording_plan_that_is_not_measured_says_the_sentence_and_the_smoke() -> None:
    plan = plan_record()
    scenarios = plan["scenarios"]
    empty = {"usd_per_rollout": None, "conversations": 0,
             "scenarios": [{"scenario": s, "conversations": 0, "costliest_usd": None} for s in scenarios],
             "costliest": None, "oldest_at": None, "prices_version": "2026-11-20", "unmeasured": list(scenarios)}
    sentence = NOT_MEASURED.format(u=4, k=4)
    plan.update(ready=False, estimate_usd=None, estimate_source=None, measure={"base": empty, "change": dict(empty)},
                not_ready={"reason": "not_measured", "sentence": sentence, "names": list(scenarios),
                           "next": {"kind": "smoke", "scenarios": list(scenarios)}})
    answer = words().plan(plan)
    said = " ".join(texts(answer))
    assert sentence in said, said
    rows = [f"{r.label}   {' '.join(r.values)}" for r in answer.rows]
    assert answer.next is not None and SMOKE_NEXT.fullmatch(answer.next.strip()), answer.next
    assert "Run it?" not in said and "~$" not in said
    assert row(answer, "measured") is None
    everything = said + " " + " ".join(rows)
    for name in scenarios:
        assert name not in said, f"the sentence names the scenario {name}"
    assert "gpt-4.1" not in everything
