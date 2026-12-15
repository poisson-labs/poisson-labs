"""PT.33, PT.34 and PT.66: the chat's `/pin`, `/pins`, `/plan pin` and `/production`, and the
front door's `poisson pin verify` and `poisson production`.

`poisson` runs as a child process in the developer's folder: in script mode for the chat, with arguments for the front door. Its lab home's address is a tap in front of the real
local server. Where a test puts a model in use it is F4's own stand-in for F8.

"Starts nothing" counts a one-conversation trial as a call (`world.calls()`), since a pin job's
conversation is one.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_support as f17
import f17_text as text
from f17_cases import CASE, READ, READS_ON, T4
from f17_support import SCENARIO, SEED, SELECTING, SELECTING_RUN, sim

pytestmark = pytest.mark.chat

FIX = "cs-agents-fix-1"
PIN = "cs-agents-pin-1"
FIXED = {"scenario": SCENARIO, "seed": SEED, "old": sim("v1"), "new": sim("v2")}
ALSO = {"scenario": "order-status", "seed": 102, "old": sim("v2"), "new": sim("v2")}
NOT_RESOLVED = {"scenario": "refund-partial", "seed": 104, "old": sim("v1"), "new": sim("v1")}


def fix_record(world: Any, conversations: list[dict]) -> dict:
    """F15's fix record, by the tests' own hand, as far as `/pin FIX` reads it: its name and
    `recorded`, one entry for each tape. The fix module is F15's."""
    recorded = []
    for conv in conversations:
        for side in ("old", "new"):
            if conv[side] is not None:
                outcome = "resolved" if 'shop. v2"' in conv[side] else "escalated"
                recorded.append({"scenario": conv["scenario"], "seed": conv["seed"], "side": side, "outcome": outcome})
    return {"schema": "poisson.api.fix/1", "id": "fix_00000000000000000000000001", "name": FIX, "tenant": "local", "install": world.backend.install,
            "by": {"id": "local", "name": None}, "created_at": "2026-11-16T11:00:00Z", "system": "cs-agents", "plan": FIX,
            "started": None, "failing_from": {"name": SELECTING, "run": SELECTING_RUN},
            "scenarios": sorted({c["scenario"] for c in conversations}), "old": None, "new": None, "baseline": None, "max_mde": "0.10",
            "same_seeds": True, "left_out_by_choice": 0, "verdict": "different", "direction": "failed less in new", "trace": None,
            "comparison": None, "recorded": recorded, "stopped": None, "ran": None, "not_read": None}


def with_fix(worlds: Any, tmp_path: Path, *conversations: dict) -> tuple[Any, Any]:
    held = list(conversations) or [FIXED]
    world = worlds(before_serving=lambda w: w.lay_source(FIX, held))
    tap = world.tap(tmp_path / "tap-home")
    tap.standins[("GET", f"/fixes/{FIX}")] = fix_record(world, held)
    return world, tap


def nothing_started(world: Any, tap: Any) -> None:
    # A trial is counted as a call: it is one conversation Prove runs.
    assert tap.named("O24", "O28") == [], "the chat sent a start or a stop"
    assert world.calls() == []


# ---------------------------------------------------------------- PT.33

def test_pt_33_pin_fix_with_one_resolving_recording_makes_it(worlds: Any, tmp_path: Path) -> None:
    """PT.33: `/pin FIX` with one resolving recording makes it."""
    world, tap = with_fix(worlds, tmp_path, FIXED, NOT_RESOLVED)
    said = f17.chat(world, tap, tmp_path, f"/pin {FIX}")
    assert said.code == 0, said.err
    [asked] = tap.named("O51")
    assert asked.client == "chat" and asked.status == 201
    assert asked.json == {"from": FIX, "scenario": SCENARIO, "seed": SEED}, asked.json
    record = world.pin(PIN).must_be(200).json
    flat = said.flat
    assert f"pinned {PIN}: {SCENARIO}, seed {SEED}, as it resolved on your change" in flat, said.out
    assert text.CONTENT in flat and record["copy"] in flat and flat.index(text.CONTENT) < flat.index(record["copy"])
    assert f"poisson pin verify {PIN}" in flat and flat.index(record["copy"]) < flat.index(f"poisson pin verify {PIN}")
    assert not (world.folder / "tests").exists(), "the chat copied the pin in"
    nothing_started(world, tap)


