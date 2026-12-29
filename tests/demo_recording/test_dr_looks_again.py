"""A recording's plan is looked at again as any other is: one that waited for its key is ready once the
key is there, and runs; one whose checkout, commit or accepted setup is no longer what a start asks
for does not say ready."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import dr_support as dr
import pytest

pytestmark = pytest.mark.server


def read(world: Any, plan: dict[str, Any]) -> dict[str, Any]:
    return world.api.get(f"/plans/{plan['name']}").must_be(200).json  # type: ignore[no-any-return]


def keys_away(world: Any, names: list[str]) -> dict[str, str | None]:
    import os

    held = {name: os.environ.get(name) for name in names}
    for name in names:
        world._setenv(name, None)
    return held


def test_a_plan_that_waited_for_its_key_is_ready_once_it_is_there_and_runs(world: Any) -> None:
    ready = world.planned_recording()
    assert ready["ready"] is True, ready["not_ready"]
    held = keys_away(world, [key["name"] for key in ready["keys"]])
    plan = world.planned_recording()
    assert plan["not_ready"]["reason"] == "key_missing", plan["not_ready"]
    assert read(world, plan)["ready"] is False
    for name, value in held.items():
        world._setenv(name, value)
    world.backend.restart()
    now = read(world, plan)
    assert now["ready"] is True and now["not_ready"] is None, now["not_ready"]
    assert {key: now[key] for key in ("episodes", "cap_usd", "estimate_usd")} == {key: plan[key] for key in ("episodes", "cap_usd", "estimate_usd")}
    assert world.finished(now)["status"] == "done"


def test_a_key_taken_away_holds_a_ready_plan_back(world: Any) -> None:
    plan = world.planned_recording()
    keys_away(world, [key["name"] for key in plan["keys"]])
    assert read(world, plan)["not_ready"]["reason"] == "key_missing"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")


def test_one_that_waited_is_not_ready_on_a_checkout_that_is_no_longer_clean(world: Any) -> None:
    held = keys_away(world, [key["name"] for key in world.planned_recording()["keys"]])
    plan = world.planned_recording()
    for name, value in held.items():
        world._setenv(name, value)
    file = Path(world.folder) / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    file.write_text(text + "\n# Another line.\n", encoding="utf-8")
    now = read(world, plan)
    assert now["ready"] is False and now["not_ready"]["reason"] == "not_a_clean_checkout", now["not_ready"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    file.write_text(text, encoding="utf-8")
    assert dr.run_git(Path(world.folder), "status", "--porcelain").stdout.strip() in ("", b"")
    assert read(world, plan)["ready"] is True
