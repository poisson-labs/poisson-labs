"""PP.20 to PP.27 and PP.33: the plan, the measuring smoke and the job.

A live plan with a side that is not measured is made and is not ready, `not_measured`; what it
names next is a smoke that measures it. A smoke is exempt. A measured plan carries its figure to
Prove in the spec's `[cost]`, no command carries `--max-cost`, and a plan whose estimate is above
its cap is not ready when it is made.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

import f11_system as system
import pp_support as pp
from f0_support import q

C1 = pp.call_usd({"model": system.MODEL, "usage": pp.usage(1000, 200)})      # one call of the stand-in provider's


def max_cost(world: Any) -> list[list[str]]:
    return [command for command in world.commands() if any("--max-cost" in word for word in command)]


def cost_text(world: Any, job: str) -> str | None:
    """The `[cost]` table of a job's spec, as written."""
    text = (world.job_folder(job) / "spec" / "prove.toml").read_text(encoding="utf-8")
    found = re.search(r"^\[cost\]\n(?:(?!\[).*\n?)*", text, re.M)
    return found.group(0).strip() if found else None


def without_key(world: Any) -> None:
    """Take the model key away from everywhere the server looks: its environment, the folder's
    `.env` and the stand-in keychain."""
    world._setenv(system.KEY_ENV, None)
    file = world.folder / ".env"
    if file.is_file():
        kept = [line for line in file.read_text(encoding="utf-8").splitlines() if not line.startswith(system.KEY_ENV + "=")]
        file.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
    for held in world.tools.folder.rglob("keychain"):
        if held.is_file():
            held.unlink()


def with_key(world: Any) -> None:
    world._setenv(system.KEY_ENV, world.keys[system.KEY_ENV])


# ---------------------------------------------------------------- PP.20, PP.21, PP.23

def test_pp_20_an_unmeasured_baseline_is_made_and_is_not_ready(pair: Any) -> None:
    """PP.20: a baseline plan with no measure is made (201), not ready, `not_measured`, and
    still carries Prove's dry run, `episodes` and the measure block. Starting it is refused,
    `not_ready`, and no job exists."""
    plan = pair.planned(kind="baseline")
    pp.is_not_measured(plan, [pp.A, pp.B])
    assert plan["not_ready"]["sentence"] == pp.NOT_MEASURED.format(u=2, k=2)
    assert plan["episodes"] == 4 and plan["sweep"]["plan"]["rollouts"] == 4 and plan["sweep"]["cost"]["total_usd"] is None
    assert plan["measure"]["unmeasured"] == [pp.A, pp.B] and plan["cap_usd"] == "5.00"
    assert len(pair.sweeps(dry=True)) == 1
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert not pair.sweeps(dry=False) and pair.provider.count() == 0
    assert not (pair.job_folder(plan["name"]) / "job.json").is_file()
    assert pair.api.get(f"/jobs/{q(plan['name'])}").status == 404


def test_pp_20_an_unmeasured_compare_is_made_and_is_not_ready(pair: Any) -> None:
    """PP.20: a compare plan whose side is not measured (here: a scenario's table changed since
    the baseline ran) is not ready, `not_measured`, with the same carried figures."""
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    for job in pp.started_jobs(pair):
        pp.edit(pair, job, lambda line: line.update(scenario_sha256="f" * 64) if line["scenario"] == pp.B else None)
    plan = pair.planned(kind="compare")
    pp.is_not_measured(plan, [pp.B])
    assert plan["episodes"] == 4 and plan["sweep"]["plan"]["rollouts"] == 4 and plan["measure"]["unmeasured"] == [pp.B]
    before = len(pair.sweeps(dry=False))
    pair.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert len(pair.sweeps(dry=False)) == before