def test_pt_33_pin_fix_with_several_lists_them_and_makes_no_pin(worlds: Any, tmp_path: Path) -> None:
    """PT.33: `/pin FIX` with several resolving recordings lists them by scenario and seed and
    makes no pin."""
    world, tap = with_fix(worlds, tmp_path, FIXED, ALSO, NOT_RESOLVED)
    said = f17.chat(world, tap, tmp_path, f"/pin {FIX}")
    assert tap.named("O51") == [] and world.pins() == [], "a pin was made though several recordings resolve"
    flat = said.flat
    for scenario, seed in ((SCENARIO, SEED), ("order-status", 102)):
        assert scenario in flat and str(seed) in flat, said.out
    assert "refund-partial" not in flat, "a recording that did not resolve is offered"
    assert f"/pin {FIX} --scenario" in flat and "--seed" in flat
    said = f17.chat(world, tap, tmp_path, f"/pin {FIX} --scenario order-status --seed 102")
    assert tap.named("O51")[-1].json == {"from": FIX, "scenario": "order-status", "seed": 102}
    assert world.pin(PIN).json["pin"]["scenario"] == "order-status"


@pytest.mark.wire
def test_pt_33_pin_job_and_to(world: Any, tmp_path: Path) -> None:
    """PT.33: `/pin JOB`, and `--to DIR`."""
    plan, job = world.recorded()
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, f"/pin {job['name']}", f"/pin {job['name']} --to spec/pinned", "/pins")
    made = tap.named("O51")
    assert [m.json for m in made] == [{"from": job["name"]}, {"from": job["name"], "to": "spec/pinned"}]
    assert all(m.client == "chat" and m.status == 201 for m in made)
    assert tap.named("O52") and all(s.client == "chat" for s in tap.calls())
    assert "cs-agents-pin-1" in said.flat and "cs-agents-pin-2" in said.flat and "spec/pinned" in said.flat
    assert text.banned_in(said.out) == [], text.banned_in(said.out)


def test_pt_33_a_refusal_is_said_with_its_next(world: Any, tmp_path: Path) -> None:
    """PT.33: in the chat, `no_recording`'s answer names the plan that records it."""
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, f"/pin {SELECTING} --scenario {SCENARIO} --seed {SEED}")
    assert tap.named("O51")[0].status == 409
    assert f"/plan pin {SELECTING} --scenario {SCENARIO} --seed {SEED}" in said.flat, said.out
    assert world.pins() == []


@pytest.mark.parametrize("line,pin_of", [
    (f"/plan pin {SELECTING} --scenario {SCENARIO} --seed {SEED}", {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED}),
    (f"/plan pin {SELECTING_RUN} --scenario order-status --seed 102", {"run": SELECTING_RUN, "scenario": "order-status", "seed": 102})])
def test_pt_33_plan_pin_makes_a_plan_and_starts_nothing(world: Any, tmp_path: Path, line: str, pin_of: dict) -> None:
    """PT.33: `/plan pin RUN|CHANGE|FIX --scenario NAME --seed N` records one conversation for a
    pinned test, and shows its cost first. In script mode nothing starts. The cost shown is the
    scenario's measured price, as a fixed line prints money."""
    one = f17.measured_usd(world, pin_of["scenario"])
    assert one is not None and one > 0, "the world holds no finished conversation of the scenario"
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, line, "y")
    [asked] = tap.named("O20")
    assert asked.client == "chat" and asked.status == 201 and asked.json["kind"] == "pin" and asked.json["pin_of"] == pin_of
    assert f"1 conversation, ~{text.usd(one)}, cap " in said.flat, said.out
    assert "a run starts only on a y typed at a terminal." in said.out, "in script mode the question is not answered no"
    nothing_started(world, tap)
    assert [j for j in world.api.items("/jobs") if j["kind"] == "pin"] == []


