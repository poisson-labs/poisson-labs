"""The run a job is writing is the job's own from the first moment Prove lists it to the moment the
job holds it, and a run a person makes beside it is still listed.

Prove lists a run as soon as its folder and its manifest are there, and writes the run's event log
only once the first conversation has ended: for all of the first conversation the event log says
nothing. The manifest says whose run it is from the start: it holds the name the sweep was given,
which for a job's sweep is the name the job will hold the run under. A sweep a person starts
beside the job has another name, or none.

The store here is one Prove's own `Store` writes and reads, and the list holds what `Store.runs`
gives, as the list Prove's command prints does.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

import f0_support  # noqa: F401 - puts the lab's source on the path, as every file of this folder does

SYSTEM = "desk"
EARLIER = "20261201T090000Z-0001"
MINE = "20261211T100000Z-abcd"
THEIRS = "20261211T100001Z-beef"
#: Each kind of job that keeps a run of the system's store, the run it holds already, and the name it
#: gives the sweep in hand.
SWEEPS = [
    ("baseline", "desk-base-2", None, "desk-base-2"),
    ("smoke", "desk-smoke-4", None, "desk-smoke-4"),
    ("compare", "desk-compare-7", None, "desk-arm-7"),
    ("fix", "desk-fix-1", None, "desk-fix-1-old"),
    ("fix", "desk-fix-1", "old", "desk-fix-1-new"),
    ("experiment", "desk-experiment-3", None, "desk-experiment-3-a"),
    ("experiment", "desk-experiment-3", "a", "desk-experiment-3-b"),
]


class Desk:
    """A lab with one system, its store, and a job in hand whose sweep has been started."""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch, kind: str, job: str, holds: str | None) -> None:
        from poisson_labs.server import _jobs as jobs
        from poisson_labs.server import _lab as labs
        from poisson_labs.server import _tools as tools

        monkeypatch.delenv("POISSON_PROVE_STORE", raising=False)
        monkeypatch.setattr(tools, "runs_document", lambda folder: self.listed_by_prove())
        self.folder = tmp / "app"
        self.store = self.folder / "prove-runs"
        self.store.mkdir(parents=True)
        self.lab = labs.Lab(tmp / "home", 0, lambda: datetime.now(timezone.utc))
        self.made(EARLIER, name=None, at="2026-12-01T09:00:00Z")
        self.held: dict[str, Any] = {"job": {"kind": kind, "name": job, "system": SYSTEM, "status": "running", "by": None}, "runs": None}
        if holds is not None:
            first = "20261211T095900Z-0002"
            self.made(first, name=f"{job}-{holds}", at="2026-12-11T09:59:00Z")
            self.held["runs"] = [{"name": f"{job}-{holds}", "role": holds, "prove_run": first}]
        self.lab.jobs[job] = self.held
        self.worker = self.lab.worker = jobs.Worker(self.lab)
        self.worker.now, self.worker.store = job, self.store
        self.worker.before = {p.name for p in self.store.iterdir()}

    def made(self, run_id: str, *, name: str | None, at: str = "2026-12-11T10:00:00Z") -> None:
        """A run as Prove leaves it when its first conversation begins: its folder and its manifest."""
        from poisson_prove.store import RunManifest, Store

        Store(self.store).create_run(RunManifest(run_id=run_id, target_id="desk", t_unit="turns", run_salt="5a17", axis_types={},
                                                 backend="local", environment={}, created_at=at, name=name))

    def listed_by_prove(self) -> dict[str, Any]:
        """Prove's list, the newest run first. A run that is not complete has no number."""
        from poisson_prove.store import Store

        store = Store(self.store)
        read = sorted((store.manifest(run_id) for run_id in store.runs()), key=lambda m: m.created_at, reverse=True)
        return {"schema": "poisson-prove.runs/1",
                "runs": [{"number": None, "run_id": m.run_id, "run_name": m.name or m.run_id, "status": m.status, "backend": m.backend,
                          "target_id": m.target_id, "t_unit": m.t_unit, "rows": store.count(m.run_id), "no_outcome": 0,
                          "created_at": m.created_at} for m in read]}

    def first_conversation_ends(self, run_id: str) -> None:
        with open(self.store / run_id / "events.jsonl", "a", encoding="utf-8") as log:
            log.write(json.dumps({"kind": "progress", "detail": {"done": 1, "kept": 1, "errored": 0, "total": 6}}) + "\n")

    def hold(self, run_id: str, name: str) -> None:
        """The sweep has ended, and its job holds the run."""
        self.held["runs"] = [*(self.held["runs"] or []), {"name": name, "role": None, "prove_run": run_id}]

    def names(self) -> dict[str, str]:
        """The list of runs: each run's name, and Prove's own id for it."""
        return {run["name"]: run["prove"]["run_id"] for run in self.lab.runs(SYSTEM, self.folder)}

    def gained(self) -> dict[str, str]:
        return {name: run_id for name, run_id in self.names().items() if run_id not in self.worker.before}


