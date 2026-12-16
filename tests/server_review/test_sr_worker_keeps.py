"""What the server's worker still holds of a job once the job has ended."""

from __future__ import annotations

import re
import time
from typing import Any

KEYISH = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.IGNORECASE)


def test_a_finished_jobs_gateway_and_its_keys_are_let_go(world: Any) -> None:
    """A live job runs to its end and nobody reads it while it runs or after: the worker holds
    nothing of it, so neither its gateway nor the environment its keys were put in."""
    plan = world.planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    name = world.start(plan["name"]).must_be(202).json["name"]
    lab = world.backend._running.lab
    worker = lab.worker
    limit = time.monotonic() + 120
    while time.monotonic() < limit and (worker.now == name or lab.jobs[name]["job"]["status"] in ("queued", "running")):
        time.sleep(0.05)
    assert lab.jobs[name]["job"]["status"] == "done", lab.jobs[name]["job"]
    time.sleep(0.5)
    held = worker.spending.get(name)
    names = [] if held is None else sorted(n for n, v in dict(getattr(held[0], "_environ", {})).items() if v and KEYISH.search(n))
    assert held is None, (
        f"the job ended and the worker still holds its gateway, whose environment has {len(names)} variable(s) named as keys, "
        f"the test's own among them: {[n for n in names if n.startswith(('F11_', 'CS_AGENTS_'))]}")


def test_reading_the_ended_job_once_lets_it_go(world: Any) -> None:
    """What holds today: the first read of the ended job's progress drops what was held."""
    plan, job = world.run(kind="smoke")
    worker = world.backend._running.lab.worker
    world.job(job["name"])
    assert job["name"] not in worker.spending


def test_a_closed_gateway_holds_none_of_the_environment_its_keys_were_in(bench: Any) -> None:
    """A gateway that was closed forwards nothing more: its session keeps no variable of the
    environment it was started with, so a reference to it that outlives the job holds no key."""
    import f11_support as s

    session = s.lab("poisson_labs.tape").gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd="5.00")
    assert any(KEYISH.search(name) for name in session._environ), "the bench gave the gateway no key, so the test shows nothing"
    session.close()
    assert dict(session._environ) == {}
