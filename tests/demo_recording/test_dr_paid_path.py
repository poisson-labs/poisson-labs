"""The recording's paid path when a reply or a provider goes wrong, and who holds the cap.

- A conversation the agent's provider failed (a 500 on its first turn, a connection dropped on
  its second) is left out: counted apart from the agent's, named in the job's log with the
  reason, kept on no tape. The rest of the side is recorded and replayed, and the gates pass.
- An agent turn that says nothing is shown to the customer's model as one fixed line, and the
  conversation goes on and is taped as any other.
- The cap is the gateway's. A side's sweep is not given Prove's `--max-cost`, so a priced side
  whose share of the cap is under Prove's own figure for it still starts and runs; and a sweep
  Prove says it stopped at its own cap is read as a cap stop.

Every provider here is scripted on loopback and nothing is paid for.
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from typing import Any

import pytest

pytestmark = pytest.mark.server

#: The line the customer's model is shown for an agent turn that said nothing, word for word.
NO_REPLY = "[The agent sent no reply.]"
#: The booking each scenario's opening names.
BOOKING = {"refund_request": "QF7K2", "irregular_ops": "MT4X9", "baggage_claim": "ZB1R6"}
FOLLOW_UP = "Is there anything else I need to do?"
#: Which conversation of a scenario, counted from 1 as the provider meets them, goes wrong and how.
FAILS = {("refund_request", 4): "answers_500", ("irregular_ops", 6): "drops_turn_2"}
SAYS_NOTHING = {("baggage_claim", 3): "says_nothing"}


def support() -> Any:
    import dr_support

    return dr_support


def run(world: Any, **how: Any) -> Any:
    import dr_read

    return dr_read.run_once(world, **how)


class _Dropped(Exception):
    """Raised inside the scripted provider: the connection closes with nothing sent."""


def script(world: Any, wrong: dict[tuple[str, int], str]) -> dict[str, Any]:
    """Lay `wrong` over the scripted provider. Conversations run one at a time, so the provider
    knows which one a request belongs to: the latest whose first turn it was asked. Gives what
    it saw: the customer's requests of the conversation whose agent said nothing."""
    import kd_provider
    from f11_hosts import Answer

    inner = world.provider._answer
    met: Counter[str] = Counter()
    state: dict[str, Any] = {"now": None, "customer_saw": []}

    def answer(got: Any) -> Any:
        asked = got.json
        messages = asked["messages"]
        if messages[0]["content"].startswith(kd_provider.CUSTOMER):
            how = wrong.get(state["now"])
            if how == "says_nothing":
                state["customer_saw"].append(messages)
            own = len([m for m in messages if m["role"] == "assistant"])
            if how in ("drops_turn_2", "says_nothing") and own == 1:
                return _reply(asked, FOLLOW_UP)
            return inner(got)
        users = [m["content"] for m in messages if m["role"] == "user"]
        if len(messages) == 2:
            scenario = next(name for name, booking in BOOKING.items() if booking in users[0])
            met[scenario] += 1
            state["now"] = (scenario, met[scenario])
        how = wrong.get(state["now"])
        if how == "answers_500":
            return Answer(500, chunks=[json.dumps({"error": {"type": "server_error", "message": "the provider is down"}}).encode()])
        if how == "drops_turn_2" and len(users) == 2:
            raise _Dropped
        said = inner(got)
        if how == "says_nothing" and len(users) == 1 and b'"tool_calls"' not in said.body:
            return _reply(asked, "")
        return said

    def _reply(asked: dict, text: str) -> Any:
        doc = {"id": "chatcmpl-fixture", "object": "chat.completion", "created": 1, "model": asked.get("model"),
               "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
               "usage": kd_provider.USAGE}
        return Answer(chunks=[json.dumps(doc).encode()])

    world.provider._answer = answer
    world.provider._server.handle_error = lambda *args: None          # a dropped connection is meant
    return state


def left_out_lines(rec: Any) -> list[str]:
    return [line for line in rec.log if "left out" in line.lower()]


# ---------------------------------------------------------------- a provider that fails

