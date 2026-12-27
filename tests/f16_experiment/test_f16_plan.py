"""EX.1 to EX.10: an experiment's request and plan, through the server's loader."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from typing import Any

import pytest

import f16_text as text
from f16_support import (MODEL_ARM, NEEDED, SCENARIOS, ExLab, loads_exact, pair_with, q, reaching, same_document,
                         scenarios_in, value_of, walk)


def not_ready(plan: dict, reason: str) -> None:
    assert plan["ready"] is False, f"the plan reads ready, and should wait on {reason}"
    assert plan["not_ready"]["reason"] == reason, plan["not_ready"]
    assert plan["not_ready"]["sentence"] == text.SENTENCES[reason]


def started_nothing(lab: ExLab, jobs_before: list[str]) -> None:
    assert lab.jobs() == jobs_before, "a plan made a job"
    assert lab.sweeps() == [], "a plan ran a sweep that was not a dry run"
    assert lab.made() == [], "a plan made a run in Prove's store"


# ---------------------------------------------------------------- EX.1

def test_ex_1_an_experiment_is_planned_and_nothing_is_started(lab: ExLab) -> None:
    """EX.1: O20 with `kind: "experiment"` answers 201 with a plan, and makes no job and no
    sweep that is not `--dry-run`."""
    jobs, plans = lab.jobs(), lab.plans()
    reply = lab.make().must_be(201)
    plan = reply.json
    assert reply.first_key == "schema" and plan["schema"] == "poisson.api.plan/1"
    assert plan["kind"] == "experiment" and plan["ready"] is True and plan["not_ready"] is None
    assert text.NAME.match(plan["name"]) and plan["name"].startswith(lab.fx.system + "-experiment-")
    assert lab.plans() == [plan["name"], *plans]
    assert plan["job"] is None
    started_nothing(lab, jobs)
    assert lab.dry(), "the plan was sized by no dry run of Prove's"
    for command in lab.ran("poisson-prove"):
        if "sweep" in command:
            assert "--dry-run" in command and "--yes" not in command, command
    assert not (lab.home / "jobs" / plan["name"]).exists()
    assert lab.api.get(f"/plans/{q(plan['name'])}").must_be(200).json == plan


def test_ex_1_the_plan_holds_what_section_4_says(lab: ExLab) -> None:
    """EX.1: the plan carries `sides`, `experiment` and 1.1's plan keys, and `approve_with`."""
    plan = lab.plan(question="would the smaller model be worse on refunds?")
    assert set(plan["sides"]) == {"a", "b"}
    assert set(text.PLAN_EXPERIMENT_KEYS) <= set(plan["experiment"])
    for key in ("episodes", "estimate_usd", "cap_usd", "ready", "approve_with", "expires_at", "made_by", "ran", "sweep", "where"):
        assert key in plan, key
    assert plan["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert plan["cap_usd"] == "2.50" and plan["made_by"] == "cli" and plan["where"] == "this_machine"
    assert plan["experiment"]["max_mde"] == "0.10"
    assert plan["experiment"]["arms"]["b"]["kind"] == "model" and plan["experiment"]["arms"]["b"]["model"] == "gpt-4.1-mini"


def test_ex_1_a_second_plan_starts_nothing_either_and_names_count_up(lab: ExLab) -> None:
    """EX.1: an experiment's plans are named `<system>-experiment-<n>`, counting on their own."""
    jobs = lab.jobs()
    first, second = lab.plan(), lab.plan(max_mde="0.05")
    number = lambda plan: int(plan["name"].rsplit("-", 1)[1])  # noqa: E731
    assert number(second) == number(first) + 1
    started_nothing(lab, jobs)


# ---------------------------------------------------------------- EX.2

def names_the_field(reply: Any, field: str) -> None:
    """A 400 that names a field of the request: in its reason word, or in its sentence."""
    body = reply.must_be_error(400, "bad_request").json
    assert field in f"{body['reason']} {body['sentence']}", f"the refusal does not name {field}: {body}"


def test_ex_2_without_a_detectable_change_no_plan_is_made(lab: ExLab) -> None:
    """EX.2: without `max_mde` the request is refused, 400 `bad_request` naming the field, and
    no plan is made."""
    jobs, plans = lab.jobs(), lab.plans()
    names_the_field(lab.make(max_mde=...), "max_mde")
    assert lab.plans() == plans, "a refused request made a plan"
    started_nothing(lab, jobs)
    assert lab.dry() == [], "Prove was asked for a plan that was refused"


def test_ex_2_no_value_is_put_in_its_place(lab: ExLab) -> None:
    """EX.2: no value is put in its place: Prove is given no `--max-mde`, its own 0.20 included,
    and the answer holds none."""
    reply = lab.make(max_mde=...).must_be_error(400, "bad_request")
    for command in lab.ran("poisson-prove"):
        assert not value_of(command, "--max-mde") and "--max-mde" not in command, command
    assert not re.search(r"(?<![0-9.])0\.20?(?![0-9])", reply.text), "a default size of change is in the answer"


def test_ex_2_a_null_detectable_change_is_none_given(lab: ExLab) -> None:
    """EX.2: `max_mde: null` is no size given: it is refused, and never planned."""
    plans = lab.plans()
    lab.make(max_mde=None).must_be_error(400, "bad_request")
    assert lab.plans() == plans
    for command in lab.ran("poisson-prove"):
        assert "--max-mde" not in command, command


# ---------------------------------------------------------------- EX.3

REFUSED = [
    ("replay_b", {"arms": {"b": {"kind": "replay"}}}, "arm_not_for_experiment"),
    ("replay_a", {"arms": {"a": {"kind": "replay"}, "b": dict(MODEL_ARM)}}, "arm_not_for_experiment"),
    ("same_models", {"arms": {"a": dict(MODEL_ARM), "b": dict(MODEL_ARM)}}, "same_arms"),
    ("same_refs", {"arms": {"a": {"kind": "ref", "ref": "main"}, "b": {"kind": "ref", "ref": "main"}}}, "same_arms"),
    ("a_left_out_and_b_the_working_tree", {"arms": {"b": {"kind": "working_tree"}}}, "same_arms"),
    ("unknown_kind_b", {"arms": {"b": {"kind": "moon_phase"}}}, "unknown_arm"),
    ("unknown_kind_a", {"arms": {"a": {"kind": "moon_phase"}, "b": dict(MODEL_ARM)}}, "unknown_arm"),
    ("scenarios_with_from_node", {"scenarios": list(SCENARIOS), "from_node": "orders-api"}, "wrong_field"),
]


@pytest.mark.parametrize("over, reason", [(o, r) for _, o, r in REFUSED], ids=[i for i, _, _ in REFUSED])
def test_ex_3_a_request_that_is_refused_makes_no_plan(lab: ExLab, over: dict, reason: str) -> None:
    """EX.3: a `replay` arm answers 400 `arm_not_for_experiment`; equal arms `same_arms`; an
    unknown kind `unknown_arm`; `scenarios` with `from_node` `wrong_field`. None makes a plan."""
    plans, jobs = lab.plans(), lab.jobs()
    files = sorted(p.name for p in (lab.home / "plans").iterdir())
    lab.make(**over).must_be_error(400, "bad_request", reason)
    assert lab.plans() == plans and lab.jobs() == jobs
    assert sorted(p.name for p in (lab.home / "plans").iterdir()) == files
    assert lab.sweeps() == []


@pytest.mark.parametrize("reason", ["arm_not_for_experiment", "same_arms"])
def test_ex_3_the_refusals_sentence_is_section_9s(lab: ExLab, reason: str) -> None:
    """EX.3: the two refusals an experiment adds say their fixed sentences."""
    over = next(o for _, o, r in REFUSED if r == reason)
    assert lab.make(**over).must_be_error(400, "bad_request", reason).json["sentence"] == text.SENTENCES[reason]


def test_ex_3_two_different_arms_of_one_kind_are_planned(lab: ExLab) -> None:
    """EX.3: arms are the same only when equal key for key: two models are an experiment."""
    plan = lab.plan(arms={"a": {"kind": "model", "model": "gpt-4.1"}, "b": dict(MODEL_ARM)})
    assert plan["ready"] is True
    assert [plan["experiment"]["arms"][s]["model"] for s in "ab"] == ["gpt-4.1", "gpt-4.1-mini"]


# ---------------------------------------------------------------- EX.4

def test_ex_4_side_a_left_out_is_the_working_tree(lab: ExLab) -> None:
    """EX.4: with `arms.a` left out, the plan's side `a` is `{"kind": "working_tree"}`."""
    plan = lab.plan(arms={"b": dict(MODEL_ARM)})
    a = plan["experiment"]["arms"]["a"]
    assert a["kind"] == "working_tree" and a.get("ref") is None and a.get("model") is None
    assert lab.api.get(f"/plans/{q(plan['name'])}").must_be(200).json["experiment"]["arms"]["a"] == a


def test_ex_4_side_a_given_is_kept_as_given(lab: ExLab) -> None:
    """EX.4: side `a` is the working tree only when it is left out."""
    plan = lab.plan(arms={"a": dict(MODEL_ARM), "b": {"kind": "working_tree"}})
    assert plan["experiment"]["arms"]["a"]["kind"] == "model"
    assert plan["experiment"]["arms"]["b"]["kind"] == "working_tree"


# ---------------------------------------------------------------- EX.5

def dry_scenarios(lab: ExLab) -> list[set[str]]:
    return [scenarios_in(d["argv"], lab.fx.scenarios) for d in lab.dry()]


def test_ex_5_the_scenarios_are_the_given_ones(lab: ExLab) -> None:
    """EX.5: the scenarios are the given ones, on both sides."""
    given = ["order-status", "refund-simple", "address-change"]
    plan = lab.plan(scenarios=given)
    assert sorted(plan["experiment"]["scenarios"]) == sorted(given)
    asked = dry_scenarios(lab)
    assert len(asked) == 2 and all(s == set(given) for s in asked), asked
    for side in "ab":
        assert plan["sides"][side]["plan"]["cells"] == len(given)


def test_ex_5_with_from_node_they_are_the_ones_the_part_reaches(lab: ExLab) -> None:
    """EX.5: or O19's for `from_node`: the scenarios the change library's own answer says reach
    that part, whatever the map's edges say."""
    reached = ["sc-slow", "order-status", "refund-partial"]
    asked = reaching(lab, reached)
    plan = lab.plan(scenarios=..., from_node="orders-api")
    assert plan["ready"] is True, plan["not_ready"]
    assert asked and all(a["name"] == "orders-api" for a in asked), "the change library was not asked about the part"
    assert sorted(plan["experiment"]["scenarios"]) == sorted(reached)
    assert all(s == set(reached) for s in dry_scenarios(lab)) and len(lab.dry()) == 2


def test_ex_5_with_from_node_those_not_known_are_covered_too_and_the_rest_are_named(lab: ExLab) -> None:
    """EX.5: a scenario whose reach is not known is one the part may reach, so it is simulated
    like the ones that reach it. The rest were not seen to reach it: the plan leaves them out,
    with how many recorded conversations those were and their first day and last."""
    reached, not_known = ["sc-slow", "order-status"], ["refund-partial", "sc-flaky"]
    reaching(lab, reached, not_known)
    plan = lab.plan(scenarios=..., from_node="orders-api")
    rest = [one for one in lab.fx.scenarios if one not in (*reached, *not_known)]
    assert plan["ready"] is True, plan["not_ready"]
    assert sorted(plan["experiment"]["scenarios"]) == sorted(plan["covers"]) == sorted([*reached, *not_known])
    assert all(s == {*reached, *not_known} for s in dry_scenarios(lab)) and len(lab.dry()) == 2
    assert plan["leaves_out"] == [{"scenario": one, "outcome": "not_seen"} for one in rest]
    held = plan["not_seen"]
    assert (sorted(held["scenarios"]), held["conversations"]) == (sorted(rest), 32 * len(rest))
    assert (held["first_day"], held["last_day"]) == ("2026-11-04", "2026-11-13")


def test_ex_5_a_part_whose_reach_is_known_of_no_scenario_is_simulated_with_them_all(lab: ExLab) -> None:
    """EX.5: "not known" is never "nothing"."""
    reaching(lab, [], lab.fx.scenarios)
    plan = lab.plan(scenarios=..., from_node="orders-api")
    assert sorted(plan["covers"]) == sorted(lab.fx.scenarios) and plan["ready"] is True, plan["not_ready"]
    assert plan["leaves_out"] == [] and plan["not_seen"] is None


def test_ex_5_with_neither_they_are_every_scenario(lab: ExLab) -> None:
    """EX.5: or every scenario."""
    plan = lab.plan(scenarios=...)
    assert sorted(plan["experiment"]["scenarios"]) == sorted(lab.fx.scenarios)
    assert plan["leaves_out"] == [] and plan["not_seen"] is None
    every = set(lab.fx.scenarios)
    for d in lab.dry():
        assert set(d["scenarios"]) == every, "a dry run was asked for some of the scenarios"
    for side in "ab":
        assert plan["sides"][side]["plan"]["cells"] == len(every)


def test_ex_5_an_unknown_name_is_refused_and_never_said(lab: ExLab) -> None:
    """EX.5: a name the setup does not hold is refused, 400 `bad_request`, `unknown_scenario`.
    The answer never holds the name, and no plan is made."""
    jobs, plans = lab.jobs(), lab.plans()
    unknown = ["zz-no-such-scenario", "zz-another-one"]
    reply = lab.make(scenarios=["refund-simple", *unknown]).must_be_error(400, "bad_request", "unknown_scenario")
    for name in unknown:
        assert name not in reply.text, f"{name} is in the answer"
    assert lab.plans() == plans, "a refused request made a plan"
    started_nothing(lab, jobs)
    assert lab.dry() == [], "Prove was asked for a plan that was refused"


def test_ex_5_a_part_that_reaches_no_scenario(lab: ExLab) -> None:
    """EX.5: a part reaching none gives `no_scenario_reaches`, with how many recorded
    conversations showed that and on which days."""
    jobs = lab.jobs()
    reaching(lab, [])
    plan = lab.make(scenarios=..., from_node="policy-store").must_be(201).json
    not_ready(plan, "no_scenario_reaches")
    started_nothing(lab, jobs)


# ---------------------------------------------------------------- EX.6

def test_ex_6_the_size_is_the_gates_replicates_needed(lab: ExLab) -> None:
    """EX.6: when Prove's gate refuses side `a` at the setup's replicates, the plan's replicates
    are the refusal's `replicates_needed` field, and side `b` has the same.

    The stand-in refuses as Prove 0.7.0 does, with the field. The plan is made with a cap above
    its estimate at Prove's number, since a plan whose estimate is over its cap is not ready."""
    lab.prove(gate={"needs": NEEDED, "refusal": "released"})
    plan = lab.plan(cap_usd="5000.00")
    assert plan["ready"] is True, f"the gate's `replicates_needed` was not read: {plan['not_ready']}"
    assert plan["experiment"]["replicates"] == NEEDED
    for side in "ab":
        assert plan["sides"][side]["plan"]["replicates"] == NEEDED, side
    asked = [d["replicates"] for d in lab.dry()]
    assert asked[0] == 3 and asked[1:] == [NEEDED, NEEDED], asked


def test_ex_6_when_the_gate_passes_the_size_is_the_setups(lab: ExLab) -> None:
    """EX.6: side `a` is sized at the setup's replicates, and side `b` has the same."""
    plan = lab.plan()
    assert plan["experiment"]["replicates"] == 3
    assert [d["replicates"] for d in lab.dry()] == [3, 3]
    assert [plan["sides"][s]["plan"]["replicates"] for s in "ab"] == [3, 3]
    for d in lab.dry():
        assert value_of(d["argv"], "--max-mde") == ["0.10"], d["argv"]


def test_ex_6_side_b_is_asked_at_side_as_size_outright(lab: ExLab) -> None:
    """EX.6 (a planted mistake): side `b` is asked for at side `a`'s replicates, by number: it is
    not left to Prove's own size for its sweep."""
    lab.replicates(5)
    plan = lab.plan()
    first, second = lab.dry()
    assert plan["experiment"]["replicates"] == first["replicates"] == 5
    assert value_of(second["argv"], "--replicates") == ["5"], "side b's dry run did not name side a's replicates"


# ---------------------------------------------------------------- EX.7

def test_ex_7_a_number_only_in_a_commands_text_is_not_read(lab: ExLab) -> None:
    """EX.7: a stand-in Prove whose refusal carries the number only in command text gives
    `size_not_worked_out`, and that number appears nowhere in the plan."""
    jobs = lab.jobs()
    lab.prove(gate={"needs": NEEDED, "refusal": "text_only"})
    reply = lab.make().must_be(201)
    plan = reply.json
    refused = [d for d in lab.dry() if d["code"] == 1]
    assert refused and str(NEEDED) in refused[0]["stderr"], "the stand-in did not refuse with its number"
    not_ready(plan, "size_not_worked_out")
    assert str(NEEDED) not in reply.text, "the number in Prove's command text is in the plan"
    assert all(d["replicates"] != NEEDED for d in lab.dry()), "Prove was asked again at a number it gave no field for"
    started_nothing(lab, jobs)
    lab.api.post(f"/plans/{q(plan['name'])}/start", {}).must_be_error(409, "refused", "not_ready")


# ---------------------------------------------------------------- EX.8

def printed(lab: ExLab) -> list[Any]:
    return [loads_exact(d["stdout"]) for d in lab.dry() if d["code"] == 0]


def test_ex_8_the_sides_are_proves_dry_run_documents(lab: ExLab) -> None:
    """EX.8: `sides.a` and `sides.b` are Prove's dry-run documents byte for byte: each key in
    its place and each number as Prove wrote it."""
    reply = lab.make().must_be(201)
    sides = reply.exact["sides"]
    first, second = printed(lab)
    assert not same_document(first, second), "the stand-in printed one document twice"
    assert same_document(sides["a"], first), "sides.a is not the first dry run as printed"
    assert same_document(sides["b"], second), "sides.b is not the second dry run as printed"
    assert same_document(reply.exact["sweep"], first), "the plan's `sweep` is not side a's document"
    served = lab.api.get(f"/plans/{q(reply.json['name'])}").must_be(200).exact
    assert same_document(served["sides"]["a"], first) and same_document(served["sides"]["b"], second)


def test_ex_8_no_command_pairs_with_a_stored_run(lab: ExLab) -> None:
    """EX.8: no command in the plan holds `--pair-with` a stored run; and Prove is asked for
    none at plan time."""
    reply = lab.make().must_be(201)
    stored = lab.stored_runs()
    for command in lab.ran("poisson-prove"):
        assert not pair_with(command), f"a plan's dry run was paired: {command}"
    for path, value in walk(reply.json):
        if isinstance(value, str) and "--pair-with" in value:
            words = value.replace("=", " ").split()
            after = [words[i + 1] for i, w in enumerate(words[:-1]) if w == "--pair-with"]
            assert not set(after) & stored, f"{path} pairs with a stored run: {value}"


def test_ex_8_the_baseline_is_named_nowhere_in_the_plan(lab: ExLab) -> None:
    """EX.8: the baseline's name appears nowhere in the plan, and nor does its run."""
    baseline = lab.api.get(f"/systems/{lab.s}/baseline").must_be(200).json
    name = baseline["run"]["name"]
    tool_id = lab.fx.run(name)["tool_id"]
    reply = lab.make().must_be(201)
    for needle in (name, tool_id):
        assert needle not in reply.text, f"the baseline ({needle}) is named in the plan"
    assert all(needle not in " ".join(c) for c in lab.ran("poisson-prove") if "sweep" in c for needle in (name, tool_id))


def test_ex_8_an_experiment_is_planned_with_no_baseline_at_all(labs: Any) -> None:
    """EX.8: an experiment needs no baseline: with none recorded the plan is ready.

    The world is measured first, since a live plan is priced from finished
    conversations and a world that files no record has none. It still holds no baseline."""
    lab = labs(file_records=False)
    lab.measured()
    lab.api.get(f"/systems/{lab.s}/baseline").must_be_error(404, "not_found")
    assert lab.plan()["ready"] is True


# ---------------------------------------------------------------- EX.9

def test_ex_9_the_estimate_is_both_sides_added_in_decimal(lab: ExLab) -> None:
    """EX.9: `estimate_usd` is the two sides' `cost.total_usd` added in decimal."""
    lab.prove(dry=[{"total_usd": "0.10"}, {"total_usd": "0.20"}])
    plan = lab.plan()
    assert isinstance(plan["estimate_usd"], str) and text.MONEY.match(plan["estimate_usd"]), plan["estimate_usd"]
    assert Decimal(plan["estimate_usd"]) == Decimal("0.30")


def test_ex_9_the_estimate_is_not_one_side_alone(lab: ExLab) -> None:
    """EX.9 (a planted mistake): both sides are costed, each from its own document's `cost`
    object, and never from the plan's cost string."""
    lab.prove(dry=[{"total_usd": "1.07"}, {"total_usd": "0.31"}])
    plan = lab.plan()
    assert Decimal(plan["estimate_usd"]) == Decimal("1.38")
    assert "987.65" not in json.dumps({k: v for k, v in plan.items() if k not in ("sides", "sweep")})


@pytest.mark.parametrize("dry", [[{"total_usd": None}, {"total_usd": "0.20"}], [{"total_usd": "0.10"}, {"total_usd": None}],
                                 [{"total_usd": None}, {"total_usd": None}]], ids=["a", "b", "both"])
def test_ex_9_with_either_side_unpriced_the_estimate_is_null(lab: ExLab, dry: list) -> None:
    """EX.9: `null` when either is `null`: unknown, never 0 and never the other side's."""
    lab.prove(dry=dry)
    plan = lab.plan()
    assert plan["estimate_usd"] is None
    assert plan["ready"] is True, "an unpriced plan is still a plan"


def test_ex_9_a_model_sides_estimate_is_that_models(lab: ExLab) -> None:
    """EX.9: a model side's estimate is that model's. Each side's sweep declares the cost the lab
    measured on that side's own model, so Prove needs nothing new for it, and the stand-in prices
    a side from the file it is given: the lab writes each side's measured cost and the stand-in
    reads it."""
    plan = lab.plan(arms={"b": dict(MODEL_ARM)})
    a, b = (plan["sides"][s]["cost"]["agent_usd_per_rollout"] for s in "ab")
    assert a is not None and b is not None
    assert Decimal(str(b)) != Decimal(str(a)), "waits on priced plans: side b is priced at the setup model's rate"


# ---------------------------------------------------------------- EX.10

LONG = "would the smaller model be worse on refunds? " * 12
TRICKY = 'Would "gpt-4.1-mini" be worse on réfunds by 55 points or more, at --detect 55 or 0.55, under a $9.99 cap\tand 77 replicates?'


def test_ex_10_a_question_over_500_characters_is_refused(lab: ExLab) -> None:
    """EX.10: `question` over 500 characters answers 400 `bad_request`, and makes no plan."""
    plans = lab.plans()
    assert len(LONG) > 501
    lab.make(question=LONG[:501]).must_be_error(400, "bad_request")
    assert lab.plans() == plans
    kept = lab.plan(question=LONG[:500])
    assert kept["experiment"]["question"] == LONG[:500]


def test_ex_10_a_question_is_kept_byte_for_byte(lab: ExLab) -> None:
    """EX.10: within 500 characters it is kept byte for byte."""
    plan = lab.plan(question=TRICKY)
    assert plan["experiment"]["question"] == TRICKY
    assert lab.api.get(f"/plans/{q(plan['name'])}").must_be(200).json["experiment"]["question"] == TRICKY


def test_ex_10_no_number_in_the_question_changes_any_other_field(lab: ExLab) -> None:
    """EX.10 (a planted mistake): no number in the question changes any other field: the size of
    change, the replicates, the cap, the estimate and Prove's own commands are what they are with
    no question at all."""
    def facts(plan: dict) -> dict:
        e = plan["experiment"]
        return {"arms": e["arms"], "scenarios": e["scenarios"], "max_mde": e["max_mde"], "replicates": e["replicates"],
                "estimate_usd": plan["estimate_usd"], "cap_usd": plan["cap_usd"], "episodes": plan["episodes"],
                "ready": plan["ready"], "not_ready": plan["not_ready"],
                "cost": [plan["sides"][s]["cost"] for s in "ab"], "plan": [plan["sides"][s]["plan"] for s in "ab"]}

    plain = lab.plan(question=...)
    plain_dry = [d["argv"] for d in lab.dry()]
    asked = lab.plan(question=TRICKY)
    asked_dry = [d["argv"] for d in lab.dry()][len(plain_dry):]
    assert facts(asked) == facts(plain)
    assert asked_dry == plain_dry, "the question changed what Prove was asked"
    for argv in asked_dry:
        assert value_of(argv, "--max-mde") == ["0.10"], argv
        assert not {"55", "0.55", "77", "9.99"} & set(argv), argv


def test_ex_10_a_question_does_not_stand_in_for_the_size_of_change(lab: ExLab) -> None:
    """EX.10 and EX.2 (a planted mistake): a question that names a size, with no `max_mde`, is
    still refused for the missing size: the size is never read out of the question."""
    plans = lab.plans()
    names_the_field(lab.make(max_mde=..., question="would it be worse by 10 points or more, say 0.10?"), "max_mde")
    assert lab.plans() == plans
    for command in lab.ran("poisson-prove"):
        assert "--max-mde" not in command, command


# ---------------------------------------------------------------- the file's cap, lowered

def lower_the_files_cap(lab: ExLab, usd: str) -> None:
    """Set the served setup file's `[cap] usd`, accepted as the file before it was: its digest is
    the registration's, so a plan made on it is not held back as unaccepted. A folder that is a
    git checkout has the change committed."""
    import hashlib

    import lab_hosts

    setup = lab.folder / "poisson.toml"
    held = setup.read_text(encoding="utf-8")
    found = re.search(r"(?m)^(\[cap\]\n(?:[^\[\n].*\n)*?)usd = [^\n]*$", held)
    assert found, "the served setup has no [cap] usd"
    setup.write_text(held[:found.start()] + found.group(1) + f"usd = {usd}" + held[found.end():], encoding="utf-8")
    if (lab.folder / ".git").exists():
        lab.git("add", "--", "poisson.toml")
        lab.git("commit", "-q", "-m", "lower the cap")
    registration = lab.folder / ".poisson" / "lab" / "registration.json"
    record = json.loads(registration.read_text(encoding="utf-8"))
    record["setup_sha256"] = hashlib.sha256(setup.read_bytes()).hexdigest()
    registration.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    lab_hosts.accept(lab.home, lab.folder)      # where the lab reads acceptance: its home


def test_an_experiment_plan_revised_after_the_files_cap_is_lowered_takes_the_lowered_cap(lab: ExLab) -> None:
    """An experiment plan whose cap came from the setup file, revised after the file's `[cap] usd`
    was lowered, carries the lowered cap: a revise never keeps a cap the file no longer says. A
    cap the request sent is kept."""
    plan = lab.plan(cap_usd=...)
    from_file = plan["cap_usd"]
    assert from_file is not None, "the fixture's setup names no cap"
    lowered = Decimal(from_file) / 2
    sent = lab.plan(cap_usd="7.00")
    lower_the_files_cap(lab, f"{lowered:.2f}")
    revised = lab.api.post(f"/plans/{q(plan['name'])}/revise", {}).must_be(201).json
    assert revised["cap_usd"] is not None and Decimal(revised["cap_usd"]) == lowered, (from_file, revised["cap_usd"])
    kept = lab.api.post(f"/plans/{q(sent['name'])}/revise", {}).must_be(201).json
    assert Decimal(kept["cap_usd"]) == Decimal("7.00"), kept["cap_usd"]
