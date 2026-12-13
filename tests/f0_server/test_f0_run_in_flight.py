"""The run a running job is writing is the job's own.

While a job's sweep goes, Prove already lists the run it is writing. The lab does not yet hold it
under the job, so the list of runs gave it a name made from Prove's number (`<system>-run-1`), with
no role, no start and nothing recorded, and the job's own run name answered `not_found` until the
sweep ended. So a page showing the running job had a row nobody started beside it, and could draw
none of the conversations that had finished.

While the sweep goes, the list of runs leaves that run out: it is listed once its job holds it.
The conversations it has finished so far are served under the job's run name. The run itself is
still `not_found` until then, since nothing of it but its rows is settled.
"""

from __future__ import annotations

from typing import Any

from f0_support import names_of, q, wait
from test_f0_jobs import TERMINAL, slower, start_slow


def run_of(job: str) -> str:
    system, number = job.rsplit("-compare-", 1)
    return f"{system}-arm-{number}"


def test_the_run_a_job_is_writing_is_not_listed_under_a_name_of_its_own(labs: Any) -> None:
    lab = labs(script=slower(None, 4000))
    job = start_slow(lab)
    before = set(names_of(lab.api, f"/systems/{lab.s}/runs")) - {run_of(job)}
    running = wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    assert running["status"] == "running", running["status"]
    assert list(lab.tools.store.glob("*/events.jsonl")), "Prove's stand-in made no run folder while it ran"
    listed = lab.api.items(f"/systems/{lab.s}/runs")
    extra = [run["name"] for run in listed if run["name"] not in before]
    assert extra == [], f"while {job} runs the list of runs holds {extra}"
    lab.api.get(f"/runs/{q(run_of(job))}").must_be_error(404, "not_found")
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)


def test_the_conversations_a_running_job_has_finished_are_served_under_its_run_name(labs: Any) -> None:
    lab = labs(script=slower(None, 4000))
    job = start_slow(lab)
    running = wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    assert running["status"] == "running", running["status"]
    rows = lab.api.get(f"/runs/{q(run_of(job))}/rows").must_be(200).json
    assert rows["kind"] == "row" and len(rows["items"]) <= running["progress"]["episodes_total"]
    for row in rows["items"]:
        assert row["scenario"] and "outcome" in row and "seed" in row
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)


def test_a_name_no_running_job_is_writing_is_still_not_found(labs: Any) -> None:
    lab = labs(script=slower(None, 4000))
    job = start_slow(lab)
    wait(lab.api, job, until=lambda j: j["status"] in TERMINAL or (j["progress"]["episodes_done"] or 0) >= 1)
    lab.api.get(f"/runs/{q(lab.s + '-arm-999')}/rows").must_be_error(404, "not_found")
    lab.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    wait(lab.api, job)


def test_once_the_job_ends_its_run_is_listed_with_who_started_it(lab: Any) -> None:
    from f0_support import run_to_end

    _, job = run_to_end(lab.api, lab.fx)
    name = job["result"]["name"] if job["kind"] != "compare" else run_of(job["name"])
    listed = {run["name"]: run for run in lab.api.items(f"/systems/{lab.s}/runs")}
    assert name in listed and listed[name]["started"] is not None and listed[name]["role"] is not None
    lab.api.get(f"/runs/{q(name)}").must_be(200)


class _Worker:
    def __init__(self, now: str | None, folder: Any) -> None:
        self.now, self.folder = now, folder

    def run_folder(self) -> Any:
        return self.folder


class _Folder:
    def __init__(self, name: str) -> None:
        self.name = name


class _Lab:
    def __init__(self, jobs: dict[str, Any], worker: Any) -> None:
        self.jobs, self.worker = jobs, worker


def _in_flight(kind: str, name: str, *, status: str = "running", system: str = "desk", runs: Any = None, folder: Any = _Folder("20261211T000000Z-abcd"),
               now: str | None = None, asked: str = "desk") -> Any:
    from poisson_labs.server import _lab as labs

    held = {"job": {"kind": kind, "system": system, "status": status}, "runs": runs}
    return labs.Lab.in_flight(_Lab({name: held}, _Worker(now if now is not None else name, folder)), asked)  # type: ignore[arg-type]


def test_the_run_in_flight_is_named_as_its_job_will_hold_it() -> None:
    """In process: the worker says which folder the sweep in hand made, and the job's kind says
    what the run will be named."""
    assert _in_flight("baseline", "desk-base-2") == ("desk-base-2", "20261211T000000Z-abcd")
    assert _in_flight("smoke", "desk-smoke-4") == ("desk-smoke-4", "20261211T000000Z-abcd")
    assert _in_flight("compare", "desk-compare-7") == ("desk-arm-7", "20261211T000000Z-abcd")
    # the job in hand reads queued for the instant before it is marked running
    assert _in_flight("baseline", "desk-base-2", status="queued") == ("desk-base-2", "20261211T000000Z-abcd")
    # a job of more than one run: the run in flight is its side's, the first side the job does
    # not hold yet, named as the job will hold it
    assert _in_flight("fix", "desk-fix-1") == ("desk-fix-1-old", "20261211T000000Z-abcd")
    old = [{"name": "desk-fix-1-old", "role": "old", "prove_run": "20261211T000000Z-0001"}]
    assert _in_flight("fix", "desk-fix-1", runs=old) == ("desk-fix-1-new", "20261211T000000Z-abcd")
    assert _in_flight("experiment", "desk-experiment-2") == ("desk-experiment-2-a", "20261211T000000Z-abcd")
    a = [{"name": "desk-experiment-2-a", "role": "a", "prove_run": "20261211T000000Z-0001"}]
    assert _in_flight("experiment", "desk-experiment-2", runs=a) == ("desk-experiment-2-b", "20261211T000000Z-abcd")
    # a demo recording keeps no run of its own under the job: its run in flight is known, not named
    assert _in_flight("demo_recording", "desk-demo-1") == (None, "20261211T000000Z-abcd")


def test_no_run_is_in_flight_without_a_running_job_of_the_system_and_a_folder_it_made() -> None:
    assert _in_flight("baseline", "desk-base-2", status="done") is None
    assert _in_flight("baseline", "desk-base-2", status="stopped") is None
    assert _in_flight("baseline", "desk-base-2", folder=None) is None
    assert _in_flight("baseline", "desk-base-2", asked="other") is None
    assert _in_flight("baseline", "desk-base-2", now="desk-base-9") is None
    # once the job holds the run, it is a run of the list and no longer in flight
    assert _in_flight("baseline", "desk-base-2", runs=[{"name": "desk-base-2", "prove_run": "20261211T000000Z-abcd"}]) is None
    from poisson_labs.server import _lab as labs

    assert labs.Lab.in_flight(_Lab({}, None), "desk") is None  # type: ignore[arg-type]
