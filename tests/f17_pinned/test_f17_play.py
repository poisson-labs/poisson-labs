"""PT.51 to PT.58 and PT.62 to PT.64, PT.68: playing a production conversation again, its pin,
and what never leaves, through the server's loader.

The customer is played and production's tool answers are given by the stand-in gateway, behind
the recorder's seam; the conversation runs through the stand-in Prove. Every test that needs a
case is red on a right build until Trace ships its conversation command.

Each side's conversation is a trial, `sweep --try … --seed 0`, which stores no run
(`world.trials()`; a trial is a call, so "nothing ran" is `world.calls() == []`); no Prove
command carries `--max-cost`, and the recorders' sessions hold the caps; the estimate's dry run
passes `--max-mde 1`; a scenario the setup does not hold is 400 `bad_request`,
`unknown_scenario`. PT.52's estimate is priced from the scenario's measure, and an unmeasured
scenario is `not_measured`, never `"0"`.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_gateway as gw
import f17_support as f17
import f17_text as text
from f17_cases import CASE, READ, READS_ON, SCENARIO, T4
from f17_support import sim

pytestmark = [pytest.mark.server]
waits = pytest.mark.waits(T4)
R2 = "the recorder's playing and Prove's one-conversation call, on the real gateway (stood in here)"
#: What Prove 0.6.0 takes in no one-conversation call (exit 2).
NOT_WITH_TRY = ("--replicates", "--max-cost", "--max-mde", "--salt", "--pair-with", "--dry-run")


def option(argv: list[str], name: str) -> str | None:
    """An option's value on a command line, `--name value` or `--name=value`; None when absent."""
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def at_seed_0(trial: dict) -> None:
    """A side's conversation is one trial at `--seed 0`, of the named scenario."""
    argv = trial["argv"]
    assert option(argv, "--try") and option(argv, "--seed") == "0" and trial["seed"] == 0, argv
    assert not any(a == o or a.startswith(o + "=") for a in argv for o in NOT_WITH_TRY), argv
    assert trial["config"] == {"scenario": SCENARIO}, trial["config"]


def turns_played(tape: Path) -> list[dict]:
    return [json.loads(gw.body_of(e, "response")) for e in gw.read_tape(tape)[1] if e["namespace"] == "user"]


def turns_on_wire(tape: Path) -> tuple[Any, list[str]]:
    """On the runs wire: the played customer's first turn is the tape header's `opening`, and
    each later turn a `user` exchange answered in the customer's provider's shape, Anthropic's
    messages."""
    header, exchanges = gw.read_tape(tape)
    said = []
    for e in exchanges:
        if e["namespace"] == "user":
            answer = json.loads(gw.body_of(e, "response"))
            said.append("".join(part.get("text", "") for part in answer["content"]))
    return header.get("opening"), said


def first_side_spent(world: Any) -> Decimal:
    """The first side's spend, as the runs gateway tallied it: its session's `spent_usd`."""
    return Decimal(str(world.recorder.sessions[0]["spent_usd"]))


def masked_turns(world: Any, case: str = CASE) -> list[str]:
    """The case's turns as masked, from what the lab gave the recorder to play."""
    return world.recorder.sessions[-1]["script"]["turns"]


# ---------------------------------------------------------------- PT.51

@waits
def test_pt_51_a_production_pin_plan_is_made_and_starts_nothing(world: Any, tmp_path: Path) -> None:
    """PT.51: O20 with `pin_of.production` makes a plan and starts nothing; O24 on it from `mcp`
    answers `not_allowed`. A trial is counted as a call."""
    case = cases.pick(world, tmp_path)
    jobs = world.api.items("/jobs")
    plan = world.api.with_(client="mcp").post(f"/systems/{world.s}/plans", {
        "kind": "pin", "pin_of": {"production": case["name"], "scenario": SCENARIO, "base": world.old_commit}, "cap_usd": "1.00"}).must_be(201).json
    assert plan["kind"] == "pin" and plan["ready"] is True and plan["job"] is None, plan["not_ready"]
    assert world.api.items("/jobs") == jobs and world.calls() == [] and world.recorder.sessions == []
    assert world.hosts.received() == [], "a plan called a host"
    world.api.with_(client="mcp").post(f"/plans/{plan['name']}/start", body=b"{not JSON").must_be_error(403, "not_allowed")
    assert world.api.items("/jobs") == jobs


