"""A first baseline and the measuring before it stay inside the caps a person typed.

`poisson github setup` says "One check or one baseline may spend at most ${cap}". On a runner that
has measured nothing, one baseline is two jobs: the smoke that measures one conversation of each
scenario, then the baseline. The two together spend at most the run's cap: the baseline's own cap
is the smaller of what the measuring left of the run's cap and what is left of the month. The
smoke's start carries the month's cap, so the server holds it under its one lock, as for every
other start. A baseline whose estimate does not fit what is left is not started, and the status
says so and says what the measuring spent.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

import f10_support as s
from test_f10_measure_first import MEASURING, descriptions, unmeasured  # noqa: F401 - `unmeasured` is a fixture

NOT_MEASURED = {"reason": "not_measured", "sentence": "Nothing is measured here yet.", "next": {"kind": "smoke"}}
OVER_CAP = {"reason": "over_cap", "sentence": "This plan's estimate is above its cap.", "next": None}


class Runner:
    """Lane N's scene on a runner that has measured nothing. The stand-in server holds the first
    baseline's plan back as `not_measured` until a smoke has finished, and each job spends what
    the test says it does. `refuse` names a kind of job whose start answers `over_month_cap`."""

    def __init__(self, scene: s.Scene, *, smoke: str | None = "0.30", estimate: str | None = "0.61", refuse: str | None = None) -> None:
        self.scene, self.backend = scene, scene.backend
        plan, state, start = self.backend._O20, self.backend._state, self.backend._O24

        def planned(seen: Any, match: Any, body: Any) -> Any:
            measured = any(self.backend.plans[name]["kind"] == "smoke" for name in self.backend.jobs)
            if body["kind"] == "smoke":
                self.backend.estimate, self.backend.not_ready = None, None
            elif not measured:
                self.backend.estimate, self.backend.not_ready = None, NOT_MEASURED
            else:
                over = estimate is not None and Decimal(estimate) > Decimal(body["cap_usd"])
                self.backend.estimate, self.backend.not_ready = estimate, OVER_CAP if over else None
            return plan(seen, match, body)

        def state_of(name: str) -> dict[str, Any]:
            job = state(name)
            if self.backend.plans[name]["kind"] == "smoke" and job["status"] == "done":
                job["progress"]["spent_usd"] = smoke
            return job

        def started(seen: Any, match: Any, body: Any) -> Any:
            if refuse is not None and self.backend.plans[match["plan"]]["kind"] == refuse:
                return self.backend._error(409, "refused", "This plan's cap is over what is left of this month's cap. Nothing was started.",
                                           "over_month_cap")
            return start(seen, match, body)

        self.backend._O20, self.backend._state, self.backend._O24 = planned, state_of, started  # type: ignore[method-assign]
        scene.runner.dispatch("baseline")

    def run(self) -> dict[str, Any]:
        self.done = self.scene.run()
        return self.done.last(s.BASELINE_CONTEXT)

    def caps(self, kind: str) -> list[str]:
        return [body["cap_usd"] for body in self.scene.planned if body["kind"] == kind]

    def kinds(self) -> list[str]:
        """The jobs that were started, by kind, in order."""
        return [self.backend.plans[name]["kind"] for name in self.backend.jobs]


# ---------------------------------------------------------------- the run's cap holds the two together

@pytest.mark.run
def test_the_baselines_cap_is_what_the_measuring_left_of_the_runs(scene: s.Scene) -> None:
    runner = Runner(scene, smoke="0.30")
    last = runner.run()
    assert last["state"] == "success", runner.done.out[-1500:]
    assert runner.caps("smoke") == ["2.00"] and runner.kinds() == ["smoke", "baseline"]
    assert Decimal(runner.caps("baseline")[-1]) == Decimal("1.70")
    assert any(line.startswith("simulating a baseline") and "capped at $1.70" in line for line in descriptions(runner.done))


@pytest.mark.run
@pytest.mark.parametrize(("before", "smoke", "cap"), [("39.00", "0.30", "0.70"), ("38.50", "0.30", "1.20"), ("38.00", "0.30", "1.70"),
                                                       ("20.00", "0.30", "1.70")])
def test_the_smaller_of_the_two_rests_holds(scene: s.Scene, before: str, smoke: str, cap: str) -> None:
    """The month's cap is $40.00, the run's $2.00: what is left of either, once the smoke's spend
    is taken from both, is the baseline's cap when it is the smaller."""
    scene.backend.jobs_before = [s.month_job(before, n=1)]
    runner = Runner(scene, smoke=smoke)
    assert runner.run()["state"] == "success", runner.done.out[-1500:]
    assert Decimal(runner.caps("baseline")[-1]) == Decimal(cap)


@pytest.mark.run
def test_a_smoke_whose_spend_is_not_known_is_counted_at_its_cap(scene: s.Scene) -> None:
    """Never at nothing: with all of the run's cap counted, there is nothing left to plan with."""
    runner = Runner(scene, smoke=None)
    last = runner.run()
    assert last["state"] == "pending" and runner.kinds() == ["smoke"], last
    assert len(runner.caps("baseline")) == 1, "a baseline was planned with nothing left of the run's cap"


