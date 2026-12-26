"""The agent's module and the model a run is on: a run on another model gives the agent that
model's name before its code is loaded, in every variable the agent or its framework reads it
from, so what a module picks by the name as it is imported is picked for the model that answers.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import f11_system as system
from f11_hosts import LocalServer

pytestmark = pytest.mark.server

ONE = ["order-status"]
OTHER = system.CUSTOMER_MODEL
#: What a module of the agent does with the name as it is imported: writes down what it held.
AT_IMPORT = '\n\nnote(what="import", own=os.environ.get({own!r}), framework=os.environ.get("MODEL"))\n'
#: The framework of the table whose variable for the model a plain OpenAI client leaves alone.
FRAMEWORK = "crewai"


@pytest.fixture
def agent(worlds: Any) -> Any:
    """A world whose agent writes down, as its module is imported, the model it was given."""
    def make(**options: Any) -> Any:
        world = worlds(system_options={"client": FRAMEWORK}, **options)
        with (world.folder / "agent" / "app.py").open("a", encoding="utf-8") as file:
            file.write(AT_IMPORT.format(own=system.MODEL_ENV))
        world.commit("the agent notes its model as it is imported")
        return world
    return make


def imported(world: Any) -> set[tuple[Any, Any]]:
    """The model each import of the agent saw, in its own variable and in its framework's; the
    list starts again."""
    seen = {(line["own"], line["framework"]) for line in world.seen("import")}
    world.seen_file.write_text("", encoding="utf-8")
    return seen


def test_a_comparisons_model_arm_is_the_model_the_agent_is_imported_under(agent: Any) -> None:
    """The baseline imports the agent under the setup's model; a comparison on another model
    imports it under that one, and that one answers; the run after it is the setup's again."""
    world = agent()
    world.baseline(scenarios=ONE)
    assert imported(world) == {(system.MODEL, system.MODEL)}
    since = world.provider.count()
    _, job = world.compare(arm={"kind": "model", "model": OTHER}, scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    assert {got.json["model"] for got in world.provider.got[since:]} == {OTHER}
    assert imported(world) == {(OTHER, OTHER)}
    _, job = world.compare(arm={"kind": "working_tree"}, scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    assert imported(world) == {(system.MODEL, system.MODEL)}


def test_a_local_arm_is_the_model_the_agent_is_imported_under(agent: Any) -> None:
    """The same for a run on a model of this machine."""
    local = LocalServer("llama3.2:latest")
    try:
        world = agent(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"})
        world.baseline(scenarios=ONE)
        imported(world)
        _, job = world.compare(arm={"kind": "local", "model": "llama3.2:latest"}, scenarios=ONE)
        assert job["status"] == "done", world.log(job["name"])
        assert imported(world) == {("llama3.2:latest", "llama3.2:latest")}
    finally:
        local.close()


@pytest.mark.parametrize("on_the_other", ("a", "b"))
def test_each_side_of_an_experiment_imports_the_agent_under_its_own_model(agent: Any, on_the_other: str) -> None:
    """An experiment's two sides are two sweeps: the side on another model imports the agent
    under it, and the side on the setup's model under the setup's, whichever runs first."""
    world = agent()
    world.baseline(scenarios=ONE)
    imported(world)
    arms = {side: {"kind": "model", "model": OTHER} if side == on_the_other else {"kind": "working_tree"} for side in ("a", "b")}
    world.measure({"kind": "compare", "arm": {"kind": "model", "model": OTHER}, "scenarios": ONE})
    plan, job = world.run(kind="experiment", arms=arms, scenarios=ONE, max_mde="0.10")
    assert job["status"] == "done", world.log(job["name"])
    in_order = [line["own"] for line in world.seen("import")]
    assert imported(world) == {(OTHER, OTHER), (system.MODEL, system.MODEL)}
    assert (in_order[0] == OTHER) == (on_the_other == "a"), in_order


def test_a_name_left_in_the_servers_own_environment_reaches_no_run(agent: Any) -> None:
    """The arm is the job's to name: a server started from a shell that already holds the
    variable gives a run on the setup's model the setup's model all the same."""
    from poisson_labs.harness.generic import AGENT_MODEL_VARIABLE

    world = agent(environ={AGENT_MODEL_VARIABLE: OTHER})
    world.baseline(scenarios=ONE)
    assert imported(world) == {(system.MODEL, system.MODEL)}, json.dumps(world.seen("import"))
