"""A job of two sides spent one amount, and its two runs' costs add up to it."""

from __future__ import annotations

import importlib
from decimal import Decimal
from typing import Any


def test_the_costs_of_a_jobs_runs_add_up_to_what_the_job_spent() -> None:
    """A job that made two runs and spent $0.30 in all, $0.10 on its first side: neither run is
    said to have cost the whole $0.30, and the two costs add up to $0.30."""
    labs = importlib.import_module("poisson_labs.server._lab")
    job = {"name": "s-experiment-1", "progress": {"spent_usd": "0.30"}}
    runs = [{"name": "s-experiment-1-a", "role": "a", "prove_run": "r1"}, {"name": "s-experiment-1-b", "role": "b", "prove_run": "r2"}]
    held = {"job": job, "runs": runs}
    costs = [labs.Lab.run_cost(None, {"held": held, **run}, {"cost": {"total_usd": "0.10" if run["role"] == "a" else "0.20"}})
             for run in runs]
    assert all(cost is not None for cost in costs), costs
    assert sum(Decimal(cost) for cost in costs) == Decimal("0.30"), f"the two runs of a job that spent 0.30 are said to cost {costs}"


def test_each_side_of_an_experiment_is_listed_at_its_own_cost(lab: Any) -> None:
    """An experiment's job run to its end, its record then saying it spent $0.30 (the stand-in
    spends nothing): the costs its two runs are listed with add up to $0.30, and are not both
    the whole of it."""
    import json

    lab.measured()
    plan, job = lab.run()
    assert job["status"] == "done", job
    record = lab.home / "jobs" / job["name"] / "job.json"
    doc = json.loads(record.read_text(encoding="utf-8"))
    doc["job"]["progress"]["spent_usd"] = "0.30"
    record.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    lab.backend.restart()
    listed = [run for run in lab.api.items(f"/systems/{lab.s}/runs") if run["name"].startswith(job["name"] + "-")]
    assert len(listed) == 2, [run["name"] for run in lab.api.items(f"/systems/{lab.s}/runs")]
    costs = {run["name"]: run.get("cost_usd") for run in listed}
    assert all(cost is not None for cost in costs.values()), costs
    assert sum(Decimal(cost) for cost in costs.values()) == Decimal("0.30"), f"the job spent 0.30; its runs are listed at {costs}"
