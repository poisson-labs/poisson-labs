"""What a job says when it did not run to a verdict for a reason of its calls' own: a call the
gateway refused before it was sent, and a run whose every conversation ended in an error.

Through the local server on F11's fixture system, against F11's stand-in provider and stand-in
Prove. Nothing here calls a model or spends.
"""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

import f11_hosts as hosts
import f11_system as system

ONE = ["order-status"]
#: A model whose maximum output costs more than a small cap: 128,000 tokens at $14 a million.
LARGE = "gpt-5.2"
REASON = "Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead."


def chat_line(job: dict) -> str:
    return str(importlib.import_module("poisson_labs.chat._run").stopped_sentence(job))


def refuse_agent(world: Any) -> None:
    """The stand-in provider answers every call for the agent's model as a provider refuses a
    parameter it does not take."""
    error = json.dumps({"error": {"message": REASON, "type": "invalid_request_error", "param": "max_tokens"}}).encode()

    def answer(got: Any) -> Any:
        try:
            asked = got.json
        except ValueError:
            return None
        return hosts.Answer(400, chunks=[error]) if asked.get("model") == system.MODEL and got.route.endswith("/chat/completions") else None

    world.provider.fail = answer


# ---------------------------------------------------------------- a call refused before it is sent

def test_a_stop_by_a_refused_call_says_which_call_and_what_to_set(worlds: Any) -> None:
    """A system whose agent calls a model with no output limit, where the model's maximum
    output costs more than the plan's cap: the first call is refused before it is sent, and the
    job ends stopped with nothing spent. Its last line says a call was not sent, names the model,
    what was held and what was left, and says what to set. It does not say the cap was reached.
    The plan says the same before it starts (`cap_under_hold`) unless the agent's finished calls
    named an output limit the cap holds; here they did, and the agent now sends a call with none."""
    world = worlds(system_options={"model": LARGE})
    world.names_a_limit(256)
    plan = world.planned(kind="baseline", scenarios=ONE, cap_usd="0.50")
    assert plan["ready"] is True, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"], job["result"]) == ("stopped", "cap", None), world.log(job["name"])
    assert world.ledger(job["name"]) == [] and Decimal(job["progress"]["spent_usd"] or "0") == 0
    refused = job["refused_call"]
    assert (refused["namespace"], refused["model"], refused["output_limit"], refused["max_output_tokens"]) == ("agent", LARGE, None, 128000)
    assert Decimal(refused["held_usd"]) > Decimal("0.50") == Decimal(refused["left_usd"])
    last = world.log(job["name"])[-1]
    for said in ("Stopped before a call was sent", f"the agent's call to {LARGE}", "names no output limit", f"${refused['held_usd']}",
                 "128,000 tokens", "$0.50 was left of the cap of $0.50", "Set an output limit on that call, or raise the cap", "There is no verdict."):
        assert said in last, (said, last)
    assert "Stopped at the cap" not in last
    shown = chat_line(job)
    assert shown.startswith("Stopped before a call was sent") and LARGE in shown and "Stopped at its cap" not in shown, shown
    assert shown.endswith("finished and are kept. There is no verdict."), shown


def test_the_plan_says_before_it_starts_that_the_cap_cannot_hold_one_call(worlds: Any) -> None:
    """The same system with nothing known of its agent's output limit: the plan under the
    $0.50 cap is not ready, `cap_under_hold`, and names the model and its maximum output."""
    world = worlds(system_options={"model": LARGE})
    plan = world.planned(kind="baseline", scenarios=ONE, cap_usd="0.50")
    told = plan["not_ready"] or {}
    assert plan["ready"] is False and told.get("reason") == "cap_under_hold", told
    assert LARGE in told["sentence"] and "128,000 tokens" in told["sentence"] and "$1.85" in told["sentence"], told["sentence"]


def test_the_same_system_runs_when_the_cap_holds_its_calls(worlds: Any) -> None:
    """The same system under a cap its calls' holds fit runs to its end: the refusal is the
    hold's, not the model's."""
    world = worlds(system_options={"model": LARGE})
    job = world.baseline(scenarios=ONE, cap_usd="5.00")
    assert job["status"] == "done" and "refused_call" not in job, job


