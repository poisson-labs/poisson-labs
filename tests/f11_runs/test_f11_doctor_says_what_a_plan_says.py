"""`poisson doctor` does not say ready where a plan says that the setup file does not run, and gives
the plan's own sentence.

The setup check lets such a file pass and a person can accept it: a conversation's scenario with no
persona or no goal, and a simulated customer on a model whose provider has no `[[hosts]]` row.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import f11_system as system
import pytest

pytestmark = pytest.mark.server

WHOLE = {"id": "order-status", "input": "Where is my order?", "persona": "A shopper.", "goal": "Find the order."}
CONVERSATION = {"turn_target": "agent.app:turn", "horizon": 4, "simuser_model": system.CUSTOMER_MODEL, "customer_version": 2}
#: What is wrong with the agent's machine and not with its file: said after the file's own faults.
AFTER_THE_FILE = (None, "capture", "capture_unknown", "key")


def desk(worlds: Any, scenario: dict[str, str], **setup: Any) -> Any:
    options = {"instrument": (), "conversation": CONVERSATION, "t_unit": "turns", "horizon": 4, "scenarios": [scenario],
               "rules": [{"outcome": "resolved", "when": "ended", "value": "goal_met"}], **setup}
    return worlds(system_options=options)


def doctor(world: Any) -> tuple[dict[str, Any], dict[str, Any], str]:
    from poisson_labs import cli

    doc, more = cli._facts(str(world.folder))
    return doc, more, cli._screen(doc, more)


@pytest.fixture(autouse=True)
def every_tool_is_here(monkeypatch: pytest.MonkeyPatch) -> None:
    """Doctor reads the installed tools, and this world's are stand-ins: they are said to be in order,
    so that what is left to say is of the file."""
    from poisson_labs import _tools

    found, demo = _tools.tools, _tools.demo

    def in_order(*args: Any) -> dict[str, Any]:
        return {name: dataclasses.replace(one, state="ok", step=None, next=None) for name, one in found(*args).items()}

    monkeypatch.setattr(_tools, "tools", in_order)
    monkeypatch.setattr(_tools, "demo", lambda *args: dataclasses.replace(demo(*args), state="ok", step=None))


def without(key: str) -> dict[str, str]:
    return {name: held for name, held in WHOLE.items() if name != key}


def openai_only() -> dict[str, Any]:
    """The customer is on a model of a provider that has no row among the hosts."""
    row = {"name": "openai", "url": "http://localhost:9/openai", "location": "header", "field": "Authorization", "format": "Bearer {key}",
           "env": system.KEY_ENV}
    return {"hosts": [row], "conversation": {**CONVERSATION, "simuser_model": system.CUSTOMER_MODEL_ANTHROPIC}}


@pytest.mark.parametrize(("scenario", "setup", "says"), [
    (without("persona"), {}, "[scenarios] persona: missing."),
    (without("goal"), {}, "[scenarios] goal: missing."),
    (WHOLE, openai_only(), "it has no [[hosts]] row for anthropic, the provider of the model claude-fable-5-2."),
], ids=["no persona", "no goal", "no host for the customer"])
def test_doctor_gives_the_plans_sentence_for_a_file_that_does_not_run(worlds: Any, scenario: dict[str, str], setup: dict[str, Any], says: str) -> None:
    world = desk(worlds, scenario, **setup)
    plan = world.planned(kind="smoke")
    sentence = f"poisson.toml does not run as it stands: {says}"
    assert (plan["ready"], plan["not_ready"]["reason"], plan["not_ready"]["sentence"]) == (False, "setup_invalid", sentence)
    doc, more, screen = doctor(world)
    assert doc["ready"] is False and doc["poisson_toml"] == "refused"
    lines = screen.rstrip("\n").splitlines()
    assert next(line for line in lines if line.startswith("poisson.toml")).endswith("it does not run as it stands")
    assert more["in_the_way"] == "does_not_run" and lines[-1] == f"not ready  {sentence} put it right, then run poisson doctor again"


def test_doctor_gives_the_plans_sentence_for_a_judge_whose_model_has_no_host(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A plan says first that the judge's package is not installed, where it is not."""
    from poisson_labs.server import _runs as runs

    rule = {"outcome": "resolved", "when": "metric", "adapter": "ragas", "metric": "agent.metrics:Scored", "model": system.CUSTOMER_MODEL_ANTHROPIC,
            "cut": 0.5, "below": True}
    world = desk(worlds, WHOLE, hosts=openai_only()["hosts"], rules=[rule])
    with monkeypatch.context() as installed:
        installed.setattr(runs.importlib.util, "find_spec", lambda name: object())
        plan = runs.look(None, world.sys, world.folder, kind="smoke", arm=None, record=False, recording=None, scenarios=None, replicates=1, environ={})
    said = "poisson.toml does not run as it stands: it has no [[hosts]] row for anthropic, the provider of the model claude-fable-5-2."
    assert (plan.reason, plan.sentence) == ("setup_invalid", said)
    assert doctor(world)[2].rstrip("\n").splitlines()[-1].startswith(f"not ready  {said}")


def test_doctor_holds_nothing_against_a_file_a_plan_takes(worlds: Any) -> None:
    world = desk(worlds, WHOLE)
    assert world.planned(kind="smoke")["ready"] is True
    doc, more, screen = doctor(world)
    assert doc["poisson_toml"] == "found" and more["in_the_way"] in AFTER_THE_FILE and "does not run" not in screen
