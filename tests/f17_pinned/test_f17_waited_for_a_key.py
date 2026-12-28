"""A pin plan that waited for its model key is ready once the key is there, with no new plan made."""

from __future__ import annotations

from typing import Any

import pytest

AGREED = ("episodes", "cap_usd", "estimate_usd", "measure", "command", "pin_of")


def test_a_pin_plan_is_ready_once_its_key_is_there_and_runs(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    ready = world.planned()
    names = [key["name"] for key in ready["keys"]]
    assert ready["ready"] is True and names, ready["not_ready"]
    env = world.folder / ".env"
    kept = env.read_text(encoding="utf-8") if env.is_file() else ""
    for name in names:
        monkeypatch.delenv(name, raising=False)
    env.write_text("".join(line + "\n" for line in kept.splitlines() if line.split("=")[0] not in names), encoding="utf-8")
    for chain in world.tmp.rglob("keychain"):
        if chain.is_file():
            chain.unlink()
    plan = world.planned()
    missing = plan["not_ready"]["names"][0]
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "key_missing"
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    assert f"Set {missing} in your shell or in this folder's .env, then run this again." in plan["not_ready"]["sentence"]
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    for name in names:
        monkeypatch.setenv(name, "PLANTED-value")
    now = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert now["ready"] is True and now["not_ready"] is None
    assert {key: now.get(key) for key in AGREED} == {key: plan.get(key) for key in AGREED}
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job