@pytest.mark.parametrize(("kind", "job", "holds", "name"), SWEEPS, ids=[one[3] for one in SWEEPS])
def test_a_jobs_run_is_never_listed_under_another_name_from_its_folders_first_moment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str,
                                                                                    job: str, holds: str | None, name: str) -> None:
    desk = Desk(tmp_path, monkeypatch, kind, job, holds)
    assert desk.gained() == {} and desk.lab.in_flight(SYSTEM) is None
    desk.made(MINE, name=name)
    assert not (desk.store / MINE / "events.jsonl").exists(), "Prove wrote an event log before a conversation ended"
    assert desk.gained() == {}, "a run nobody made is listed while the job's first conversation runs"
    assert desk.lab.in_flight(SYSTEM) == (name, MINE)
    desk.first_conversation_ends(MINE)
    assert desk.gained() == {}
    assert desk.lab.in_flight(SYSTEM) == (name, MINE)
    desk.hold(MINE, name)
    assert desk.gained() == {name: MINE}
    assert desk.worker.before <= set(desk.names().values()), "a run made before the job is gone from the list"


@pytest.mark.parametrize("theirs", [None, "my-own-try"], ids=["with no name", "with a name of its own"])
def test_a_run_a_person_makes_beside_the_job_is_listed_all_along(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, theirs: str | None) -> None:
    """The person's sweep begins after the job's was started, writes its folder first, and is the
    last to write to its event log: none of it makes the run the job's."""
    desk = Desk(tmp_path, monkeypatch, "baseline", "desk-base-2", None)
    desk.made(THEIRS, name=theirs)
    assert list(desk.gained().values()) == [THEIRS] and desk.lab.in_flight(SYSTEM) is None
    desk.first_conversation_ends(THEIRS)
    assert list(desk.gained().values()) == [THEIRS] and desk.lab.in_flight(SYSTEM) is None, "a person's run is taken for the job's"
    desk.made(MINE, name="desk-base-2")
    assert list(desk.gained().values()) == [THEIRS] and desk.lab.in_flight(SYSTEM) == ("desk-base-2", MINE)
    desk.first_conversation_ends(MINE)
    desk.first_conversation_ends(THEIRS)
    assert list(desk.gained().values()) == [THEIRS] and desk.lab.in_flight(SYSTEM) == ("desk-base-2", MINE)
    assert desk.worker.events(desk.worker.run_folder())["done"] == 1
    desk.hold(MINE, "desk-base-2")
    gained = desk.gained()
    assert gained.pop("desk-base-2") == MINE and list(gained.values()) == [THEIRS]


@pytest.mark.parametrize("moment", ["runs_document", "in_flight", "run_names", "read_tags"])
def test_a_run_its_job_takes_hold_of_while_the_list_is_made_has_no_other_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                              moment: str) -> None:
    """The list is made from four reads, and a sweep can end between any two of them."""
    from poisson_labs.server import _tools as tools
    from poisson_labs.server import _versions as versions

    desk = Desk(tmp_path, monkeypatch, "baseline", "desk-base-2", None)
    desk.made(MINE, name="desk-base-2")
    desk.first_conversation_ends(MINE)
    owner = {"runs_document": tools, "read_tags": versions}.get(moment, desk.lab)
    real, ended = getattr(owner, moment), []

    def then_the_sweep_ends(*args: Any, **kwargs: Any) -> Any:
        read = real(*args, **kwargs)
        if not ended:
            ended.append(True)
            desk.hold(MINE, "desk-base-2")
        return read

    monkeypatch.setattr(owner, moment, then_the_sweep_ends)
    gained = desk.gained()
    assert ended, f"the list was made without {moment}"
    assert gained in ({}, {"desk-base-2": MINE}), f"the job's run is listed as {gained}"
    assert desk.gained() == {"desk-base-2": MINE}
