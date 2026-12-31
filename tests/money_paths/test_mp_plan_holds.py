"""A plan looks at one call to every model its run is known to call, not to the agent's alone.

The gateway holds each call's worst case against the cap, whoever makes the call. The simulated
customer's calls and a judge's are made by the harness at a limit of its own; the agent may call
more models than the one its setup names, which its finished conversations show. A plan whose
cap cannot hold one of those calls is not ready, and names the model that does not fit.
"""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

import f11_support as s
import f11_system as system
from test_f11_record import EXTRAS, metric

SHOPPER = [{"id": "order-status", "input": "alpha", "persona": "A shopper.", "goal": "Get help."}]
ASKS = [{"id": "order-status", "input": "ask Where is order 7?"}, {"id": "other", "input": "ask Something else"}]
#: Dear enough that one call of the harness's own costs more than the agent's one call.
DEAR = "gpt-5.5-pro"
LIMIT = 256


def prices() -> Any:
    return importlib.import_module("poisson_labs.tape._prices")


def talking(model: str = DEAR, horizon: int = 3, **more: Any) -> dict[str, Any]:
    return {"conversation": {"turn_target": "agent.app:turn", "horizon": horizon, "simuser_model": model}, "t_unit": "turns",
            "horizon": horizon, "scenarios": SHOPPER, **more}


def judged(model: str = DEAR) -> dict[str, Any]:
    return {"rules": [metric(model=model), *system.default_rules()], "scenarios": ASKS[:1]}


def held_for(namespace: str, model: str = DEAR) -> Decimal:
    """What one such call is held at with none made yet: a customer's request at 8 KiB, and a
    judge's, which holds the conversation, at the room a plan leaves for any request."""
    return prices().plan_hold(model, prices().harness_limit(namespace, "openai"), 8_192 if namespace == "user" else None)


def says(plan: dict[str, Any], model: str, whose: str, hold: Decimal, tokens: int, cap: str) -> None:
    told = plan["not_ready"] or {}
    assert plan["ready"] is False and told.get("reason") == "cap_under_hold", (plan["ready"], told)
    assert told["names"] == [model] and Decimal(told["held_usd"]) == hold and told["output_limit"] == tokens, told
    cents = hold.quantize(Decimal("0.01"), rounding="ROUND_CEILING")
    assert told["sentence"] == (
        f"The cap ${cap} cannot hold one call to {model}, {whose}: such a call is held at ${cents} before it is sent, the cost of its "
        f"request and of its output limit ({tokens:,} tokens). A cap of ${told['fits_usd']} would fit this plan. Nothing was started."), told
    assert Decimal(told["fits_usd"]) >= hold


@pytest.mark.parametrize("whose", ["the simulated customer's model", "a judge's model"])
def test_a_plan_whose_cap_cannot_hold_the_harnesss_own_call_names_its_model(worlds: Any, monkeypatch: Any, whose: str) -> None:
    """The agent's one call fits the cap; the customer's, or the judge's, does not. The plan is
    not ready and names that model. At the cap it names, it is ready."""
    monkeypatch.syspath_prepend(str(EXTRAS))
    namespace = "user" if "customer" in whose else "judge"
    world = worlds(system_options=talking() if namespace == "user" else judged())
    world.names_a_limit(LIMIT)
    hold = held_for(namespace)
    assert prices().plan_hold(system.MODEL, LIMIT) < Decimal("0.50") < hold
    plan = world.planned(kind="baseline", cap_usd="0.50")
    says(plan, DEAR, whose, hold, prices().harness_limit(namespace, "openai"), "0.50")
    assert world.start(plan["name"]).status == 409 and world.provider.count() == 0
    again = world.planned(kind="baseline", cap_usd=plan["not_ready"]["fits_usd"])
    assert again["ready"] is True, again["not_ready"]


def test_a_cap_with_room_for_a_customers_request_is_not_held_back_for_a_larger_one(worlds: Any) -> None:
    """The customer's request is the harness's own prompt and the messages so far, a few
    kilobytes: a plan leaves it 8 KiB, and not the room it leaves an agent's."""
    world = worlds(system_options=talking())
    world.names_a_limit(LIMIT)
    limit = prices().harness_limit("user", "openai")
    fits = (held_for("user") + Decimal("0.01")).quantize(Decimal("0.01"), rounding="ROUND_CEILING")
    assert fits < prices().plan_hold(DEAR, limit)
    plan = world.planned(kind="baseline", cap_usd=str(fits))
    assert plan["ready"] is True, plan["not_ready"]


def test_a_customer_that_is_never_asked_holds_nothing(worlds: Any) -> None:
    """With one turn a conversation, the scenario's own first message is all the customer says."""
    world = worlds(system_options=talking(horizon=1))
    world.names_a_limit(LIMIT)
    plan = world.planned(kind="baseline", cap_usd="0.50")
    assert plan["ready"] is True, plan["not_ready"]


def test_a_local_agent_leaves_the_customers_call_to_be_held(worlds: Any) -> None:
    """An agent on a local model costs nothing. Its customer is still asked, and held."""
    from f11_hosts import LocalServer

    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"}, system_options=talking())
        plan = world.planned(kind="smoke", arm={"kind": "local", "model": "llama3.2:latest"}, cap_usd="0.50")
        says(plan, DEAR, "the simulated customer's model", held_for("user"), prices().harness_limit("user", "openai"), "0.50")
    finally:
        local.close()


