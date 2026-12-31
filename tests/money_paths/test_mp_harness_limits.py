"""The harness names an output limit on every model call it makes itself, on both routes, and a
recording made before it did still replays.

The harness makes two kinds of call: the simulated customer's, and a judge's. A call's limit is
what the gateway holds for it against the cap, so a small cap holds a small call. The limit is a
field of the request, and a recorded request is found by all of its fields: a conversation
recorded without it is found all the same.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, Mapping

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from test_f11_record import EXTRAS, JUDGE_ASK, ONE, metric

SHOPPER = [{"id": "order-status", "input": "alpha", "persona": "A shopper.", "goal": "Get help."}]
#: A priced model whose own maximum is far above what a customer or a judge needs.
LARGE = "gpt-5.1"
CHAT = "v1/chat/completions"


def limits() -> dict[str, int]:
    return {"user": importlib.import_module("poisson_labs.harness.simuser").CUSTOMER_MAX_COMPLETION_TOKENS,
            "judge": importlib.import_module("poisson_labs.harness.adapters").JUDGE_MAX_COMPLETION_TOKENS}


def bench_of(benches: Any, model: str) -> Any:
    """A conversation of three turns whose customer and judge are both on `model`."""
    bench = benches(conversation={"turn_target": "agent.app:turn", "horizon": 3, "simuser_model": model}, t_unit="turns", horizon=3,
                    scenarios=SHOPPER, rules=[{**metric(), "model": model}, *system.default_rules()])
    bench.provider.say = says
    return bench


def says(got: Any) -> str:
    text = got.body.decode()
    if JUDGE_ASK in text:
        return "0.9"
    return "and one thing more" if s.CUSTOMER_PROMPT in text else "reply to: fine"


def ran_on(bench: Any, session: Any, **how: Any) -> Any:
    found = str(Path(s.lab().__file__).resolve().parents[1])
    ran = bench.sweep(session, ONE, **how, env={"PYTHONPATH": ":".join([str(s.SITE), str(EXTRAS), found])})
    bench.close(session)
    return ran


def of_harness(bench: Any) -> dict[str, list[dict[str, Any]]]:
    """The bodies the provider was sent by the customer and by the judge."""
    out: dict[str, list[dict[str, Any]]] = {"user": [], "judge": []}
    for got in bench.provider.got:
        text = got.body.decode()
        if JUDGE_ASK in text:
            out["judge"].append(got.json)
        elif s.CUSTOMER_PROMPT in text:
            out["user"].append(got.json)
    return out


@pytest.mark.parametrize(("model", "field"), [(system.CUSTOMER_MODEL, "max_completion_tokens"), (LARGE, "max_completion_tokens"),
                                              (system.CUSTOMER_MODEL_ANTHROPIC, "max_tokens")])
def test_the_customers_and_the_judges_calls_name_a_limit_on_both_routes(benches: Any, model: str, field: str) -> None:
    bench = bench_of(benches, model)
    ran = ran_on(bench, bench.gateway("live"))
    assert None not in ran.outcomes.values(), [row.get("error") for row in ran.rows]
    sent = of_harness(bench)
    assert len(sent["user"]) == 2 and len(sent["judge"]) == 1, sent
    others = {"max_tokens", "max_completion_tokens", "max_output_tokens"} - {field}
    for body in (*sent["user"], *sent["judge"]):
        assert isinstance(body.get(field), int) and body[field] > 0 and not others & set(body), sorted(body)
    if field == "max_completion_tokens":
        assert {body[field] for body in sent["user"]} == {limits()["user"]} and sent["judge"][0][field] == limits()["judge"]
    [line] = [json.loads(one) for one in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(isinstance(call["output_limit"], int) for call in line["calls"] if call["namespace"] != "agent"), line["calls"]


def test_every_model_of_the_table_can_be_asked_for_that_much() -> None:
    """A provider refuses a request that asks for more output than its model gives."""
    rows = [row for row in importlib.import_module("poisson_labs.model").prices() if row["provider"] == "openai"]
    assert rows and max(limits().values()) <= min(int(row["max_output_tokens"]) for row in rows)


def test_a_cap_that_holds_the_customers_and_the_judges_limit_runs_the_conversation(benches: Any) -> None:
    """The customer and the judge are on a model whose own maximum costs more than the whole
    cap. Each call is held at the limit it names, so the run ends whole."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    row = prices.price_row(LARGE)
    cap = "0.90"
    assert prices.worst_case(0, prices.max_output(row), row) > prices.Decimal(cap)
    bench = bench_of(benches, LARGE)
    session = bench.gateway("live", cap_usd=cap)
    ran = ran_on(bench, session)
    assert session.refused_call is None, session.refused_call
    assert None not in ran.outcomes.values(), [row.get("error") for row in ran.rows]


