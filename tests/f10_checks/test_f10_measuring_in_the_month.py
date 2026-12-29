"""The summary's month line counts what the measuring before a first baseline spent, however that
job ends.

On a runner that has measured nothing, a first baseline runs one small job first. The step ends
with that job when it fails, stops at the cap, is stopped, or the runner's step is cancelled. The
summary's line "... spent by this workflow this month on this runner." is the only place the
person reads the month, so it holds that job on each of those endings: at what it spent, and at
its cap when what it spent is not known.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f10_support as s

pytestmark = pytest.mark.run
MONTH = re.compile(r"\$([0-9.]+) of \$40\.00 spent by this workflow this month on this runner\.")
BEFORE = "10.00"
NOT_MEASURED = {"reason": "not_measured", "sentence": "Nothing is measured here yet.", "next": {"kind": "smoke"}}


@pytest.fixture
def measuring(scene: s.Scene) -> s.Scene:
    """A first baseline on a runner that has measured nothing, in a month with $10.00 spent."""
    backend = scene.backend
    plan = backend._O20

    def planned(seen: Any, match: Any, body: Any) -> Any:
        smoke = body["kind"] == "smoke"
        backend.estimate, backend.not_ready = None, None if smoke else NOT_MEASURED
        return plan(seen, match, body)

    backend._O20 = planned  # type: ignore[method-assign]
    backend.jobs_before = [s.month_job(BEFORE, n=1)]
    scene.runner.dispatch("baseline")
    return scene


def month_in(summary: str) -> Decimal:
    found = MONTH.findall(summary)
    assert len(found) == 1, summary[-1500:]
    return Decimal(found[0])


def kinds(scene: s.Scene) -> list[str]:
    return [scene.backend.plans[name]["kind"] for name in scene.backend.jobs]


@pytest.mark.parametrize(("status", "reason"), [("failed", None), ("stopped", "cap"), ("stopped", "person")],
                         ids=["failed", "stopped at the cap", "stopped"])
@pytest.mark.parametrize(("spent", "counted"), [("0.26", "10.26"), ("0", "10.00"), (None, "12.00")], ids=["spent", "spent nothing", "not known"])
def test_a_measuring_job_that_does_not_finish_is_in_the_months_line(measuring: s.Scene, status: str, reason: str | None, spent: str | None,
                                                                    counted: str) -> None:
    measuring.backend.statuses = [status]
    measuring.backend.ending.update(stop_reason=reason, progress={"spent_usd": spent})
    done = measuring.run()
    assert kinds(measuring) == ["smoke"], "a baseline was started after a measuring job that did not finish"
    assert month_in(done.summary) == Decimal(counted)


def cancelled(scene: s.Scene) -> str:
    """Start the step, cancel it once its job runs, and give the summary it leaves."""
    scene.backend.statuses = ["running"]
    child: subprocess.Popen = scene.runner.start()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not scene.backend.of("O26"):
        assert child.poll() is None, f"the command ended before its job ran:\n{child.stdout.read().decode()}"
        time.sleep(0.05)
    os.kill(child.pid, signal.SIGINT)
    child.communicate(timeout=30)
    return scene.runner.summary_file.read_text(encoding="utf-8")


def test_a_measuring_job_the_runner_cancels_is_in_the_months_line(measuring: s.Scene) -> None:
    summary = cancelled(measuring)
    assert kinds(measuring) == ["smoke"] and len(measuring.backend.of("O28")) == 1
    assert month_in(summary) == Decimal("10.26")


def test_a_check_the_runner_cancels_is_in_the_months_line_too(scene: s.Scene) -> None:
    scene.backend.jobs_before = [s.month_job(BEFORE, n=1)]
    summary = cancelled(scene)
    assert month_in(summary) == Decimal("10.26")


#: The command's own child, with a shorter wait for a job it asked to stop (30 s as it ships).
IMPATIENT = """import runpy
from poisson_labs.github import _run
_run.STOP_WAIT = 1.0
runpy.run_path({child!r}, run_name="__main__")
"""


def test_a_cancelled_job_the_server_does_not_stop_counts_at_its_cap(measuring: s.Scene, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The stop is refused: the job may go on, so it is counted at what it may yet spend, not
    at what it has spent so far."""
    child = tmp_path / "impatient_child.py"
    child.write_text(IMPATIENT.format(child=str(s.CHILD)), encoding="utf-8")
    monkeypatch.setattr(s, "CHILD", child)
    state = measuring.backend._state

    def spending(name: str) -> dict[str, Any]:
        held = state(name)
        held["progress"]["spent_usd"] = "0.11"
        return held

    measuring.backend._state = spending  # type: ignore[method-assign]
    measuring.backend._O28 = lambda seen, match, body: measuring.backend._error(  # type: ignore[method-assign]
        409, "refused", "This job cannot be stopped.", "ended")
    assert month_in(cancelled(measuring)) == Decimal("12.00")