def test_dr_a_recording_leaves_out_what_the_provider_failed_and_replays_the_rest(world: Any) -> None:
    """A 500 on the first turn of one base conversation and a dropped connection on the second
    turn of another: both are left out with the reason and neither is taped; every other
    conversation is recorded and replayed, and gates 1 to 4 pass."""
    dr = support()
    script(world, FAILS)
    rec = run(world)
    assert rec.error is None and rec.job is not None, rec.error
    base_run = rec.block["sides"]["base"]["run"]
    rows = rec.rows[base_run]
    errored = {r["config"]["scenario"]: str(r["error"]) for r in rows if r["outcome"] is None}
    assert len(rows) == len(dr.SCENARIOS) * dr.REPLICATES and len([r for r in rows if r["outcome"] is None]) == 2
    assert set(errored) == {"refund_request", "irregular_ops"}, errored
    assert errored["refund_request"].startswith("ProviderFailed") and "HTTP 500" in errored["refund_request"]
    assert errored["irregular_ops"].startswith("ProviderFailed") and "did not answer" in errored["irregular_ops"]
    assert "app_error" not in {r["outcome"] for r in rows}, "a provider's failure was counted against the agent"

    # counted apart from the agent's, and named in the job's log with the reason
    assert rec.job["progress"]["failed_not_agent"] == 2, rec.job["progress"]
    lines = left_out_lines(rec)
    assert len(lines) == 2, rec.log
    assert any("refund_request" in line and "HTTP 500" in line for line in lines), lines
    assert any("irregular_ops" in line and "did not answer" in line for line in lines), lines

    # neither is taped; every other conversation of the side is
    taped = Counter(h["scenario"] for h in rec.heads("base"))
    assert taped == {"refund_request": dr.REPLICATES - 1, "irregular_ops": dr.REPLICATES - 1, "baggage_claim": dr.REPLICATES}, taped
    assert len(rec.heads("change")) == len(dr.SCENARIOS) * dr.REPLICATES
    held = [json.loads(line) for line in (rec.folder / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert Counter(line["scenario"] for line in held if line["side"] == "base") == taped

    # nothing was asked twice
    assert len([g for g in world.provider.got if g.status == 500]) == 1, "the call the provider answered 500 was asked again"

    # the rest is replayed with nothing missing, and the gates pass
    assert len(rec.replays) == 4, "the four replays did not all run"
    report = json.loads((rec.folder / "replay.json").read_text(encoding="utf-8"))
    assert report["misses"] == [] and report["unconsumed"] == [], report
    gates = rec.block["gates"]
    assert all(gates[n]["passed"] is True for n in ("1", "2", "3", "4")), gates


def test_dr_a_recording_with_conversations_left_out_ships_with_the_tapes_it_has(world: Any, tmp_path: Any) -> None:
    """Two base conversations are left out. Every gate passes, so the job ends done and
    `demo.json` is written: the same eleven keys, `replicates` the plan's, each side's count and
    list the tapes that side has. The keyless demo's own checks hold of the job's files."""
    import shutil

    import kd_wheel

    from poisson_labs.demo_recording import check_demo

    dr = support()
    script(world, FAILS)
    rec = run(world)
    job = rec.ended("done")
    assert job["progress"]["failed_not_agent"] == 2 and len(left_out_lines(rec)) == 2
    assert rec.demo_path.is_file(), "every gate passed and no demo.json was written"
    doc = json.loads(rec.demo_path.read_text(encoding="utf-8"))
    whole = len(dr.SCENARIOS) * dr.REPLICATES
    assert tuple(doc) == kd_wheel.MANIFEST_KEYS, list(doc)
    assert doc["replicates"] == dr.REPLICATES and doc["scenarios"] == list(dr.SCENARIOS)
    assert doc["sides"]["base"]["count"] == len(doc["sides"]["base"]["tapes"]) == len(rec.tapes("base")) == whole - 2
    assert doc["sides"]["change"]["count"] == len(doc["sides"]["change"]["tapes"]) == len(rec.tapes("change")) == whole

    root = tmp_path / "demo"
    root.mkdir()
    shutil.copy(rec.demo_path, root / "demo.json")
    shutil.copytree(rec.folder / "tapes", root / "tapes")
    shutil.copytree(rec.folder / "change", root / "change")
    for check in (kd_wheel.check_kd_3, kd_wheel.check_kd_4, kd_wheel.check_kd_5, kd_wheel.check_kd_6, kd_wheel.check_kd_7):
        check(root)
    # the demo's check still refuses a side with no tape of a scenario
    import f11_format as fmt

    for path in kd_wheel.tapes(root, "change"):
        if fmt.read_tape(path)[0]["scenario"] == "baggage_claim":
            path.unlink()
    with pytest.raises(AssertionError):
        kd_wheel.check_kd_5(root)

    # what the read-back still refuses: a scenario with more tapes than replicates, and one with none
    assert check_demo(rec.folder) == []
    copy = tmp_path / "job"
    shutil.copytree(rec.folder, copy)
    (copy / "demo.json").write_text(json.dumps({**doc, "replicates": dr.REPLICATES - 1}), encoding="utf-8")
    assert any("more tapes than replicates" in line for line in check_demo(copy)), "a scenario with more tapes than replicates read back"
    (copy / "demo.json").write_text(json.dumps({**doc, "scenarios": [*doc["scenarios"], "never_recorded"]}), encoding="utf-8")
    assert any("has no tape" in line for line in check_demo(copy)), "a scenario with no tape read back"


# ---------------------------------------------------------------- an agent turn that says nothing

def test_dr_a_turn_that_says_nothing_is_recorded_replayed_and_shipped(world: Any) -> None:
    """One base conversation's agent says nothing on its first turn: the customer's model is
    shown the fixed line and writes again, the conversation is taped with the empty reply as it
    was, every replay finds every reply, the gates pass and `demo.json` is written."""
    import f11_format as fmt

    dr = support()
    saw = script(world, SAYS_NOTHING)
    rec = run(world)
    job = rec.ended("done")
    assert job["progress"]["failed_not_agent"] == 0 and not left_out_lines(rec)
    assert len(saw["customer_saw"]) == 2, "the conversation whose agent said nothing did not go on to a second turn"
    assert saw["customer_saw"][0][-1] == {"role": "user", "content": NO_REPLY}, saw["customer_saw"][0]
    assert all(str(m["content"]).strip() for messages in saw["customer_saw"] for m in messages), "the customer's model was sent empty content"
    assert len(rec.heads("base")) == len(rec.heads("change")) == len(dr.SCENARIOS) * dr.REPLICATES

    empties = 0
    for path in rec.tapes("base"):
        _, exchanges = fmt.read_tape(path)
        if not any(NO_REPLY.encode() in fmt.unb64(e["request_body"]) for e in exchanges if e["namespace"] == "user"):
            continue
        empties += 1
        agent_side = b"".join(fmt.unb64(e["request_body"]) + fmt.unb64(e["response_body"]) for e in exchanges if e["namespace"] == "agent")
        assert NO_REPLY.encode() not in agent_side, "the fixed line was written into the agent's side of the tape"
        said = [json.loads(fmt.unb64(e["response_body"]))["choices"][0]["message"] for e in exchanges if e["namespace"] == "agent"]
        assert any(m.get("content") == "" and not m.get("tool_calls") for m in said), "the tape does not keep the empty reply"
    assert empties == 1

    gates = rec.block["gates"]
    assert all(gates[n]["passed"] is True for n in ("1", "2", "3", "4")), gates
    report = json.loads((rec.folder / "replay.json").read_text(encoding="utf-8"))
    assert report["misses"] == [] and report["unconsumed"] == [], report
    assert rec.demo_path.is_file() and rec.block["demo_json"] is not None, rec.log[-3:]


# ---------------------------------------------------------------- the cap is the gateway's

def test_dr_a_priced_side_runs_under_a_cap_left_below_proves_own_figure(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """After an earlier job, a side is priced at the costliest earlier conversation times its
    conversations: more than the side spends, since not every conversation is the costliest. A
    cap that covers what both sides spend and has room to hold one call of the simulated
    customer's, and that leaves the change side less than Prove's figure for it, runs to its
    end: the gateway holds the cap, and no sweep is given `--max-cost`."""
    # The fixture agent names no output limit and this cap is a few calls' real cost: its model
    # is one with no known maximum output, so its calls leave under that cap.
    __import__("f11_support").no_known_maximum(monkeypatch)
    dr = support()
    # The customer's calls name an output limit, and each is held at it: the answers cost enough
    # here that this room is less than what Prove's figure leaves over.
    costlier(world, 20)
    first = run(world, pilot=True)
    first.ended("done")
    by = {(line["side"], line["namespace"]): Decimal(0) for line in first.ledger}
    for line in first.ledger:
        by[line["side"], line["namespace"]] += Decimal(line["cost_usd"])
    # In the second job the base tree's agent calls cost twice what they did: the base side then
    # spends more than it was priced at, and what is left for the change side is under its figure.
    spent = {"base": 2 * by["base", "agent"] + by["base", "user"], "change": first.spent("change")}
    assert all(amount > 0 for amount in spent.values()), spent
    prices = __import__("f11_support").lab("poisson_labs.tape._prices")
    [customer] = {line["model"] for line in first.ledger if line["namespace"] == "user"}
    room = prices.plan_hold(customer, prices.harness_limit("user", "openai"), prices.CUSTOMER_REQUEST_BYTES)
    cap = spent["base"] + spent["change"] + room
    costlier(world, 2, of_base=True)

    rec = run(world, pilot=True, cap_usd=dr.money(cap))
    assert rec.error is None and rec.plan is not None, rec.error
    priced = (rec.plan_file.get("sides") or rec.plan["sides"])["change"]["cost"]
    figure = Decimal(str(priced["agent_usd"]))
    assert priced["agent_usd_per_rollout"] is not None and figure > 0, "the second job's sides are not priced"
    assert cap - spent["base"] < figure, "the cap left for the change side is not below Prove's figure for it"
    assert cap >= Decimal(str(rec.plan["estimate_usd"])), "the cap is under the plan's estimate: the job would not start"
    job = rec.ended("done")
    assert job["stop_reason"] is None and rec.failed is None, (rec.failed, rec.log[-3:])
    assert rec.spent("change") == spent["change"] and rec.spent("base") == spent["base"]
    change = [s for s in rec.sessions if s["mode"] == "record" and s["side"] == "change"]
    assert len(change) == 1 and Decimal(change[0]["cap_usd"]) == cap - spent["base"], "the change side's gateway does not hold what is left of the cap"
    sweeps = [c for c in rec.commands if "sweep" in c and "--dry-run" not in c]
    assert sweeps and not [c for c in sweeps if "--max-cost" in c], "a side's sweep was given Prove's own cap"


def costlier(world: Any, times: int, *, of_base: bool = False) -> None:
    """From here on, a call is answered with this many times the usage: every call, or those of
    the base tree's agent alone. The change tree's agent is told never to refund, which is how
    the provider tells the two."""
    import kd_provider
    from f11_hosts import Answer

    inner = world.provider._answer

    def answer(got: Any) -> Any:
        said = inner(got)
        system = got.json["messages"][0]["content"]
        if of_base and (system.startswith(kd_provider.CUSTOMER) or "Never issue a refund" in system):
            return said
        doc = json.loads(said.body)
        doc["usage"] = {**doc["usage"], **{key: times * doc["usage"][key] for key in ("prompt_tokens", "completion_tokens", "total_tokens")}}
        return Answer(chunks=[json.dumps(doc).encode()])

    world.provider._answer = answer


STOPS_AT_ITS_OWN_CAP = '''\
import json, pathlib, subprocess, sys
argv = sys.argv[1:]
done = subprocess.run([sys.executable, {standin!r}, *argv], capture_output=True, text=True)
sys.stderr.write(done.stderr)
out, code, mark = done.stdout, done.returncode, pathlib.Path({mark!r})
if argv[:1] == ["sweep"] and "--dry-run" not in argv and code == 0 and not mark.exists():
    doc = json.loads(out)
    doc["stopped_by"] = "max_cost"
    out, code = json.dumps(doc), 3
    mark.write_text("1")
sys.stdout.write(out)
sys.exit(code)
'''


def test_dr_a_sweep_prove_stopped_at_its_own_cap_is_a_cap_stop(world: Any) -> None:
    """Should Prove still stop a sweep at a cap of its own (`stopped_by: "max_cost"`, exit 3),
    the job ends stopped at the cap, as when the gateway stops it: never as a failure."""
    dr = support()
    wrapper = world.tools.folder / "stops_at_its_own_cap.py"
    wrapper.write_text(STOPS_AT_ITS_OWN_CAP.format(standin=str(dr.PROVE), mark=str(world.tools.folder / "stopped-once")), encoding="utf-8")
    shim = world.tools.bin / "poisson-prove"
    shim.write_text(shim.read_text(encoding="utf-8").replace(str(dr.PROVE), str(wrapper)), encoding="utf-8")
    assert str(wrapper) in shim.read_text(encoding="utf-8")
    rec = run(world, pilot=True)
    job = rec.ended("stopped")
    assert job["stop_reason"] == "cap", (job, rec.log[-3:])
    assert rec.failed is None, "a cap stop is written down as a failure"
    assert len(rec.sides) == 1, "the change side ran after Prove stopped the base side at its cap"
    assert rec.heads("base"), "what had finished was not sealed"
