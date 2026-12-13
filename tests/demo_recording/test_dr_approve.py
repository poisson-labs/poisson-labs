"""`poisson approve` on a demo recording plan held back for its setup file.

A plan made on a setup file no person has accepted as it stands is not ready, and `poisson
approve` walks the file's decisions before it asks anything about the plan. After the last
accept it writes the acceptance and has the server make the plan again on the accepted file.
For a demo recording that second plan has to be the same request as the first: the commit, the
planted change, the label, the scenarios, the size, the gate's setting, the smoke conversation
and the outcome the change is expected to move. The person then reaches the plan's question.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytestmark = pytest.mark.server

RUN_IT = "Run it? [y/N]"
ACCEPT = "accept this block? [a/s]"
WROTE = "wrote poisson.toml"
OLD_PERSONA = 'persona = "A traveller standing at the baggage belt."'
NEW_PERSONA = 'persona = "A traveller standing at the baggage belt with one bag missing."'
#: The keys of a plan's own block that say what was asked, and so are the same on the plan made again.
#: (`file` is worked out from the patch once the setup is accepted, so it is not among them.)
ASKED = ("commit", "source_repo", "patch_sha256", "label", "scenarios", "replicates", "max_mde", "smoke", "pilot")


def support() -> Any:
    import dr_support

    return dr_support


def changed_since_acceptance(world: Any) -> str:
    """Commit a change to one scenario of the fork's setup file, so the file at the new commit
    is not the text a person accepted. Gives the new commit."""
    import kd_support as kd

    file = world.folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    assert text.count(OLD_PERSONA) == 1
    file.write_text(text.replace(OLD_PERSONA, NEW_PERSONA), encoding="utf-8")
    kd.git(world.folder, "commit", "-q", "-am", "the baggage scenario's customer, said more fully")
    assert kd.git(world.folder, "status", "--porcelain") == ""
    return kd.git(world.folder, "rev-parse", "HEAD").strip()


def held_back(world: Any, *, pilot: bool) -> dict:
    commit = changed_since_acceptance(world)
    plan = world.planned_pilot(commit=commit) if pilot else world.planned_recording(commit=commit)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_unaccepted", plan["not_ready"]
    return plan


def revise(world: Any, plan: dict, body: dict | None = None) -> Any:
    from f0_support import q

    return world.api.post(f"/plans/{q(plan['name'])}/revise", {} if body is None else body)


@pytest.mark.parametrize("pilot", [False, True], ids=["a recording", "a pilot"])
def test_dr_a_plan_held_back_for_its_setup_is_made_again_from_an_empty_body(worlds: Any, pilot: bool) -> None:
    """O23 with an empty body on a demo recording plan that is not ready answers 201 with a new
    plan of the same request. Once the file is accepted, the plan made again is ready and its
    design states the outcome the first request named."""
    dr = support()
    world = worlds()
    first = held_back(world, pilot=pilot)
    again = revise(world, first)
    assert again.status == 201, f"the plan could not be made again from an empty body: {again.status} {again.text[:300]}"
    second = again.json
    assert second["name"] != first["name"] and second["kind"] == dr.KIND
    for key in ASKED:
        assert second[dr.KIND][key] == first[dr.KIND][key], key
    assert second["cap_usd"] == first["cap_usd"] and second["scenarios"] == first["scenarios"]
    assert second["not_ready"]["reason"] == "setup_unaccepted"
    assert second[dr.KIND]["salt"] != first[dr.KIND]["salt"], "a plan made again draws a salt of its own"

    world.accept(world.setup_text()).must_be(200)
    third = revise(world, second).must_be(201).json
    assert third["ready"] is True, third["not_ready"]
    assert third[dr.KIND]["design"]["outcome"] == {**dr.OUTCOME, "expected": "worse"}
    assert third[dr.KIND]["file"] == dr.PATCH_FILE
    for key in ASKED:
        assert third[dr.KIND][key] == first[dr.KIND][key], key


def test_dr_approve_walks_the_setup_then_reaches_the_plans_question(worlds: Any) -> None:
    """At a terminal, `poisson approve` on such a plan shows the changed decision, writes the
    acceptance after the `a`, shows the plan made again and asks `Run it? [y/N]`. No error line
    is printed, the fork is left a clean checkout, and an `n` starts nothing."""
    import kd_support as kd

    dr = support()
    world = worlds()
    plan = held_back(world, pilot=False)
    term = world.terminal("approve", plan["name"])
    code: int | None = None
    ended = False
    try:
        at = 0
        for _ in range(5):
            assert term.until(re.compile(re.escape(ACCEPT) + "|" + re.escape(RUN_IT) + "|poisson approve:"), 120, after=at), term.text[-3000:]
            if ACCEPT not in term.flat[at:]:
                break
            at = term.type("a")
        shown = term.flat
        assert "poisson approve:" not in shown, f"the command printed an error after the walk: {term.text[-2000:]}"
        assert "leaves out a field" not in shown
        assert WROTE in shown, term.text[-2000:]
        assert RUN_IT in shown, f"the person never reached the plan's question:\n{term.text[-3000:]}"
        assert shown.index(WROTE) < shown.rindex(RUN_IT)
        assert "a demo recording of" in shown[shown.index(WROTE):], "the plan made again was not shown before the question"
        term.type("n")
        assert term.until("not started", 30), term.text[-1000:]
        code = term.end()
        ended = True
    finally:
        if not ended:
            term.end(5)
    assert code == 0, (code, term.text[-1500:])
    assert [job for job in world.jobs() if job["kind"] == dr.KIND] == [], "an n at the question started a job"
    assert kd.git(world.folder, "status", "--porcelain") == "", "accepting the file left the fork with uncommitted changes"
    newest = max((p for p in world.api.items(f"/systems/{world.sys}/plans") if p["kind"] == dr.KIND), key=lambda p: p["created_at"])
    assert newest["name"] != plan["name"] and newest["ready"] is True, newest["not_ready"]
    assert newest[dr.KIND]["design"]["outcome"] == {**dr.OUTCOME, "expected": "worse"}