def test_pp_21_next_is_the_smoke_of_the_unmeasured_scenarios_in_the_setups_order(worlds: Any) -> None:
    """PP.21, PP.23: `not_ready.next` is `{kind: "smoke", scenarios}`, the unmeasured scenarios
    in the setup's order whatever order the plan named them in, and no arm. A plan made from it
    is ready; once its job has ended `done`, the first plan made again is ready and priced."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B, pp.C)})
    pp.smoke(world, pp.B)
    plan = world.planned(kind="baseline", scenarios=[pp.C, pp.B, pp.A])
    pp.is_not_measured(plan, [pp.A, pp.C])
    assert plan["not_ready"]["sentence"] == pp.NOT_MEASURED.format(u=2, k=3)
    assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": [pp.A, pp.C]}
    smoke = world.planned(**plan["not_ready"]["next"])
    assert smoke["ready"] is True and smoke["kind"] == "smoke", smoke["not_ready"]
    job = pp.ended(world, smoke)
    assert job["status"] == "done", world.log(job["name"])
    again = world.planned(kind="baseline", scenarios=[pp.C, pp.B, pp.A])
    pp.is_priced(again, C1 * 3, 6)
    assert again["estimate_source"] and again["not_ready"] is None


@pytest.mark.parametrize("arm", ({"kind": "model", "model": system.CUSTOMER_MODEL}, {"kind": "local", "model": "llama3.2:latest"}))
def test_pp_21_next_carries_the_sides_arm_for_a_model_or_local_arm(worlds: Any, arm: dict) -> None:
    """PP.21, PP.23: for a side on a `model` or `local` arm, `next` carries the same arm, so the
    smoke measures the side's own agent model. After that smoke the compare plan is priced."""
    from f11_hosts import LocalServer

    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"}, system_options={"scenarios": pp.scenarios(pp.A, pp.B)})
        pp.smoke(world, pp.A, pp.B)
        world.baseline()
        plan = world.planned(kind="compare", arm=arm)
        pp.is_not_measured(plan, [pp.A, pp.B])
        nxt = plan["not_ready"]["next"]
        assert set(nxt) == {"kind", "scenarios", "arm"} and (nxt["kind"], nxt["scenarios"]) == ("smoke", [pp.A, pp.B]), nxt
        assert (nxt["arm"]["kind"], nxt["arm"]["model"]) == (arm["kind"], arm["model"])
        smoke = world.planned(**nxt)
        assert smoke["ready"] is True, smoke["not_ready"]
        job = pp.ended(world, smoke)
        assert job["status"] == "done", world.log(job["name"])
        assert {line["agent_model"] for line in pp.lines(world, job["name"])} == {arm["model"]}
        again = world.planned(kind="compare", arm=arm)
        assert again["ready"] is True and again["estimate_usd"] is not None, again["not_ready"]
    finally:
        local.close()


def test_pp_21_a_working_tree_or_ref_arm_adds_no_arm_to_next(pair: Any) -> None:
    """PP.21: a `working_tree` or `ref` side runs the setup's model, so its smoke names no arm."""
    pair.plant_run("prove-run-base-0", "2026-11-10T00:00:00Z", [])
    pp.smoke(pair, pp.A, pp.B)
    pair.baseline()
    for job in pp.started_jobs(pair):
        pp.lines_file(pair, job).unlink()
    for body in ({}, {"arm": {"kind": "ref", "ref": "HEAD"}}):
        plan = pair.planned(kind="compare", **body)
        pp.is_not_measured(plan, [pp.A, pp.B])
        assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": [pp.A, pp.B]}


# ---------------------------------------------------------------- PP.22

def test_pp_22_an_unmeasured_smoke_is_ready_unpriced_and_runs_one_conversation_each(pair: Any) -> None:
    """PP.22: a smoke plan with no measure is ready, with no estimate and no source; its job's
    spec has no `[cost]`, its sweep no `--max-cost`, and it runs exactly one conversation of each
    scenario it names, whatever the setup's `[sweep] replicates`."""
    plan = pair.planned(kind="smoke", scenarios=[pp.A, pp.B])
    assert plan["ready"] is True and plan["not_ready"] is None
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None and plan["episodes"] == 2
    assert plan["measure"]["usd_per_rollout"] is None and plan["measure"]["unmeasured"] == [pp.A, pp.B]
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert pp.cost_table(pair, job["name"]) is None and not max_cost(pair)
    rows = pair.stored(pair.prove_runs(job["name"])[0])
    assert sorted(row["config"]["scenario"] for row in rows) == sorted([pp.A, pp.B])
    assert pair.provider.count() == 1 + 3 and len(pp.lines(pair, job["name"])) == 2


def test_pp_22_a_smoke_naming_no_scenario_runs_the_setups_first_once(pair: Any) -> None:
    """PP.22: with no scenario named a smoke runs one conversation of the setup's first."""
    plan = pair.planned(kind="smoke")
    assert plan["ready"] is True and plan["episodes"] == 1 and plan["covers"] == [pp.A], plan
    job = pp.ended(pair, plan)
    assert [row["config"]["scenario"] for row in pair.stored(pair.prove_runs(job["name"])[0])] == [pp.A]
    assert pair.provider.count() == 1


