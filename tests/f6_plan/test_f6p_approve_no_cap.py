"""`poisson approve` on a plan refused because its setup file holds no cap. The plan names this
command as its next step, so at a terminal the command asks for what is missing: it walks the
decisions no person has accepted as they stand (the cap among them, typed), writes the file, makes
the plan again and only then asks whether to run it. With its input on a pipe it accepts nothing."""

from __future__ import annotations

import re
from typing import Any

import pytest

import f6p_world as w
from f0_support import q

CAP_PROMPT = "cap, in dollars:"


def without_cap(text: str) -> str:
    kept, taken = re.subn(r"\n\[cap\]\nusd = [^\n]*\n", "\n", text)
    assert taken == 1 and "cap_usd" not in kept, "the fixture's file still gives a cap"
    return kept


def no_cap_plan(world: Any) -> dict[str, Any]:
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    return plan


@pytest.mark.commands
@pytest.mark.parametrize("never_accepted", [False, True], ids=["accepted without a cap", "never accepted, no cap"])
def test_at_a_terminal_the_cap_is_asked_for_before_the_run_is_offered(worlds: Any, never_accepted: bool) -> None:
    def no_cap(folder: Any) -> None:
        for file in folder.glob("repo/poisson.toml"):
            file.write_text(without_cap(file.read_text(encoding="utf-8")), encoding="utf-8")
        w.never_accepted(folder)

    if never_accepted:
        world = worlds(mutate=no_cap)
    else:
        world = worlds()
        world.api.put(f"/systems/{q(world.system)}/setup", {"text": without_cap(world.fx.setup_text)}).must_be(200)
    plan = no_cap_plan(world)
    jobs = [j["name"] for j in world.jobs()]
    term = world.terminal("approve", plan["name"])
    # A file with no cap was never accepted as it stands: every decision is shown, and each needs `a`.
    at, accepted = 0, 0
    while CAP_PROMPT not in term.text:
        assert accepted < 4, f"the cap was not asked for after four decisions:\n{term.text[-1500:]}"
        assert term.until(w.QUESTION, after=at, seconds=60), term.text[at:]
        assert w.RUN_IT not in term.text, "the run was offered before the decisions were accepted"
        at = term.type("a")
        accepted += 1
        term.until(re.compile(re.escape(CAP_PROMPT) + r"|\d of 4"), after=at, seconds=20)
    assert accepted == 4, f"the cap was asked for after {accepted} decisions"
    at = term.type("2.00")
    assert term.until(w.RUN_IT, after=at), term.text[at:]
    held = world.setup()
    assert held["accepted_at"] is not None and re.search(r"(?m)^usd = 2\.00$", held["text"]), held["text"][-400:]
    old = world.plan(plan["name"])
    made_again = world.plan(old["replaced_by"]) if isinstance(old.get("replaced_by"), str) else None
    assert made_again is not None, "the plan was not made again after the file was written"
    assert made_again["ready"] is True and float(made_again["cap_usd"]) == 2.0, (made_again["ready"], made_again["not_ready"], made_again["cap_usd"])
    term.type("n")
    term.end(20)
    assert [j["name"] for j in world.jobs()] == jobs and world.sweeps(dry=False) == []


@pytest.mark.commands
def test_with_its_input_on_a_pipe_nothing_is_accepted_and_nothing_started(worlds: Any) -> None:
    world = worlds()
    world.api.put(f"/systems/{q(world.system)}/setup", {"text": without_cap(world.fx.setup_text)}).must_be(200)
    plan = no_cap_plan(world)
    before = world.setup()["text"]
    done = world.command("approve", plan["name"], input="a\n2.00\ny\n")
    assert world.setup()["text"] == before and world.plan(plan["name"])["job"] is None and world.sweeps(dry=False) == []
    assert w.RUN_IT not in done.out