def test_a_stop_at_the_cap_still_says_the_cap(world: Any) -> None:
    """A run whose tally reaches its cap is stopped at the cap and says so: its job carries no
    refused call, and the chat's line names the cap."""
    world.provider.usage = lambda got: None                       # an answer with no usage counts at all that was held for it
    plan = world.planned(kind="baseline", scenarios=ONE, cap_usd="0.07")
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap"), world.log(job["name"])
    tally = Decimal(job["progress"]["spent_usd"])
    assert Decimal("0") < tally <= Decimal("0.07")
    if "refused_call" in job:
        # The second call's hold did not fit what the first left: said as a call that was not sent.
        assert tally < Decimal("0.07") and chat_line(job).startswith("Stopped before a call was sent")
    else:
        assert chat_line(job).startswith("Stopped at its cap of $0.07."), chat_line(job)
    assert tally == sum(Decimal(line["cost_usd"]) for line in world.ledger(job["name"]))


def test_a_zero_cap_is_a_stop_at_the_cap(world: Any) -> None:
    """With nothing to spend the stop is the cap's own: no call's hold is blamed. (The plan is
    ready under a zero cap only where the agent's finished calls show one call holds nothing:
    a limit of no tokens, held at no input.)"""
    world.names_a_limit(0, held=0)
    plan = world.planned(kind="baseline", scenarios=ONE, cap_usd="0")
    assert plan["ready"] is True, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap"), world.log(job["name"])
    assert "refused_call" not in job
    assert world.log(job["name"])[-1].startswith("Stopped at the cap")


# ---------------------------------------------------------------- every conversation errored

def test_a_paid_baseline_whose_first_conversation_errored_gives_the_providers_reason(world: Any) -> None:
    """A paid baseline is stopped at its first conversation when that one captured no step of
    the agent. When the provider refused the agent's call, the job's last line gives the
    provider's own reason too."""
    refuse_agent(world)
    plan = world.planned(kind="baseline", scenarios=ONE)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "failed", (job, world.log(job["name"]))
    last = world.log(job["name"])[-1]
    assert f"HTTP 400 to the agent's call to {system.MODEL}" in last and REASON in last and "is not billed" in last, last


@pytest.mark.parametrize("capture", [True, False])
def test_a_run_whose_conversations_all_errored_does_not_end_done(worlds: Any, capture: bool) -> None:
    """The provider refuses the agent's every call (HTTP 400), so the only conversation ends in
    the system's own error. The job ends failed, not done: its last line says how many
    conversations errored, gives the provider's own reason, and says a refused call is not
    billed. The ledger holds each refused call at 0 tokens and $0."""
    world = worlds() if capture else worlds(system_options={"instrument": ()})
    refuse_agent(world)
    kind = "smoke"
    plan = world.planned(kind=kind, scenarios=ONE)
    assert plan["ready"] is True, plan["not_ready"]
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["stop_reason"], job["result"]) == ("failed", None, None), (job, world.log(job["name"]))
    n = 1
    assert world.job_file(job["name"])["failed"] == {"reason": "all_errored", "count": n}
    last = world.log(job["name"])[-1]
    for said in ("Every conversation ended in an error of the system's own", f"{n} of {n} ended app_error", "Nothing was measured",
                 f"HTTP 400 to the agent's call to {system.MODEL}", REASON, "is not billed"):
        assert said in last, (said, last)
    lines = [line for line in world.ledger(job["name"]) if line["namespace"] == "agent"]
    assert lines and all((line["input_tokens"], line["output_tokens"], line["cost_usd"]) == (0, 0, "0") for line in lines), lines


def test_a_baseline_whose_conversations_all_errored_is_done_and_says_what_it_holds(worlds: Any) -> None:
    """A baseline of a system that errors in every conversation is still a baseline a fix can be
    measured against: it ends done, and its last line says every conversation errored and why."""
    world = worlds(system_options={"instrument": ()})
    refuse_agent(world)
    job = world.baseline(scenarios=ONE)
    last = world.log(job["name"])[-1]
    assert last.startswith("Prove's sweep finished. Every conversation ended in an error of the system's own: 2 of 2 ended app_error."), last
    assert REASON in last and "Fix it and run this again" not in last, last


def test_a_run_with_one_conversation_that_finished_still_ends_done(world: Any) -> None:
    """A run in which some conversation did not error is done, as before."""
    job = world.baseline(scenarios=ONE)
    assert job["status"] == "done" and world.log(job["name"])[-1].startswith("Prove's sweep finished.")
