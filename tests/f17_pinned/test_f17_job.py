"""PT.13 to PT.15: the pin job, through the server's loader.

The job's one conversation runs through the stand-in Prove (`tests/action_loop/prove_cli.py`,
with this folder's fixture `f17_prove.py`), which runs the stand-in system for real through the
stand-in recorder's gateway. PT.14's tests are marked `wire`: they record through the runs
recorder at its seam, on the runs wire, and are red until the recorder is built.

The one conversation is Prove 0.6.0's trial, `sweep --try SPEC --config @… --seed N --yes
--json`, which stores no run (`world.trials()`; a trial is a call, so "nothing ran" is
`world.calls() == []`); the recorder's session holds the cap and no Prove command carries
`--max-cost`; the estimate's dry run passes `--max-mde 1`; an unknown scenario is 400; a finding
is read through Break's real `chosen` and run under its real `conditioned` in the job's
`rollout.py`, its case and seed `chosen`'s, read from a hunt's folder laid by the tests' own hand,
and no Break command runs; a finding `chosen` says is not pinnable, or that has no seed, is
`not_pinnable`.

PT.13's estimate is priced from the scenario's measure, a finished conversation of it on the
setup's models; with none the plan is `not_measured`.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f17_documents as docs
import f17_gateway as gw
import f17_support as f17
import f17_text as text
from f17_support import SCENARIO, SEED, SELECTING, SELECTING_RUN, sim

pytestmark = [pytest.mark.server]

def option(argv: list[str], name: str) -> str | None:
    """An option's value on a command line, `--name value` or `--name=value`; None when absent."""
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def no_max_cost(world: Any) -> None:
    """PP.32: no Prove command of the plan or the job carries `--max-cost`."""
    for asked in world.sweeps():
        assert not any(a == "--max-cost" or a.startswith("--max-cost=") for a in asked["argv"]), asked["argv"]


def one_trial(ran: dict, folder: Path, seed: int, config: dict) -> None:
    """The job's one conversation is Prove 0.6.0's trial."""
    argv = ran["argv"]
    assert option(argv, "--try") and Path(option(argv, "--try")).name == "prove.toml", argv
    assert option(argv, "--seed") == str(seed) and "--yes" in argv and "--json" in argv, argv
    held = option(argv, "--config")
    assert held and held.startswith("@") and Path(held[1:]).name == "condition.json", argv
    assert ran["config"] == config and ran["seed"] == seed, (ran["config"], ran["seed"])
    assert not any(o in argv for o in ("--replicates", "--max-mde", "--salt", "--pair-with", "--dry-run", "--max-cost")), argv
    assert ran["target"] == "rollout:rollout" and Path(ran["spec"]).parent.name == "spec", (ran["target"], ran["spec"])


def jobs_of(world: Any, kind: str = "pin") -> list[dict]:
    return [j for j in world.api.items("/jobs") if j["kind"] == kind]


# ---------------------------------------------------------------- PT.13

