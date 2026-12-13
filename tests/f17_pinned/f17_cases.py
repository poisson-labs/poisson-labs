"""Steps the production tests share: a read, a pick, a production pin job, its pin.

Every one of them goes through O55 and O58, so through Trace's conversation command, which
Trace has not got yet: on a right build each fails at its first step, with the reason said. No
case is laid by hand.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f17_documents as docs

T4 = "Trace's conversation command, and the readers it takes"
#: Tests that pass once the lab reads production traces, which this version keeps switched off.
READS_ON = "the production reads, switched on by PRODUCTION_READS in poisson_labs/_released.py"
READ, CASE = "cs-agents-read-1", "cs-agents-case-1"
#: The scenario a person names for the fixture's conversation: its outcome rule decides the pin.
SCENARIO = "refund-simple"


def read(world: Any, tmp_path: Path, *, control: dict | None = None, reader: str = "langsmith", flags: list[str] | None = None,
         files: int = 2, folder: str = "exports") -> tuple[str, list[Path]]:
    """Trace files outside the system's folder, read into the lab: the read's name and the files."""
    world.trace(**(control if control is not None else docs.control(world.key)))
    paths = docs.trace_files(tmp_path / folder, files)
    job = world.wait(world.read(reader, paths, docs.FLAGS if flags is None else flags).must_be(202).json["name"])
    assert job["status"] == "done", f"waits on {T4}: the read did not end done: {world.log(job['name'])}"
    return job["result"]["name"], paths


def number_of(world: Any, name: str, source_id: str) -> int:
    """The read's number for the fixture's conversation with this source id, found by its facts."""
    wanted = next(f for f in docs.FAILURES if f["source_id"] == source_id)
    failures = world.api.get(f"/production/{name}").must_be(200).json["failures"]
    [found] = [f for f in failures if (f["steps"], f["tool_calls"], f["kind"]) == (wanted["steps"], wanted["tool_calls"], wanted["kind"])]
    return found["n"]


def pick(world: Any, tmp_path: Path, *, source_id: str = docs.SESSION_ID, keep: bool | None = None, **kw: Any) -> dict:
    """A read and a pick of the fixture's conversation: the case's record."""
    name, _ = read(world, tmp_path, **kw)
    reply = world.pick(name, number_of(world, name, source_id), keep)
    assert reply.status == 201, f"waits on {T4}: the pick was not made: {reply.raw!r}"
    return reply.json


def played(world: Any, tmp_path: Path, *, base: bool = True, scenario: str = SCENARIO, keep: bool | None = None,
           source_id: str = docs.SESSION_ID, cap: str = "1.00", **kw: Any) -> tuple[dict, dict, dict]:
    """A case, its pin plan and its job run to the end: the case's record, the plan and the job."""
    case = pick(world, tmp_path, source_id=source_id, keep=keep, **kw)
    assert world.hosts.received() == [], "a read or a pick sent something to a host"
    world.on_wire()                    # a `wire` test plays the case through F11's own recorder
    pin_of = {"production": case["name"], "scenario": scenario}
    if base:
        pin_of["base"] = world.old_commit
    plan = world.planned(pin_of, cap_usd=cap)
    assert plan["ready"] is True, f"the production pin plan is not ready: {plan['not_ready']}"
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    return case, plan, job


def pinned(world: Any, tmp_path: Path, **kw: Any) -> tuple[dict, dict, dict]:
    """The same, and the pin made from the job: the case's record, the job and the pin's record."""
    case, plan, job = played(world, tmp_path, **kw)
    assert job["status"] == "done", world.log(job["name"])
    return case, job, world.make(job["name"]).must_be(201).json


def case_folder(world: Any, case: str = CASE) -> Path:
    return world.home / "production" / "cases" / case
