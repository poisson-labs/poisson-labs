"""A recording's plan made while Prove cannot be read is not ready, `tool_missing`.

Measuring reads each finished conversation's outcome from Prove's store through Prove's own
package. With `poisson_prove` not importable where the server runs, no conversation reads as
finished, so the plan names Prove and the command that installs it, before `not_measured`.
"""

from __future__ import annotations

import importlib.abc
import re
import sys
from importlib import metadata
from typing import Any

import pytest

pytestmark = pytest.mark.server

SENTENCE = "Prove cannot be read where the lab runs, so no finished conversation can be measured."


class _Hidden(importlib.abc.MetaPathFinder):
    def find_spec(self, name: str, path: Any = None, target: Any = None) -> Any:
        if name == "poisson_prove" or name.startswith("poisson_prove."):
            raise ImportError("No module named 'poisson_prove'")
        return None


def hide_prove(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `poisson_prove` not importable in this process, the server's own."""
    for name in [k for k in sys.modules if k == "poisson_prove" or k.startswith("poisson_prove.")]:
        monkeypatch.delitem(sys.modules, name)
    monkeypatch.setattr(sys, "meta_path", [_Hidden(), *sys.meta_path])


def floor() -> str:
    for line in metadata.requires("poisson-labs") or []:
        found = re.match(r"poisson-prove\s*>=\s*([0-9][^,;\s]*)", line)
        if found:
            return found.group(1)
    raise AssertionError("the lab names no floor for poisson-prove")


def test_the_plan_names_prove_and_starts_nothing(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    ready = world.planned_recording()
    assert ready["ready"] is True, ready["not_ready"]
    hide_prove(monkeypatch)
    plan = world.planned_recording()
    assert plan["ready"] is False and plan["not_ready"] is not None, plan
    held = plan["not_ready"]
    assert held["reason"] == "tool_missing" and held["sentence"] == SENTENCE and held["names"] == ["poisson-prove"], held
    assert isinstance(held["next"], str) and held["next"].endswith(f'install "poisson-prove>={floor()}"'), held
    refused = world.start(plan["name"])
    assert refused.status == 409 and refused.json["reason"] == "not_ready", refused.json
