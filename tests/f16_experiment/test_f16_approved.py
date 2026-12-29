"""An experiment is the one a person said yes to: when the setup file is another one by the time its
job starts, or by the time its second side does, the run is not made and the job says to plan again.
A plan that waits says ready again only where a start would start it."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from f16_support import ExLab, shared_support, wait
from lab_queue import waiting

SETUP_CHANGED = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."


def edited(lab: ExLab) -> None:
    file = Path(lab.folder) / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8") + "\n# Another line.\n", encoding="utf-8")


def said(lab: ExLab, name: str) -> str:
    return str([item["line"] for item in lab.api.items(f"/jobs/{name}/log")][-1])


def test_a_setup_file_changed_while_it_waited_stops_it_before_a_side_runs(lab: ExLab) -> None:
    plan = lab.plan()
    assert plan["ready"] is True, plan["not_ready"]
    with waiting(lab.backend):
        shared_support.start(lab.api, plan["name"]).must_be(202)
        edited(lab)
    job = wait(lab.api, plan["name"])
    assert job["status"] == "failed" and said(lab, plan["name"]) == SETUP_CHANGED
    assert lab.sweeps() == []


def test_one_changed_as_the_first_side_runs_stops_it_before_the_second(lab: ExLab) -> None:
    lab.prove(run={"a": {"delay_ms": 300}})
    plan = lab.plan()
    shared_support.start(lab.api, plan["name"]).must_be(202)
    until = time.monotonic() + 30
    while not lab.sweeps() and time.monotonic() < until:
        time.sleep(0.02)
    edited(lab)
    job: Any = wait(lab.api, plan["name"])
    assert job["status"] == "failed" and said(lab, plan["name"]) == SETUP_CHANGED
    assert len(lab.sweeps()) == 1, "the second side was run on a file nobody was shown"


def test_its_plan_is_not_ready_once_the_file_is_another(lab: ExLab) -> None:
    plan = lab.plan()
    edited(lab)
    now = lab.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert now["ready"] is False, "a start would be refused"
    shared_support.start(lab.api, plan["name"]).must_be_error(409, "refused")