@pytest.mark.wire
def test_pt_33_plan_pin_for_a_finding_and_for_a_pin(world: Any, tmp_path: Path) -> None:
    """PT.33: `/plan pin --finding PATH`, `/plan pin PIN`."""
    record = world.pinned()
    finding = docs.write_finding(tmp_path / "findings" / "3.toml", judged_by="your check")
    tap = world.tap(tmp_path / "tap-home")
    f17.chat(world, tap, tmp_path, f"/plan pin --finding {finding}", f"/plan pin {record['name']}")
    asked = [a.json["pin_of"] for a in tap.named("O20")]
    assert asked == [{"finding": str(finding)}, {"pin": record["name"]}], asked
    assert tap.named("O24") == []


# ---------------------------------------------------------------- PT.34

def copied(world: Any, **kw: Any) -> dict:
    record = world.pinned(**kw)
    assert world.copy_in(record).returncode == 0
    world.hosts.clear()
    return record


@pytest.mark.wire
def test_pt_34_poisson_pin_verify_prints_the_answer_and_exits_0_when_it_tells_them_apart(world: Any, tmp_path: Path) -> None:
    """PT.34: `poisson pin verify NAME` prints the check's answer and exits 0 for `tells them
    apart`."""
    copied(world)
    tap = world.tap(tmp_path / "tap-home")
    said = f17.front_door(world, tap, "pin", "verify", PIN)
    assert said.code == 0, said.out + said.err
    [asked] = tap.named("O54")
    assert asked.client == "cli" and asked.status == 202
    assert tap.named("O26"), "the job was not read"
    assert not [s for s in tap.calls() if s.call in ("O20", "O24")], "verifying asked for a plan or a start"
    flat = said.flat
    assert f"tells them apart {PIN}" in flat, said.out
    assert f"on your code {text.RESOLVED_HERE}" in flat and f"on {world.old_commit[:7]}" in flat
    assert "its recording does not hold (request 2, a" in flat and "agent call)" in flat
    assert "[y/N]" not in said.out, "a verify asks to be approved"
    assert world.hosts.received() == []


@pytest.mark.wire
def test_pt_34_it_exits_1_when_it_does_not_tell_them_apart(worlds: Any, tmp_path: Path) -> None:
    """PT.34: exits 1 for every other lead: `does not tell them apart`."""
    world = worlds(before=sim("v2"), code=sim("v2") + "\n# nothing a conversation asks changes\n")
    copied(world)
    said = f17.front_door(world, world.tap(tmp_path / "tap-home"), "pin", "verify", PIN)
    assert said.code == 1, said.out + said.err
    assert f"does not tell them apart {PIN}" in said.flat and text.SAME_BEFORE in said.flat


@pytest.mark.wire
def test_pt_34_it_exits_1_when_it_does_not_hold_here(world: Any, tmp_path: Path) -> None:
    copied(world)
    f17.write_sim(world.folder, sim("v2", force="escalated"))
    said = f17.front_door(world, world.tap(tmp_path / "tap-home"), "pin", "verify", PIN)
    assert said.code == 1 and f"does not hold here {PIN}" in said.flat, said.out
    assert text.outcome("escalated")[1:] in said.flat


@pytest.mark.wire
def test_pt_34_it_exits_1_with_no_code_before(worlds: Any, tmp_path: Path) -> None:
    world = worlds(selecting={"commit": None})
    copied(world)
    said = f17.front_door(world, world.tap(tmp_path / "tap-home"), "pin", "verify", PIN)
    assert said.code == 1 and f"no code before {PIN}" in said.flat, said.out


