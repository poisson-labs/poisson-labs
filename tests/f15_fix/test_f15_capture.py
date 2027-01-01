"""A fix job looks at its first conversation, as every paid job does.

A fix job pays for two sweeps. When the first conversation of its first sweep, the old side's,
called the agent's model and still captured no step of the agent, neither side's outcomes can
be read from steps, and the job stops there: `no_agent_step`, with the sentence that says what to check and what was spent,
the new side never started, and no fix record made. An agent that called no model in that
conversation lost nothing a capture could have seen, and its job runs both sides.

The stand-in Prove here runs no rollout, so what the rollout writes down of the first
conversation is written by a shim in front of it, in the file the job names for it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

FIRST = "first_conversation.json"
VARIABLE = "POISSON_LABS_FIRST_CONVERSATION"
#: The job's watcher sends SIGINT as soon as it reads the first conversation, so the shim blocks
#: SIGINT and SIGTERM before it writes the file. A stop sent from then on stays pending through the
#: exec, and the stand-in takes it once it has set its own handlers (`prove_cli.py`), however
#: slowly it starts.
SHIM = '''import json, os, signal, sys
signal.pthread_sigmask(signal.SIG_BLOCK, {{signal.SIGINT, signal.SIGTERM}})
path = os.environ.get("{variable}")
seen = "{seen}"
with open(seen, "a", encoding="utf-8") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "named": path}}) + "\\n")
if path and "sweep" in sys.argv and "--dry-run" not in sys.argv:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({{"schema": "poisson.lab.first_conversation/1", "agent_steps": {steps}, "agent_calls": {calls}, "span_kinds": {{"llm": 2}}}}, f)
os.execv("{real}", ["{real}", *sys.argv[1:]])
'''


def first_conversation_of(world: Any, steps: int, calls: int = 2) -> Path:
    """Put a shim in front of the stand-in Prove that writes down a first conversation with
    that many steps of the agent and that many calls of its model, where the job asks for it.
    Gives the file of what it saw."""
    real = world.tools.bin / "poisson-prove.stand-in"
    (world.tools.bin / "poisson-prove").rename(real)
    seen = world.tools.folder / "first_seen.jsonl"
    seen.write_text("", encoding="utf-8")
    code = world.tools.folder / "first_shim.py"
    code.write_text(SHIM.format(variable=VARIABLE, seen=seen, real=real, steps=steps, calls=calls), encoding="utf-8")
    shim = world.tools.bin / "poisson-prove"
    shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{code}" "$@"\n', encoding="utf-8")
    shim.chmod(0o755)
    return seen


def named(seen: Path) -> list[str | None]:
    """For each sweep that ran, in order, the file it was told to write its first conversation in."""
    held = [json.loads(line) for line in seen.read_text(encoding="utf-8").splitlines()]
    return [one["named"] for one in held if "sweep" in one["argv"] and "--dry-run" not in one["argv"]]


@pytest.mark.server
def test_a_fix_job_whose_first_conversation_captured_nothing_is_stopped(world: Any) -> None:
    seen = first_conversation_of(world, 0)
    plan, job = world.run()
    log = world.log(job["name"])
    assert job["status"] == "failed", (job["status"], log)
    held = json.loads((world.job_folder(job["name"]) / "job.json").read_text(encoding="utf-8"))
    assert held["failed"]["reason"] == "no_agent_step", held["failed"]
    last = log[-1]
    assert "The first conversation captured no step of the agent, so the run was stopped before another was paid for." in last, last
    assert "[capture] instrument in poisson.toml" in last and "openai" in last and "Spent so far: $" in last, last
    # the old side alone was swept, and it was the one looked at
    ran = named(seen)
    assert len(ran) == 1 and ran[0] is not None and ran[0].endswith(FIRST), ran
    assert [m["side"] for m in world.runs_made()] == ["old"]
    assert world.fix_checks() == [] and not world.proves("diff")
    world.fix(job["name"]).must_be_error(404, "not_found")


@pytest.mark.server
def test_a_fix_job_stopped_at_its_first_conversation_keeps_it(world: Any) -> None:
    """The first conversation is written down before Prove has it to keep: here before the sweep
    has kept anything. The run that was stopped still holds it."""
    first_conversation_of(world, 0)
    _, job = world.run()
    held = json.loads((world.job_folder(job["name"]) / "job.json").read_text(encoding="utf-8"))
    assert held["failed"]["reason"] == "no_agent_step", held["failed"]
    [ran] = held["runs"]
    kept = [row for row in world.stored(ran["prove_run"]) if row.get("outcome") is not None]
    assert kept, "the conversation that was paid for is not in the run"


@pytest.mark.server
def test_a_fix_job_whose_first_conversation_captured_a_step_runs_both_sides(world: Any) -> None:
    """The job goes on as before, and each side's sweep is told to write a file of its own."""
    seen = first_conversation_of(world, 3)
    _, job = world.run()
    assert job["status"] == "done", (job, world.log(job["name"]))
    ran = named(seen)
    assert len(ran) == 2 and ran[0] is not None and ran[1] is not None and ran[1] != ran[0], ran


@pytest.mark.server
def test_a_fix_job_whose_agent_called_no_model_runs_both_sides(world: Any) -> None:
    """No step of the agent was captured, and its model was never called in that conversation:
    the job is not stopped."""
    seen = first_conversation_of(world, 0, calls=0)
    _, job = world.run()
    assert job["status"] == "done", (job, world.log(job["name"]))
    assert len(named(seen)) == 2
