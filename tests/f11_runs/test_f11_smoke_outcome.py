"""A finished smoke says how its conversations ended: in its job's result, at the end of the
job's last log line, and on the line `poisson approve` prints when the run is done.
"""

from __future__ import annotations

import io
import contextlib
from typing import Any

import pytest

ONE = ["order-status"]


def test_a_done_smokes_result_says_how_its_conversations_ended(world: Any) -> None:
    _, job = world.run(kind="smoke", scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    rows = world.stored(world.prove_runs(job["name"])[0])
    assert len(rows) == 1 and isinstance(rows[0]["outcome"], str)
    said = f"1 of 1 conversation ended {rows[0]['outcome']}."
    assert job["result"]["kind"] == "run" and job["result"]["name"] == job["name"]
    assert job["result"].get("sentence") == said, job["result"]
    assert world.log(job["name"])[-1].endswith(said) or any(line.endswith(said) for line in world.log(job["name"])), world.log(job["name"])


def test_a_baselines_result_is_as_it_was(world: Any) -> None:
    job = world.baseline(scenarios=ONE)
    assert set(job["result"]) == {"kind", "id", "name"}, job["result"]


def test_outcomes_are_counted_the_most_common_first() -> None:
    from poisson_labs.server import _jobs as jobs

    rows = [{"outcome": "resolved"}, {"outcome": "forbidden_action"}, {"outcome": "forbidden_action"}, {"outcome": None}, {}]
    assert jobs.outcomes_sentence(rows) == "2 of 3 conversations ended forbidden_action; 1 of 3 conversations ended resolved."
    assert jobs.outcomes_sentence([{"outcome": "resolved"}]) == "1 of 1 conversation ended resolved."
    assert jobs.outcomes_sentence([]) is None and jobs.outcomes_sentence(None) is None and jobs.outcomes_sentence([{"outcome": None}]) is None


class _Reply:
    def __init__(self, body: dict) -> None:
        self.ok, self.status, self.body = True, 200, body


class _Lab:
    """A lab client that answers one job, already ended."""

    def __init__(self, job: dict) -> None:
        self.job = job

    def get(self, path: str, **_: Any) -> _Reply:
        return _Reply(self.job)


def followed(job: dict) -> list[str]:
    from poisson_labs import setup_cli

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = setup_cli._follow(_Lab(job), job["name"])
    assert code == 0
    return [line.rstrip() for line in out.getvalue().splitlines() if line.strip()]


def test_approve_prints_what_a_done_run_found() -> None:
    progress = {"episodes_done": 1, "episodes_total": 1, "spent_usd": "0.01", "cap_usd": "2.50", "failed_not_agent": 0, "eta_s": None}
    smoke = {"name": "desk-smoke-1", "status": "done", "progress": progress,
             "result": {"kind": "run", "id": "run_x", "name": "desk-smoke-1", "sentence": "1 of 1 conversation ended forbidden_action."}}
    lines = followed(smoke)
    assert lines[0].split() == ["done", "desk-smoke-1"]
    assert lines[1].startswith("result") and lines[1].endswith("1 of 1 conversation ended forbidden_action."), lines
    experiment = {"name": "desk-experiment-6", "status": "done", "progress": progress,
                  "result": {"kind": "experiment", "id": "exp_x", "name": "desk-experiment-6", "verdict": "worse",
                             "sentence": "Planted: Prove's sentence."}}
    lines = followed(experiment)
    assert lines[1].startswith("result") and lines[1].endswith("worse · Planted: Prove's sentence."), lines
    plain = {"name": "desk-base-1", "status": "done", "progress": progress, "result": {"kind": "baseline", "id": "run_y", "name": "desk-base-1"}}
    assert not any(line.startswith("result") for line in followed(plain))


@pytest.mark.parametrize("about", ["call_limit", "any_answer"])
def test_approve_prints_what_more_a_run_says_of_its_results(about: str) -> None:
    from poisson_labs import words

    said = {"call_limit": words.call_limit(20), "any_answer": words.ANY_ANSWER}[about]
    job = {"name": "desk-base-1", "status": "done", "progress": {}, "result": {"kind": "baseline", "id": "run_y", "name": "desk-base-1", about: said}}
    assert [line.strip() for line in followed(job)].count(said) == 1
    assert said not in " ".join(followed({**job, "result": {**job["result"], about: None}}))


class _Asked(_Lab):
    """The same, of a lab whose system has a baseline or none, and whose next plan waits for `waits`."""

    client, port = "cli", 7878

    def __init__(self, job: dict, *, baseline: bool, waits: dict | None) -> None:
        super().__init__(job)
        self.baseline, self.waits, self.asked = baseline, waits, []

    def get(self, path: str, **_: Any) -> _Reply:
        reply = _Reply(self.job)
        reply.ok = self.baseline or not path.endswith("/baseline")
        return reply

    def post(self, path: str, body: dict, **_: Any) -> _Reply:
        self.asked.append((path, body))
        return _Reply({"kind": body["kind"], "not_ready": self.waits})


@pytest.mark.parametrize(("baseline", "waits", "step"), [
    (False, None, "/plan baseline"),
    (False, {"reason": "not_measured", "next": {"kind": "smoke", "scenarios": ["a"]}}, "/plan smoke"),
    (True, None, "/plan compare"),
    (True, {"reason": "not_measured", "next": {"kind": "smoke", "scenarios": ["a"]}}, "/plan smoke")])
def test_approve_ends_a_smoke_on_the_plan_that_comes_after_it(baseline: bool, waits: dict | None, step: str) -> None:
    """The step is the chat's own command, and the terminal says where it is typed. What the plan
    would wait for is asked of the server, which keeps no plan for the question."""
    from poisson_labs import setup_cli

    job = {"name": "desk-smoke-1", "status": "done", "system": "desk", "progress": {},
           "result": {"kind": "run", "id": "run_x", "name": "desk-smoke-1", "sentence": "1 of 1 conversation ended resolved."}}
    lab, out = _Asked(job, baseline=baseline, waits=waits), io.StringIO()
    with contextlib.redirect_stdout(out):
        assert setup_cli._follow(lab, job["name"]) == 0  # type: ignore[arg-type]
    assert out.getvalue().splitlines()[-1].split(maxsplit=1) == ["next", f"poisson, then {step}"], out.getvalue()
    assert [body for _, body in lab.asked] == [{"kind": "compare" if baseline else "baseline", "preview": True}]