@pytest.mark.wire
def test_pt_34_it_exits_1_when_the_pin_is_not_there_or_differs(world: Any, tmp_path: Path) -> None:
    """PT.34, from the front door: the not-found line, and a differing file named."""
    record = world.pinned()
    tap = world.tap(tmp_path / "tap-home")
    said = f17.front_door(world, tap, "pin", "verify", PIN)
    assert said.code == 1 and text.not_there(PIN) in said.flat, said.out
    assert world.copy_in(record).returncode == 0
    said = f17.front_door(world, tap, "pin", "verify", PIN, "--path", "spec/elsewhere")
    assert said.code == 1 and text.not_there(PIN, "spec/elsewhere") in said.flat, said.out
    assert tap.named("O54")[-1].json == {"path": "spec/elsewhere"}
    path = world.folder / "tests/poisson/pinned" / PIN / "pin.json"
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    said = f17.front_door(world, tap, "pin", "verify", PIN)
    assert said.code == 1 and "pin.json" in said.flat
    assert world.checks_run() == []
    said = f17.front_door(world, tap, "pin", "verify", "cs-agents-pin-99")
    assert said.code != 0


@pytest.mark.wire
def test_pt_34_it_exits_1_when_the_job_ends_with_no_answer(world: Any, tmp_path: Path) -> None:
    """PT.34: exit 0 is for `tells them apart` and nothing else: a check that failed or was
    stopped has no lead, and is no success. The tap answers O54 and O26 with such a job."""
    copied(world)
    tap = world.tap(tmp_path / "tap-home")
    real = world.verified(PIN)
    for status in ("failed", "stopped"):
        job = {**real, "name": "cs-agents-pincheck-77", "id": "job_" + "7" * 26, "status": status,
               "stop_reason": "person" if status == "stopped" else None, "result": None}
        del job["check"]
        tap.standins[("POST", f"/pins/{PIN}/verify")] = (202, {**job, "status": "running"})
        tap.standins[("GET", "/jobs/cs-agents-pincheck-77")] = job
        said = f17.front_door(world, tap, "pin", "verify", PIN)
        assert said.code == 1, f"a check that {status} exits {said.code}: {said.out}{said.err}"
        assert "tells them apart" not in said.out


@pytest.mark.wire
def test_pt_34_nothing_is_written_in_the_repo(world: Any, tmp_path: Path) -> None:
    """PT.34: `poisson pin verify` writes nothing in the repo."""
    copied(world)
    before = f17.snapshot(world.folder)
    f17.front_door(world, world.tap(tmp_path / "tap-home"), "pin", "verify", PIN)
    assert f17.moved(before, f17.snapshot(world.folder)) == []


# ---------------------------------------------------------------- PT.66

@pytest.mark.waits(READS_ON)
def test_pt_66_production_read_from_the_chat_and_the_front_door_starts_a_read(world: Any, tmp_path: Path) -> None:
    """PT.66: `/production read READER PATH… -- FLAGS…` and `poisson production read …`, typed by
    a person, ask O55 with the reader, the paths and the flags as typed."""
    paths = [str(p) for p in docs.trace_files(tmp_path / "exports")]
    tap = world.tap(tmp_path / "tap-home")
    line = "read langsmith " + " ".join(paths) + " -- " + " ".join(docs.FLAGS)
    f17.chat(world, tap, tmp_path, "/production " + line)
    f17.front_door(world, tap, "production", *line.split(" "))
    asked = tap.named("O55")
    assert [a.client for a in asked] == ["chat", "cli"] and all(a.status == 202 for a in asked)
    for one in asked:
        assert one.json == {"reader": "langsmith", "paths": paths, "flags": docs.FLAGS}, one.json
    assert tap.named("O20", "O24") == [], "a read asked for a plan or a start"


@pytest.mark.waits(READS_ON)
def test_pt_66_production_with_nothing_read_yet(world: Any, tmp_path: Path) -> None:
    """PT.66: `/production` and `poisson production list` make only their call, O56."""
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, "/production")
    assert said.code == 0 and tap.named("O56") and not tap.named("O55", "O58", "O20")
    assert "poisson production read" in said.flat, "with nothing read, the chat does not say how to read"
    tap.clear()
    said = f17.front_door(world, tap, "production", "list")
    assert tap.named("O56") and all(s.client == "cli" for s in tap.calls()) and not tap.named("O55")


