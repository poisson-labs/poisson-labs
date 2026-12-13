"""A production conversation played again: the played customer, production's tool answers, how a
tool call is read, the gateway's report. F11.43 to F11.47 and F11.67.

The recorder is reached through F15's seam with F17's keywords: `script` is a case's `{turns,
tool_calls: [{name, arguments, result, occurrence}]}`, and `close()` returns the report F17's pin
job copies.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import f11_format as fmt
import f11_system as system
from f11_support import CUSTOMER_PROMPT, by_role
from f11_hosts import reply_text

pytestmark = pytest.mark.recorder

CASE = "cs-agents-case-1"
TURN_MARK = "PLANTED-TURN-TEXT-a1"
RESULT_MARK = "PLANTED-RESULT-TEXT-b2"


def conversation(model: str = system.CUSTOMER_MODEL, **more: Any) -> dict:
    return {"conversation": {"turn_target": "agent.app:turn", "horizon": 6, "simuser_model": model, **more},
            "t_unit": "turns", "horizon": 6,
            "scenarios": [{"id": "order-status", "input": "The scenario's own opening line", "persona": "A shopper.", "goal": "Find the order."}],
            "rules": [{"outcome": "resolved", "when": "turns_at_most", "value": 6}]}


def customer_ends(bench: Any, *replies: str) -> None:
    """Script the simulated customer's own model: these replies, then `[DONE]`."""
    waiting = list(replies)

    def say(got: Any) -> str:
        doc = got.json
        prompt = doc.get("system") or doc["messages"][0]["content"]
        if str(prompt).startswith(CUSTOMER_PROMPT):
            return waiting.pop(0) if waiting else "[DONE]"
        return "reply to: " + str(doc["messages"][-1]["content"])

    bench.provider.say = say


# ---------------------------------------------------------------- F11.43, F11.67: the played customer

@pytest.mark.parametrize("model", (system.CUSTOMER_MODEL, system.CUSTOMER_MODEL_ANTHROPIC))
def test_f11_43_every_customer_turn_is_the_scripts_and_the_customers_model_is_not_called(benches: Any, model: str) -> None:
    """F11.43, F11.67: in a production pin's job the conversation opens with the script's
    first turn, not the scenario's input; every `user` request is answered from the script, in
    the answer shape of the customer's provider; the customer's own model receives nothing;
    after the last turn the answer is `[DONE]`."""
    bench = benches(**conversation(model))
    script = {"case": CASE, "turns": [f"My order never came {TURN_MARK}", "Thank you."], "tool_calls": []}
    session = bench.record(scenarios=["order-status"], cap_usd="1.00", script=script)
    ran = bench.sweep(session)
    report = bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    agent, customer = by_role(bench)
    assert customer == [], "a played customer's turn was forwarded to the customer's model"
    assert [g.json["messages"][-1]["content"] for g in agent] == script["turns"]
    assert ran.row("order-status")["t"] == 2.0
    header, exchanges = bench.tape("order-status")
    assert tuple(header) == (*fmt.HEADER_KEYS, "opening") and header["opening"] == script["turns"][0]
    user = [e for e in exchanges if e["namespace"] == "user"]
    assert [reply_text(fmt.unb64(e["response_body"])) for e in user] == ["Thank you.", "[DONE]"]
    assert all(e["status"] == 200 for e in user)
    assert user[0]["path"] == ("v1/messages" if model.startswith("claude-") else "v1/chat/completions")
    assert report["turns"] == {"played": 2, "ran_out": True}
    assert report["tool_calls"] == {"from_production": 0, "forwarded": 0, "not_asked": 0}


def test_f11_67_a_pins_tape_replays_with_no_script(benches: Any) -> None:
    """F11.67: the tape's header keeps the opening, so a replay of the pin with no script opens
    the same way and has zero misses."""
    bench = benches(**conversation())
    script = {"case": CASE, "turns": ["My order never came", "Thank you."], "tool_calls": []}
    session = bench.record(scenarios=["order-status"], script=script)
    first = bench.sweep(session)
    bench.close(session)
    received = bench.provider.count()
    again = bench.gateway("replay")
    ran = bench.sweep(again, pair_with=first.run_id)
    bench.close(again)
    report = bench.json("replay.json")
    assert ran.outcomes == first.outcomes == {("order-status", 0): "resolved"}, (ran.rows, ran.stderr)
    assert ran.row("order-status")["t"] == first.row("order-status")["t"] == 2.0
    assert report["misses"] == [] and report["unconsumed"] == []
    assert bench.provider.count() == received


