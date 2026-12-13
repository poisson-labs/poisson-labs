"""The first conversation is looked at when it ended in an error, too.

An agent can call its model, be paid for, and then raise: a tool that breaks, a reply it cannot
read. When every conversation ends that way and the capture sees no step of the agent, nothing
was written down of the first one, and the job ran every conversation it planned, each paid for
and each an error. So a conversation that called the agent's model is looked at whether it
ended or raised: with no step of the agent captured, the job stops `no_agent_step` after it,
before another conversation is paid for.

The world is the demo recording's: the fork, with an agent that asks its model once and then
raises, making no span of its own.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from test_dr_capture import REASON, first_conversation, support

pytestmark = pytest.mark.server

ASK_LINE = "        answer = client.chat.completions.create(model=os.environ.get(\"AIRLINE_MODEL\", MODEL), messages=messages, tools=tools.SCHEMAS)\n"


def raising_agent() -> str:
    """The fixture agent raising as soon as its model has answered: the call is made and paid
    for, no tool runs, and no span of the agent is made."""
    code = (support().FIXTURE / "repo" / "airline" / "agent.py").read_text(encoding="utf-8")
    assert code.count(ASK_LINE) == 1, "the fixture agent's call of its model is not written as this test expects"
    return code.replace(ASK_LINE, ASK_LINE + "        raise RuntimeError(\"the agent broke after its model answered\")\n")


def stopped_after_one(world: Any, job: dict, plan: dict) -> None:
    name = job["name"]
    log = world.log(name)
    assert job["status"] == "failed", (job["status"], log)
    assert world.job_file(name)["failed"]["reason"] == REASON, world.job_file(name)["failed"]
    held = first_conversation(world, name)
    assert held["agent_steps"] == 0 and held["agent_calls"] >= 1, held
    ledger = world.ledger(name)
    agent_calls = [line for line in ledger if line.get("namespace") == "agent"]
    assert len(agent_calls) == held["agent_calls"] and plan["episodes"] > 1, \
        f"the agent's model was asked {len(agent_calls)} times: conversations after the first were paid for"
    assert len(world.provider.got) == len(ledger), "the provider was asked for a call the ledger does not hold"
    spent = sum((Decimal(line["cost_usd"]) for line in ledger if line.get("cost_usd") is not None), Decimal(0))
    assert spent > 0 and Decimal(job["progress"]["spent_usd"]) == spent, (job["progress"], spent)
    last = log[-1]
    assert "The first conversation captured no step of the agent" in last, last
    assert "[capture] instrument in poisson.toml" in last and "openai" in last and "Spent so far: $" in last, last


def test_dr_a_paid_baseline_whose_agent_calls_its_model_and_then_raises_is_stopped_after_its_first(worlds: Any) -> None:
    world = worlds(files={"airline/agent.py": raising_agent()})
    plan, job = world.run("baseline")
    stopped_after_one(world, job, plan)
    assert job["result"] is None


def test_dr_a_recording_whose_agent_calls_its_model_and_then_raises_is_stopped_after_its_first(worlds: Any) -> None:
    """The same for a demo recording's pilot: its base side stops after one conversation and
    its change side never starts."""
    world = worlds(files={"airline/agent.py": raising_agent()})
    plan = world.planned_pilot()
    assert plan["ready"] is True, plan["not_ready"]
    job = world.finished(plan)
    stopped_after_one(world, job, plan)
    assert world.block(job["name"])["sides"]["change"] is None