def test_pt_66_route_never_carries_read_or_keep_customer_text(world: Any, tmp_path: Path) -> None:
    """PT.66: ROUTE's answer never carries `read` or `--keep-customer-text`: a model that routes
    to either starts nothing and unmasks nothing."""
    paths = [str(p) for p in docs.trace_files(tmp_path / "exports")]
    tap = world.tap(tmp_path / "tap-home")
    f17.chat(world, tap, tmp_path, "read my production traces and show me what went wrong",
             route=[{"command": "/production", "args": ["read", "langsmith", *paths, "--", *docs.FLAGS]}])
    assert tap.named("O55") == [], "a read was started on a model's word"
    assert world.commands("poisson-trace") == []
    f17.chat(world, tap, tmp_path, "pick the first one and keep the customer's words",
             route=[{"command": "/production", "args": ["pick", READ, "1", "--keep-customer-text"]}])
    assert not [a for a in tap.named("O58") if a.json.get("keep_customer_text")], "customer text was kept on a model's word"
    assert tap.named("O55") == []


@pytest.mark.waits(T4)
def test_pt_66_each_production_form_prints_its_lines_and_makes_only_its_calls(world: Any, tmp_path: Path) -> None:
    """PT.66: each `/production` form prints its read, list and case lines and makes only its calls;
    PT.44 for a chat line; PT.50's `/production show`."""
    name, paths = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, "/production", f"/production {name}", f"/production pick {name} {number}",
                    f"/production show {CASE}")
    assert said.code == 0, said.err
    assert [s.call for s in tap.calls() if s.call and s.call not in ("O1", "O6")] == ["O56", "O57", "O58", "O59"], \
        f"a form made a call that is not its own: {[(s.method, s.path) for s in tap.calls()]}"
    assert tap.named("O55") == [] and all(s.client == "chat" for s in tap.calls())
    assert tap.named("O58")[0].json.get("keep_customer_text") in (None, False)
    flat = said.flat
    assert f"did not resolve {name}, newest first" in flat and "2026-11-24 14:02" in flat and "tool_error" in flat
    assert f"/production pick {name} " in flat
    assert f"picked {CASE}: conversation {number} of {name}, which did not resolve" in flat
    assert text.WORDS_NOT_FOUND in flat and "2 email addresses" in flat
    assert f"/plan pin --production {CASE} --scenario NAME --base COMMIT" in flat
    shown = flat[flat.index(text.OWN_DISK):] if text.OWN_DISK in flat else ""
    assert shown, "the script is not shown under the own-disk sentence"
    assert docs.NAME in shown and docs.STREET in shown and "customer-1@example.com" in shown, "the masked script is not shown"
    before_show = flat[:flat.index(text.OWN_DISK)]
    for what, marker in [*docs.NEVER_KEPT.items(), ("a source id", "sess-PLANTED"), ("a customer's name", docs.NAME),
                         *[(f"a planted {k}", v) for k, values in docs.PLANTED.items() for v in values]]:
        assert marker not in (before_show if marker == docs.NAME else flat), f"{what} is in a chat line: {marker}"
    assert text.banned_in(before_show) == []


@pytest.mark.waits(T4)
def test_pt_66_keep_customer_text_typed_sets_it(world: Any, tmp_path: Path) -> None:
    """PT.66: `pick --keep-customer-text` typed sets it, in the chat and at the front door."""
    name, _ = cases.read(world, tmp_path)
    number = str(cases.number_of(world, name, docs.SESSION_ID))
    tap = world.tap(tmp_path / "tap-home")
    f17.chat(world, tap, tmp_path, f"/production pick {name} {number} --keep-customer-text")
    f17.front_door(world, tap, "production", "pick", name, number, "--keep-customer-text")
    f17.front_door(world, tap, "production", "pick", name, number)
    asked = tap.named("O58")
    assert [a.client for a in asked] == ["chat", "cli", "cli"]
    assert [bool(a.json.get("keep_customer_text")) for a in asked] == [True, True, False]
    assert [world.api.get(f"/production-cases/cs-agents-case-{i}").json["case"]["customer_text"] for i in (1, 2, 3)] == ["kept", "kept", "masked"]