@pytest.mark.parametrize("pin_of", [{"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED},
                                    {"run": SELECTING_RUN, "scenario": SCENARIO, "seed": SEED}], ids=["a-comparison", "a-run"])
def test_pt_13_a_pin_plan_is_made_and_starts_nothing(world: Any, pin_of: dict) -> None:
    """PT.13: O20 with `kind: "pin"` makes a plan and starts nothing."""
    reply = world.plan(pin_of)
    plan = reply.must_be(201).json
    assert plan["kind"] == "pin" and plan["ready"] is True and plan["not_ready"] is None, plan["not_ready"]
    assert plan["job"] is None and plan["cap_usd"] == "1.00" and plan["made_by"] == "cli"
    assert plan["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert plan["episodes"] == 1, "a pin job is one conversation"
    assert jobs_of(world) == [] and world.calls() == [], "a plan started something"
    assert world.recorder is None or world.recorder.sessions == [], "a plan started a recording"
    assert world.api.get(f"/plans/{plan['name']}").must_be(200).json == plan


@pytest.mark.parametrize("scenario", [SCENARIO, "sc-costly"])
def test_pt_13_the_estimate_is_the_measured_price_of_one_conversation_of_that_scenario(world: Any, scenario: str) -> None:
    """PT.13: its estimate is the price of one conversation of that scenario. The price is the
    scenario's measure, what a finished conversation of it on the setup's models cost, and no
    figure of Prove's own: the plan's one side carries its `measure` block, the dry run's spec
    declares that figure as `[cost] usd_per_rollout`, and the estimate is the dry run's
    `cost.total_usd` for the one conversation."""
    one = f17.measured_usd(world, scenario)
    assert one is not None and one > 0, "the world holds no finished conversation of the scenario"
    plan = world.planned({"run": SELECTING_RUN, "scenario": scenario, "seed": SEED})
    assert plan["ready"] is True, plan["not_ready"]
    assert list(plan["measure"]) == ["new"], plan["measure"]
    block = plan["measure"]["new"]
    assert Decimal(block["usd_per_rollout"]) == one and block["unmeasured"] == [], block
    assert [held["scenario"] for held in block["scenarios"]] == [scenario], block["scenarios"]
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) == one, plan["estimate_usd"]
    assert plan["estimate_source"] == "spec", plan["estimate_source"]
    asked = world.sweeps(dry_run=True)
    assert asked and asked[-1]["scenarios"] == [scenario] and asked[-1]["replicates"] == 1, asked
    assert asked[-1]["declared_usd"] is not None and Decimal(asked[-1]["declared_usd"]) == one, asked[-1]
    # The dry run of one conversation passes `--max-mde 1`, so Prove's power gate does not
    # refuse it.
    mde = option(asked[-1]["argv"], "--max-mde")
    assert mde is not None and Decimal(mde) == 1, asked[-1]["argv"]
    no_max_cost(world)
    assert world.calls() == []


def test_pt_13_with_no_measured_conversation_the_plan_is_not_measured(world: Any) -> None:
    """Unknown is `null`, never `0`. A scenario no finished conversation measures gives a plan
    that is made and is not ready, `not_measured`: its estimate and its source are `null`, `names`
    is the scenario, `next` is the smoke that measures it, the dry run's spec declares no cost,
    and nothing starts."""
    f17.no_conversation_on_record(world)
    plan = world.planned()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["not_ready"]["names"] == [SCENARIO], plan["not_ready"]
    assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": [SCENARIO]}, plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None, (plan["estimate_usd"], plan["estimate_source"])
    block = plan["measure"]["new"]
    assert block["usd_per_rollout"] is None and block["unmeasured"] == [SCENARIO] and block["conversations"] == 0, block
    assert plan["cap_usd"] == "1.00", "the cap is not carried beside the missing estimate"
    asked = world.sweeps(dry_run=True)
    assert asked and asked[-1]["declared_usd"] is None, "an unmeasured side's spec declares a cost"
    no_max_cost(world)
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert jobs_of(world) == [] and world.calls() == []


def test_pt_13_a_pin_plan_with_no_cap_says_no_cap(worlds: Any) -> None:
    """PT.13, PP.31: with no cap sent and none in the setup file, the plan is made and is not
    ready, `no_cap`, its `cap_usd` `null` and its figures carried; nothing starts."""
    import re

    def capless(held: str) -> str:
        found = re.search(r"(?ms)^\[cap\]\n.*?(?=^\[|\Z)", held)
        assert found, "the fixture's setup has no [cap] table"
        return held[:found.start()] + held[found.end():]

    world = worlds(setup=capless)
    one = f17.measured_usd(world, SCENARIO)
    plan = world.planned(cap_usd=None)
    assert plan["ready"] is False and plan["cap_usd"] is None, plan
    assert plan["not_ready"]["reason"] == "no_cap" and plan["not_ready"]["sentence"] == "No cap is set: setup asks you for one."
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}", plan["not_ready"]
    assert one is not None and Decimal(plan["estimate_usd"]) == one, "the figures are not carried beside the missing cap"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert jobs_of(world) == [] and world.calls() == []


def test_pt_13_an_estimate_above_the_cap_is_over_cap(world: Any) -> None:
    """PT.13: a priced plan whose estimate is above its cap is made and
    is not ready, `over_cap`; no Prove command is given the cap."""
    plan = world.planned(cap_usd="0.000001")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "over_cap", plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']} --cap <amount>", plan["not_ready"]
    assert plan["estimate_usd"] is not None and Decimal(plan["estimate_usd"]) > Decimal("0.000001")
    no_max_cost(world)
    world.start(plan["name"]).must_be_error(409, "refused", "over_cap")
    assert jobs_of(world) == [] and world.calls() == []