def test_pp_22_a_measured_smoke_is_priced_as_any_plan(pair: Any) -> None:
    """PP.22: a smoke whose scenarios are measured is priced: the costliest measuring line, one
    conversation a scenario."""
    pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="smoke", scenarios=[pp.A, pp.B])
    pp.is_priced(plan, C1 * 3, 2)
    job = pp.ended(pair, plan)
    assert job["status"] == "done" and pp.cost_table(pair, job["name"])["basis"] == plan["estimate_source"]
    assert not max_cost(pair)


def test_pp_22_a_smoke_takes_a_model_or_local_arm_and_no_other(pair: Any) -> None:
    """PP.22: a smoke takes an arm of kind `model` or `local`. Any other arm on a smoke is a
    bad request, `wrong_field`, and no plan is made; so is a scenario the setup does not name,
    `unknown_scenario`."""
    for arm in ({"kind": "ref", "ref": "HEAD"}, {"kind": "working_tree"}, {"kind": "replay"}):
        pair.plan(kind="smoke", arm=arm).must_be_error(400, "bad_request", "wrong_field")
    pair.plan(kind="smoke", scenarios=[pp.A, "no-such-scenario"]).must_be_error(400, "bad_request", "unknown_scenario")
    assert not pair.sweeps()
    plan = pair.planned(kind="smoke", arm={"kind": "model", "model": system.CUSTOMER_MODEL})
    assert plan["ready"] is True and plan["arm"]["model"] == system.CUSTOMER_MODEL


# ---------------------------------------------------------------- PP.23

def test_pp_23_after_the_measuring_smoke_ends_done_the_first_plan_made_again_is_ready_and_priced(pair: Any) -> None:
    """PP.23: a plan that is not measured names its smoke. Once that smoke's job has ended `done`
    with every conversation finished, the same plan made again is ready, and priced at the
    costliest of the smoke's conversations."""
    first = pair.planned(kind="baseline")
    pp.is_not_measured(first, [pp.A, pp.B])
    smoke = pair.planned(**first["not_ready"]["next"])
    assert smoke["ready"] is True, smoke["not_ready"]
    job = pp.ended(pair, smoke)
    assert job["status"] == "done", pair.log(job["name"])
    costs = [pp.line_usd(line) for line in pp.lines(pair, job["name"])]
    assert len(costs) == 2
    again = pair.planned(kind="baseline")
    pp.is_priced(again, max(costs), 4)
    assert again["measure"]["costliest"]["job"] == job["name"] and again["measure"]["conversations"] == 2
    assert again["name"] != first["name"]
    assert pair.api.get(f"/plans/{q(first['name'])}").must_be(200).json["ready"] is False, "the first plan's own record was changed"


def test_pp_23_a_smoke_conversation_with_no_outcome_still_measures_its_scenario(pair: Any) -> None:
    """PP.23: the smoke measures every conversation that spent, whatever its outcome. With one
    of its two left without an outcome, the plan made again is ready and measures both."""
    first = pair.planned(kind="baseline")
    job = pp.ended(pair, pair.planned(**first["not_ready"]["next"]))
    assert job["status"] == "done", pair.log(job["name"])
    pp.set_outcome(pair, job["name"], None, scenario=pp.B)
    again = pair.planned(kind="baseline")
    assert again["ready"] is True, again["not_ready"]
    assert again["measure"]["conversations"] == 2


# ---------------------------------------------------------------- PP.24, PP.33

def test_pp_24_a_measured_plan_carries_its_cost_and_no_max_cost(pair: Any) -> None:
    """PP.24: a measured plan's one dry run and its job's sweep each run a spec that declares
    the `[cost]`; neither carries `--max-cost`, and the dry run is asked once."""
    pp.smoke(pair, pp.A, pp.B)
    asked = len(pair.sweeps(dry=True))
    plan = pair.planned(kind="baseline")
    pp.is_priced(plan, C1 * 3, 4)
    assert len(pair.sweeps(dry=True)) == asked + 1, "the plan's dry run was not asked exactly once"
    assert Decimal(str(plan["sweep"]["cost"]["agent_usd_per_rollout"])) == C1 * 3
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    cost = pp.cost_table(pair, job["name"])
    assert Decimal(str(cost["usd_per_rollout"])) == C1 * 3 and cost["basis"] == plan["estimate_source"]
    assert not max_cost(pair)


