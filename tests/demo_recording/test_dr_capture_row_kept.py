"""The first conversation of a stopped job is kept, however long its outcome takes to read.

The harness writes down what the first conversation captured while the conversation is still its
own: the outcome rules are judged after it, and only then does Prove have the conversation to
keep. So a job that stops there ends the spending on sight of that file, and interrupts Prove
once the conversation is kept.

Here a rule of the system's own takes longer to answer than the job takes to see the file. The
job still fails `no_agent_step`, no later conversation asks anything of a model, and the run
holds the first conversation with its outcome.
"""

from __future__ import annotations

from typing import Any

import pytest

from dr_support import SCENARIOS
from test_dr_capture import REASON, first_conversation, silent_agent
from test_dr_capture_paid_jobs import silent_agent_of, stopped_for_no_step
from test_dr_real import real_prove

#: Longer than a job takes between two looks at the file, by far.
SECONDS = 1.5
JUDGE = f'''"""An outcome rule that takes its time."""
import time


def slow(sample):
    time.sleep({SECONDS})
    return False
'''
#: Enough replicates for real Prove to take the design. All but the first are refused unasked.
ENOUGH = 200
FIRST_RULE = "[[rule]]\n"
CLIENT = "from openai import OpenAI\n"
TURN = "def turn(history, message):\n"


def a_slow_rule(text: str) -> str:
    """The setup with the slow rule before every other one."""
    return text.replace(FIRST_RULE, '[[rule]]\noutcome = "resolved"\nwhen = "custom"\ntarget = "airline.judge:slow"\n\n' + FIRST_RULE, 1)


def unseen_agent() -> str:
    """The agent with no span of its own, and the capture taken off its model's client as it is
    loaded: what real Prove runs with would otherwise see each call of the model."""
    code = silent_agent()
    assert code.count(CLIENT) == 1, "the fixture agent's client is not imported as this test expects"
    return code.replace(CLIENT, CLIENT + "from openinference.instrumentation.openai import OpenAIInstrumentor\n").replace(
        TURN, TURN + "    OpenAIInstrumentor().uninstrument()\n")


def lost_from_here(world: Any) -> None:
    """The working tree's agent makes no span from now on."""
    (world.folder / "airline" / "agent.py").write_text(silent_agent_of(world), encoding="utf-8")


@pytest.mark.server
@pytest.mark.parametrize("kind", ["baseline", "compare"])
def test_dr_a_stopped_job_keeps_its_first_conversation(worlds: Any, kind: str) -> None:
    world = worlds(files={"airline/judge.py": JUDGE, **({"airline/agent.py": silent_agent()} if kind == "baseline" else {})},
                   setup_edit=a_slow_rule)
    if kind == "compare":
        _, base = world.run("baseline")
        assert base["status"] == "done", world.log(base["name"])
        lost_from_here(world)
    plan, job = world.run(kind)
    stopped_for_no_step(world, job, plan)
    assert len(world.conversations(job["name"])) == 1, "a second conversation was held"


@pytest.mark.server
def test_dr_a_stopped_experiment_keeps_its_first_conversation(worlds: Any) -> None:
    world = worlds(files={"airline/judge.py": JUDGE, "airline/agent.py": silent_agent()}, setup_edit=a_slow_rule)
    other = {"kind": "model", "model": "gpt-4.1"}
    _, measured = world.run("smoke", scenarios=list(SCENARIOS), arm=other)
    assert measured["status"] == "done", world.log(measured["name"])
    plan, job = world.run("experiment", arms={"b": other}, max_mde="1", scenarios=list(SCENARIOS))
    stopped_for_no_step(world, job, plan)
    assert len(world.conversations(job["name"])) == 1, "a second conversation was held"


@pytest.mark.server
def test_dr_a_stopped_recording_keeps_its_first_conversation(worlds: Any) -> None:
    """The recording watches its sides itself, and keeps its runs in a store of its own."""
    world = worlds(files={"airline/judge.py": JUDGE, "airline/agent.py": silent_agent()}, setup_edit=a_slow_rule)
    plan = world.planned_pilot()
    assert plan["ready"] is True, plan["not_ready"]
    job = world.finished(plan)
    name = job["name"]
    assert job["status"] == "failed" and world.job_file(name)["failed"]["reason"] == REASON, (job, world.log(name))
    assert first_conversation(world, name)["agent_steps"] == 0
    assert len(world.conversations(name)) == 1, "a second conversation was held"
    runs = [p.name for p in (world.job_folder(name) / "store").iterdir() if (p / "manifest.json").is_file()]
    assert len(runs) == 1, runs
    kept = [row for row in world.stored(name, runs[0]) if row.get("outcome") is not None]
    assert len(kept) == 1, f"{len(kept)} conversations were kept, and one was held"


@pytest.mark.prove
def test_dr_a_stopped_job_on_real_prove_keeps_its_first_conversation(worlds: Any) -> None:
    real_prove()
    world = worlds(files={"airline/judge.py": JUDGE, "airline/agent.py": unseen_agent()}, real_prove=True,
                   setup_edit=lambda text: a_slow_rule(text).replace("replicates = 2\n", f"replicates = {ENOUGH}\n"))
    asked = len(world.provider.got)                          # what the world's own measuring asked
    plan, job = world.run("baseline")
    stopped_for_no_step(world, job, plan)
    assert len(world.conversations(job["name"])) == 1, "a second conversation was held"
    assert len(world.provider.got) - asked == len(world.ledger(job["name"])), "a model was asked for a conversation nobody was told of"
