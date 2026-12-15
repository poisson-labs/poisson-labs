"""PP.7 to PP.14: which lines measure a plan's side.

Each test measures a two-scenario system with a real smoke, then changes one thing about a line
or about the row Prove holds for it, and makes the plan again. A scenario with no line left that
measures it makes the plan not ready, `not_measured`, naming that scenario.
"""

from __future__ import annotations

import shutil
from datetime import timedelta
from typing import Any

import pytest

import f11_system as system
import pp_support as pp


def measured(world: Any) -> dict:
    job = pp.smoke(world, pp.A, pp.B)
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 2, plan["not_ready"]
    return job


def change_a(world: Any, job: Any, change: Any) -> None:
    def on(line: dict) -> Any:
        return change(line) if line["scenario"] == pp.A else None

    pp.edit(world, job["name"], on)


# ---------------------------------------------------------------- PP.7

@pytest.mark.parametrize("key", pp.LINE_KEYS)
def test_pp_7_a_line_lacking_a_new_key_measures_nothing(pair: Any, key: str) -> None:
    """PP.7: a line written before these keys, or lacking any one of them, measures nothing."""
    job = measured(pair)
    change_a(pair, job, lambda line: line.pop(key) and None)
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])


def test_pp_7_a_line_with_only_the_old_keys_measures_nothing(pair: Any) -> None:
    """PP.7: lines as they were written before (`side`, `scenario`, `config_hash`, `seed`,
    `calls` and no more) measure nothing, whatever they cost."""
    job = measured(pair)
    pp.edit(pair, job["name"], lambda line: {k: line[k] for k in pp.OLD_KEYS})
    plan = pair.planned(kind="baseline")
    pp.is_not_measured(plan, [pp.A, pp.B])
    assert plan["measure"]["conversations"] == 0 and plan["measure"]["costliest"] is None


# ---------------------------------------------------------------- PP.8

@pytest.mark.parametrize("key, value", [("agent_model", system.CUSTOMER_MODEL), ("user_model", system.CUSTOMER_MODEL),
                                        ("judge_model", [system.CUSTOMER_MODEL])])
def test_pp_8_a_line_on_another_model_measures_nothing(pair: Any, key: str, value: Any) -> None:
    """PP.8: a line whose agent's, customer's or judges' model is not the side's measures
    nothing."""
    job = measured(pair)
    change_a(pair, job, lambda line: line.update({key: value}))
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])


def test_pp_8_lines_on_the_setups_model_do_not_measure_a_model_arm(pair: Any) -> None:
    """PP.8: a plan whose side runs the agent on another model (a `model` arm) is not measured
    by lines of the setup's model, and lines of the arm's model do not measure the setup's."""
    measured(pair)
    pair.baseline()
    arm = {"kind": "model", "model": system.CUSTOMER_MODEL}
    plan = pair.planned(kind="compare", arm=arm)
    pp.is_not_measured(plan, [pp.A, pp.B])
    pp.smoke(pair, pp.A, pp.B, arm=arm)
    again = pair.planned(kind="compare", arm=arm)
    assert again["ready"] is True, again["not_ready"]
    assert again["measure"]["conversations"] == 2 and again["measure"]["costliest"]["scenario"] == pp.B
    row = next(r for r in __import__("f11_support").lab("poisson_labs.model").prices() if r["model"] == system.CUSTOMER_MODEL)
    assert pp.per_rollout(again) == pp.call_usd({"model": system.CUSTOMER_MODEL, "usage": pp.usage(1000, 200)}, [row]) * 3
    assert pair.planned(kind="baseline")["measure"]["conversations"] == 6, "the arm's lines were counted for the setup's model"


def test_pp_8_a_setup_whose_model_changed_is_not_measured_by_the_old_models_lines(pair: Any) -> None:
    """PP.8: with `[model] requested` changed, the earlier lines measure nothing."""
    measured(pair)
    pair.relay(model=system.CUSTOMER_MODEL)
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A, pp.B])


# ---------------------------------------------------------------- PP.9

def test_pp_9_a_line_of_another_scenario_digest_measures_nothing(pair: Any) -> None:
    """PP.9: a line whose `scenario_sha256` is not the plan's digest of that scenario measures
    nothing: not another 64 hex, and not the other scenario's digest."""
    job = measured(pair)
    other = pp.the_line(pair, job["name"], pp.B)["scenario_sha256"]
    change_a(pair, job, lambda line: line.update(scenario_sha256="0" * 64))
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])
    change_a(pair, job, lambda line: line.update(scenario_sha256=other))
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])


# ---------------------------------------------------------------- PP.10

