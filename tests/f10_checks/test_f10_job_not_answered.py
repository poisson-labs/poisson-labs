"""A check whose job the lab's server no longer has, or says nothing readable about, ends.

The server's 404 is the last word on a job, so the check ends at it. Another error, or an answer
that is no job, can pass: it is asked again, `POLL_TRIES` times in a row, and then the check ends
the same way. On both the job is asked to stop, and the month counts it: at what it spent, and at
its cap when that is not known.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
from test_f10_measuring_in_the_month import kinds, measuring, month_in  # noqa: F401 - `measuring` is a fixture

GONE = "The lab's server no longer has the job this run started, so its result cannot be read."
SILENT = "The lab's server gave no answer about the job this run started, asked 12 times in a row."


def without_its_job(scene: s.Scene) -> None:
    """The server loses the job once it has started."""
    def gone(seen: Any, match: Any, body: Any) -> Any:
        return scene.backend._not_found()

    scene.backend.statuses = ["running"]
    scene.backend._O26 = scene.backend._O28 = gone  # type: ignore[method-assign]


@pytest.mark.run
def test_a_check_whose_job_is_gone_ends_with_the_reason(scene: s.Scene) -> None:
    without_its_job(scene)
    done = scene.run(timeout=25)
    assert done.code == 1, f"the check did not end:\n{done.out[-800:]}"
    status = done.last(s.CONTEXT)
    assert (status["state"], status["description"]) == ("error", f"did not finish: {GONE}")
    assert len(scene.backend.of("O26")) == 1 and len(scene.backend.of("O28")) == 1
    assert GONE in done.summary and month_in(done.summary) == Decimal("2.00")


@pytest.mark.run
def test_a_measuring_job_that_is_gone_ends_the_run_before_its_baseline(measuring: s.Scene) -> None:  # noqa: F811
    without_its_job(measuring)
    done = measuring.run(timeout=25)
    assert done.code == 1 and kinds(measuring) == ["smoke"]
    assert done.statuses[-1]["description"] == f"did not finish: {GONE}"
    assert month_in(done.summary) == Decimal("12.00")


# ---- asked again, in process, with no wait between two looks

RUNNING = {"name": "a-compare-1", "status": "running", "progress": {"cap_usd": "2.00"}}
DONE = {**RUNNING, "status": "done", "progress": {"cap_usd": "2.00", "spent_usd": "0.61"}}
STOPPED = {**RUNNING, "status": "stopped", "progress": {"cap_usd": "2.00", "spent_usd": "0.26"}}
BUSY = (503, {"error": "busy", "sentence": "The home's files could not be read."})
NO_ANSWERS = {"a 503": BUSY, "a 500 with no text": (500, None), "a page": (200, None), "a list": (200, []), "another document": (200, {"items": []})}


class Server:
    """Answers each look at the job from a list, the last one for good, and a stop."""

    def __init__(self, looks: list[tuple[int, Any]], stop: tuple[int, Any] = (200, STOPPED)) -> None:
        self.looks, self.stop = looks, stop
        self.asked: list[str] = []

    def get(self, path: str, **how: Any) -> Any:
        self.asked.append("look")
        return self._reply(*self.looks[min(self.asked.count("look"), len(self.looks)) - 1])

    def post(self, path: str, body: Any = None, **how: Any) -> Any:
        assert path == "/jobs/a-compare-1/stop"
        self.asked.append("stop")
        return self._reply(*self.stop)

    @staticmethod
    def _reply(status: int, doc: Any) -> Any:
        from poisson_labs.github import _lab as labs

        return labs.Reply(status, b"<html>" if doc is None else json.dumps(doc).encode("utf-8"), None)


def watched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: Server) -> tuple[Any, Any, list[Any]]:
    from poisson_labs.github import _run as run
    from poisson_labs.github import _workflow as workflow

    monkeypatch.setattr(run, "POLL_SECONDS", 0.0)
    monkeypatch.setattr(run, "STOP_WAIT", 0.5)
    made = run.Run({"GITHUB_REPOSITORY": s.REPOSITORY, "GITHUB_RUN_ID": "1"}, run.Event("pull_request", "check", "a" * 40, "a" * 40, number=7), tmp_path)
    made.settings = workflow.read(s.workflow_text())
    made.lab = server  # type: ignore[assignment]
    ended: list[Any] = []
    monkeypatch.setattr(made, "end", lambda system, ending: ended.append(ending))
    system = run.System(".", tmp_path, "cs-agents")
    return made.watch(system, dict(RUNNING)), system, ended


@pytest.mark.unit
@pytest.mark.parametrize("answer", NO_ANSWERS.values(), ids=NO_ANSWERS)
def test_an_answer_that_is_no_job_is_asked_for_twelve_times_and_then_ends_the_check(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                                    answer: tuple[int, Any]) -> None:
    server = Server([answer])
    job, system, [ending] = watched(monkeypatch, tmp_path, server)
    assert job is None and server.asked == ["look"] * 12 + ["stop"]
    assert ending.state == "error" and ending.refusal.startswith(SILENT) and ending.description == f"did not finish: {ending.refusal}"[:140]
    assert ("It last said: The home's files could not be read." in ending.refusal) == (answer is BUSY)
    assert system.report["month"]["spent"] == Decimal("0.26"), "what the stopped job spent is known"


@pytest.mark.unit
@pytest.mark.parametrize("answer", NO_ANSWERS.values(), ids=NO_ANSWERS)
def test_a_server_that_says_nothing_of_the_stop_either_leaves_the_job_counted_at_its_cap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                                          answer: tuple[int, Any]) -> None:
    job, system, [ending] = watched(monkeypatch, tmp_path, Server([BUSY], stop=answer))
    assert job is None and ending.state == "error" and system.report["month"]["spent"] == Decimal("2.00")


@pytest.mark.unit
def test_an_answer_in_between_starts_the_count_again(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    server = Server([BUSY] * 11 + [(200, RUNNING)] + [BUSY] * 11 + [(200, DONE)])
    job, system, ended = watched(monkeypatch, tmp_path, server)
    assert job == DONE and ended == [] and "stop" not in server.asked
    assert system.report["month"]["spent"] == Decimal("0.61")


@pytest.mark.unit
def test_a_job_that_is_gone_after_a_while_ends_the_check_at_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    missing = (404, {"error": "not_found", "sentence": "There is no record of that name."})
    server = Server([(200, RUNNING), BUSY, missing], stop=missing)
    job, system, [ending] = watched(monkeypatch, tmp_path, server)
    assert job is None and server.asked == ["look"] * 3 + ["stop"] and ending.refusal == GONE
