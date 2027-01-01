"""A check whose job the lab's server no longer has, or says nothing readable about, ends.

The server's 404 is the last word on a job, so the check ends at it. Another error, or an answer
that is no job, can pass: it is asked again, `POLL_TRIES` times in a row, and then the check ends
the same way. So it is for a job whose status is none of those the server gives. On each the job is
asked to stop, by its own name, and the month counts it: at what it spent, and at its cap until that
is known. An answer that leaves out the job's name, its cap or its counts takes none of them away.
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
        self.paths: list[str] = []

    def get(self, path: str, **how: Any) -> Any:
        self.asked.append("look")
        self.paths.append(path)
        return self._reply(*self.looks[min(self.asked.count("look"), len(self.looks)) - 1])

    def post(self, path: str, body: Any = None, **how: Any) -> Any:
        assert path == "/jobs/a-compare-1/stop"
        self.asked.append("stop")
        return self._reply(*self.stop)

    @staticmethod
    def _reply(status: int, doc: Any) -> Any:
        from poisson_labs.github import _lab as labs

        return labs.Reply(status, b"<html>" if doc is None else json.dumps(doc).encode("utf-8"), None)


def watched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, server: Server, *, job: dict[str, Any] = RUNNING, month: str = "0",
            cancelled: bool = False) -> tuple[Any, Any, list[Any]]:
    from poisson_labs.github import _run as run
    from poisson_labs.github import _workflow as workflow

    monkeypatch.setattr(run, "POLL_SECONDS", 0.0)
    monkeypatch.setattr(run, "STOP_WAIT", 0.5)
    made = run.Run({"GITHUB_REPOSITORY": s.REPOSITORY, "GITHUB_RUN_ID": "1"}, run.Event("pull_request", "check", "a" * 40, "a" * 40, number=7), tmp_path)
    made.settings = workflow.read(s.workflow_text())
    made.lab = server  # type: ignore[assignment]
    made.month_spent = Decimal(month)
    if cancelled:
        made.interrupted.set()
        monkeypatch.setattr(run.hub, "pull", lambda *_: None)
    ended: list[Any] = []
    monkeypatch.setattr(made, "end", lambda system, ending: ended.append(ending))
    system = run.System(".", tmp_path, "cs-agents")
    return made.watch(system, dict(job)), system, ended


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


# ---- an answer that leaves something out

SPENDING = {**RUNNING, "progress": {"cap_usd": "2.00", "spent_usd": "0.61", "episodes_done": 9, "episodes_total": 24}}
MISSING = (404, {"error": "not_found", "sentence": "There is no record of that name."})


@pytest.mark.unit
@pytest.mark.parametrize(("looks", "stop", "month"), [
    ([BUSY], BUSY, "5.00"),
    ([BUSY], (200, {"name": "a-compare-1", "status": "stopped"}), "5.00"),
    ([BUSY], (200, {"name": "a-compare-1", "status": "stopped", "progress": {"spent_usd": "0.71"}}), "3.71"),
    ([(200, {"status": "running"}), MISSING], MISSING, "5.00"),
    ([(200, {"status": "running", "progress": {"cap_usd": None, "spent_usd": None}}), MISSING], (200, {"status": "stopped", "progress": None}), "5.00"),
], ids=["nothing of the stop", "a stop with no spend", "a stop with its spend", "a look with the status alone", "looks and a stop with nothing in them"])
def test_the_month_counts_a_job_at_its_cap_until_its_spend_is_known(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, looks: list[tuple[int, Any]],
                                                                    stop: tuple[int, Any], month: str) -> None:
    """$3.00 is in the month, and the job runs under a cap of $2.00. `Server.post` takes a stop at the job's own address only."""
    server = Server(looks, stop)
    job, system, [ending] = watched(monkeypatch, tmp_path, server, job=SPENDING, month="3.00")
    assert job is None and ending.state == "error" and server.asked.count("stop") == 1
    assert set(server.paths) == {"/jobs/a-compare-1"}
    assert system.report["month"]["spent"] == Decimal(month)


@pytest.mark.unit
@pytest.mark.parametrize("status", ["done", "failed", "stopped"])
def test_a_job_that_ends_with_its_status_alone_keeps_its_name_and_is_counted_at_its_cap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str) -> None:
    job, system, ended = watched(monkeypatch, tmp_path, Server([(200, {"status": status})]), job=SPENDING, month="3.00")
    assert ended == [] and (job["name"], job["status"]) == ("a-compare-1", status)
    assert job["progress"]["cap_usd"] == "2.00" and (job["progress"]["episodes_done"], job["progress"]["episodes_total"]) == (9, 24)
    assert job["progress"].get("spent_usd") is None, "what it had spent at an earlier look is not what it spent"
    assert system.report["month"]["spent"] == Decimal("5.00")