def test_pt_13_o24_on_it_from_the_mcp_client_is_not_allowed(world: Any) -> None:
    """PT.13: O24 on it from `mcp` answers `not_allowed`, before the body is read; the MCP client
    can make the plan."""
    as_mcp = world.api.with_(client="mcp")
    plan = as_mcp.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED},
                                                     "cap_usd": "1.00"}).must_be(201).json
    assert plan["made_by"] == "mcp" and plan["ready"] is True
    as_mcp.post(f"/plans/{plan['name']}/start", {}).must_be_error(403, "not_allowed")
    as_mcp.post(f"/plans/{plan['name']}/start", body=b"{this is not JSON").must_be_error(403, "not_allowed")
    assert jobs_of(world) == [] and world.calls() == []
    assert world.api.get(f"/plans/{plan['name']}").json["job"] is None


@pytest.mark.parametrize("pin_of", [{}, {"comparison": SELECTING}, {"comparison": SELECTING, "scenario": SCENARIO},
                                    {"run": SELECTING_RUN, "comparison": SELECTING, "scenario": SCENARIO, "seed": SEED},
                                    {"comparison": SELECTING, "scenario": SCENARIO, "seed": "101"}, "cs-agents-compare-8"])
def test_pt_13_a_pin_of_that_cannot_be_read_is_a_bad_request(world: Any, pin_of: Any) -> None:
    """`pin_of` names one source: a run, a comparison or a fix with its scenario and seed, a
    finding, or a pin."""
    reply = world.api.post(f"/systems/{world.s}/plans", {"kind": "pin", "pin_of": pin_of, "cap_usd": "1.00"})
    assert reply.status == 400, reply.raw
    assert world.api.items(f"/systems/{world.s}/plans") == [p for p in world.api.items(f"/systems/{world.s}/plans") if p["kind"] != "pin"]


def test_pt_13_a_scenario_or_a_source_that_is_not_there(world: Any) -> None:
    """A scenario the setup does not hold is 400 `bad_request`, `unknown_scenario`, naming the
    field, and no plan is made."""
    before = world.api.items(f"/systems/{world.s}/plans")
    reply = world.plan({"comparison": SELECTING, "scenario": "no-such-scenario", "seed": SEED})
    reply.must_be_error(400, "bad_request", "unknown_scenario")
    assert "pin_of.scenario" in reply.json["sentence"], reply.json["sentence"]
    assert world.api.items(f"/systems/{world.s}/plans") == before, "a plan was made"
    world.plan({"comparison": "cs-agents-compare-999", "scenario": SCENARIO, "seed": SEED}).must_be_error(404, "not_found")
    assert world.calls() == []


def test_pt_13_a_system_that_cannot_be_recorded_is_not_ready(worlds: Any) -> None:
    """The job records, so a system that cannot be recorded gives `cannot_record`."""
    world = worlds(recorder=gw.Recorder(can=False, reason="cannot_record"))
    plan = world.planned()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.calls() == []


# ---------------------------------------------------------------- PT.14

