"""Leaving the tapes (KD.26 and KD.27). Lane S.

The demo's recorded replies cover its own two versions. Whether tapes serve is decided by the
tapes' names and the request keys, never by a header: an edit outside `poisson.toml` leaves the
tree with no side; an edit of `poisson.toml` is judged by what it reaches.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_format as fmt
import kd_support as s

pytestmark = pytest.mark.server

OUTSIDE = {
    "its code": ("airline/agent.py", "\n# a change of the person's own\n"),
    "a tool's code": ("airline/tools.py", "\n# a change of the person's own\n"),
    "a prompt": ("prompts/system.md", "Always thank the customer twice.\n"),
    "the changed prompt, again": ("prompts/refunds.md", "- And never mention the weather.\n"),
    "a scenario file": ("scenarios/refund_request.md", "The customer is in a hurry.\n"),
}


def not_ready_for_want_of_tapes(world: Any, kinds: tuple[str, ...] = ("smoke", "baseline", "compare")) -> None:
    jobs, sweeps = len(world.jobs()), len(world.sweeps(dry=False))
    for kind in kinds:
        for body in ({}, {"all": True}) if kind == "compare" else ({},):
            plan = world.planned(kind, **body)
            assert plan["ready"] is False, f"{kind}: ready on a tree the tapes were not made for"
            assert plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
            assert plan["not_ready"]["sentence"] == s.EDITED, plan["not_ready"]["sentence"]
            refused = world.start(plan["name"])
            assert 400 <= refused.status < 500 and refused.json["reason"] == "not_ready", (refused.status, refused.json)
            assert world.api.get(f"/plans/{plan['name']}").must_be(200).json["job"] is None
    assert len(world.jobs()) == jobs and len(world.sweeps(dry=False)) == sweeps, "something was replayed against code the tapes were not made for"


# ---------------------------------------------------------------- KD.26, outside poisson.toml

@pytest.mark.parametrize("what", sorted(OUTSIDE))
def test_kd_26_an_edit_outside_the_setup_file_is_not_ready(world: Any, what: str) -> None:
    """KD.26: after the planted change, any further edit to the demo's
    code, prompts or scenario files makes the next plan, of every kind, not ready,
    `no_recording`, with the edited-demo sentence (`s.EDITED`); no job can be started and nothing
    is replayed."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    path, more = OUTSIDE[what]
    with open(world.folder / path, "a", encoding="utf-8") as file:
        file.write(more)
    not_ready_for_want_of_tapes(world)


def test_kd_26_an_edit_before_the_baseline_is_not_ready_either(world: Any) -> None:
    """KD.26: the same holds on the tree as shipped. An edit that is not the planted change
    leaves no baseline to run and no patch to apply."""
    s.lab(s.DEMO)
    world.lay()
    with open(world.folder / "airline" / "agent.py", "a", encoding="utf-8") as file:
        file.write("\n# a change of the person's own\n")
    not_ready_for_want_of_tapes(world, ("smoke", "baseline"))
    assert world.record()["change_applied_at"] is None


