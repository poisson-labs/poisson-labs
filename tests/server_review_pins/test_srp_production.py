"""The production reads, which this version keeps switched off. The first test holds that they
are off as released. The others switch them on for the test, as the version that turns them on
would, and hold what a read and a pick may write and keep."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

import f17_cases as cases
import f17_documents as docs
import f17_support as f17

pytestmark = [pytest.mark.server]

EMAIL = "jane.roe@example.test"


@pytest.fixture
def reads_on(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The switch on, and the stand-in Trace answering its conversation and otel commands as the
    released Trace will (README, "After the release")."""
    monkeypatch.setattr(importlib.import_module("poisson_labs.server._production"), "AVAILABLE", True)
    folder = tmp_path / "documents" / "trace"
    folder.mkdir(parents=True)
    for name in ("conversation.json", "import_otel.json"):
        (folder / name).write_text(json.dumps({"exit": 0, "stdout": "@DOCUMENT@", "stderr": ""}), encoding="utf-8")
    monkeypatch.setenv("POISSON_F17_DOCUMENTS", str(folder.parent))


def test_as_released_a_production_read_starts_nothing(world: Any, tmp_path: Path) -> None:
    """With the switch as this version ships it, a read is not served: no job starts and Trace
    is never run, whatever flags the request holds."""
    assert importlib.import_module("poisson_labs._released").PRODUCTION_READS is False
    paths = docs.trace_files(tmp_path / "exports", 1)
    jobs = len(world.api.items("/jobs"))
    reply = world.read("langsmith", paths, ["--store", str(tmp_path / "outside")])
    assert reply.status not in (200, 201, 202), (reply.status, reply.json)
    assert len(world.api.items("/jobs")) == jobs and world.trace_calls() == []


@pytest.mark.parametrize("flag", ["--store", "--run"])
def test_a_reads_flags_cannot_move_where_trace_writes(world: Any, tmp_path: Path, reads_on: None, flag: str) -> None:
    """A read whose flags name `--store` or `--run` again: refused, or Trace is started with the
    lab's own store and run and no second one, so nothing is written outside the lab's home."""
    world.trace(**docs.control(world.key))
    paths = docs.trace_files(tmp_path / "exports", 1)
    outside = str(tmp_path / "outside-the-home")
    reply = world.read("langsmith", paths, [*docs.FLAGS, flag, outside])
    if reply.status == 202:
        world.wait(reply.json["name"])
    calls = world.trace_calls("import")
    assert reply.status != 202 or calls, "the read was taken and Trace's import never ran: the test showed nothing"
    given = [value for call in calls for value in f17.value_of(call["argv"], flag)]
    assert outside not in given, f"the read answered {reply.status} and Trace's import was started with {flag} {given}"


def test_a_failed_reads_log_holds_no_customer_text_and_no_key(world: Any, tmp_path: Path, reads_on: None) -> None:
    """Trace refuses a read and names the line it could not take, which holds a customer's
    address and a key's value: the job's log, which any client may read, holds neither."""
    control = docs.control(world.key)
    control["import"] = {"exit": 1, "stderr": f"error: line 3 could not be read: {{\"user\": \"{EMAIL}\", \"auth\": \"{world.key}\"}}\n"}
    world.trace(**control)
    paths = docs.trace_files(tmp_path / "exports", 1)
    job = world.wait(world.read("langsmith", paths, docs.FLAGS).must_be(202).json["name"])
    assert job["status"] == "failed" and world.trace_calls("import"), job
    logged = "\n".join(world.api.with_(client="mcp").items(f"/jobs/{job['name']}/log")[i]["line"] for i in range(len(world.log(job["name"]))))
    held = [what for what, value in (("the customer's address", EMAIL), ("the key's value", world.key)) if value in logged]
    assert held == [], f"the failed read's log, read by the mcp client, holds {held}"


def test_a_case_picked_with_a_key_is_made_once_across_a_restart(world: Any, tmp_path: Path, reads_on: None) -> None:
    """O58 sent again with its key and its body after the server started again: the case it
    made, and no second case."""
    name, _ = cases.read(world, tmp_path)
    number = cases.number_of(world, name, docs.SESSION_ID)
    first = world.pick(name, number, key="srp-case-key").must_be(201).json
    world.backend.restart()
    again = world.pick(name, number, key="srp-case-key")
    kept = sorted(path.name for path in (world.home / "production" / "cases").iterdir() if path.is_dir())
    assert kept == [first["name"]], f"the same key and body after a restart answered {again.status} and left the cases {kept}"
