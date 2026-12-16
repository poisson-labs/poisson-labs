"""A job of two sides spent one amount: each of its runs is listed at what its own side spent,
and the two costs add up to the job's."""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any


def test_the_costs_of_a_jobs_runs_add_up_to_what_the_job_spent() -> None:
    """A job that made two runs and spent $0.30 in all, $0.10 on its first side, as its record
    says of each run: each run is listed at its own side's spend, neither at the whole $0.30,
    and the two add up to $0.30. What Prove lists as each run's cost is its estimate and is
    not read."""
    labs = importlib.import_module("poisson_labs.server._lab")
    job = {"name": "s-experiment-1", "progress": {"spent_usd": "0.30"}}
    runs = [{"name": "s-experiment-1-a", "role": "a", "prove_run": "r1", "spent_usd": "0.10"},
            {"name": "s-experiment-1-b", "role": "b", "prove_run": "r2", "spent_usd": "0.20"}]
    held = {"job": job, "runs": runs}
    costs = [labs.Lab.run_cost(None, {"held": held, **run}, {"cost": {"total_usd": "0.30"}}) for run in runs]
    assert [Decimal(cost) for cost in costs] == [Decimal("0.10"), Decimal("0.20")], f"the two runs of a job that spent 0.30 are said to cost {costs}"


def test_a_side_that_ran_on_recorded_replies_is_listed_at_nothing() -> None:
    """A job whose first side spent the whole $0.30 and whose second ran on recorded replies:
    the second run is listed at $0, never at the first side's cost."""
    labs = importlib.import_module("poisson_labs.server._lab")
    job = {"name": "s-fix-1", "progress": {"spent_usd": "0.30"}}
    runs = [{"name": "s-fix-1-old", "role": "old", "prove_run": "r1", "spent_usd": "0.30"},
            {"name": "s-fix-1-new", "role": "new", "prove_run": "r2", "spent_usd": "0"}]
    costs = [labs.Lab.run_cost(None, {"held": {"job": job, "runs": runs}, **run}, {"cost": {"total_usd": "0.30"}}) for run in runs]
    assert [Decimal(cost) for cost in costs] == [Decimal("0.30"), Decimal(0)], costs


def _experiment_done(lab: Any) -> tuple[dict[str, Any], Any, dict[str, Any]]:
    lab.measured()
    _, job = lab.run()
    assert job["status"] == "done", job
    record = lab.home / "jobs" / job["name"] / "job.json"
    return job, record, json.loads(record.read_text(encoding="utf-8"))


def _listed(lab: Any, job: dict[str, Any]) -> dict[str, Any]:
    listed = [run for run in lab.api.items(f"/systems/{lab.s}/runs") if run["name"].startswith(job["name"] + "-")]
    assert len(listed) == 2, [run["name"] for run in lab.api.items(f"/systems/{lab.s}/runs")]
    return {run["name"]: run.get("cost_usd") for run in listed}


def test_each_side_of_an_experiment_is_listed_at_its_own_cost(lab: Any) -> None:
    """An experiment's job run to its end writes on each run's record what that side's gateway
    tallied, and the two add up to what the job spent (the stand-in spends nothing). Its record
    then saying the job spent $0.30, $0.10 on side a and $0.20 on side b: the two runs are
    listed at $0.10 and $0.20, and not both at the whole of it."""
    job, record, doc = _experiment_done(lab)
    written = [run.get("spent_usd") for run in doc["runs"]]
    assert all(one is not None for one in written), doc["runs"]
    assert sum(Decimal(one) for one in written) == Decimal(doc["job"]["progress"]["spent_usd"]), (written, doc["job"]["progress"])
    doc["job"]["progress"]["spent_usd"] = "0.30"
    for run in doc["runs"]:
        run["spent_usd"] = "0.10" if run["role"] == "a" else "0.20"
    record.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    lab.backend.restart()
    costs = _listed(lab, job)
    assert costs == {f"{job['name']}-a": "0.10", f"{job['name']}-b": "0.20"}, f"the job spent 0.30; its runs are listed at {costs}"


def test_a_record_written_before_runs_carried_their_cost_is_read_from_the_jobs_ledger(lab: Any) -> None:
    """A job's record as an earlier version wrote it, its runs carrying no cost of their own,
    whose ledger holds $0.10 for side a and $0.20 for side b: each run is listed at what the
    ledger holds for its side, and the two add up to the $0.30 the job spent."""
    job, record, doc = _experiment_done(lab)
    doc["job"]["progress"]["spent_usd"] = "0.30"
    for run in doc["runs"]:
        run.pop("spent_usd", None)
    record.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    lines = [{"side": "a", "cost_usd": "0.04"}, {"side": "b", "cost_usd": "0.20"}, {"side": "a", "cost_usd": "0.06"}]
    (record.parent / "ledger.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    lab.backend.restart()
    costs = _listed(lab, job)
    assert all(cost is not None for cost in costs.values()), costs
    assert {name: Decimal(cost) for name, cost in costs.items()} == {f"{job['name']}-a": Decimal("0.10"), f"{job['name']}-b": Decimal("0.20")}, (
        f"the job spent 0.30; its runs are listed at {costs}")