@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_the_job_records_exactly_one_conversation_on_the_working_tree(world: Any) -> None:
    """PT.14: the job records exactly one conversation, that scenario and seed, on the working tree.
    On the recorder's seam: Prove's child is given the session's two variables, the gateway in
    record mode, and the job names the working tree's setup for the gateway."""
    before = f17.snapshot(world.folder, leave_out=(".poisson",))
    plan, job = world.recorded()
    assert job["status"] == "done" and job["kind"] == "pin", world.log(job["name"])
    assert world.runs_made() == [], "the job stored a Prove run: a trial stores none"
    [ran] = world.trials()
    one_trial(ran, world.job_folder(job["name"]), SEED, {"scenario": SCENARIO})
    assert ran["end"] == "tried" and ran["outcome"] == "resolved", ran
    assert Path(option(ran["argv"], "--try")).resolve().is_relative_to(world.job_folder(job["name"]).resolve()), ran["argv"]
    sweep = json.loads((world.job_folder(job["name"]) / "sweep.json").read_text(encoding="utf-8"))
    assert sweep == json.loads(ran["printed"]), "the job did not keep Prove's standard output as sweep.json"
    assert sweep["verdict"] == "ok" and sweep["try"]["seed"] == SEED, sweep
    [built] = [r for r in world.rollouts() if r["what"] == "rollout" and r["pid"] != __import__("os").getpid()]
    assert Path(built["setup"]).resolve() == (world.folder / "poisson.toml").resolve(), "the rollout is not the working tree's setup's"
    assert Path(built["repo"]).resolve() == world.folder.resolve(), "the rollout does not read the working tree's code"
    assert Path(ran["cwd"]).resolve() == world.folder.resolve(), "the conversation did not run in the developer's folder"
    assert ran["code"] == f17.sha256(world.folder / "agent/sim.py"), "it is not the working tree's code that ran"
    no_max_cost(world)
    assert ran["recording"], "Prove's child was not given the recorder's variables"
    assert ran["wire"]["mode"] == "record" and ran["wire"]["gateway"], "Prove's child was not given F11's gateway in record mode"
    assert Path(ran["wire"]["setup"]).resolve() == (world.folder / "poisson.toml").resolve(), "the setup named is not the working tree's"
    tapes = world.tapes(job["name"])
    assert list(tapes) == ["new"] and len(tapes["new"]) == 1, tapes
    header, exchanges = gw.read_tape(tapes["new"][0])
    assert (header["scenario"], header["seed"], header["outcome"]) == (SCENARIO, SEED, "resolved") and len(exchanges) == 6
    assert tapes["new"][0].name == f"{header['config_hash']}-{SEED}.jsonl.gz"
    [session] = world.recorder.sessions
    assert session["scenarios"] == [SCENARIO] and Path(session["tapes"]) == world.job_folder(job["name"]) / "tapes" / "new"
    # The gateway holds the cap, the plan's, in the recorder's session.
    assert session["cap_usd"] is not None and Decimal(session["cap_usd"]) == Decimal("1.00") and session["script"] is None
    assert world.recorder.closed == [session["tapes"]], "the recording was not closed"
    assert Path(world.recorder.asked[0]).resolve() == world.folder.resolve()
    assert set(session["environ"]) == {"POISSON_LABS_GATEWAY", "POISSON_LABS_MODE"} and session["environ"]["POISSON_LABS_MODE"] == "record"
    assert session["environ"]["POISSON_LABS_GATEWAY"] == ran["wire"]["gateway"], "Prove's child was given another gateway"
    assert Path(session["setup"]).resolve() == (world.folder / "poisson.toml").resolve()
    assert f17.moved(before, f17.snapshot(world.folder, leave_out=(".poisson",))) == [], "the job changed the developer's folder"
    assert [p for p in world.folder.rglob("*.jsonl.gz")] == [], "a tape is under the developer's folder"


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_nothing_records_until_a_person_starts_the_plan(world: Any) -> None:
    """On the recorder's seam: no recording session is opened until a person starts the plan."""
    world.on_wire()
    plan = world.planned()
    assert world.calls() == [] and world.tapes(plan["name"]) == {} and world.recorder.sessions == []
    started = world.start(plan["name"]).must_be(202).json
    assert started["kind"] == "pin" and started["started"]["plan"] == plan["name"]
    world.wait(started["name"])
    assert len(world.trials()) == 1 and world.runs_made() == [] and len(world.recorder.sessions) == 1


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_pin_recorded_again_is_the_same_scenario_and_seed(world: Any) -> None:
    """`pin_of: {"pin": NAME}` records the pin's own conversation again, after a tape miss."""
    record = world.pinned({"run": SELECTING_RUN, "scenario": "order-status", "seed": 102})
    plan, job = world.recorded({"pin": record["name"]})
    assert job["status"] == "done", world.log(job["name"])
    ran = world.trials()[-1]
    one_trial(ran, world.job_folder(job["name"]), 102, {"scenario": "order-status"})
    again = world.make(job["name"]).must_be(201).json
    assert (again["pin"]["scenario"], again["pin"]["seed"]) == ("order-status", 102) and again["name"] != record["name"]


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_conversation_that_did_not_end_leaves_no_tape_and_no_pin(worlds: Any) -> None:
    """Through the job: a conversation that ended with an error has no tape (on the runs wire the
    gateway writes one at its close and the job's sealing removes it)."""
    world = worlds(code=sim("v2").replace('"/v1/chat/completions"', '"/v1/chat/completions" + undefined_name'))
    plan, job = world.recorded()
    # The call was made and did not end; Prove prints `failed`, exit 1.
    [ran] = world.trials()
    assert ran["end"] == "failed" and ran["exit"] == 1 and ran["ended"] == "raised", ran
    assert json.loads((world.job_folder(job["name"]) / "sweep.json").read_text(encoding="utf-8"))["verdict"] == "failed"
    assert job["status"] == "failed", job
    assert "raised" in world.log(job["name"])[-1], world.log(job["name"])
    assert world.tapes(job["name"]) == {}
    reply = world.make(job["name"])
    assert reply.status == 409 and reply.json["reason"] in ("no_recording", "not_resolved_here"), reply.raw


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_for_a_finding_the_job_records_under_its_condition(world: Any) -> None:
    """PT.14: for a finding, the one conversation is recorded under its condition, and the pin
    keeps the finding's file as its "before" and the condition as its `fault`. The case and the
    seed are `chosen`'s, read from the hunt's store; the job's `rollout.py` is two statements, the
    setup's rollout under Break's `conditioned`; the condition is read from the printed row's
    `meta["poisson_break_reapplied"]`; no Break command runs."""
    world.on_wire()
    finding = world.lay_hunt()
    plan = world.planned({"finding": str(finding)})
    assert plan["ready"] is True, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", world.log(job["name"])
    assert world.commands("poisson-break") == [], "a Break command ran"
    [ran] = world.trials()
    one_trial(ran, world.job_folder(job["name"]), docs.HUNT_SEED, {"scenario": docs.CASE})
    assert ran["reapplied"] is not None, "the conversation did not run under Break's conditioned"
    assert ran["reapplied"]["schema"] == "poisson_break.reapplied/1" and ran["reapplied"]["condition"] == docs.CONDITION
    assert ran["reapplied"]["seed"] == docs.HUNT_SEED and ran["reapplied"]["landed"] is True, ran["reapplied"]
    assert ran["recording"] and ran["wire"]["mode"] == "record", "the finding's case was not recorded on F11's gateway"
    assert Path(ran["cwd"]).resolve() == world.folder.resolve()
    rollout = (world.job_folder(job["name"]) / "spec" / "rollout.py").read_text(encoding="utf-8")
    assert "conditioned(" in rollout and "build_rollout(" in rollout and docs.CONDITION in rollout, rollout
    assert "break.toml" in rollout and ".prepare" in rollout, rollout
    [tape] = world.tapes(job["name"])["new"]
    assert [e["namespace"] for e in gw.read_tape(tape)[1]].count("tool") == 1, "the condition stopped no tool call"
    record = world.make(job["name"]).must_be(201).json
    pin = record["pin"]
    assert pin["fault"] == docs.CONDITION and pin["scenario"] == docs.CASE and pin["seed"] == docs.HUNT_SEED
    assert pin["expected_outcome"] == "resolved"
    folder = world.pin_folder(record["name"]) / "tests/poisson/pinned" / record["name"]
    assert pin["before"]["kind"] == "finding" and pin["before"]["file"] == "finding.toml"
    assert (folder / "finding.toml").read_bytes() == finding.read_bytes(), "the finding's file is not kept as it was"
    assert finding.read_bytes() == docs.finding_toml(judged_by="break").encode("utf-8"), "the finding's own file was changed"


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_findings_case_that_is_no_scenario_of_the_setup_is_a_bad_request(world: Any) -> None:
    """A chosen case that is no scenario of the setup is 400
    `bad_request`, `unknown_scenario`, naming `pin_of.finding`; no plan is made, nothing runs."""
    finding = world.lay_hunt(runs=[("no-such-case", 77, "failed")], case="no-such-case")
    before = world.api.items(f"/systems/{world.s}/plans")
    reply = world.plan({"finding": str(finding)})
    reply.must_be_error(400, "bad_request", "unknown_scenario")
    assert "pin_of.finding" in reply.json["sentence"], reply.json["sentence"]
    assert world.api.items(f"/systems/{world.s}/plans") == before and world.calls() == []


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_condition_that_did_not_land_leaves_no_tape_and_no_pin(world: Any) -> None:
    """With Break's record saying `landed` false the condition did not apply,
    so the side is sealed with no row, nothing is pinned, and the job's log names Break's
    `limits`. `check_policy` is asked only when a refund is wanted, never in this scenario."""
    world.on_wire()
    finding = world.lay_hunt(condition="tool:check_policy#1=timeout")
    plan = world.planned({"finding": str(finding)})
    assert plan["ready"] is True, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    [ran] = world.trials()
    assert ran["reapplied"] is not None and ran["reapplied"]["landed"] is False, ran["reapplied"]
    assert world.tapes(job["name"]) == {}, "a conversation the condition did not reach left a tape"
    assert any("limits" in line or "did not apply" in line or "landed" in line for line in world.log(job["name"])), \
        world.log(job["name"])
    reply = world.make(job["name"])
    assert reply.status == 409, reply.raw
    assert world.pins() == []


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_findings_seed_is_never_the_labs_own(world: Any, tmp_path: Path) -> None:
    """The case and the seed are always `chosen`'s. A copy
    of the finding's file outside its hunt's folder carries no seed: the plan is not ready, and
    no seed of the lab's own is taken."""
    finding = world.lay_hunt()
    copy = world.folder / "elsewhere" / "3.toml"
    copy.parent.mkdir()
    copy.write_bytes(finding.read_bytes())
    plan = world.planned({"finding": str(copy)})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_pinnable", plan["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.calls() == [] and world.tapes(plan["name"]) == {}


