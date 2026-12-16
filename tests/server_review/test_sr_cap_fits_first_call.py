"""The cap a plan names when its own cap cannot hold one call is one the first call fits under:
what is held for a call counts its request as well as its output limit, so the figure a plan
gives counts a request too."""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import f11_system as system

PRICES = "poisson_labs.tape._prices"
#: A model whose maximum output costs a whole number of cents: 128,000 tokens at $10 a million.
WHOLE_CENT = "gpt-5.1"


def test_an_unmeasured_smoke_planned_again_at_the_cap_its_plan_named_sends_its_first_call(worlds: Any) -> None:
    """A smoke of a system with no finished conversation, on a model whose maximum output
    costs a whole number of cents, under a cap below one call's hold: the plan is not ready
    and names a cap that would fit. Planned again at that cap it is ready, and its job's
    first call is sent to the provider: the cap named leaves room for the call's request
    beside its output."""
    prices = importlib.import_module(PRICES)
    row = prices.price_row(WHOLE_CENT)
    output_alone = prices.worst_case(0, prices.max_output(row), row)
    assert output_alone == output_alone.quantize(Decimal("0.01")), output_alone
    world = worlds(system_options={"model": WHOLE_CENT}, measured=False)
    refused = world.planned(kind="smoke", cap_usd="0.10")
    told = refused["not_ready"] or {}
    assert refused["ready"] is False and told.get("reason") == "cap_under_hold", (refused["ready"], told)
    assert Decimal(told["fits_usd"]) > output_alone and Decimal(told["held_usd"]) > output_alone, told
    plan = world.planned(kind="smoke", cap_usd=told["fits_usd"])
    assert plan["ready"] is True, plan["not_ready"]
    since = world.provider.count()
    started = world.start(plan["name"]).must_be(202).json
    job = world.wait(started["name"])
    sent = world.provider.count() - since
    assert sent > 0, (f"under the cap ${told['fits_usd']} its own plan named, the job sent no call: "
                      f"{job.get('refused_call')}; {world.log(job['name'])[-2:]}")
    ledger = world.ledger(job["name"])
    assert ledger and ledger[0]["model"] in (WHOLE_CENT, system.CUSTOMER_MODEL), ledger[:1]


def test_a_cap_equal_to_the_output_alone_is_not_ready(worlds: Any) -> None:
    """A cap that is exactly the cost of the model's maximum output holds no call, since a
    call's request is held too: the plan is not ready, and does not wait for the job to find out."""
    prices = importlib.import_module(PRICES)
    row = prices.price_row(WHOLE_CENT)
    output_alone = prices.worst_case(0, prices.max_output(row), row)
    world = worlds(system_options={"model": WHOLE_CENT}, measured=False)
    plan = world.planned(kind="smoke", cap_usd=str(output_alone.quantize(Decimal("0.01"))))
    assert plan["ready"] is False and (plan["not_ready"] or {}).get("reason") == "cap_under_hold", (plan["ready"], plan["not_ready"])


def _job(folder: Path, name: str, calls: list[dict[str, Any]], at: str = "2026-12-01T00:00:00Z", model: str = system.MODEL) -> tuple[str, Path]:
    one = folder / name
    one.mkdir()
    line = {"side": "new", "scenario": "order-status", "agent_model": model, "calls": calls, "at": at}
    (one / "conversations.jsonl").write_text(json.dumps(line) + "\n", encoding="utf-8")
    return name, one


def test_a_plan_counts_the_largest_request_the_agents_finished_calls_were_held_at(tmp_path: Path) -> None:
    """With finished conversations on record, one call's hold counts the largest input any of
    the agent's calls to its model was held at; with none on record, a request of the stated
    allowance. Either way it is the gateway's own arithmetic for a request of that size."""
    prices = importlib.import_module(PRICES)
    calls = importlib.import_module("poisson_labs.server._calls")
    made = "2026-12-02T00:00:00Z"
    agent = {"namespace": "agent", "model": system.MODEL, "usage": None, "output_limit": 1024}
    jobs = [_job(tmp_path, "a", [{**agent, "input_held": 900}, {**agent, "input_held": 5200}, {**agent},
                                 {"namespace": "user", "model": system.MODEL, "usage": None, "input_held": 99000},
                                 {**agent, "local": True, "input_held": 88000}, {**agent, "input_held": True},
                                 {**agent, "model": "another-model", "input_held": 77000}]),
            _job(tmp_path, "old", [{**agent, "input_held": 66000}], at="2026-10-01T00:00:00Z")]
    assert prices.largest_request(jobs, agent_model=system.MODEL, made_at=made) == 5200
    assert prices.largest_request(jobs[1:], agent_model=system.MODEL, made_at=made) is None
    assert prices.largest_request([], agent_model=system.MODEL, made_at=made) is None
    row = prices.price_row(system.MODEL)
    assert prices.REQUEST_ALLOWANCE_BYTES == 32768
    for request, size in ((5200, 5200), (None, 32768), (0, 0)):
        expected = max(prices.worst_case(size, 1024, row, kept) for kept in (None, "30m", "12h"))
        assert prices.plan_hold(system.MODEL, 1024, request) == expected, request
        just_under = str(expected - Decimal("0.000001"))
        told = calls.cap_under_hold(just_under, None, [system.MODEL], {system.MODEL: 1024}, "p", {system.MODEL: request} if request is not None else {})
        assert told is not None and Decimal(told["held_usd"]) == expected and Decimal(told["fits_usd"]) >= expected, (request, told)
        assert calls.cap_under_hold(str(expected), None, [system.MODEL], {system.MODEL: 1024}, "p",
                                    {system.MODEL: request} if request is not None else None) is None, request
    assert prices.plan_hold("a-model-with-no-row", None) is None


def test_the_gateway_writes_down_what_input_each_call_was_held_at(bench: Any) -> None:
    """Each call of a conversation's line carries the input tokens it was held at: its
    request's bytes, and for a request with an image what the image is held at beside them."""
    import f11_support as s

    session = bench.gateway("live", cap_usd="5.00")
    wire = s.Wire(session)
    wire.open()
    plain = json.dumps({"model": system.MODEL, "messages": [{"role": "user", "content": "plain"}], "max_tokens": 16}).encode()
    parts = [{"type": "text", "text": "look"}, {"type": "image_url", "image_url": {"url": "https://images.example.invalid/a.png"}}]
    pictured = json.dumps({"model": system.MODEL, "messages": [{"role": "user", "content": parts}], "max_tokens": 16}).encode()
    assert wire.chat("agent", "plain", max_tokens=16).status == 200
    assert wire.chat("agent", parts, max_tokens=16).status == 200
    wire.close()
    bench.close(session)
    lines = [json.loads(line) for line in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [call.get("input_held") for call in lines[0]["calls"]] == [len(plain), len(pictured) + 9954], lines[0]["calls"]
