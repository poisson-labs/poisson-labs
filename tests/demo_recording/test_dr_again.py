"""A second recording of one design, and what earlier jobs spent: DR.11 and DR.12.

One world is shared by this file's tests (the `history` fixture): a pilot of the very design a
recording will have, then that recording, with plans asked along the way and afterwards.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


@pytest.fixture(scope="module")
def history(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    """`None` without the module. Else a dict: the world, still up, and each plan as it was
    answered: `first` (a recording planned before any job), the pilot's plan and job (the recording's own
    design, marked pilot), `after_pilot` (a recording planned once the pilot had run), the
    recording's plan and job, and `error` when a step did not go as far."""
    import importlib
    import traceback

    try:
        importlib.import_module("poisson_labs.demo_recording")
    except ImportError:
        yield None
        return

    import dr_support as dr

    world = dr.World(tmp_path_factory.mktemp("history") / "world")
    held: dict[str, Any] = {"world": world, "error": None}
    try:
        held["first"] = world.planned_recording()
        same_design = {"replicates": dr.REPLICATES, "max_mde": dr.MAX_MDE, "smoke": dict(dr.SMOKE)}
        held["pilot_plan"], held["pilot_job"] = world.pilot(seconds=900.0, **same_design)
        held["after_pilot"] = world.planned_recording()
        held["plan"] = held["after_pilot"]
        held["job"] = world.finished(held["plan"], 900.0)
    except BaseException:  # noqa: BLE001 - said by the tests that read it
        held["error"] = traceback.format_exc()
    yield held
    world.close()


def went(history: Any) -> Any:
    assert history["error"] is None, history["error"]
    assert history["pilot_job"]["status"] == "done" and history["job"]["status"] == "done", (history["pilot_job"], history["job"])
    return history["world"]


def spent(job: dict) -> Decimal:
    return Decimal(job["progress"]["spent_usd"])


# ---------------------------------------------------------------- DR.11

def test_dr_11_a_pilot_of_the_same_design_does_not_count(history: Any) -> None:
    dr = support()
    went(history)
    assert history["pilot_plan"][dr.KIND]["design_sha256"] == history["first"][dr.KIND]["design_sha256"], \
        "the pilot here was meant to carry the recording's own design"
    assert history["after_pilot"]["ready"] is True, f"a recording is held back by a pilot: {history['after_pilot']['not_ready']}"


def test_dr_11_a_recording_of_a_design_already_recorded_is_refused_naming_the_job(history: Any) -> None:
    dr = support()
    world = went(history)
    again = world.planned_recording()
    assert again[dr.KIND]["design_sha256"] == history["plan"][dr.KIND]["design_sha256"]
    assert again["ready"] is False and again["not_ready"]["reason"] == "design_recorded", again["not_ready"]
    named = list(dr.fmt.strings({k: v for k, v in again["not_ready"].items() if k not in ("sentence", "next", "reason")}))
    assert history["job"]["name"] in named, f"the job that recorded the design is not named as data: {again['not_ready']}"
    assert world.start(again["name"]).status != 202


def test_dr_11_another_design_and_a_pilot_are_still_planned(history: Any) -> None:
    dr = support()
    world = went(history)
    for other in (world.planned_recording(label="Another label"), world.planned_recording(max_mde="0.7"),
                  world.planned_recording(replicates=dr.REPLICATES + 1), world.planned_pilot(),
                  world.planned_pilot(replicates=dr.REPLICATES, max_mde=dr.MAX_MDE, smoke=dict(dr.SMOKE))):
        assert other["ready"] is True, f"held back: {other['not_ready']}"


def test_dr_11_a_plan_made_before_the_design_was_recorded_does_not_start_a_second_recording(history: Any) -> None:
    """DR.42 too: gate 1 checks again what the plan checked, before any spend."""
    dr = support()
    world = went(history)
    ran_before = len(world.ran())
    started = world.start(history["first"]["name"])
    if started.status == 202:
        job = world.wait(started.json["name"])
        assert job["status"] == "failed", "a second recording of one design ran"
        assert world.job_file(job["name"])["failed"]["reason"] == "design_recorded"
        assert world.ledger(job["name"]) == []
    assert len(world.ran()) == ran_before, "a sweep ran for a second recording of one design"
    assert len([j for j in world.jobs() if j["kind"] == dr.KIND and j["status"] == "done"]) == 2


def test_dr_11_a_recording_that_never_started_its_change_side_does_not_count(world: Any) -> None:
    dr = support()
    patch = world.patch_of({"airline/tools.py": world.text_at_commit("airline/tools.py") + "\n# one more line\n"})
    plan, job = world.record(patch=patch)
    assert job["status"] == "done" and len([s for s in world.ran() if s["mode"] == "record"]) == 1, "this job was meant to stop at gate 2"
    again = world.planned_recording(patch=patch)
    assert again[dr.KIND]["design_sha256"] == plan[dr.KIND]["design_sha256"]
    assert again["ready"] is True, f"held back by a job that never started its change side: {again['not_ready']}"


# ---------------------------------------------------------------- DR.12

def test_dr_12_spent_before_is_the_sum_of_every_earlier_demo_recording_job_pilots_included(history: Any) -> None:
    dr = support()
    world = went(history)
    pilot, recording = spent(history["pilot_job"]), spent(history["job"])
    assert pilot > 0 and recording > 0
    assert history["first"][dr.KIND]["spent_before_usd"] == "0"
    assert Decimal(history["after_pilot"][dr.KIND]["spent_before_usd"]) == pilot, "a pilot's spend is left out"
    later = world.planned_recording(label="A later one")
    assert Decimal(later[dr.KIND]["spent_before_usd"]) == pilot + recording
    assert dr.fmt.is_money(later[dr.KIND]["spent_before_usd"]), later[dr.KIND]["spent_before_usd"]
    assert Decimal(world.planned_pilot()[dr.KIND]["spent_before_usd"]) == pilot + recording


def test_dr_12_jobs_of_other_kinds_are_not_counted(world: Any) -> None:
    dr = support()
    plan, job = world.run("baseline")
    assert job["status"] == "done" and Decimal(job["progress"]["spent_usd"]) > 0
    assert world.planned_recording()[dr.KIND]["spent_before_usd"] == "0"