@pytest.mark.recorder
@pytest.mark.wire
@pytest.mark.parametrize("refusal", [{"exit": 1, "line": "cannot read sweep file spec/prove.toml"},
                                     {"exit": 2, "line": "unrecognized arguments: --replicates 1"}], ids=["exit-1", "exit-2"])
def test_pt_14_a_refusal_before_the_call_ends_the_job_failed_with_proves_line(worlds: Any, refusal: dict) -> None:
    """Exit 1 with nothing on standard output, or exit 2, is a setup Prove
    refused before any call: the job ends `failed` with Prove's error line, and nothing is
    pinned."""
    world = worlds(control={"try_refused": refusal})
    plan, job = world.recorded()
    [ran] = world.trials()
    assert ran["exit"] == refusal["exit"] and not ran["printed"], ran
    assert job["status"] == "failed", job
    assert any(refusal["line"] in line for line in world.log(job["name"])), world.log(job["name"])
    assert world.tapes(job["name"]) == {}
    assert world.make(job["name"]).status == 409


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_the_job_passes_the_recorder_on_cap_and_on_fault(world: Any) -> None:
    """The job passes the recorder `on_cap` and `on_fault`,
    so the gateway's tally reaching the cap stops it, and a call the price table cannot price
    fails it, as every job that calls a model."""
    plan, job = world.recorded()
    [session] = world.recorder.sessions
    assert {"on_cap", "on_fault"} <= set(session["passed"]), session["passed"]