@pytest.mark.waits(T4)
def test_pt_66_the_front_doors_forms(world: Any, tmp_path: Path) -> None:
    """PT.66: `poisson production read`, `list [READ]`, `pick READ N` and `forget NAME` print
    their lines and make only their calls."""
    world.trace(**docs.control(world.key))
    paths = [str(p) for p in docs.trace_files(tmp_path / "exports")]
    tap = world.tap(tmp_path / "tap-home")
    said = f17.front_door(world, tap, "production", "read", "langsmith", *paths, "--", *docs.FLAGS)
    assert said.code == 0, said.out + said.err
    assert f"read {READ}: 7 conversations from your traces, 3 did not resolve" in said.flat, said.out
    assert "read by Trace's langsmith reader; " + text.READ_SECOND_LINE in said.flat and f"/production {READ}" in said.flat
    assert "[y/N]" not in said.out
    listed = f17.front_door(world, tap, "production", "list", READ)
    assert f"did not resolve {READ}, newest first" in listed.flat
    number = str(cases.number_of(world, READ, docs.SESSION_ID))
    picked = f17.front_door(world, tap, "production", "pick", READ, number)
    assert f"picked {CASE}" in picked.flat and text.WORDS_NOT_FOUND in picked.flat
    for one in (said, listed, picked):
        for marker in ("sess-PLANTED", docs.NAME, docs.EMAIL, docs.TRACE_ID):
            assert marker not in one.out
    forgot = f17.front_door(world, tap, "production", "forget", CASE)
    assert forgot.code == 0 and not cases.case_folder(world).exists()
    assert tap.named("forget_case") and not tap.named("forget_read")
    f17.front_door(world, tap, "production", "forget", READ)
    assert tap.named("forget_read") and world.reads() == []
    assert all(s.client == "cli" for s in tap.calls()) and tap.named("O20", "O24") == []


@pytest.mark.waits(T4)
def test_pt_66_plan_pin_production_plans_and_starts_nothing(world: Any, tmp_path: Path) -> None:
    """PT.66: `/plan pin --production … --scenario …` plans; the pin plan's lines are
    printed."""
    case = cases.pick(world, tmp_path)
    tap = world.tap(tmp_path / "tap-home")
    said = f17.chat(world, tap, tmp_path, f"/plan pin --production {CASE} --scenario {cases.SCENARIO} --base {world.old_commit} --cap 2.00", "y",
                    f"/plan pin --production {CASE}")
    first, second = tap.named("O20")
    assert first.json["pin_of"] == {"production": CASE, "scenario": cases.SCENARIO, "base": world.old_commit} and first.json["cap_usd"] == "2.00"
    assert second.json["pin_of"] == {"production": CASE}
    flat = said.flat
    # The estimate is the two sides' measured price.
    two = text.usd(f17.measured_usd(world, cases.SCENARIO) * 2)
    assert f"a pinned test from production for cs-agents on this machine, 2 conversations, ~{two}, cap $2.00" in flat, said.out
    assert f"plays {CASE}'s 3 customer turns, from your production traces" in flat
    assert f"decides {text.DECIDES}" in flat and f"sends {text.SENDS_MASKED}" in flat
    assert text.REASONS["no_scenario"] in flat
    assert tap.named("O24") == [] and world.calls() == []      # a trial is a call


@pytest.mark.parametrize("success", ["completed", "order_placed"])
def test_pin_fix_takes_the_recording_that_ended_in_the_declared_success(worlds: Any, tmp_path: Path, success: str) -> None:
    """`[outcomes] success` in the setup names the outcome a recording must have ended in."""
    world, tap = with_fix(worlds, tmp_path, FIXED, NOT_RESOLVED)
    fix = fix_record(world, [FIXED, NOT_RESOLVED])
    for one in fix["recorded"]:
        one["outcome"] = success if one["outcome"] == "resolved" else one["outcome"]
    tap.standins[("GET", f"/fixes/{FIX}")] = fix
    tap.standins[("GET", "/systems/cs-agents/setup")] = {"schema": "poisson.api.setup/1", "parsed": {"outcomes": {"success": success}}}
    f17.chat(world, tap, tmp_path, f"/pin {FIX}")
    [asked] = tap.named("O51")
    assert asked.json == {"from": FIX, "scenario": SCENARIO, "seed": SEED}, asked.json