@pytest.mark.run
def test_an_estimate_that_no_longer_fits_the_runs_cap_starts_no_baseline(scene: s.Scene) -> None:
    """$1.90 fits the $2.00 cap and not the $1.70 the measuring left of it."""
    runner = Runner(scene, smoke="0.30", estimate="1.90")
    last = runner.run()
    assert runner.kinds() == ["smoke"]
    assert last["state"] == "pending" and last["description"] == (
        "not run: estimated at $1.90, over the $1.70 left of the $2.00 cap in poisson.yml. Measuring first spent $0.30.")
    assert runner.done.manifest()["status"]["reason"] == "over_cap" and runner.done.code == 0


@pytest.mark.run
def test_an_estimate_equal_to_what_is_left_starts(scene: s.Scene) -> None:
    runner = Runner(scene, smoke="0.30", estimate="1.70")
    assert runner.run()["state"] == "success" and runner.kinds() == ["smoke", "baseline"]


@pytest.mark.run
def test_with_all_of_the_cap_spent_on_measuring_no_baseline_is_planned(scene: s.Scene) -> None:
    runner = Runner(scene, smoke="2.00")
    last = runner.run()
    assert runner.kinds() == ["smoke"] and len(runner.caps("baseline")) == 1
    assert last["state"] == "pending"
    assert last["description"] == "not run: nothing is left of the $2.00 cap in poisson.yml. Measuring first spent $2.00."


# ---------------------------------------------------------------- the month's cap

@pytest.mark.run
def test_every_start_carries_the_months_cap(scene: s.Scene) -> None:
    runner = Runner(scene)
    runner.run()
    assert runner.kinds() == ["smoke", "baseline"]
    assert [seen.json for seen in scene.started] == [{"month_cap_usd": "40.00"}, {"month_cap_usd": "40.00"}]


@pytest.mark.run
def test_a_smoke_the_server_refuses_for_the_month_ends_the_step(scene: s.Scene) -> None:
    runner = Runner(scene, refuse="smoke")
    last = runner.run()
    assert runner.kinds() == [] and len(runner.caps("baseline")) == 1
    assert last["state"] == "pending" and last["description"] == "not run: over this month's cap in poisson.yml. Nothing was spent."
    assert runner.done.manifest()["status"]["reason"] == "over_month_cap"
    for text in (runner.done.out, runner.done.summary):
        assert "$40.00 is left of $40.00 for this month." in text, text[-1500:]


@pytest.mark.run
@pytest.mark.parametrize("where", ["the estimate", "nothing left", "the server"])
def test_a_baseline_over_the_month_after_measuring_does_not_say_nothing_was_spent(scene: s.Scene, where: str) -> None:
    spent, refuse = {"the estimate": ("39.40", None), "nothing left": ("39.70", None), "the server": ("20.00", "baseline")}[where]
    scene.backend.jobs_before = [s.month_job(spent, n=1)]
    runner = Runner(scene, smoke="0.30", refuse=refuse)
    last = runner.run()
    assert runner.kinds() == ["smoke"]
    assert last["state"] == "pending" and last["description"] == "not run: over this month's cap in poisson.yml. Measuring first spent $0.30."
    assert runner.done.manifest()["status"]["reason"] == "over_month_cap"


@pytest.mark.run
def test_a_baseline_with_no_estimate_after_measuring_does_not_say_nothing_was_spent(scene: s.Scene) -> None:
    runner = Runner(scene, smoke="0.30", estimate=None)
    last = runner.run()
    assert runner.kinds() == ["smoke"] and last["state"] == "pending"
    assert last["description"] == "not run: this check has no cost estimate, so it cannot be held to the cap. Measuring first spent $0.30."


@pytest.mark.unit
def test_the_lines_after_measuring_fit_a_status_and_the_rest_keep_theirs() -> None:
    from poisson_labs import words
    from poisson_labs.words import _status as status

    for reason in ("over_cap", "over_month_cap", "no_estimate"):
        for left in ("123.456789", None):
            line = status.after_measuring(reason, spent="123.456789", estimate="123.456789", left=left, cap="123.456789")
            assert len(line) <= status.LIMIT and line.endswith("Measuring first spent $123.456789.") and "Nothing was spent" not in line
    assert words.status_note("over_cap", estimate="2.01", cap="2.00") == \
        "not run: estimated at $2.01, over the $2.00 cap in poisson.yml. Nothing was spent."


# ---------------------------------------------------------------- on the lab's own server

@pytest.mark.git
def test_on_the_labs_own_server_the_two_jobs_stay_inside_the_runs_cap(unmeasured: Any) -> None:  # noqa: F811
    world = unmeasured(workflow=s.workflow_text(cap="2.00", month="5.00"))
    world.prove(each="0.01", cost_each="0.01")
    done = world.baseline()
    assert done.last(s.BASELINE_CONTEXT)["state"] == "success", done.out[-1500:]
    (smoke,), (baseline,) = world.made("smoke"), world.made("baseline")
    spent = Decimal(str(smoke["progress"]["spent_usd"]))
    assert spent > 0 and len([line for line in descriptions(done) if MEASURING.match(line)]) == 1
    assert Decimal(str(baseline["progress"]["cap_usd"])) == Decimal("2.00") - spent
    assert re.search(r"capped at \$" + re.escape(str(baseline["progress"]["cap_usd"])), " ".join(descriptions(done)))