def plan_at_age(world: Any, job: dict, age: timedelta) -> dict:
    """A baseline plan made exactly `age` after the first scenario's line closed. The server's
    clock moves, so the line's `at` is set from the last plan's time until a plan lands on the
    wanted second."""
    last = pp.parse(world.planned(kind="smoke")["created_at"])
    for _ in range(40):
        at = pp.stamp(last + timedelta(seconds=1) - age)
        change_a(world, job, lambda line: line.update(at=at))
        plan = world.planned(kind="baseline")
        last = pp.parse(plan["created_at"])
        if last - pp.parse(at) == age:
            return plan
    raise AssertionError("no plan was made on the wanted second")


def test_pp_10_a_line_thirty_days_old_measures_and_a_second_older_does_not(pair: Any) -> None:
    """PP.10: a line that closed exactly 30 days (30 times 24 hours) before the plan was made
    measures. One that closed 30 days and one second before it measures nothing."""
    job = measured(pair)
    plan = plan_at_age(pair, job, timedelta(days=30))
    assert plan["ready"] is True and plan["measure"]["unmeasured"] == [], plan["not_ready"]
    assert plan["measure"]["oldest_at"] == pp.the_line(pair, job["name"], pp.A)["at"]
    pp.is_not_measured(plan_at_age(pair, job, timedelta(days=30, seconds=1)), [pp.A])


def test_pp_10_a_newer_line_of_the_same_scenario_measures(pair: Any) -> None:
    """PP.10: with one line of a scenario too old and a newer one beside it, the scenario is
    measured by the newer one alone."""
    job = measured(pair)
    made = pp.parse(pair.planned(kind="smoke")["created_at"])
    change_a(pair, job, lambda line: [{**line, "at": pp.stamp(made - timedelta(days=45))}, {**line, "at": pp.stamp(made - timedelta(days=3))}])
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["measure"]["scenarios"][0] == {"scenario": pp.A, "conversations": 1, "costliest_usd": plan["measure"]["scenarios"][0]["costliest_usd"]}
    assert plan["measure"]["conversations"] == 2


# ---------------------------------------------------------------- PP.11

@pytest.mark.parametrize("outcome", (None, "app_error"))
def test_pp_11_a_conversation_with_no_outcome_or_an_app_error_measures(pair: Any, outcome: Any) -> None:
    """PP.11: a line whose Prove row has no outcome (the harness's fault) or `app_error`
    measures: every conversation that spent counts, whatever its outcome."""
    job = measured(pair)
    pp.set_outcome(pair, job["name"], outcome, scenario=pp.A)
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 2, plan["not_ready"]


@pytest.mark.parametrize("outcome", ("resolved", "wrong_refund", "escalated"))
def test_pp_11_a_conversation_with_any_other_outcome_measures(pair: Any, outcome: str) -> None:
    """PP.11: a line whose row's outcome is any other word of the system's outcomes measures:
    a conversation that finished badly still cost what it cost."""
    job = measured(pair)
    pp.set_outcome(pair, job["name"], outcome)
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 2, plan["not_ready"]


@pytest.mark.parametrize("gone", ("the row", "the rows", "the run"))
def test_pp_11_a_line_with_no_row_measures_nothing(pair: Any, gone: str) -> None:
    """PP.11: a line whose row is not in the run, or whose run cannot be read, measures
    nothing, and the plan is still made."""
    job = measured(pair)
    if gone == "the row":
        pp.edit_rows(pair, job["name"], lambda row: row["config"]["scenario"] != pp.A)
        names = [pp.A]
    elif gone == "the rows":
        pp.rows_file(pair, job["name"]).write_text("not json at all\n", encoding="utf-8")
        names = [pp.A, pp.B]
    else:
        shutil.rmtree(pp.rows_file(pair, job["name"]).parent)
        names = [pp.A, pp.B]
    pp.is_not_measured(pair.planned(kind="baseline"), names)


def test_pp_11_a_line_whose_seed_has_no_row_measures_nothing(pair: Any) -> None:
    """PP.11: the row is the one of the same run with the line's `config_hash` and `seed`. A
    line whose seed no row has measures nothing."""
    job = measured(pair)
    change_a(pair, job, lambda line: line.update(seed=line["seed"] + 1))
    pp.is_not_measured(pair.planned(kind="baseline"), [pp.A])


def test_pp_11_a_conversation_the_agent_raised_in_measures(worlds: Any) -> None:
    """PP.11: a conversation in which the agent raised ends `app_error`. Its line, with the
    calls it made first, measures: what it spent counts."""
    boom = {"id": "boom", "input": "ask Hello; raise ValueError"}
    world = worlds(system_options={"scenarios": [*pp.scenarios(pp.A), boom]})
    plan = world.planned(kind="smoke", scenarios=[pp.A, "boom"])
    job = pp.ended(world, plan)
    rows = {row["config"]["scenario"]: row["outcome"] for row in world.stored(world.prove_runs(job["name"])[0])}
    assert rows["boom"] == "app_error", rows
    plan = world.planned(kind="baseline", scenarios=[pp.A, "boom"])
    assert "boom" not in plan["measure"]["unmeasured"], plan["measure"]


