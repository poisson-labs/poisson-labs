"""`poisson approve` on a plan whose setup file holds its cap only as `[sweep] cap_usd`.

Such a file can no longer be accepted (accepting runs the loader check, and the loader has never
read `[sweep] cap_usd`), but one accepted before that check came in can still sit on disk,
accepted as it stands. It counts as having no cap: the plan is not ready, `no_cap`, and approve
asks for `[cap] usd` before the run is offered, as it does for a file with no cap at all.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import pytest

import f6p_world as w
from f0_support import q

CAP_PROMPT = "cap, in dollars:"


def sweep_cap_only(text: str, cap: str) -> str:
    """The fixture's setup file with its cap only in `[sweep] cap_usd`, no `[cap]` table."""
    kept, taken = re.subn(r"\n\[cap\]\nusd = [^\n]*\n", "\n", text)
    assert taken == 1, "the fixture's file gives no [cap] usd"
    kept, put = re.subn(r"(\[sweep\]\n(?:[^\[\n][^\n]*\n)*)", lambda m: m.group(1) + f'cap_usd = "{cap}"\n', kept, count=1)
    assert put == 1, "the fixture's file has no [sweep] table"
    return kept


def laid_as_accepted(world: Any, text: str) -> None:
    """The file on disk as an accept before the loader check left it: its registration holds its
    digest and an accept time."""
    (world.folder / "poisson.toml").write_text(text, encoding="utf-8")
    registration = world.folder / ".poisson" / "lab" / "registration.json"
    record = json.loads(registration.read_text(encoding="utf-8"))
    record.update(setup_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), accepted_at="2026-11-21T00:00:00Z")
    registration.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


@pytest.mark.commands
def test_at_a_terminal_approve_asks_for_cap_usd_for_a_file_with_only_sweep_cap_usd(worlds: Any) -> None:
    world = worlds()
    laid_as_accepted(world, sweep_cap_only(world.fx.setup_text, "60.00"))
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["ready"] is False and plan["cap_usd"] is None, (plan["ready"], plan["cap_usd"])
    assert plan["not_ready"]["reason"] == "no_cap" and plan["not_ready"]["next"] == f"poisson approve {plan['name']}", plan["not_ready"]
    jobs = [j["name"] for j in world.jobs()]
    term = world.terminal("approve", plan["name"])
    at, accepted = 0, 0
    while CAP_PROMPT not in term.text:
        assert accepted < 4, f"the cap was not asked for after four decisions:\n{term.text[-1500:]}"
        assert term.until(w.QUESTION, after=at, seconds=60), term.text[at:]
        assert w.RUN_IT not in term.text, "the run was offered before the cap was asked for"
        at = term.type("a")
        accepted += 1
        term.until(re.compile(re.escape(CAP_PROMPT) + r"|\d of 4"), after=at, seconds=20)
    at = term.type("2.00")
    assert term.until(w.RUN_IT, after=at), term.text[at:]
    held = world.setup()
    assert held["accepted_at"] is not None and re.search(r"(?m)^usd = 2\.00$", held["text"]), held["text"][-400:]
    assert "cap_usd" not in held["text"], "the [sweep] cap_usd line was kept beside [cap] usd"
    old = world.plan(plan["name"])
    made_again = world.plan(old["replaced_by"]) if isinstance(old.get("replaced_by"), str) else None
    assert made_again is not None, "the plan was not made again after the file was written"
    assert made_again["ready"] is True and float(made_again["cap_usd"]) == 2.0, (made_again["ready"], made_again["not_ready"])
    term.type("n")
    term.end(20)
    assert [j["name"] for j in world.jobs()] == jobs and world.sweeps(dry=False) == []