def test_kd_26_a_committed_edit_is_not_ready_either(world: Any) -> None:
    """KD.26: the side is chosen by the tree, not by git's state. An edit the person
    committed still matches neither version."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    with open(world.folder / "prompts" / "system.md", "a", encoding="utf-8") as file:
        file.write("Always thank the customer twice.\n")
    world.git("add", "-A")
    world.git("commit", "-q", "-m", "the person's own change")
    not_ready_for_want_of_tapes(world, ("baseline", "compare"))


# ---------------------------------------------------------------- KD.26, the setup file

NO_TAPE_OF_ITS_NAME = {
    "a scenario's id": ('id = "baggage_claim"', 'id = "lost_bag"', [('scenarios = ["baggage_claim"]', 'scenarios = ["lost_bag"]'),
                                                                      ('"irregular_ops", "baggage_claim"]', '"irregular_ops", "lost_bag"]')]),
}


def test_kd_26_a_setup_edit_that_leaves_a_conversation_with_no_tape_is_not_ready(world: Any) -> None:
    """KD.26: a scenario's id changed in `poisson.toml`, and accepted, leaves that
    scenario's conversations with no tape of their name: a plan that covers it is not ready,
    `no_recording`, with the edited-demo sentence, and the count of conversations with no tape is
    given."""
    s.lab(s.DEMO)
    world.lay()
    text = world.setup_text()
    for old, new in (('id = "baggage_claim"', 'id = "lost_bag"'), ('scenarios = ["baggage_claim"]', 'scenarios = ["lost_bag"]'),
                     ('"irregular_ops", "baggage_claim"]', '"irregular_ops", "lost_bag"]')):
        assert old in text
        text = text.replace(old, new)
    world.accept(text).must_be(200)
    plan = world.planned("baseline")
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == s.EDITED
    assert 2 in [v for v in plan["not_ready"].values() if isinstance(v, int) and not isinstance(v, bool)], \
        f"the two conversations with no tape are not counted: {plan['not_ready']}"
    assert world.start(plan["name"]).status >= 400 and world.jobs() == []


@pytest.mark.parametrize("what,old,new", [
    ("the model's name", 'requested = "gpt-4.1-mini"', 'requested = "gpt-4.1"'),
    ("a scenario's input", "My booking is ZB1R6.", "My booking is ZB1R6, and I am in a hurry."),
    ("the customer's goal", 'goal = "Get the fare for booking QF7K2 refunded."', 'goal = "Get the fare for booking QF7K2 refunded today."'),
])
def test_kd_26_a_setup_edit_that_reaches_a_request_ends_in_a_miss_and_no_verdict(worlds: Any, what: str, old: str, new: str) -> None:
    """KD.26: an edit of `poisson.toml` that reaches a request (the
    model's name, a scenario's input, what the customer is told) is planned, since every
    conversation still has a tape of its name, and replays to a miss: the job ends `failed`,
    `tape_miss`, with the edited-demo sentence; no request is answered live; and no result is
    reported."""
    s.lab(s.DEMO)
    world = worlds(netoff=True)
    with s.network_raises() as left:
        world.lay()
        world.done("baseline")
        world.edit_setup(old, new)
        plan = world.planned("compare", all=True)
        assert plan["ready"] is True, (what, plan["not_ready"])
        job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert left == [] and s.left(world.netoff_log) == []
    assert job["status"] == "failed" and job["result"] is None, (what, job)
    held = world.job_file(job["name"])
    assert held["failed"]["reason"] == "tape_miss" and held["failed"]["count"] >= 1, held["failed"]
    assert held["comparison"] is None
    assert s.EDITED in list(fmt.strings([world.log(job["name"]), world.job(job["name"])])), world.log(job["name"])
    report = world.replay(job["name"])
    assert report["misses"] and all(set(m) == {"side", "ordinal", "namespace"} for m in report["misses"]), report
    assert [c["name"] for c in world.api.items(f"/systems/{world.sys}/comparisons")] == []
    assert not (world.job_folder(job["name"]) / "diff.json").exists(), "a verdict was worked out for an edited demo"


@pytest.mark.parametrize("what,old,new", [
    ("the cap", "usd = 5.00", "usd = 3.50"),
    ("a comment", "# The setup file of Poisson Air", "# My own notes. The setup file of Poisson Air"),
    ("a citation", 'cited = ["poisson-air:prompts/refunds.md:1"]', 'cited = ["poisson-air:prompts/refunds.md:3"]'),
    ("a rule's scope", 'value = "rebook_flight"\nscenarios = ["irregular_ops"]', 'value = "rebook_flight"\nscenarios = ["irregular_ops", "refund_request"]'),
])
def test_kd_26_a_setup_edit_that_reaches_no_request_replays_with_no_miss(world: Any, what: str, old: str, new: str) -> None:
    """KD.26 (journey B.3): an edit of `poisson.toml` that reaches no request (the cap, a
    comment, a citation, the rules) is ready and replays with zero misses."""
    s.lab(s.DEMO)
    world.lay()
    world.edit_setup(old, new)
    plan, job = world.done("baseline")
    report = world.replay(job["name"])
    assert report["misses"] == [] and report["unconsumed"] == [], (what, report)
    assert all(r["outcome"] is not None for r in world.rows(job["name"]))


def test_kd_26_key_order_reaches_no_request(world: Any) -> None:
    """KD.26: the same tables in another order are the same requests."""
    s.lab(s.DEMO)
    world.lay()
    text = world.setup_text()
    head, cap, rest = text.partition("[cap]\nusd = 5.00\n")
    assert cap
    world.accept(head + rest.rstrip("\n") + "\n\n" + cap).must_be(200)
    _, job = world.done("baseline")
    assert world.replay(job["name"])["misses"] == []


# ---------------------------------------------------------------- KD.27

@pytest.mark.parametrize("what", ["its code", "a prompt", "a scenario file"])
def test_kd_27_with_the_edit_undone_the_plan_is_ready_again(world: Any, what: str) -> None:
    """KD.27: the edit undone, the plan is ready again, and its run replays with no miss."""
    s.lab(s.DEMO)
    world.lay()
    world.done("baseline")
    path, more = OUTSIDE[what]
    file = world.folder / path
    kept = file.read_bytes()
    with open(file, "a", encoding="utf-8") as handle:
        handle.write(more)
    assert world.planned("compare")["ready"] is False
    file.write_bytes(kept)
    plan, job = world.done("compare")
    assert plan["not_ready"] is None and world.replay(job["name"])["misses"] == []
    assert job["result"]["verdict"] == "worse"


def test_kd_27_a_setup_edit_undone_replays_again(world: Any) -> None:
    """KD.27: the setup file put back as it was, and accepted, replays with no miss."""
    s.lab(s.DEMO)
    world.lay()
    original = world.setup_text()
    world.edit_setup('requested = "gpt-4.1-mini"', 'requested = "gpt-4.1"')
    _, missed = world.run("baseline")
    assert missed["status"] == "failed"
    world.accept(original).must_be(200)
    _, job = world.done("baseline")
    assert world.replay(job["name"])["misses"] == []