@waits
def test_pt_51_the_reasons_a_production_pin_plan_is_not_ready(worlds: Any, tmp_path: Path) -> None:
    """PT.51: with no `scenario` it is not ready, `no_scenario`; with a scenario the setup does
    not hold, `unknown_scenario`; with a trace file changed, `trace_changed`. The unknown
    scenario is 400 `bad_request`, `unknown_scenario`, naming the field, and no plan is made; a
    trial is counted as a call."""
    world = worlds()
    name, paths = cases.read(world, tmp_path)
    case = world.pick(name, cases.number_of(world, name, docs.SESSION_ID)).must_be(201).json["name"]
    plan = world.planned({"production": case})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_scenario"
    assert plan["not_ready"]["sentence"] == text.REASONS["no_scenario"]
    before = world.api.items(f"/systems/{world.s}/plans")
    reply = world.plan({"production": case, "scenario": "no-such-scenario"})
    reply.must_be_error(400, "bad_request", "unknown_scenario")
    assert "pin_of.scenario" in reply.json["sentence"], reply.json["sentence"]
    assert world.api.items(f"/systems/{world.s}/plans") == before, "a plan was made"
    paths[0].write_text(paths[0].read_text(encoding="utf-8") + "{}\n", encoding="utf-8")
    plan = world.planned({"production": case, "scenario": SCENARIO})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "trace_changed"
    assert plan["not_ready"]["sentence"] == text.REASONS["trace_changed"]
    for name in [p["name"] for p in world.api.items(f"/systems/{world.s}/plans") if p["kind"] == "pin"]:
        world.start(name).must_be_error(409, "refused", "not_ready")
    world.plan({"production": "cs-agents-case-99", "scenario": SCENARIO}).must_be_error(404, "not_found")
    assert world.calls() == []


@waits
def test_pt_51_a_system_that_cannot_be_recorded_is_not_ready(worlds: Any, tmp_path: Path) -> None:
    """PT.51: on a system that setup reads as not recordable, `cannot_record`."""
    world = worlds(recorder=gw.Recorder(can=False, reason="cannot_record"))
    case = cases.pick(world, tmp_path)
    plan = world.planned({"production": case["name"], "scenario": SCENARIO})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_record"


# ---------------------------------------------------------------- PT.52

@waits
@pytest.mark.parametrize("base,conversations", [(False, 1), (True, 2)])
def test_pt_52_one_conversation_or_two_with_base_and_the_measured_price_of_them(world: Any, tmp_path: Path, base: bool,
                                                                               conversations: int) -> None:
    """PT.52: the plan holds one conversation on the working tree, or two with `base`. The dry
    run passes `--max-mde 1`. Its estimate is priced from the scenario's measure, each side
    measured on its own by the scenario its job runs, and the played opening changes nothing in
    that: one `measure` block a side, in the order the sides run, each dry run's spec declaring
    its side's figure, the estimate the sides' totals."""
    one = f17.measured_usd(world, SCENARIO)
    assert one is not None and one > 0, "the world holds no finished conversation of the scenario"
    case = cases.pick(world, tmp_path)
    pin_of = {"production": case["name"], "scenario": SCENARIO, **({"base": world.old_commit} if base else {})}
    plan = world.planned(pin_of)
    assert plan["ready"] is True and plan["episodes"] == conversations
    assert list(plan["measure"]) == (["old", "new"] if base else ["new"]), plan["measure"]
    for block in plan["measure"].values():
        assert Decimal(block["usd_per_rollout"]) == one and block["unmeasured"] == [], block
    assert Decimal(plan["estimate_usd"]) == one * conversations, plan["estimate_usd"]
    asked = world.sweeps(dry_run=True)
    assert asked and all(a["scenarios"] == [SCENARIO] and a["replicates"] == 1 for a in asked), asked
    for a in asked:
        mde = option(a["argv"], "--max-mde")
        assert mde is not None and Decimal(mde) == 1, a["argv"]
        assert option(a["argv"], "--max-cost") is None and "--max-cost" not in a["argv"], a["argv"]
        assert a["declared_usd"] is not None and Decimal(a["declared_usd"]) == one, a


