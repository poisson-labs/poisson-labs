"""The laid demo's setup file is accepted as shipped, so it is not behind its own repo.

"The demo's file ships accepted." Accepting a setup file keeps the evidence each decision was
accepted on (`.poisson/lab/basis.json`) and the text as accepted (`accepted.toml`). A value of
the file that differs from what the reader would propose is then the file's own, and is proposed
back only when the repo's evidence for it moves. With no basis every such value reads as "never
accepted through Poisson" and counts as a pending change, and the first plan on the untouched
demo says "poisson.toml is N changes behind this repo".

Each world here checks the setup with the lab's own reader, not a stand-in drift check.
"""

from __future__ import annotations

from typing import Any

import pytest

import kd_support as s

NEVER = "never accepted through Poisson"


def laid(worlds: Any) -> Any:
    """A world whose drift check is the lab's own reader, with the demo laid down."""
    setup = s.lab("poisson_labs.setup")
    world = worlds(drift=None, engines={"pending": setup.pending})
    world.lay()
    return world


def pending(world: Any) -> list[dict]:
    return s.lab("poisson_labs.setup").pending(str(world.folder), None)


@pytest.mark.git
def test_laying_the_demo_keeps_what_was_accepted(worlds: Any) -> None:
    """The lay keeps what an accept keeps: every decision key's evidence digest as read at the
    lay, and the setup file's text as accepted. The checkout stays clean."""
    s.lab(s.DEMO)
    world = laid(worlds)
    digests = s.lab("poisson_labs.setup").digests(str(world.folder))
    basis = s.read_json(world.folder / ".poisson" / "lab" / "basis.json")
    assert basis["schema"] == "poisson.lab.basis/1"
    assert {key: held["evidence_sha256"] for key, held in basis["keys"].items()} == digests
    accepted = (world.folder / ".poisson" / "lab" / "accepted.toml").read_bytes()
    assert accepted == (world.folder / "poisson.toml").read_bytes()
    assert world.status() == "", world.status()


@pytest.mark.git
def test_the_untouched_demo_is_not_behind(worlds: Any) -> None:
    """On the demo's own untouched repo nothing is pending: the system, its setup and a plan
    all say 0 changes behind, and the plan's sentences hold no line about being behind."""
    s.lab(s.DEMO)
    world = laid(worlds)
    assert pending(world) == [], [(c["key"], c["evidence"][0]["value"]) for c in pending(world)]
    assert world.system()["setup_behind"] == 0
    assert world.api.get(f"/systems/{world.sys}/setup").must_be(200).json["behind"] == 0
    assert world.api.items(f"/systems/{world.sys}/setup/changes") == []
    plan = world.planned("baseline")
    assert plan["setup_behind"] == 0
    said = s.lab("poisson_labs.mcp_plan").plan_sentences(plan)
    assert not any("behind" in line for line in said), said


def a_change_of_the_repo_after_the_lay_is_still_said(world: Any, file: str, old: str, new: str, key: str) -> None:
    """Being accepted as shipped hides nothing that moves later: when the repo's evidence for a
    decision changes, that decision is pending, and it is not called never accepted. For a demo
    whose repo the reader reads decisions from (the fixture's is too small for that)."""
    assert pending(world) == []
    path = world.folder / file
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{file} no longer holds {old!r} once"
    path.write_text(text.replace(old, new), encoding="utf-8")
    found = pending(world)
    assert [change["key"] for change in found] == [key], [change["key"] for change in found]
    assert not any(str(line["value"]).startswith(NEVER) for change in found for line in change["evidence"]), found[0]["evidence"]
    assert world.system()["setup_behind"] == 1
