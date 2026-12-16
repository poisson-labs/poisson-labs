"""A runner's first baseline is not measured: the step measures first, once, then plans again.

A live plan is ready only when its scenarios are measured, so on a runner where nothing has run
the first baseline's plan is not ready, `not_measured`, and names the smoke that measures it.
On a baseline event the step plans that smoke as given, under this run's cap, starts it as the
`action` client (so the month counts it), follows it to its end, and plans the baseline again
with the caps worked out anew. It does that once a run. The baseline's green line says it
measured first.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

import f10_support as s

pytestmark = pytest.mark.git

MEASURING = re.compile(r"^measuring first: simulating (\d+) conversations?, capped at \$[0-9.]+$")
SPENT = re.compile(r"\$([0-9.]+) of \$([0-9.]+) spent by this workflow this month")


@pytest.fixture
def unmeasured(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Make a world whose home holds no finished conversation: nothing is measured."""
    import f10_world

    monkeypatch.setattr(f10_world.World, "measure", lambda self: None)
    monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)

    def make(**options: Any) -> Any:
        return worlds(register=False, **options)

    return make


def descriptions(done: s.Done) -> list[str]:
    return [one["description"] for one in done.statuses if one["context"] == s.BASELINE_CONTEXT]


def test_the_first_baseline_measures_first_then_finishes(unmeasured: Any) -> None:
    world = unmeasured()
    done = world.baseline()
    said = descriptions(done)
    last = done.last(s.BASELINE_CONTEXT)
    assert last["state"] == "success", f"the baseline did not finish: {said}\n{done.out[-1500:]}"
    assert last["description"].startswith("measured first"), last["description"]
    measuring = [line for line in said if MEASURING.match(line)]
    assert len(measuring) == 1, said
    assert said.index(measuring[0]) < next(i for i, line in enumerate(said) if line.startswith("simulating a baseline")), said
    smokes, baselines = world.made("smoke"), world.made("baseline")
    assert [j["status"] for j in smokes] == ["done"] and [j["status"] for j in baselines] == ["done"], (smokes, baselines)
    assert int(MEASURING.match(measuring[0]).group(1)) == smokes[0]["progress"]["episodes_total"]
    assert smokes[0]["created_at"] <= baselines[0]["created_at"]


def test_the_month_counts_the_smoke_and_the_baseline(unmeasured: Any) -> None:
    world = unmeasured(workflow=s.workflow_text(cap="2.00", month="5.00"))
    world.prove(each="0.01", cost_each="0.01")
    done = world.baseline()
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success", done.out[-1500:]
    jobs = world.made("smoke") + world.made("baseline")
    total = sum((Decimal(str(j["progress"]["spent_usd"])) for j in jobs), Decimal(0))
    assert total > 0, jobs
    found = SPENT.search(done.summary)
    assert found is not None, done.summary[-1500:]
    assert Decimal(found.group(1)) == total and Decimal(found.group(2)) == Decimal("5.00"), (found.group(0), total)


def test_a_smoke_stopped_at_the_cap_ends_the_step_and_no_baseline_starts(unmeasured: Any) -> None:
    """The cap holds one call to the model and no more than one conversation: the measuring
    smoke starts, is stopped at the cap, and the step ends there."""
    world = unmeasured(workflow=s.workflow_text(cap="0.40", month="5.00"))
    world.prove(each=None, cost_each="0.40")         # a dry run prices nothing; each conversation costs the whole cap
    done = world.baseline()
    last = done.last(s.BASELINE_CONTEXT)
    assert last["state"] == "pending" and last["description"].startswith("stopped at the cap"), last
    assert [j["status"] for j in world.made("smoke")] == ["stopped"]
    assert world.made("baseline") == []


def test_a_cap_that_cannot_hold_one_call_starts_no_smoke_and_says_so(unmeasured: Any) -> None:
    """On a runner where nothing has run, a workflow cap below what is held for one call to the
    model: the measuring smoke's plan is not ready, so no smoke and no baseline is started and
    nothing is spent. The status says the lab's own sentence: the cap, the model and what one
    call holds."""
    world = unmeasured(workflow=s.workflow_text(cap="0.01", month="5.00"))
    world.prove(each=None, cost_each="0.01")
    done = world.baseline()
    last = done.last(s.BASELINE_CONTEXT)
    assert last["state"] == "error" and "cannot hold one call" in last["description"], last
    assert world.made("smoke") == [] and world.made("baseline") == []


def test_it_measures_once_and_a_later_baseline_does_not_measure_again(unmeasured: Any) -> None:
    world = unmeasured()
    assert world.baseline().last(s.BASELINE_CONTEXT)["state"] == "success"
    world.runner.attempt = 2
    world.github.run["run_attempt"] = 2
    done = world.baseline()
    last = done.last(s.BASELINE_CONTEXT)
    assert last["state"] == "success" and not last["description"].startswith("measured first"), last
    assert not [line for line in descriptions(done) if MEASURING.match(line)]
    assert len(world.made("smoke")) == 1 and len(world.made("baseline")) == 2