@waits
def test_pt_52_an_unmeasured_scenario_is_not_measured_and_never_zero(world: Any, tmp_path: Path) -> None:
    """PT.52: or `null`, never `"0"`. An unmeasured scenario never reads `"0"`: the plan is not
    ready, `not_measured`, its estimate `null`, `names` the scenario and `next` the smoke that
    measures it."""
    case = cases.pick(world, tmp_path)
    f17.no_conversation_on_record(world)
    plan = world.planned({"production": case["name"], "scenario": SCENARIO, "base": world.old_commit})
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "not_measured", plan["not_ready"]
    assert plan["not_ready"]["names"] == [SCENARIO], plan["not_ready"]
    assert plan["not_ready"]["next"] == {"kind": "smoke", "scenarios": [SCENARIO]}, plan["not_ready"]
    assert plan["estimate_usd"] is None and plan["estimate_source"] is None, (plan["estimate_usd"], plan["estimate_source"])
    assert all(block["usd_per_rollout"] is None and block["unmeasured"] == [SCENARIO] for block in plan["measure"].values()), plan["measure"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


@waits
@pytest.mark.parametrize("keep", [False, True], ids=["masked", "kept"])
def test_pt_52_the_plans_lines_are_the_specs(world: Any, tmp_path: Path, keep: bool) -> None:
    """PT.52: its lines are the production pin plan's, the `sends` row in its masked or kept
    form."""
    import importlib

    case = cases.pick(world, tmp_path, keep=keep)
    plan = world.planned({"production": case["name"], "scenario": SCENARIO, "base": world.old_commit})
    answer = importlib.import_module(text.WORDS).plan(plan)
    rows = {row.label: " ".join(row.values) for row in answer.rows}
    assert [label for label in rows if label in text.PLAN_ROWS] == [label for label in text.PLAN_ROWS if label in rows]
    assert set(text.PLAN_ROWS) - {"ran"} <= set(rows), sorted(set(text.PLAN_ROWS) - set(rows))
    said = f17.answer_text(answer)
    # The estimate is the two sides' measured price.
    two = text.usd(f17.measured_usd(world, SCENARIO) * 2)
    assert said.startswith(f"plan a pinned test from production for cs-agents on this machine, 2 conversations, ~{two}, cap $1.00"), said[:200]
    assert rows["plays"] == f"{case['name']}'s 3 customer turns, from your production traces"
    assert rows["on"] == f"your change, and on {world.old_commit[:7]} before it (exported, read only)"
    assert rows["decides"] == text.DECIDES and rows["tools"] == text.TOOLS_ROW and rows["calls"] == text.CALLS_ROW
    assert rows["sends"] == (text.SENDS_KEPT if keep else text.SENDS_MASKED)
    assert rows["records"] == "both conversations, kept on this machine" and rows["where"] == "this machine"
    for line in f17.fixed_lines(answer):
        assert text.banned_in(line) == [], line
    assert docs.NAME not in said and "refund" not in said.replace(SCENARIO, "")


# ---------------------------------------------------------------- PT.53

@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_53_every_user_request_is_answered_from_the_script_and_never_forwarded(world: Any, tmp_path: Path) -> None:
    """PT.53: in the job, every `user` request is answered from the script, turn
    by turn, and never forwarded (the stand-in customer provider receives nothing); each answer
    is a `user` exchange on the tape. On the runs wire the first turn is the open answer's
    `opening`, kept in the tape's header, and every later one a `user` exchange."""
    case, plan, job = cases.played(world, tmp_path, base=False)
    assert job["status"] == "done", world.log(job["name"])
    assert world.hosts.user.received == [], "the script's turns were asked of the simulated customer's model"
    [tape] = world.tapes(job["name"])["new"]
    opening, played = turns_on_wire(tape)
    script = masked_turns(world)
    assert len(script) == 3 and [opening, *played] == script[:2], "the tape's opening and user exchanges are not the script's turns in order"
    assert world.hosts.agent.received, "the system's model was not called: the conversation was not played again"
    said = [json.loads(r["body"])["message"] for r in world.hosts.agent.received]
    assert said == script[:2], "the system's model did not hear the script's turns"
    assert gw.read_tape(tape)[0]["seed"] == 0 and gw.read_tape(tape)[0]["scenario"] == SCENARIO


@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_53_after_the_last_turn_the_answer_is_the_setups_end_of_a_conversation(world: Any, tmp_path: Path) -> None:
    """PT.53: after the last turn the answer is the setup's end of a conversation: the script
    holds one turn, the system asks for a second, and the conversation ends there. On the runs
    wire the one turn is the `opening`, and the end is the reply `[DONE]`."""
    case, plan, job = cases.played(world, tmp_path, base=False, source_id="sess-PLANTED-45")
    assert job["status"] == "done", world.log(job["name"])
    [tape] = world.tapes(job["name"])["new"]
    opening, played = turns_on_wire(tape)
    assert opening == "I only want to know where it is." and played == ["[DONE]"]
    assert world.hosts.user.received == []
    record = world.make(job["name"]).must_be(201).json
    assert record["production"]["turns"] == {"in_production": 1, "played": 1, "ran_out": True}


@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_53_the_recorder_is_given_the_case_as_masked(world: Any, tmp_path: Path) -> None:
    """The lab hands the recorder the case's turns and tool calls, as masked, to play."""
    case, plan, job = cases.played(world, tmp_path)
    assert [Path(s["tapes"]).name for s in world.recorder.sessions] == ["old", "new"]
    for session in world.recorder.sessions:
        play = session["script"]
        assert set(play) >= {"turns", "tool_calls"} and len(play["turns"]) == 3 and len(play["tool_calls"]) == 2
        assert all(set(call) >= {"name", "arguments", "result", "occurrence"} for call in play["tool_calls"])
        held = json.dumps(play)
        for values in docs.PLANTED.values():
            for value in values:
                assert value not in held, f"the recorder was given unmasked text: {value}"
        assert session["scenarios"] == [SCENARIO]
    # As PT.55 holds it: the first side is given the plan's cap, the second the cap less the
    # first side's reported spend, in decimal: on the recorder's seam, the spend its gateway
    # tallied, `spent_usd`.
    spent = first_side_spent(world)
    assert [Decimal(s["cap_usd"]) for s in world.recorder.sessions] == [Decimal("1.00"), Decimal("1.00") - spent]


# ---------------------------------------------------------------- PT.54

@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_54_a_matching_tool_call_is_answered_from_production_and_any_other_is_forwarded(world: Any, tmp_path: Path) -> None:
    """PT.54: a `tool` request whose name and arguments match a script's tool call,
    by occurrence, is answered with its masked result and not forwarded; one that matches none is
    forwarded unchanged; the gateway's counts equal what the stand-in tool server received and
    what was answered."""
    case, plan, job = cases.played(world, tmp_path, base=False)
    assert job["status"] == "done", world.log(job["name"])
    [tape] = world.tapes(job["name"])["new"]
    tools = [e for e in gw.read_tape(tape)[1] if e["namespace"] == "tool"]
    asked = [(e["path"].rsplit("/", 1)[-1], json.loads(gw.body_of(e, "request"))) for e in tools]
    assert [name for name, _ in asked] == ["lookup_order", "check_policy", "lookup_order"], asked
    received = [(r["path"].split("?")[0].rsplit("/", 1)[-1], json.loads(r["body"])) for r in world.hosts.tool.received]
    assert received == asked[1:], "what the tool server received is not the two calls production does not hold, unchanged"
    script = world.recorder.sessions[-1]["script"]
    first = json.loads(gw.body_of(tools[0], "response"))
    assert first == script["tool_calls"][0]["result"], "the matching call was not answered with production's own result, as masked"
    assert asked[0][1] == script["tool_calls"][0]["arguments"], "the fixture's first call does not match production's"
    assert json.loads(gw.body_of(tools[1], "response"))["tool"] == "check_policy", "a call production does not hold was not answered by the tool"
    assert json.loads(gw.body_of(tools[2], "response"))["status"] == "delivered"
    record = world.make(job["name"]).must_be(201).json
    assert record["production"]["tool_calls"] == {"in_production": 2, "from_production": 1, "forwarded": 2, "not_asked": 1}
    assert record["production"]["turns"] == {"in_production": 3, "played": 2, "ran_out": False}


# ---------------------------------------------------------------- PT.55

@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_55_the_agents_calls_are_forwarded_and_recorded_and_no_marker_reaches_a_host(world: Any, tmp_path: Path) -> None:
    """PT.55: the agent's model calls are forwarded and recorded under the plan's cap; with
    `customer_text: "masked"` no request any stand-in host receives holds a planted marker; no
    request goes to an address the system's clients did not already call. The job's spend is
    held to the plan's cap as FP.25 and EX.13 hold it: the first side is given the cap, the
    second the cap less the first side's reported spend, in decimal. On the recorder's seam the
    spend is the first side's gateway's `spent_usd`, and the addresses the system's clients call
    are the setup's `[[hosts]]` rows': the lab's process, where the runs gateway runs, connects
    to no other. As PP.32 holds: no `--max-cost` on either side's Prove call, which is a trial at
    `--seed 0`; the recorders' `cap_usd` alone hold the plan's cap and the cap less the first
    side's `spent_usd`."""
    with f17.Connects() as seen:
        case, plan, job = cases.played(world, tmp_path, cap="0.75")
    assert job["status"] == "done", world.log(job["name"])
    assert len(world.hosts.agent.received) == 4, "two model calls on each side were not all forwarded"
    for side in ("old", "new"):
        [tape] = world.tapes(job["name"])[side]
        agent = [e for e in gw.read_tape(tape)[1] if e["namespace"] == "agent"]
        assert len(agent) == 2 and all(json.loads(gw.body_of(e, "response")).get("reply") for e in agent)
    assert world.runs_made() == [], "a side stored a Prove run: a trial stores none"
    first, second = world.trials()
    spent = first_side_spent(world)
    caps = [Decimal("0.75"), Decimal("0.75") - spent]
    assert [Decimal(s["cap_usd"]) for s in world.recorder.sessions] == caps, \
        f"the recorder was not given the plan's cap, then the cap less the first side's spend ({spent})"
    assert [r["max_cost"] for r in (first, second)] == [None, None], [r["max_cost"] for r in (first, second)]
    assert not any("--max-cost" in a for r in world.sweeps() for a in r["argv"]), "a Prove command carried --max-cost"
    for trial in (first, second):
        at_seed_0(trial)
    sent = world.hosts.text()
    for kind, values in docs.PLANTED.items():
        for value in values:
            assert value not in sent, f"a planted {kind} was sent to a host: {value}"
    for what, marker in docs.NEVER_KEPT.items():
        assert marker not in sent, f"{what} was sent to a host"
    reached = {port for host, port in seen.addresses if f17.loopback(host)}
    assert seen.addresses and reached <= f17.row_ports(world), \
        f"a request went to an address the setup's [[hosts]] rows do not name: {sorted(set(seen.addresses))}"
    assert all(f17.loopback(host) for host, _ in seen.addresses), seen.addresses
    assert world.hosts.stranger.connections == 0 and world.hosts.user.received == []
    assert all(f17.loopback(host) for host in world.backend.outbound()), world.backend.outbound()


@waits
@pytest.mark.recorder
@pytest.mark.wire
def test_pt_55_kept_text_is_sent_as_the_person_kept_it_but_for_keys(world: Any, tmp_path: Path) -> None:
    """With the text kept, the system's own model hears it as written; key-shaped text and
    key values never."""
    case, plan, job = cases.played(world, tmp_path, base=False, keep=True)
    sent = world.hosts.agent.text()
    assert docs.EMAIL in sent and docs.CARD in sent
    assert docs.KEY_LONG not in world.hosts.text() and docs.KEY_PREFIXED not in world.hosts.text()


# ---------------------------------------------------------------- PT.56

@waits
@pytest.mark.git
@pytest.mark.wire
def test_pt_56_with_base_it_is_exported_run_first_and_the_export_is_gone_after(world: Any, tmp_path: Path) -> None:
    """PT.56: with `base`, the job exports it with `git archive` into its own folder and runs it
    first; across the job the system's folder and `.git` are byte for byte as before, but for
    the Prove store and `.poisson/`, and the export is gone after. The two sides are two trials
    at `--seed 0`, not two stored runs."""
    case = cases.pick(world, tmp_path)
    world.on_wire()                    # the case is played through the runs recorder
    log = world.watch_git()
    before = f17.snapshot(world.folder, leave_out=(".poisson",))
    plan = world.planned({"production": case["name"], "scenario": SCENARIO, "base": world.old_commit})
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", world.log(job["name"])
    assert world.runs_made() == [], "a side stored a Prove run: a trial stores none"
    first, second = world.trials()
    assert str(Path(first["cwd"]).resolve()).startswith(str(world.job_folder(job["name"]).resolve())), "the base did not run in the job's own folder"
    assert first["code"] == f17.sha256_text(sim("v1")), "it is not the base commit's code that ran first"
    assert Path(second["cwd"]).resolve() == world.folder.resolve() and second["code"] == f17.sha256(world.folder / "agent/sim.py")
    for trial in (first, second):
        at_seed_0(trial)
    assert [r["outcome"] for r in (first, second)] == ["escalated", "resolved"]
    archives = [c for c in world.git_commands(log, inside=world.folder) if c["verb"] == "archive"]
    assert len(archives) == 1 and world.old_commit in archives[0]["argv"]
    verbs = {c["verb"] for c in world.git_commands(log, inside=world.folder)}
    assert verbs <= set(f17.GIT_ALLOWED), sorted(verbs - set(f17.GIT_ALLOWED))
    assert f17.moved(before, f17.snapshot(world.folder, leave_out=(".poisson",))) == [], "the job changed the system's folder"
    assert not Path(first["cwd"]).exists(), "the export was not removed"
    assert [f for f in f17.files_under(world.job_folder(job["name"])) if f.endswith(".py")] == []
    assert set(world.tapes(job["name"])) == {"old", "new"}


@waits
@pytest.mark.wire
def test_pt_56_without_base_nothing_is_exported(world: Any, tmp_path: Path) -> None:
    """`--base` has no default: one conversation, on the working tree, one trial at `--seed 0`,
    not a run."""
    case = cases.pick(world, tmp_path)
    world.on_wire()                    # the case is played through the runs recorder
    log = world.watch_git()
    plan = world.planned({"production": case["name"], "scenario": SCENARIO})
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    [trial] = world.trials()
    at_seed_0(trial)
    assert world.runs_made() == [] and set(world.tapes(job["name"])) == {"new"}
    assert [c for c in world.git_commands(log) if c["verb"] == "archive"] == []


# ---------------------------------------------------------------- PT.57

@waits
@pytest.mark.wire
def test_pt_57_the_pin_is_the_working_trees_recording_with_production_json_as_its_before(world: Any, tmp_path: Path) -> None:
    """PT.57: O51 from a production pin job pins the working tree's recording: a pin's files with
    `production.json` as the before, `before.kind: "production"`, `before.commit` the base,
    `scenario` the named one, `seed` 0, `expected_outcome` the recording's own."""
    case, job, record = cases.pinned(world, tmp_path)
    name, pin = record["name"], record["pin"]
    folder = world.pin_folder(name) / "tests/poisson/pinned" / name
    assert sorted(p.name for p in folder.iterdir()) == ["conversation.jsonl.gz", "pin.json", "production.json"]
    [new] = world.tapes(job["name"])["new"]
    assert (folder / "conversation.jsonl.gz").read_bytes() == new.read_bytes(), "the pin is not the working tree's recording"
    assert pin["before"] == {"file": "production.json", "sha256": f17.sha256(folder / "production.json"), "kind": "production",
                             "outcome": "escalated", "commit": world.old_commit}
    assert (pin["scenario"], pin["seed"], pin["expected_outcome"], pin["recorded"]["side"]) == (SCENARIO, 0, "resolved", "new")
    assert set(pin) == set(text.PIN_KEYS), "a key was added to pin.json"
    assert "missed" not in json.dumps(pin), "production's outcome is in pin.json"
    assert record["production"] == json.loads((folder / "production.json").read_text(encoding="utf-8"))
    assert record["production"]["production"]["outcome"] == "missed"
    header, exchanges = gw.read_tape(folder / "conversation.jsonl.gz")
    assert header["outcome"] == "resolved" and {e["namespace"] for e in exchanges} == {"user", "tool", "agent"}
    replies = [json.loads(gw.body_of(e, "response"))["reply"] for e in exchanges if e["namespace"] == "agent"]
    assert replies == ["Your order is sorted."] * 2, "the agent's replies on the tape are not the change's own"
    assert docs.MODEL_REPLY not in gw.tape_text(folder / "conversation.jsonl.gz")


@waits
@pytest.mark.wire
def test_pt_57_without_base_the_before_has_no_commit(world: Any, tmp_path: Path) -> None:
    """PT.57: `before.commit` the base or `null`; `before.outcome` the old side's outcome
    when it ran, else production's. The expected outcome is never production's."""
    case, job, record = cases.pinned(world, tmp_path, base=False)
    pin = record["pin"]
    assert pin["before"]["commit"] is None and pin["before"]["kind"] == "production" and pin["before"]["outcome"] == "missed"
    assert pin["expected_outcome"] == "resolved" and record["production"]["reproduced"] is None
    assert "missed" not in json.dumps({k: v for k, v in pin.items() if k != "before"})


@waits
@pytest.mark.wire
def test_pt_57_a_working_tree_recording_that_did_not_resolve_answers_not_resolved_here(worlds: Any, tmp_path: Path) -> None:
    """PT.57: a working-tree recording that did not resolve answers `not_resolved_here`."""
    world = worlds(code="v1")
    case, plan, job = cases.played(world, tmp_path)
    assert job["status"] == "done", world.log(job["name"])
    world.make(job["name"]).must_be_error(409, "refused", "not_resolved_here")
    assert world.pins() == []


@waits
@pytest.mark.wire
def test_pt_57_an_outcome_a_model_decided_is_refused_for_a_production_pin_too(worlds: Any, tmp_path: Path) -> None:
    """`decided_by_model` when Prove's `outcome_by` for it is `llm`. `outcome_by` is read from the
    root span of the printed `try.meta["trace"]` (the job's `sweep.json`), not a stored row."""
    world = worlds(control={"outcome_by": "llm"})
    case, plan, job = cases.played(world, tmp_path, base=False)
    printed = json.loads((world.job_folder(job["name"]) / "sweep.json").read_text(encoding="utf-8"))
    [root] = [span for span in printed["try"]["meta"]["trace"]["spans"] if span.get("parent_id") is None]
    assert root["outcome_by"] == "llm", root
    world.make(job["name"]).must_be_error(409, "refused", "decided_by_model")


# ---------------------------------------------------------------- PT.58

@waits
@pytest.mark.unit
@pytest.mark.parametrize("base", [True, False], ids=["with-base", "without"])
@pytest.mark.wire
def test_pt_58_production_json_has_exactly_its_keys_and_no_text_no_id_and_no_path(world: Any, tmp_path: Path, base: bool) -> None:
    """PT.58: `production.json` has exactly its own keys and holds no text from a conversation,
    no id from the trace and no path."""
    case, job, record = cases.pinned(world, tmp_path, base=base)
    name = record["name"]
    file = world.pin_folder(name) / "tests/poisson/pinned" / name / "production.json"
    raw = file.read_text(encoding="utf-8")
    doc = json.loads(raw)
    assert list(doc)[0] == "schema" and doc["schema"] == text.PRODUCTION_FILE_SCHEMA
    assert set(doc) == set(text.PRODUCTION_KEYS), sorted(set(doc) ^ set(text.PRODUCTION_KEYS))
    assert set(doc["production"]) == set(text.PRODUCTION_FACTS) and set(doc["turns"]) == set(text.TURNS_KEYS)
    assert set(doc["tool_calls"]) == set(text.TOOL_CALLS_KEYS) and set(doc["masked"]) == set(text.MASKED_KEYS)
    assert set(doc["versions"]) == {"trace", "reader"} and all(set(f) == {"sha256", "bytes"} for f in doc["files"])
    assert (doc["reader"], doc["read"], doc["case"], doc["customer_text"]) == ("langsmith", READ, CASE, "masked")
    assert doc["production"] == case["case"]["production"] and doc["production"]["outcome_from"] in text.OUTCOME_FROM
    assert doc["production"]["started_on"] == "2026-11-24", "production's start is kept as more than a date"
    assert doc["masked"] == case["case"]["masked"]
    assert doc["reproduced"] == ({"commit": world.old_commit, "outcome": "escalated"} if base else None)
    for what, marker in [*docs.NEVER_KEPT.items(), ("a source id", "sess-PLANTED"), ("a name", docs.NAME), ("a turn", "refund"),
                         ("the lab's home", str(world.home)), ("a trace file's folder", str(tmp_path)), ("a trace file", "traces-0")]:
        assert marker not in raw.replace(f'"{SCENARIO}"', ""), f"production.json holds {what}: {marker}"
    for values in docs.PLANTED.values():
        assert not [v for v in values if v in raw]
    assert not [s for s in strings_of({k: v for k, v in doc.items() if k != "schema"}) if "/" in s or "\\" in s], "production.json holds a path"


def strings_of(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings_of(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings_of(v)]
    return []


@waits
@pytest.mark.unit
@pytest.mark.wire
def test_pt_58_no_marker_is_in_any_tape_any_pin_file_any_log_line_or_any_output(world: Any, tmp_path: Path) -> None:
    """PT.48, to its end: after the case is played again and pinned, no planted value is in any
    file under the lab's home, any tape, any pin file, any log line or any output."""
    case, job, record = cases.pinned(world, tmp_path)
    everything = f17.all_text(world.home) + json.dumps(record) + json.dumps(world.api.items("/jobs")) + \
        "\n".join(line for one in world.api.items("/jobs") for line in world.log(one["name"])) + world.hosts.text()
    for kind, values in docs.PLANTED.items():
        for value in values:
            assert value not in everything, f"a planted {kind} is kept or sent: {value}"
    outside = f17.all_text(world.home, leave_out=(f"production/reads/{READ}/",))
    for what, marker in docs.NEVER_KEPT.items():
        assert marker not in outside, f"{what} is kept: {marker}"
    pin_text = f17.all_text(world.pin_folder(record["name"]))
    assert world.key not in pin_text and f17.HEADER_MARKER not in pin_text and f17.QUERY_MARKER not in pin_text


# ---------------------------------------------------------------- PT.62

@waits
@pytest.mark.git
@pytest.mark.wire
def test_pt_62_verify_on_a_production_pin_with_a_before_commit_tells_them_apart(world: Any, tmp_path: Path) -> None:
    """PT.62: `poisson pin verify` on a production pin with a `before.commit` runs `check` on the
    working tree and on that commit, and leads with what the two results say."""
    case, job, record = cases.pinned(world, tmp_path)
    assert world.copy_in(record).returncode == 0
    world.hosts.clear()
    check = world.verified(record["name"])["check"]
    assert check["lead"] == "tells them apart" and check["here"] == {"holds": True, "message": None}
    assert check["before"]["commit"] == world.old_commit and check["before"]["holds"] is False
    assert len(world.checks_run()) == 2 and world.hosts.received() == []


@waits
@pytest.mark.git
@pytest.mark.wire
def test_pt_62_without_one_no_code_before(world: Any, tmp_path: Path) -> None:
    """PT.62: without one, `no code before`."""
    case, job, record = cases.pinned(world, tmp_path, base=False)
    assert world.copy_in(record).returncode == 0
    check = world.verified(record["name"])["check"]
    assert check["lead"] == "no code before" and check["before"] is None and check["here"]["holds"] is True


# ---------------------------------------------------------------- PT.63

def share(setup: str) -> str:
    assert "send = false" in setup
    return setup.replace("send = false", "send = true") + 'key_env = "POISSON_CLOUD_KEY"\n'


@waits
@pytest.mark.wire
def test_pt_63_nothing_is_sent_with_content_sharing_turned_on(worlds: Any, tmp_path: Path) -> None:
    """PT.63: across a read, a pick, a pin job, a pin and a verify, signed in and with content
    sharing turned on, no request reaches a Poisson Cloud address and no read, case, script,
    tape, `production.json` or pin is sent; the only connections a recording job opens beyond
    loopback are the system's own model calls and its forwarded tool calls (here, the stand-in
    hosts). On the runs wire the recording job's forwards are made by the runs gateway, in the
    lab's own process: every connection that process opens while the case is read, picked, played
    again and pinned goes to the system's model's host or its tool host, the `[[hosts]]` rows its
    own calls go to, and the model's host is among them."""
    world = worlds(setup=share, environ={"POISSON_CLOUD_KEY": "psn-PLANTED-CLOUD-KEY-7c1d"})
    with f17.Connects() as seen:
        case, job, record = cases.pinned(world, tmp_path)
    assert world.copy_in(record).returncode == 0
    assert world.verified(record["name"])["check"]["lead"] == "tells them apart"
    assert all(f17.loopback(host) for host in world.backend.outbound()), f"a connection left this machine: {world.backend.outbound()}"
    assert seen.addresses and all(f17.loopback(host) for host, _ in seen.addresses), \
        f"the recording job opened no connection, or one beyond loopback: {sorted(set(seen.addresses))}"
    reached = {port for _, port in seen.addresses}
    assert world.hosts.agent.port in reached and reached <= {world.hosts.agent.port, world.hosts.tool.port}, \
        f"the recording job connected to an address that is neither the system's model's nor its tools': {sorted(set(seen.addresses))}"
    received = world.hosts.received()
    assert {r["host"] for r in received} <= {"agent", "tool"}, "something was sent to a host that is neither the model's nor a tool's"
    sent = world.hosts.text()
    for name in (record["name"], case["name"], READ, "production.json", "script.txt", "conversation.jsonl.gz"):
        assert name not in sent, f"{name} was sent"
    assert "psn-PLANTED-CLOUD-KEY-7c1d" not in sent and "psn-PLANTED-CLOUD-KEY-7c1d" not in f17.all_text(world.home)


# ---------------------------------------------------------------- PT.64

@pytest.mark.waits(READS_ON)
def test_pt_64_no_call_this_section_adds_is_a_cloud_call(world: Any, tmp_path: Path) -> None:
    """PT.64: no production-read call is a cloud call; each works signed out, with no Poisson
    key. Held here for the calls that need no read: O55, O56, and the refusals of O57 to O59."""
    import os

    assert not [k for k in os.environ if k.startswith("POISSON_CLOUD") or k == "POISSON_API_KEY"]
    assert world.api.get(f"/systems/{world.s}/production").must_be(200).json["items"] == []
    world.read("langsmith", docs.trace_files(tmp_path / "exports"), docs.FLAGS).must_be(202)
    for reply in (world.api.get("/production/cs-agents-read-9"), world.api.get("/production-cases/cs-agents-case-9"),
                  world.pick("cs-agents-read-9", 1)):
        reply.must_be_error(404, "not_found")
    assert all(f17.loopback(host) for host in world.backend.outbound())


@waits
@pytest.mark.wire
def test_pt_64_the_whole_of_it_works_signed_out(world: Any, tmp_path: Path) -> None:
    """PT.64: a read, a list, a pick, a case, a plan, a job and a pin, with no Poisson key."""
    case, job, record = cases.pinned(world, tmp_path)
    for path in (f"/systems/{world.s}/production", f"/production/{READ}", f"/production-cases/{CASE}", f"/pins/{record['name']}"):
        assert world.api.get(path).status == 200, path
    assert all(f17.loopback(host) for host in world.backend.outbound())


# ---------------------------------------------------------------- PT.68

@waits
def test_pt_68_reads_are_held_to_the_ten_newest_and_the_eleventh_says_which_went(world: Any, tmp_path: Path) -> None:
    """PT.68: reads are held to the 10 newest; an eleventh removes the oldest's folder and says
    so in one line."""
    world.trace(**docs.control(world.key))
    paths = docs.trace_files(tmp_path / "exports")
    jobs = []
    for i in range(11):
        job = world.wait(world.read("langsmith", paths, docs.FLAGS).must_be(202).json["name"])
        assert job["status"] == "done", f"waits on {T4}: {world.log(job['name'])}"
        jobs.append(job)
        if i == 9:
            assert len(world.reads()) == 10 and (world.home / "production/reads/cs-agents-read-1").is_dir()
    names = [r["name"] for r in world.reads()]
    assert len(names) == 10 and "cs-agents-read-1" not in names and "cs-agents-read-11" in names
    assert not (world.home / "production/reads/cs-agents-read-1").exists(), "the oldest read's folder was not removed"
    said = [line for line in world.log(jobs[-1]["name"]) if "cs-agents-read-1" in line.replace("cs-agents-read-11", "")]
    assert len(said) == 1, f"the eleventh read does not say in one line that the oldest was removed: {world.log(jobs[-1]['name'])}"
    world.api.get("/production/cs-agents-read-1").must_be_error(404, "not_found")


@waits
def test_pt_68_cases_are_held_to_the_ten_newest(world: Any, tmp_path: Path) -> None:
    """PT.68: cases too."""
    name, _ = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    for i in range(11):
        last = world.pick(name, number).must_be(201)
        assert i == 10 or last.json["removed"] is None, "a case was removed before there were ten"
    held = sorted(p.name for p in (world.home / "production/cases").iterdir())
    assert len(held) == 10 and "cs-agents-case-1" not in held and "cs-agents-case-11" in held
    world.api.get("/production-cases/cs-agents-case-1").must_be_error(404, "not_found")
    assert last.json["removed"] == "cs-agents-case-1", "the eleventh pick does not say the oldest was removed"
    assert world.pick(name, number).must_be(201).json["removed"] == "cs-agents-case-2"


@waits
@pytest.mark.wire
def test_pt_68_forget_removes_one_and_nothing_else_does(world: Any, tmp_path: Path) -> None:
    """PT.68: `forget NAME` removes one; nothing else removes a read or a case. `forget` is a
    DELETE of the read's or the case's path, refused for `mcp`."""
    case, job, record = cases.pinned(world, tmp_path)
    assert world.copy_in(record).returncode == 0
    world.verified(record["name"])
    assert cases.case_folder(world).is_dir() and (world.home / "production/reads" / READ).is_dir(), "a job, a pin or a verify removed one"
    as_mcp = world.api.with_(client="mcp")
    as_mcp.delete(f"/production-cases/{CASE}").must_be_error(403, "not_allowed")
    as_mcp.delete(f"/production/{READ}").must_be_error(403, "not_allowed")
    assert cases.case_folder(world).is_dir()
    assert world.api.delete(f"/production-cases/{CASE}").status in (200, 204)
    assert not cases.case_folder(world).exists() and (world.home / "production/reads" / READ).is_dir()
    world.api.get(f"/production-cases/{CASE}").must_be_error(404, "not_found")
    assert world.api.delete(f"/production/{READ}").status in (200, 204)
    assert not (world.home / "production/reads" / READ).exists()
    assert world.reads() == [] and world.pin(record["name"]).status == 200, "forgetting a read or a case removed a pin"
    assert (world.pin_folder(record["name"]) / "tests/poisson/pinned" / record["name"] / "production.json").is_file()
    world.api.delete(f"/production/{READ}").must_be_error(404, "not_found")
