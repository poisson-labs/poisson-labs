"""An experiment plan whose capture package is not installed is not ready, `capture_missing`.

An experiment runs the system on two sides, and Prove records the agent's steps through the
instrumentor the setup's `[capture] instrument` names. With that instrumentor not installed
where the server runs, both sides would be paid for and record no step of the agent, so the plan
says so before anything is started, as every other plan that runs the system does: not ready,
`capture_missing`, the missing names as data and one install command. It carries its figures as
a plan held back by a missing key does.
"""

from __future__ import annotations

from importlib import metadata
from typing import Any

import pytest

from f16_support import ExLab, q

SENTENCE = ("The capture package for [capture] instrument in poisson.toml is not installed here, "
            "so the run would record no step of the agent.")
PACKAGE = '"openinference-instrumentation-openai==0.1.61"'


def nothing_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """This process finds no instrumentor; every other entry-point group is read as it is."""
    real = metadata.entry_points

    def entry_points(**selected: Any) -> Any:
        return [] if selected.get("group") == "opentelemetry_instrumentor" else real(**selected)

    monkeypatch.setattr(metadata, "entry_points", entry_points)


def test_an_experiment_plan_with_no_capture_installed_is_not_ready_and_starts_nothing(lab: ExLab, monkeypatch: pytest.MonkeyPatch) -> None:
    ready = lab.plan()
    assert ready["ready"] is True, ready["not_ready"]
    nothing_installed(monkeypatch)
    plan = lab.plan()
    assert plan["ready"] is False and plan["not_ready"] is not None, plan
    held = plan["not_ready"]
    assert held["reason"] == "capture_missing" and held["sentence"] == SENTENCE and held["names"] == ["openai"], held
    assert isinstance(held["next"], str) and "install" in held["next"] and held["next"].endswith(PACKAGE), held
    assert plan["estimate_usd"] == ready["estimate_usd"]
    jobs = lab.jobs()
    refused = lab.api.post(f"/plans/{q(plan['name'])}/start", {})
    assert refused.status == 409 and refused.json["reason"] == "not_ready", refused.json
    assert lab.jobs() == jobs


def test_the_same_plan_starts_once_the_package_is_installed(lab: ExLab, monkeypatch: pytest.MonkeyPatch) -> None:
    """The package is no part of the plan, so installing it is enough: the plan is read again as
    ready, at the size, price and cap it was shown with, and it starts."""
    with monkeypatch.context() as gone:
        nothing_installed(gone)
        plan = lab.plan()
    assert plan["not_ready"]["reason"] == "capture_missing"
    now = lab.api.get(f"/plans/{q(plan['name'])}").must_be(200).json
    assert now["ready"] is True and now["not_ready"] is None
    assert [now[key] for key in ("episodes", "estimate_usd", "cap_usd", "experiment")] == [plan[key] for key in ("episodes", "estimate_usd", "cap_usd", "experiment")]
    lab.api.post(f"/plans/{q(plan['name'])}/start", {}).must_be(202)