@pytest.mark.recorder
@pytest.mark.wire
def test_pt_14_a_pin_job_looks_at_its_conversation_by_the_capture_rule(world: Any) -> None:
    """A pin job whose setup names a `[capture] instrument` looks at its
    conversation by the one rule every paid job has: Prove's child is given
    `POISSON_LABS_FIRST_CONVERSATION`, `<job>/first_conversation.json`."""
    plan, job = world.recorded()
    [ran] = world.trials()
    assert ran["first_conversation"] is not None, "the pin job named no first conversation for the capture look"
    assert Path(ran["first_conversation"]) == world.job_folder(job["name"]) / "first_conversation.json"


# ---------------------------------------------------------------- PT.15

def test_pt_15_a_finding_the_users_check_judged_is_not_ready(world: Any, tmp_path: Path) -> None:
    """PT.15: a finding whose `judged_by` names the user's check gives `ready: false`,
    `decided_by_model` (`your check` is all Break's file says)."""
    finding = docs.write_finding(world.folder / "findings" / "1.toml", judged_by="your check")
    plan = world.planned({"finding": str(finding)})
    assert plan["kind"] == "pin" and plan["ready"] is False
    assert plan["not_ready"]["reason"] == "decided_by_model", plan["not_ready"]
    assert plan["not_ready"]["sentence"] and text.banned_in(plan["not_ready"]["sentence"]) == []
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.commands("poisson-break") == [] and world.calls() == []


