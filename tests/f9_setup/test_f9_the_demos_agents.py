"""The demo's own setup file says which part holds each of its agents.

Its conversations end at "Refunds and Compensation Agent" and at "Triage Agent", and its parts are
called `refunds-compensation` and `triage`: the line each part cites is where the code names the
agent, and the map counts the conversation there.
"""

from __future__ import annotations

import importlib.resources
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

#: The last steps of the recorded change's conversations that did not resolve, as the scenario
#: pages say them, and how many ended at each.
ENDED = {"Refunds and Compensation Agent": 28, "Triage Agent": 6, "Seat and Special Services Agent": 1, "faq_lookup_tool": 1, "issue_compensation": 1}
AGENTS = {"service:refunds-compensation": "Refunds and Compensation Agent", "service:triage": "Triage Agent",
          "service:seat-special-services": "Seat and Special Services Agent", "service:flight-information": "Flight Information Agent",
          "service:booking-cancellation": "Booking and Cancellation Agent", "service:faq": "FAQ Agent"}


@pytest.fixture
def demo(tmp_path: Path) -> Path:
    folder = tmp_path / "airline-support"
    shutil.copytree(str(importlib.resources.files("poisson_labs_demo") / "repo"), folder)
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=a", "-c", "user.email=a@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "the demo"]):
        subprocess.run(["git", "-C", str(folder), *args], check=True)
    return folder


def lab_of(folder: Path) -> Any:
    from datetime import UTC, datetime

    from poisson_labs.server import _setup as setups

    return SimpleNamespace(registration=lambda _: {"here": "airline-support", "repos": {}}, setup_of=lambda _: setups.read(folder),
                           baseline_job=lambda _: None, listed=lambda _: [], now=lambda: datetime.now(UTC))


def test_each_agent_of_the_demo_is_the_part_that_cites_it(demo: Path) -> None:
    from poisson_labs.server import _map as maps

    assert maps.Asked(lab_of(demo), demo).agents() == {part: {name} for part, name in AGENTS.items()}


def test_every_ending_of_the_recorded_change_is_on_the_map(demo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _map as maps

    ended = [(name, name.endswith("Agent")) for name, n in ENDED.items() for _ in range(n)]
    monkeypatch.setattr(maps, "ended_at", lambda *_: ended)
    nodes = maps.document(lab_of(demo), "airline-support", demo)["nodes"]
    shown = {one: held["ended_here"] for one, held in nodes.items() if held["ended_here"]}
    # A part's count is its agent's endings and those at the tools it serves; a tool has its own.
    assert shown == {"service:refunds-compensation": 28 + 2, "service:triage": 6, "service:seat-special-services": 1, "service:faq": 1,
                     "tool:faq_lookup_tool": 1, "tool:issue_compensation": 1}