# ---------------------------------------------------------------- PP.12

def test_pp_12_a_line_on_another_commit_measures_and_the_basis_names_its_commit(pair: Any) -> None:
    """PP.12: a change of code does not make a measure stale. A plan made on a later commit, or
    for the working tree or a ref, is priced from the earlier commit's lines, and its basis names
    the line's commit, not the plan's."""
    measured(pair)
    pair.baseline()
    old = pair.git("rev-parse", "HEAD")
    app = pair.folder / "agent" / "app.py"
    app.write_text(app.read_text(encoding="utf-8").replace("made-up shop", "made-up store"), encoding="utf-8")
    new = pair.commit("the prompt changed")
    assert new != old
    for body in ({"kind": "baseline"}, {"kind": "compare"}, {"kind": "compare", "arm": {"kind": "ref", "ref": "HEAD"}}):
        plan = pair.planned(**body)
        assert plan["ready"] is True, (body, plan["not_ready"])
        assert plan["measure"]["costliest"]["commit"] == old
        assert pp.BASIS.match(plan["estimate_source"]).group(3) == old[:7] != new[:7]


# ---------------------------------------------------------------- PP.13

def test_pp_13_tapes_with_no_line_measure_nothing(pair: Any) -> None:
    """PP.13: a job folder that holds tapes and a ledger, and no line, measures nothing: only
    lines are read."""
    measured(pair)
    recorded = pp.ended(pair, pair.planned(kind="baseline", record=True))
    assert recorded["status"] == "done" and sum(len(v) for v in pair.tapes(recorded["name"]).values()) == 4
    assert pair.ledger(recorded["name"]), "the recorded job kept no ledger"
    for job in pp.started_jobs(pair):
        pp.lines_file(pair, job).unlink(missing_ok=True)
    plan = pair.planned(kind="baseline")
    pp.is_not_measured(plan, [pp.A, pp.B])
    assert plan["measure"]["conversations"] == 0


# ---------------------------------------------------------------- PP.14

def test_pp_14_lines_of_every_kind_of_job_are_read(pair: Any) -> None:
    """PP.14: a baseline's and a compare's conversations measure as a smoke's do."""
    smoke = measured(pair)
    base = pair.baseline()
    _, compared = pair.compare()
    assert compared["status"] == "done", pair.log(compared["name"])
    assert pair.planned(kind="baseline")["measure"]["conversations"] == 2 + 4 + 4
    pp.lines_file(pair, smoke["name"]).unlink()
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 8, plan["not_ready"]
    pp.lines_file(pair, base["name"]).unlink()
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["conversations"] == 4, plan["not_ready"]
    assert plan["measure"]["costliest"]["job"] == compared["name"]


def test_pp_14_a_stopped_jobs_finished_conversations_measure(pair: Any, monkeypatch: Any) -> None:
    """PP.14: a job stopped at its cap leaves lines for the conversations that ended, and they
    measure. (The agent's model is one with no known maximum output, so its calls leave under a
    cap of three calls' cost.)"""
    pp.no_known_maximum(monkeypatch)
    cap = pp.call_usd({"model": system.MODEL, "usage": pp.usage(1000, 200)}) * 3
    job = pp.ended(pair, pair.planned(kind="smoke", scenarios=[pp.A, pp.B], cap_usd=str(cap)))
    assert job["status"] == "stopped", pair.log(job["name"])
    plan = pair.planned(kind="baseline")
    pp.is_not_measured(plan, [pp.B])
    assert plan["measure"]["scenarios"][0]["conversations"] == 1
    one = pair.planned(kind="baseline", scenarios=[pp.A])
    assert one["ready"] is True and one["measure"]["costliest"]["job"] == job["name"], one["not_ready"]


def test_pp_14_a_failed_jobs_finished_conversations_measure(pair: Any) -> None:
    """PP.14: a job that ended `failed` after its conversations ran left lines and rows, and
    they measure."""
    pair.how(exit={"sweep": 1})
    job = pp.ended(pair, pair.planned(kind="smoke", scenarios=[pp.A, pp.B]))
    assert job["status"] == "failed", (job["status"], pair.log(job["name"]))
    pair.how()
    assert len(pp.lines(pair, job["name"])) == 2
    plan = pair.planned(kind="baseline")
    assert plan["ready"] is True and plan["measure"]["costliest"]["job"] == job["name"], plan["not_ready"]