def test_pt_15_a_finding_break_judged_is_not_refused_as_a_models(world: Any, tmp_path: Path) -> None:
    """PT.15: `judged_by = "break"` is never `decided_by_model`."""
    finding = docs.write_finding(world.folder / "findings" / "2.toml", judged_by="break")
    plan = world.planned({"finding": str(finding)})
    assert plan["not_ready"] is None or plan["not_ready"]["reason"] != "decided_by_model", plan["not_ready"]
    assert world.commands("poisson-break") == [] and world.calls() == [], "a plan ran Break or a conversation"


@pytest.mark.parametrize("problem", ["missing", "not_toml", "other_schema"])
def test_pt_15_a_finding_file_that_cannot_be_read_makes_no_ready_plan(world: Any, tmp_path: Path, problem: str) -> None:
    """The finding's file is `poisson_break.finding/1`, TOML, read and never served whole."""
    file = world.folder / "findings" / "9.toml"
    file.parent.mkdir(parents=True)
    if problem == "not_toml":
        file.write_text("this is { not toml", encoding="utf-8")
    elif problem == "other_schema":
        file.write_text(docs.finding_toml(judged_by="break").replace("poisson_break.finding/1", "poisson_break.finding/9"), encoding="utf-8")
    reply = world.plan({"finding": str(file)})
    assert reply.status in (201, 400, 404), reply.raw
    if reply.status == 201:
        assert reply.json["ready"] is False
    assert world.commands("poisson-break") == [] and world.calls() == []


@pytest.mark.parametrize("condition,why", [("input:customer_text=empty", "not a tool change"),
                                           ("tool:lookup_order#1=no_such_change", "unknown change"),
                                           ("this is no condition", "bad condition")],
                         ids=["not-a-tool-change", "unknown-change", "bad-condition"])
def test_pt_15_a_finding_break_will_not_pin_is_not_pinnable_with_its_reason(world: Any, condition: str, why: str) -> None:
    """A finding `chosen` says is not pinnable gives a plan not
    ready, `not_pinnable`, its `names` `[why_not]`, Break's own words; nothing runs."""
    finding = world.lay_hunt(condition=condition)
    plan = world.planned({"finding": str(finding)})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_pinnable", plan["not_ready"]
    assert plan["not_ready"]["names"] == [why], plan["not_ready"]
    assert plan["not_ready"]["sentence"] and text.banned_in(plan["not_ready"]["sentence"]) == []
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.commands("poisson-break") == [] and world.calls() == []


def test_pt_15_a_finding_with_no_seed_is_not_pinnable_no_seed(world: Any, tmp_path: Path) -> None:
    """A finding with no seed (a copy of the file outside its hunt's folder) gives
    `not_pinnable`, `names` `["no seed"]`; with `pinnable` false as well, Break's reason is said."""
    plan = world.planned({"finding": str(docs.write_finding(world.folder / "loose" / "3.toml", judged_by="break"))})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_pinnable", plan["not_ready"]
    assert plan["not_ready"]["names"] == ["no seed"], plan["not_ready"]
    both = world.planned({"finding": str(docs.write_finding(world.folder / "both" / "3.toml", condition="input:customer_text=empty"))})
    assert both["not_ready"]["reason"] == "not_pinnable" and both["not_ready"]["names"] == ["not a tool change"], both["not_ready"]
    assert world.calls() == []


def test_pt_15_a_finding_the_users_check_judged_is_decided_by_model_before_not_pinnable(world: Any, tmp_path: Path) -> None:
    """`not_pinnable` is checked after `decided_by_model`."""
    file = docs.write_finding(world.folder / "loose" / "3.toml", judged_by="your check", condition="input:customer_text=empty")
    plan = world.planned({"finding": str(file)})
    assert plan["not_ready"]["reason"] == "decided_by_model", plan["not_ready"]