@pytest.mark.parametrize("kind", ("baseline", "smoke"))
def test_pp_33_a_plan_over_its_cap_is_made_and_is_not_ready(pair: Any, kind: str) -> None:
    """PP.33, PP.24: a measured plan whose estimate is above its cap is made (201) and is not
    ready, `over_cap`: its sentence is the over-the-cap line, its `next` the flag that raises the
    cap, and it carries the estimate and every figure. Prove's dry run was asked once, with no
    `--max-cost`. Starting it is refused, `over_cap`, and no job starts."""
    pp.smoke(pair, pp.A, pp.B)
    rollouts = 4 if kind == "baseline" else 2
    estimate = C1 * 3 * rollouts
    cap = estimate - Decimal("0.000001")
    asked, ran = len(pair.sweeps(dry=True)), len(pair.sweeps(dry=False))
    plan = pair.planned(kind=kind, scenarios=[pp.A, pp.B], cap_usd=str(cap))
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "over_cap", plan["not_ready"]
    said = pp.OVER_CAP.match(plan["not_ready"]["sentence"])
    assert said and Decimal(said.group(2)) == cap, plan["not_ready"]["sentence"]
    assert "--cap" in str(plan["not_ready"]["next"]), plan["not_ready"]["next"]
    assert Decimal(plan["estimate_usd"]) == estimate and plan["estimate_source"] and Decimal(plan["cap_usd"]) == cap
    assert plan["episodes"] == rollouts and plan["sweep"]["plan"]["rollouts"] == rollouts and plan["measure"]["unmeasured"] == []
    assert len(pair.sweeps(dry=True)) == asked + 1 and not max_cost(pair)
    pair.start(plan["name"]).must_be_error(409, "refused", "over_cap")
    assert len(pair.sweeps(dry=False)) == ran and not (pair.job_folder(plan["name"]) / "job.json").is_file()


def test_pp_33_an_estimate_equal_to_the_cap_is_ready_and_starts(pair: Any, monkeypatch: Any) -> None:
    """PP.33, PP.24: an estimate equal to the cap is not over it. The plan is ready, and its
    job starts and runs. (The agent's model is one with no known maximum output, so its calls
    leave under a cap of exactly what they cost.)"""
    pp.no_known_maximum(monkeypatch)
    pp.smoke(pair, pp.A, pp.B)
    estimate = C1 * 3 * 4
    plan = pair.planned(kind="baseline", cap_usd=str(estimate))
    assert plan["ready"] is True and Decimal(plan["estimate_usd"]) == Decimal(plan["cap_usd"]) == estimate, plan["not_ready"]
    job = pp.ended(pair, plan)
    assert job["status"] == "done", (job, pair.log(job["name"]))
    assert not max_cost(pair)


def test_pp_33_an_unmeasured_smoke_has_nothing_to_be_over(pair: Any) -> None:
    """PP.33: a plan with no estimate is not over its cap, however small the cap. A cap that
    small cannot hold one call, which is another reason (`cap_under_hold`) and never `over_cap`;
    under the smallest cap that holds one call the unmeasured smoke is ready."""
    plan = pair.planned(kind="smoke", scenarios=[pp.A], cap_usd="0.000001")
    assert plan["estimate_usd"] is None and plan["not_ready"]["reason"] == "cap_under_hold", plan["not_ready"]
    plan = pair.planned(kind="smoke", scenarios=[pp.A], cap_usd=plan["not_ready"]["fits_usd"])
    assert plan["ready"] is True and plan["estimate_usd"] is None, plan["not_ready"]


# ---------------------------------------------------------------- PP.25, PP.26

def test_pp_25_the_job_declares_what_the_plan_declared(pair: Any) -> None:
    """PP.25: the job's spec's `[cost]` is the approved plan's, as written, though a costlier
    line was written between the plan and the start: the measure is not worked out again at the
    start."""
    smoke = pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline")
    pp.is_priced(plan, C1 * 3, 4)
    pp.edit(pair, smoke["name"], lambda line: line.update(calls=[{**call, "usage": pp.usage(900000, 90000)} for call in line["calls"]]))
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    cost = pp.cost_table(pair, job["name"])
    assert set(cost) == {"usd_per_rollout", "basis"}, cost
    assert Decimal(str(cost["usd_per_rollout"])) == Decimal(plan["measure"]["usd_per_rollout"]) == C1 * 3
    assert cost["basis"] == plan["estimate_source"]
    written = cost_text(pair, job["name"])
    assert f'basis = "{plan["estimate_source"]}"' in written, written
    assert re.search(r"^usd_per_rollout = 0\.00216$", written, re.M), written


