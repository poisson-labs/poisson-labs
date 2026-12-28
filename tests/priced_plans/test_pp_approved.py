"""A run is the run a person said yes to.

What a plan was made from is kept beside it: the setup file, the files its scenarios name, the size
it was priced at, the baseline it is paired with, and whether it is the smaller comparison. All of
it comes back after the server is started again. A job waits its turn: when that comes, and one of
those files is another one now, the job does not run, says to plan again, and spends nothing.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f11_system as system
import pp_support as pp
from lab_queue import waiting
from test_pp_digest import WITH_FILES
from test_pp_looks_again import measured, on_disk, read
from test_pp_plan import with_key, without_key

SETUP_CHANGED = "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again."
SCENARIO_CHANGED = "A file of a scenario changed after this plan was made, so it is not the plan you approved. Plan again."


def size_run(world: Any, job: str) -> Any:
    """The replicates of the sweep file the job gave Prove."""
    return world.spec(job)["replicates"]


def did_not_run(world: Any, name: str, paid_before: int, sentence: str = SETUP_CHANGED) -> None:
    job = world.wait(name)
    assert job["status"] == "failed", (job, world.log(name))
    assert world.log(name)[-1] == sentence
    assert world.job_file(name)["failed"]["reason"] == "setup_changed"
    assert Decimal(job["progress"]["spent_usd"]) == 0 and world.ledger(name) == []
    assert len(world.sweeps(dry=False)) == paid_before, "Prove was asked to run it"


# ------------------------------------------------------------------ the server started again

def test_a_size_asked_for_is_the_size_run_after_the_server_was_started_again(pair: Any) -> None:
    measured(pair)
    without_key(pair)
    plan = pair.planned(kind="baseline", replicates=5)
    assert plan["not_ready"]["reason"] == "key_missing" and plan["episodes"] == 10
    with_key(pair)
    pair.backend.restart()
    assert read(pair, plan["name"])["ready"] is True
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert size_run(pair, job["name"]) == 5 and job["progress"]["episodes_done"] == 10, job["progress"]


def test_a_plan_made_again_after_a_restart_asks_for_the_size_it_had(pair: Any) -> None:
    measured(pair)
    plan = pair.planned(kind="baseline", replicates=5)
    pair.backend.restart()
    again = pair.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json
    assert again["episodes"] == plan["episodes"] == 10


def test_the_smaller_comparison_is_still_the_smaller_one_when_it_is_planned_again(pair: Any) -> None:
    measured(pair)
    pair.baseline()
    plan = pair.planned(kind="compare", all=False)
    pair.backend.restart()
    again = pair.api.post(f"/plans/{plan['name']}/revise", {}).must_be(201).json
    assert on_disk(pair, plan["name"])["all"] is False and on_disk(pair, again["name"])["all"] is False
    assert again["covers"] == plan["covers"]


def test_a_comparison_after_a_restart_is_the_size_it_was_priced_at(pair: Any) -> None:
    measured(pair)
    pair.run(kind="baseline", replicates=3)
    plan = pair.planned(kind="compare")
    assert plan["ready"] is True and plan["episodes"] == 6, plan["not_ready"]
    pair.backend.restart()
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert size_run(pair, job["name"]) == 3 and job["progress"]["episodes_done"] == 6


# ------------------------------------------------------------------ a file changed while the job waited

@pytest.mark.parametrize("kind", ["smoke", "baseline", "compare"])
@pytest.mark.parametrize("accepted", [True, False])
def test_a_job_whose_setup_file_changed_while_it_waited_does_not_run(pair: Any, kind: str, accepted: bool) -> None:
    measured(pair)
    if kind == "compare":
        pair.baseline()
    plan, paid = pair.planned(kind=kind), len(pair.sweeps(dry=False))
    assert plan["ready"] is True, plan["not_ready"]
    with waiting(pair.backend) as jobs:
        pair.start(plan["name"]).must_be(202)
        if accepted:
            pair.relay(replicates=30)
        else:
            file = Path(pair.folder) / "poisson.toml"
            file.write_text(file.read_text(encoding="utf-8").replace(system.MODEL, "another-model"), encoding="utf-8")
    assert jobs == [plan["name"]]
    did_not_run(pair, plan["name"], paid)


def test_so_does_one_whose_scenario_file_changed(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": WITH_FILES})
    pp.smoke(world, pp.A, pp.B)
    plan, paid = world.planned(kind="baseline"), len(world.sweeps(dry=False))
    with waiting(world.backend):
        world.start(plan["name"]).must_be(202)
        (world.folder / "policies" / "refunds.md").write_text("Refunds within 60 days. Made up.\n", encoding="utf-8")
    did_not_run(world, plan["name"], paid, SCENARIO_CHANGED)
    planned = world.planned(kind="smoke", scenarios=[pp.A])
    (world.folder / "policies" / "refunds.md").write_text("Refunds within 90 days. Made up.\n", encoding="utf-8")
    refused = world.start(planned["name"])
    refused.must_be_error(409, "refused", "setup_changed")
    assert refused.json["sentence"] == read(world, planned["name"])["not_ready"]["sentence"] == SCENARIO_CHANGED


def test_a_scenario_the_plan_does_not_run_may_change(worlds: Any) -> None:
    world = worlds(system_options={"scenarios": WITH_FILES})
    plan = world.planned(kind="smoke", scenarios=[pp.B])
    (world.folder / "policies" / "refunds.md").write_text("Refunds within 60 days. Made up.\n", encoding="utf-8")
    assert pp.ended(world, plan)["status"] == "done"


def test_what_the_lab_writes_in_the_file_itself_does_not_stop_a_waiting_job(pair: Any) -> None:
    """Whether results are sent is a line of the setup file, and no part of what a run is."""
    planned = [pair.planned(kind="smoke", scenarios=[one]) for one in (pp.A, pp.B)]
    text = (pair.folder / "poisson.toml").read_text(encoding="utf-8")
    with waiting(pair.backend):
        pair.start(planned[0]["name"]).must_be(202)
        pair.api.put(f"/systems/{pair.sys}/send", {"send": True}).must_be(200)
    assert (pair.folder / "poisson.toml").read_text(encoding="utf-8") != text
    assert pair.wait(planned[0]["name"])["status"] == "done", pair.log(planned[0]["name"])
    assert pp.ended(pair, planned[1])["status"] == "done"


# ------------------------------------------------------------------ the baseline the plan names

def test_a_comparison_is_paired_with_the_baseline_its_plan_names(pair: Any) -> None:
    """A newer baseline of another size ends while the comparison waits."""
    measured(pair)
    first = pair.baseline()
    plan = pair.planned(kind="compare")
    assert plan["does"]["against"] == first["name"] and plan["episodes"] == 4
    _, second = pair.run(kind="baseline", replicates=3)
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert second["name"] != first["name"]
    assert size_run(pair, job["name"]) == 2 and job["progress"]["episodes_done"] == 4
    assert pair.job_file(job["name"])["comparison"]["before"] == first["name"]


def test_what_is_kept_beside_a_plan_is_in_its_file(pair: Any) -> None:
    measured(pair)
    plan = pair.planned(kind="baseline", replicates=3)
    held = on_disk(pair, plan["name"])
    assert held["size"] == held["replicates"] == 3 and held["cap_from"] == "request"
    assert set(held["made_from"]["scenarios"]) == {pp.A, pp.B} and held["setup_sha256"] == system.digest(pair.folder / "poisson.toml")