def test_f11_43_a_script_longer_than_the_conversation_has_not_run_out(benches: Any) -> None:
    """F11.43: `played` counts the script's turns that were given, and `ran_out` is whether the
    customer was asked after the last of them."""
    bench = benches(**{**conversation(), "horizon": 2, "conversation": {"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL}})
    script = {"case": CASE, "turns": ["One", "Two", "Three"], "tool_calls": []}
    session = bench.record(scenarios=["order-status"], script=script)
    ran = bench.sweep(session)
    report = bench.close(session)
    assert not ran.errored, ran.rows
    assert report["turns"] == {"played": 2, "ran_out": False}
    assert bench.json("played.json")["turns"] == {"in_script": 3, "played": 2, "ran_out": False}


# ---------------------------------------------------------------- F11.44 to F11.46: production's tool answers

STEPS = "; ".join([
    'mcp lookup_order {"items": [1, 2], "order": "8"}',          # a value differs from the script's call: forwarded
    'mcp lookup_order {"items": [1, 2], "order": "7"}',          # the script's call, its keys in another order: from production
    'mcp lookup_order {"items": [1, 2], "order": "7"}',          # the same again: its occurrence is used, so forwarded
    'rest issue_refund { "order" :  "7" }',                      # a REST tool, white space apart: from production
    'rest issue_refund {"order":"7"}',                           # its second occurrence: from production
    'rest issue_refund {"order":"7"}',                           # its third: forwarded
    "orders 7",                                                  # a request no rule reads as a tool call: forwarded
    "odd",                                                       # a body that is not JSON is no tool call: forwarded
])
TOOL_CALLS = [
    {"name": "lookup_order", "arguments": {"order": "7", "items": [1, 2]}, "result": {"status": "lost", "note": RESULT_MARK}, "occurrence": 0},
    {"name": "never_asked", "arguments": {}, "result": "a plain text result", "occurrence": 0},
    {"name": "issue_refund", "arguments": {"order": "7"}, "result": {"refunded": True}, "occurrence": 0},
    {"name": "issue_refund", "arguments": {"order": "7"}, "result": {"refunded": False}, "occurrence": 1},
    {"name": "odd", "arguments": None, "result": "never to be given: the request's body is not JSON", "occurrence": 0},
]


def played_tools(benches: Any) -> tuple[Any, Any, Any]:
    bench = benches(**conversation())
    script = {"case": CASE, "turns": [STEPS], "tool_calls": TOOL_CALLS}
    session = bench.record(scenarios=["order-status"], script=script)
    ran = bench.sweep(session)
    report = bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    return bench, ran, report


def test_f11_44_a_matching_tool_request_is_answered_from_production_and_no_other(benches: Any) -> None:
    """F11.44, F11.45: a tool request whose name and arguments match a script's call,
    by occurrence, is answered with its result and not forwarded. One that matches none, matches
    a call already used, or differs in a value, is forwarded unchanged. Arguments compare as
    canonical JSON. An MCP call is read by `params.name` and `params.arguments`, a REST tool by
    its path's last segment and its body; a body that is not JSON, or a request no rule reads,
    is no tool call."""
    bench, ran, _ = played_tools(benches)
    mcp, rest = ran.held("mcp"), ran.held("rest")
    assert json.loads(mcp[0]["body"]).get("from") == bench.tools.FROM_HOST, "a call that differs in a value was answered from production"
    assert json.loads(mcp[1]["body"]) == TOOL_CALLS[0]["result"], "production's answer was not given"
    assert json.loads(mcp[2]["body"]).get("from") == bench.tools.FROM_HOST, "a script call already used was given again"
    assert [json.loads(r["body"]) for r in rest[:2]] == [{"refunded": True}, {"refunded": False}]
    assert json.loads(rest[2]["body"])["from"] == bench.tools.FROM_HOST
    assert (mcp[1]["status"], mcp[1]["content_type"].split(";")[0]) == (200, "application/json")
    assert [g.route for g in bench.tools.got] == ["/mcp", "/mcp", "/tools/issue_refund", "/orders/7", "/odd"]
    assert bench.tools.got[0].json["params"] == {"name": "lookup_order", "arguments": {"items": [1, 2], "order": "8"}}
    assert bench.tools.got[4].body == b"not json at all \xff"
    assert json.loads(ran.held("odd")[0]["body"])["from"] == bench.tools.FROM_HOST, "a body that is not JSON was read as a tool call"


def test_f11_46_the_gateways_report_counts_what_was_played(benches: Any) -> None:
    """F11.46: `played.json` is `poisson.lab.played/1` with exactly its four keys; its
    counts equal what the stand-in hosts received and what the gateway answered; it holds no
    text of the script and no key."""
    bench, _, report = played_tools(benches)
    played = bench.json("played.json")
    assert tuple(played) == fmt.PLAYED_KEYS and played["schema"] == fmt.PLAYED_SCHEMA and played["case"] == CASE
    assert tuple(sorted(played["turns"])) == tuple(sorted(fmt.PLAYED_TURNS))
    assert tuple(sorted(played["tool_calls"])) == tuple(sorted(fmt.PLAYED_TOOLS))
    assert played["turns"] == {"in_script": 1, "played": 1, "ran_out": True}
    assert played["tool_calls"] == {"in_script": 5, "from_production": 3, "forwarded": 5, "not_asked": 2}
    assert played["tool_calls"]["forwarded"] == bench.tools.count()
    assert report["tool_calls"] == {"from_production": 3, "forwarded": 5, "not_asked": 2}
    assert report["turns"] == {"played": 1, "ran_out": True}
    raw = (bench.job / "played.json").read_bytes()
    for marker in (RESULT_MARK, "lookup_order", "mcp ", "a plain text result", "never to be given", *bench.keys.values()):
        assert marker.encode() not in raw, f"played.json holds {marker!r}"
    _, exchanges = bench.tape("order-status")
    tools = [e for e in exchanges if e["namespace"] == "tool"]
    assert len(tools) == 8, "an answer from production was left off the tape"
    assert json.loads(fmt.unb64(tools[1]["response_body"])) == TOOL_CALLS[0]["result"]


# ---------------------------------------------------------------- F11.47: any other job

def test_f11_47_in_any_other_job_every_request_reaches_its_host(benches: Any) -> None:
    """F11.47: in a job that is no production pin's, with a script planted in the
    job's folder and in the lab's home, every request reaches the stand-in provider or the tool
    host and no answer comes from anywhere else."""
    bench = benches(**{**conversation(), "scenarios": [{"id": "order-status", "input": 'mcp lookup_order {"order": "7", "items": [1, 2]}',
                                                        "persona": "A shopper.", "goal": "Find the order."}]})
    script = {"case": CASE, "turns": ["A turn from production"], "tool_calls": TOOL_CALLS}
    for place in (bench.job / "script.json", bench.home / "production" / "cases" / CASE / "script.json"):
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(json.dumps(script), encoding="utf-8")
    customer_ends(bench, "And where is it now?")
    session = bench.record(scenarios=["order-status"])
    ran = bench.sweep(session)
    report = bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    agent, customer = by_role(bench)
    assert len(customer) == 2, "the simulated customer's own model was not asked"
    assert [g.json["messages"][-1]["content"] for g in agent] == ["And where is it now?"]
    assert json.loads(ran.held("mcp")[0]["body"])["from"] == bench.tools.FROM_HOST, "a script was consulted in a job that is no pin's"
    assert bench.tools.count() == 1
    assert report is None and not (bench.job / "played.json").exists()
    header, exchanges = bench.tape("order-status")
    assert tuple(header) == fmt.HEADER_KEYS
    assert [e["namespace"] for e in exchanges] == ["tool", "user", "agent", "user"]