@pytest.mark.unit
def test_a_job_is_counted_at_what_it_spent_where_that_is_over_its_cap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    over = {**SPENDING, "progress": {"cap_usd": "2.00", "spent_usd": "2.10"}}
    _, system, _ = watched(monkeypatch, tmp_path, Server([(200, {"status": "done"})]), job=over, month="3.00")
    assert system.report["month"]["spent"] == Decimal("5.10")


@pytest.mark.unit
def test_a_cancelled_check_whose_stop_says_nothing_of_the_spend_is_counted_at_its_cap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    server = Server([(200, SPENDING)], (200, {"status": "stopped"}))
    job, system, [ending] = watched(monkeypatch, tmp_path, server, job=SPENDING, month="3.00", cancelled=True)
    assert job is None and server.asked == ["stop"] and system.report["month"]["spent"] == Decimal("5.00")
    assert ending.description == "stopped. 9 of 24 conversations finished and are kept. There is no verdict."


@pytest.mark.run
def test_a_start_that_is_answered_with_the_status_alone_is_followed_by_the_plans_name_and_cap(scene: s.Scene) -> None:
    """A job goes by the name of the plan it was started from."""
    started = scene.backend._O24

    def bare(seen: Any, match: Any, body: Any) -> Any:
        started(seen, match, body)
        return 202, "application/json", {"status": "queued"}

    without_its_job(scene)
    scene.backend._O24 = bare  # type: ignore[method-assign]
    done = scene.run(timeout=25)
    [name] = scene.backend.jobs
    assert done.code == 1 and [seen.path for seen in (*scene.backend.of("O26"), *scene.backend.of("O28"))] == [f"/jobs/{name}", f"/jobs/{name}/stop"]
    assert month_in(done.summary) == Decimal("2.00")


@pytest.mark.run
def test_a_check_stopped_at_its_cap_says_the_last_spend_it_read(scene: s.Scene) -> None:
    state = scene.backend._state

    def spending(name: str) -> dict[str, Any]:
        held = state(name)
        if held["status"] == "running":
            held["progress"]["spent_usd"] = "1.97"
            return held
        return held if held["status"] == "queued" else {"status": "stopped", "stop_reason": "cap"}

    scene.backend.statuses = ["queued", "running", "stopped"]
    scene.backend._state = spending  # type: ignore[method-assign]
    done = scene.run()
    status = done.last(s.CONTEXT)
    assert status["state"] == "pending" and status["description"].endswith(" conversations, $1.97 of $2.00. There is no verdict."), status
    assert month_in(done.summary) == Decimal("2.00")


@pytest.mark.run
def test_a_job_of_the_month_whose_status_is_not_known_is_counted_at_its_cap(scene: s.Scene) -> None:
    """The month's other jobs are counted by the same rule: $0.61 is what this one has spent so far."""
    scene.backend.jobs_before = [s.month_job("0.61", n=1, status="unavailable"), s.month_job("1.00", n=2)]
    assert month_in(scene.run().summary) == Decimal("3.61")


# ---- a status that is none of the server's

UNKNOWN = (200, {**RUNNING, "status": "unavailable", "progress": {"cap_usd": "9.00", "spent_usd": "0.90"}})


@pytest.mark.unit
@pytest.mark.parametrize("looks", [[UNKNOWN, UNKNOWN], [UNKNOWN, BUSY]], ids=["each time", "in turns with a 503"])
def test_a_status_nobody_knows_is_asked_for_twelve_times_and_then_the_job_is_stopped(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                                                     looks: list[tuple[int, Any]]) -> None:
    server = Server([(200, SPENDING), *looks * 10, (200, DONE)], BUSY)
    job, system, [ending] = watched(monkeypatch, tmp_path, server, job=SPENDING, month="3.00")
    assert job is None and server.asked[:14] == ["look"] * 13 + ["stop"]
    assert ending.state == "error" and ending.refusal.startswith(SILENT)
    assert system.report["month"]["spent"] == Decimal("5.00"), "counted at the cap of the last job that could be read"


@pytest.mark.unit
@pytest.mark.parametrize("status", ["queued", "running"])
def test_a_job_that_goes_on_is_followed_for_as_long_as_it_does(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str) -> None:
    server = Server([(200, {**RUNNING, "status": status})] * 40 + [UNKNOWN] * 11 + [(200, {**RUNNING, "status": status})] + [UNKNOWN] * 11 + [(200, DONE)])
    job, system, ended = watched(monkeypatch, tmp_path, server)
    assert job == DONE and ended == [] and "stop" not in server.asked and system.report["month"]["spent"] == Decimal("0.61")