def test_pp_26_revising_a_plan_works_the_measure_out_again(pair: Any) -> None:
    """PP.26: a revised plan is a new plan, measured as it stands then: a costlier line written
    since the first plan is its figure."""
    smoke = pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline")
    pp.is_priced(plan, C1 * 3, 4)
    held = pp.edit(pair, smoke["name"], lambda line: line.update(calls=[{**call, "usage": pp.usage(5000, 700)} for call in line["calls"]]))
    costliest = max(pp.line_usd(line) for line in held)
    revised = pair.api.post(f"/plans/{q(plan['name'])}/revise", {"cap_usd": "9.25"}).must_be(201).json
    assert revised["name"] != plan["name"] and revised["cap_usd"] == "9.25"
    pp.is_priced(revised, costliest, 4)
    for job in pp.started_jobs(pair):
        pp.lines_file(pair, job).unlink(missing_ok=True)
    unmeasured = pair.api.post(f"/plans/{q(revised['name'])}/revise", {"cap_usd": "9.50"}).must_be(201).json
    pp.is_not_measured(unmeasured, [pp.A, pp.B])


# ---------------------------------------------------------------- PP.27

def test_pp_27_cannot_price_comes_before_not_measured_and_the_measure_is_carried(worlds: Any) -> None:
    """PP.27: a model with no row in the price table is `cannot_price` first; the plan still
    carries the measure block."""
    world = worlds(system_options={"scenarios": pp.scenarios(pp.A, pp.B), "model": system.UNPRICED_MODEL})
    plan = world.planned(kind="baseline")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_price", plan["not_ready"]
    assert plan["measure"]["unmeasured"] == [pp.A, pp.B] and plan["measure"]["usd_per_rollout"] is None


def test_pp_27_not_measured_comes_before_a_missing_key_whose_word_is_key_missing(pair: Any) -> None:
    """PP.27: with no measure and no key, the plan says `not_measured`. Measured and with no
    key it says `key_missing`, the API's word, and never `no_key`."""
    without_key(pair)
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A, pp.B])
    with_key(pair)
    pp.smoke(pair, pp.A, pp.B)
    without_key(pair)
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
    assert "no_key" not in str(plan["not_ready"])
    assert Decimal(plan["estimate_usd"]) == C1 * 3 * 4 and plan["measure"]["unmeasured"] == []


def test_pp_27_over_cap_comes_last(pair: Any) -> None:
    """PP.27: a plan with no key and an estimate above its cap says `key_missing`: `over_cap`
    is the last reason looked for."""
    pp.smoke(pair, pp.A, pp.B)
    without_key(pair)
    plan = pair.planned(kind="baseline", cap_usd="0.000001")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
    with_key(pair)
    assert pair.planned(kind="baseline", cap_usd="0.000001")["not_ready"]["reason"] == "over_cap"


def test_pp_27_no_cap_and_a_changed_setup_come_before_not_measured(pair: Any) -> None:
    """PP.27: a plan with no cap says `no_cap`, and one whose setup changed since it was
    accepted says `setup_unaccepted`, before `not_measured`; `no_cap` is the first of the two.
    Each still carries the measure block."""
    file = pair.relay(drop=["cap"])
    body = {"where": "this_machine", "kind": "baseline"}
    plan = pair.api.post(f"/systems/{pair.sys}/plans", body).must_be(201).json
    assert plan["not_ready"]["reason"] == "no_cap" and plan["measure"]["unmeasured"] == [pp.A, pp.B], plan["not_ready"]
    file.write_text(file.read_text(encoding="utf-8") + "\n# a change nobody accepted\n", encoding="utf-8")
    plan = pair.api.post(f"/systems/{pair.sys}/plans", body).must_be(201).json
    assert plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    capped = pair.planned(kind="baseline")
    assert capped["not_ready"]["reason"] == "setup_unaccepted" and capped["measure"]["unmeasured"] == [pp.A, pp.B], capped["not_ready"]
