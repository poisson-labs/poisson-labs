"""The heading of a plan names what the plan runs. A smoke that names no scenario runs one, the
setup's first, and its heading says which, wherever the plan is printed."""

from __future__ import annotations

from typing import Any

import pytest

import f6p_world as w
from f0_support import q


def heading(text: str) -> str:
    (line,) = [one for one in text.replace("\r", "").splitlines() if one.startswith(" plan ")]
    return line.strip()


def plan(kind: str, **more: Any) -> dict[str, Any]:
    return {"name": f"shop-{kind}-1", "kind": kind, "system": "shop", "scenarios": None, "covers": ["a"], "episodes": 1, **more}


@pytest.mark.unit
def test_a_smokes_heading_names_its_one_scenario() -> None:
    from poisson_labs import setup_cli

    def said(**more: Any) -> str:
        return setup_cli.plan_lines(plan(**more))[0].split(" · ")[-1]

    assert said(kind="smoke") == "a"
    assert said(kind="smoke", scenarios=["b", "c"], covers=["b", "c"]) == "b, c"
    assert said(kind="baseline", covers=["a", "b", "c"]) == "all scenarios"
    assert said(kind="baseline", scenarios=["b"], covers=["b"]) == "b"
    assert said(kind="compare", covers=["a", "b", "c"], leaves_out=[]) == "all scenarios"


@pytest.mark.commands
def test_approve_names_the_scenario_a_smoke_runs(worlds: Any) -> None:
    """On a setup of several scenarios, with the plan the local server made, on a pipe and at a terminal."""
    world = worlds()
    ids = world.api.get(f"/systems/{q(world.system)}/setup").must_be(200).json["parsed"]["scenarios"]["ids"]
    assert len(ids) > 1
    made = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "smoke"}).must_be(201).json
    assert made["scenarios"] is None and made["covers"] == ids[:1]
    wanted = f"plan      {made['name']} · smoke of {world.system} · {ids[0]}"
    assert heading(world.command("approve", made["name"], input="").out) == wanted
    term = world.terminal("approve", made["name"])
    assert term.until(w.RUN_IT), term.text
    assert heading(term.text) == wanted
    term.type("n")
    term.end(20)