# ---------------------------------------------------------------- recordings made before

def as_recorded_before(bench: Any) -> int:
    """Each tape's customer's and judge's requests as they were sent before the harness named a
    limit: without the field, each under the key of the request it then was. Gives how many."""
    changed = 0
    for tape in bench.tapes():
        header, exchanges = fmt.read_tape(tape)
        for one in exchanges:
            body = json.loads(fmt.unb64(one["request_body"]))
            if one["namespace"] in ("user", "judge") and body.pop("max_completion_tokens", None) is not None:
                raw = json.dumps(body).encode()
                one.update(request_body=fmt.b64(raw), key=fmt.request_key(one["namespace"], "POST", CHAT, raw))
                changed += 1
        fmt.write_tape(tape, header, exchanges)
    return changed


def replayed(bench: Any, first: Any) -> tuple[Any, Mapping[str, Any]]:
    since = bench.provider.count()
    ran = ran_on(bench, bench.gateway("replay"), name="again", pair_with=first.run_id)
    assert bench.provider.count() == since, "a replay sent a request to a provider"
    return ran, bench.json("replay.json")


@pytest.mark.parametrize("before", [False, True], ids=["recorded now", "recorded before"])
def test_a_recording_replays_whether_or_not_it_names_the_limit(benches: Any, before: bool) -> None:
    bench = bench_of(benches, system.CUSTOMER_MODEL)
    first = ran_on(bench, bench.record())
    assert None not in first.outcomes.values(), [row.get("error") for row in first.rows]
    if before:
        assert as_recorded_before(bench) == 3
    again, report = replayed(bench, first)
    assert again.outcomes == first.outcomes, [row.get("error") for row in again.rows]
    assert (report["misses"], report["unconsumed"], report["judge_served"]) == ([], [], True), report


def test_only_the_limit_is_looked_past(benches: Any) -> None:
    """A recorded customer's request that differs in anything else is still not this request,
    and an agent's request is found by all of its fields, a limit of its own among them."""
    bench = bench_of(benches, system.CUSTOMER_MODEL)
    ran_on(bench, bench.record())
    as_recorded_before(bench)
    [tape] = bench.tapes()
    header, exchanges = fmt.read_tape(tape)
    first = next(one for one in exchanges if one["namespace"] == "user")
    ask = json.loads(fmt.unb64(first["request_body"]))
    agent = json.loads(fmt.unb64(exchanges[0]["request_body"]))
    wire = s.Wire(bench.gateway("replay"))
    wire.open("order-status", seed=header["seed"], config_hash=header["config_hash"])

    def asked(namespace: str, body: Mapping[str, Any]) -> int:
        return wire.send("POST", f"{namespace}/{CHAT}", json.dumps(body).encode()).status

    limit = {"max_completion_tokens": limits()["user"]}
    assert asked("user", {**ask, **limit, "temperature": 1}) == 404
    assert asked("user", {**ask, **limit, "messages": ask["messages"][:1]}) == 404
    assert asked("agent", {**agent, **limit}) == 404
    assert asked("agent", agent) == 200
    assert asked("user", {**ask, **limit}) == 200
    assert asked("user", {**ask, **limit}) == 404, "one recorded answer was given twice"


# ---------------------------------------------------------------- an answer the limit cut before a word

def cut_short(body: Mapping[str, Any]) -> bytes:
    return json.dumps({"id": "chatcmpl-cut", "object": "chat.completion", "created": 1, "model": body.get("model"),
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": ""}, "finish_reason": "length"}],
                       "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}}).encode()


@pytest.mark.parametrize("whose", ["user", "judge"])
def test_an_answer_with_no_words_at_the_limit_is_never_the_agents(benches: Any, whose: str) -> None:
    """A model that thinks may reach the limit before it says a word. The conversation is then
    given no outcome, and says why: the agent is not sent an empty message, nor judged by one."""
    from f11_hosts import Answer

    bench = bench_of(benches, system.CUSTOMER_MODEL)
    sign = {"user": s.CUSTOMER_PROMPT, "judge": JUDGE_ASK}[whose]
    bench.provider.fail = lambda got: Answer(200, chunks=[cut_short(got.json)]) if sign in got.body.decode() else None
    ran = ran_on(bench, bench.gateway("live"))
    [row] = ran.rows
    who = {"user": "the simulated customer's call", "judge": "the judge's call"}[whose]
    assert row["outcome"] is None and f"{who} on {system.CUSTOMER_MODEL} reached its output limit of {limits()[whose]:,} tokens " \
        "before it said anything" in str(row["error"]), row