# ---------------------------------------------------------------- the agent's other models

def called(world: Any, *calls: dict[str, Any], scenario: str = "order-status", agent_model: str = system.MODEL) -> None:
    """A finished conversation of the system's in which these calls were made."""
    file = world.job_folder(world.measuring) / "conversations.jsonl"
    kept = json.loads(file.read_text(encoding="utf-8").splitlines()[0])
    kept.update(scenario=scenario, agent_model=agent_model, calls=[{"usage": None, "counted_usd": "0.000000", **one} for one in calls])
    with file.open("a", encoding="utf-8") as out:
        out.write(json.dumps(kept) + "\n")


def test_a_plan_looks_at_every_model_the_agents_finished_conversations_called(worlds: Any) -> None:
    """The agent's own model fits the cap; another model its finished conversations called,
    with no output limit, does not: the plan names that one, at that model's maximum output."""
    world = worlds(system_options={"scenarios": ASKS})
    world.names_a_limit(LIMIT)
    asks = {"namespace": "agent", "model": DEAR, "output_limit": None, "input_held": 900}
    called(world, asks, scenario="other")
    plan = world.planned(kind="smoke", scenarios=["order-status"], cap_usd="0.50")
    assert plan["ready"] is True, ("a model another scenario called is held for this one", plan["not_ready"])
    called(world, asks)
    plan = world.planned(kind="smoke", scenarios=["order-status"], cap_usd="0.50")
    told = plan["not_ready"] or {}
    hold = prices().plan_hold(DEAR, None, 900)
    assert plan["ready"] is False and told["names"] == [DEAR] and Decimal(told["held_usd"]) == hold, told
    assert "names no output limit" in told["sentence"] and "128,000" in told["sentence"], told["sentence"]
    swapped = world.planned(kind="smoke", arm={"kind": "model", "model": "gpt-4.1-mini"}, scenarios=["order-status"], cap_usd="0.50")
    assert swapped["ready"] is True, ("a run whose every agent call goes to one model holds for another", swapped["not_ready"])


def test_of_several_calls_that_do_not_fit_the_dearest_is_named(worlds: Any) -> None:
    """The cap a plan names fits the whole plan: it is made of the call held at the most."""
    calls = importlib.import_module("poisson_labs.server._calls")
    holds = importlib.import_module("poisson_labs.server._holds")
    beside = [holds.Call("user", DEAR, 1024, 0), holds.Call("judge", DEAR, 4096, 0)]
    told = calls.cap_under_hold("0.001", "0.10", [system.MODEL], {system.MODEL: LIMIT}, "p", {system.MODEL: 100}, beside)
    dearest = prices().plan_hold(DEAR, 4096, 0)
    assert Decimal(told["held_usd"]) == dearest and "a judge's model" in told["sentence"], told
    assert Decimal(told["fits_usd"]) == (dearest + Decimal("0.10")).quantize(Decimal("0.01"), rounding="ROUND_CEILING")
    assert calls.cap_under_hold(told["fits_usd"], "0.10", [system.MODEL], {system.MODEL: LIMIT}, "p", {system.MODEL: 100}, beside) is None


def test_a_stored_plan_looks_at_the_same_calls_when_it_is_started(worlds: Any) -> None:
    """A plan that was ready, then the agent's finished conversations showed another model: the
    start finds what a plan made now would say."""
    world = worlds(system_options={"scenarios": ASKS[:1]})
    world.names_a_limit(LIMIT)
    plan = world.planned(kind="smoke", cap_usd="0.50")
    assert plan["ready"] is True, plan["not_ready"]
    called(world, {"namespace": "agent", "model": DEAR, "output_limit": None, "input_held": 900})
    refused = world.start(plan["name"])
    assert refused.status == 409 and world.provider.count() == 0, (refused.status, refused.json)


# ---------------------------------------------------------------- what is read from the lines

def test_what_is_known_of_the_calls_a_system_made(tmp_path: Any) -> None:
    def job(name: str, at: str, *calls: dict[str, Any], **line: Any) -> tuple[str, Any]:
        folder = tmp_path / name
        folder.mkdir()
        text = json.dumps({"scenario": "a", "agent_model": "m", "calls": list(calls), "at": at, **line})
        (folder / "conversations.jsonl").write_text(text + "\n", encoding="utf-8")
        return name, folder

    now, made = "2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z"
    one = {"namespace": "agent", "model": "x", "output_limit": 100, "input_held": 5}
    jobs = [job("first", now, one, {**one, "output_limit": 300, "input_held": 4}, {**one, "namespace": "user", "model": "u", "input_held": 70},
                {**one, "model": "here", "local": True}),
            job("none named", now, {**one, "model": "y", "output_limit": None}, {**one, "model": "y"}, scenario="b"),
            job("other agent", now, {**one, "model": "z"}, agent_model="n"),
            job("long ago", "2026-10-01T00:00:00Z", {**one, "output_limit": 9000})]
    known = prices().known_calls
    assert known(jobs, namespace="agent", made_at=made, agent_model="m") == {"x": (300, 5), "y": (None, 5)}
    assert known(jobs, namespace="agent", made_at=made, agent_model="m", scenarios=["a"]) == {"x": (300, 5)}
    assert known(jobs, namespace="user", made_at=made) == {"u": (100, 70)}
