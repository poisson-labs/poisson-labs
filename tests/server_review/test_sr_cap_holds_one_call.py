"""A live plan is ready only under a cap that can hold one call: the gateway holds each call's
worst case before it is sent, so a cap below one call's hold stops the run before its first call."""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import f11_support as s
import f11_system as system

PRICES = "poisson_labs.tape._prices"


def hold_of(limit: int | None = None) -> Decimal:
    """What a plan counts as held for one call: its output limit (the model's maximum with
    none), and a request of the size a plan allows for where it knows none of the agent's."""
    prices = importlib.import_module(PRICES)
    row = prices.price_row(system.MODEL)
    tokens = limit if limit is not None else prices.max_output(row)
    return max(prices.worst_case(prices.REQUEST_ALLOWANCE_BYTES, tokens, row, kept) for kept in (None, "30m", "12h"))


def test_a_live_plan_whose_cap_is_below_one_calls_hold_is_not_ready_and_says_what_would_fit(world: Any) -> None:
    """A live smoke under a cap below what is held for one call to its model that names no
    output limit: the plan is not ready, `cap_under_hold`, before anyone approves it. Its
    sentence names the model, the hold, the model's maximum output it is the cost of, and a cap
    that would fit, and says an output limit on the agent's calls lowers the hold. Starting it
    starts nothing and sends nothing."""
    hold = hold_of()
    assert Decimal("0.06") < hold < Decimal("0.07"), hold
    since = world.provider.count()
    plan = world.planned(kind="smoke", cap_usd="0.05")
    told = plan["not_ready"] or {}
    assert plan["ready"] is False and told.get("reason") == "cap_under_hold", (plan["ready"], told)
    sentence = told["sentence"]
    for part in (system.MODEL, "$0.07", "32,768", "output limit", "$0.05"):
        assert part in sentence, (part, sentence)
    assert told["names"] == [system.MODEL] and Decimal(told["held_usd"]) == hold and told["output_limit"] is None, told
    assert Decimal(told["fits_usd"]) >= hold and f"${told['fits_usd']}" in sentence, told
    assert told["next"] == f"poisson approve {plan['name']} --cap <amount>", told["next"]
    started = world.start(plan["name"])
    assert started.status != 202 and world.provider.count() == since, (started.status, started.json)


def test_a_cap_that_holds_one_call_is_not_held_back(world: Any) -> None:
    """The same smoke under the cap the sentence names is ready."""
    refused = world.planned(kind="smoke", cap_usd="0.05")
    plan = world.planned(kind="smoke", cap_usd=refused["not_ready"]["fits_usd"])
    assert plan["ready"] is True, plan["not_ready"]


def test_a_plan_on_recorded_replies_is_held_to_no_call(world: Any) -> None:
    """A replay sends no call, so nothing is held for one: its plan is ready under a cap below
    any call's hold."""
    world.baseline(scenarios=["order-status"])
    _, recorded = world.compare(scenarios=["order-status"], record=True)
    assert recorded["status"] == "done", recorded
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=["order-status"], cap_usd="0.01")
    assert plan["ready"] is True, plan["not_ready"]


def test_the_gateway_writes_down_the_output_limit_each_call_named(bench: Any) -> None:
    """Each call of a conversation's line carries the output limit its request named, `null`
    for one that named none: what a later plan reads to know what one call holds."""
    session = bench.gateway("live", cap_usd="5.00")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "with a limit", max_tokens=256).status == 200
    assert wire.chat("agent", "with none").status == 200
    wire.close()
    bench.close(session)
    lines = [json.loads(line) for line in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [call.get("output_limit", "absent") for call in lines[0]["calls"]] == [256, None], lines[0]["calls"]


def _line(model: str, limits: list[Any], at: str) -> dict[str, Any]:
    calls = [{"namespace": "agent", "model": model, "usage": None, **({} if limit == "absent" else {"output_limit": limit})} for limit in limits]
    calls.append({"namespace": "user", "model": "gpt-4.1-mini", "usage": None, "output_limit": None})
    return {"side": "new", "scenario": "order-status", "agent_model": model, "calls": calls, "at": at}


def test_a_plan_is_held_to_the_limit_the_agents_finished_calls_named(tmp_path: Path) -> None:
    """When every call the agent made to its model in this system's finished conversations
    named an output limit, one call's hold is the cost of the largest of those limits; when
    one named none, or was written before limits were kept, it is the model's maximum output."""
    prices = importlib.import_module(PRICES)

    def job(name: str, lines: list[dict[str, Any]]) -> tuple[str, Path]:
        folder = tmp_path / name
        folder.mkdir()
        (folder / "conversations.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
        return name, folder

    at, made = "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z"
    named = job("named", [_line(system.MODEL, [256, 1024], at), _line("another-model", [None], at)])
    assert prices.named_limit([named], agent_model=system.MODEL, made_at=made) == 1024
    for word, limits in (("none", [256, None]), ("older", [256, "absent"])):
        assert prices.named_limit([named, job(word, [_line(system.MODEL, limits, at)])], agent_model=system.MODEL, made_at=made) is None, word
    assert prices.named_limit([job("empty", [])], agent_model=system.MODEL, made_at=made) is None
    assert prices.named_limit([job("old", [_line(system.MODEL, [256], "2026-10-01T00:00:00Z")])], agent_model=system.MODEL, made_at=made) is None
    calls = importlib.import_module("poisson_labs.server._calls")
    assert calls.cap_under_hold("0.05", None, [system.MODEL], {system.MODEL: 1024}, "p") is None
    told = calls.cap_under_hold("0.001", "0.0004", [system.MODEL], {system.MODEL: 1024}, "p")
    assert told is not None and told["reason"] == "cap_under_hold" and told["output_limit"] == 1024, told
    assert Decimal(told["held_usd"]) == hold_of(1024) and "1,024" in told["sentence"] and system.MODEL in told["sentence"], told
    assert calls.cap_under_hold("0.05", None, ["a-model-with-no-row"], {}, "p") is None
