"""A recording's plan whose capture package is not installed is not ready, `capture_missing`.

A demo recording runs the system on two sides, and Prove records the agent's steps through the
instrumentor the setup's `[capture] instrument` names. With that instrumentor not installed where
the server runs, the recording would be paid for and record no step of the agent, so its plan
says so before anything is started, as every other plan that runs the system does: not ready,
`capture_missing`, the missing names as data and one install command.
"""

from __future__ import annotations

from importlib import metadata
from typing import Any

import pytest

pytestmark = pytest.mark.server

SENTENCE = ("The capture package for [capture] instrument in poisson.toml is not installed here, "
            "so the run would record no step of the agent.")
PACKAGE = '"openinference-instrumentation-openai==0.1.61"'


def nothing_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """This process finds no instrumentor; every other entry-point group is read as it is."""
    real = metadata.entry_points

    def entry_points(**selected: Any) -> Any:
        return [] if selected.get("group") == "opentelemetry_instrumentor" else real(**selected)

    monkeypatch.setattr(metadata, "entry_points", entry_points)


def test_a_recordings_plan_with_no_capture_installed_is_not_ready_and_starts_nothing(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    ready = world.planned_recording()
    assert ready["ready"] is True, ready["not_ready"]
    nothing_installed(monkeypatch)
    plan = world.planned_recording()
    assert plan["ready"] is False and plan["not_ready"] is not None, plan
    held = plan["not_ready"]
    assert held["reason"] == "capture_missing" and held["sentence"] == SENTENCE and held["names"] == ["openai"], held
    assert isinstance(held["next"], str) and "install" in held["next"] and held["next"].endswith(PACKAGE), held
    refused = world.start(plan["name"])
    assert refused.status == 409 and refused.json["reason"] == "not_ready", refused.json
