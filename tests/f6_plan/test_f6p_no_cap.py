"""A plan on a setup file no person has accepted, and a plan with no cap (F6.116 and F6.117,
and the plan block's no-cap row). Lanes S and C.

The local server is the lab's own, through its loader, with Prove's dry run stood in by the
document a test lays (`f6p_world.dry_run`). `poisson mcp` is a child process with the tests'
scripted client; `poisson approve` and the chat run with their input on a pipe, so nothing typed
can start anything.

What these tests hold:

- A plan not ready for `setup_unaccepted` also says the size, cost and limit sentences, between
  the plan's own sentence and the approval sentence, so a no-cap plan's cost sentence is said by
  the `plan` tool. Every other not-ready reason reads as it did.
- The no-cap row is held where a person sees a plan: the plan block `poisson approve` and the
  chat's `/plan` print. For a plan with no cap it holds no cap figure and a `cap` row reading
  "No cap is set: setup asks you for one.". The words layer's whole plan line is not held here.
- No other test holds a missing cap refused: the two `cap_usd` cases of
  `test_f6_42_a_bad_input_makes_no_call_and_says_which_key` and the shared OT75 plant values of the
  wrong type or form, which stay `bad_request`.

What a plan with no cap answers, and what its dry run is asked:

- A plan whose cap comes out as none is not ready with the reason `no_cap`, a reason of its own
  that is looked for before `setup_unaccepted`. Its own sentence is "No cap is set: setup asks
  you for one." and its `next` is `poisson approve <plan>`. A file that holds no cap, planned
  with a cap sent in the body, has a cap, and is `setup_unaccepted` as before.
- No dry run carries `--max-cost`, with a cap or without: the plan's dry run is asked once, and
  the cap is held by the gateway when a job runs.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

import pytest

import f6p_support as s
import f6p_world as w
from f0_support import q

UNACCEPTED = "poisson.toml has not been accepted by a person as it stands."
NO_CAP = "No cap is set: setup asks you for one."
ESTIMATED_NO_CAP = "Estimated at {estimate}. " + NO_CAP
NOT_PRICED_NO_CAP = "Not priced: Prove gave no estimate for this run. " + NO_CAP
MONEY = re.compile(r"\$\s?[0-9][0-9,]*(?:\.[0-9]+)?")
#: The plan block's `cap` row for a plan with no cap: the row's name, then the no-cap sentence.
CAP_ROW = re.compile(r"^\s*cap\s+" + re.escape(NO_CAP) + r"\s*$", re.M)
#: The four reasons a setup file is unaccepted.
REASONS = ("never accepted", "changed since it was accepted", "a confirm marker", "no cap")
ESTIMATE, LIMIT = "0.96", "0.28120"


def plans_path(world: Any) -> str:
    return f"/systems/{q(world.system)}/plans"


def without_cap(text: str) -> str:
    """The fixture's setup file with its cap taken out: neither `[cap] usd` nor `[sweep] cap_usd`."""
    kept, taken = re.subn(r"\n\[cap\]\nusd = [^\n]*\n", "\n", text)
    assert taken == 1 and "cap_usd" not in kept, "the fixture's file still gives a cap"
    return kept


def with_marker(text: str) -> str:
    kept, put = re.subn(r"^\[\[scenarios\]\][ \t]*$", "[[scenarios]]  # confirm", text, count=1, flags=re.M)
    assert put == 1, "the fixture's file has no [[scenarios]] table"
    return kept


def accept(world: Any, text: str) -> None:
    """O12 with this text: the registration's digest is the file's, as after a person's accept."""
    world.api.put(f"/systems/{q(world.system)}/setup", {"text": text}).must_be(200)


def unaccepted(worlds: Any, reason: str, **how: Any) -> Any:
    """A world whose setup file is unaccepted for one of the four reasons, and no other."""
    if reason == "never accepted":
        return worlds(mutate=w.never_accepted, **how)
    world = worlds(**how)
    if reason == "changed since it was accepted":
        file = world.folder / "poisson.toml"
        file.write_text(file.read_text(encoding="utf-8") + "\n# edited by hand after it was accepted\n", encoding="utf-8")
    elif reason == "a confirm marker":
        accept(world, with_marker(world.fx.setup_text))
    else:
        accept(world, without_cap(world.fx.setup_text))
    return world


def figures(plan: dict[str, Any]) -> dict[str, Any]:
    """What a plan reads from Prove's dry run: the document, and the figures taken from it."""
    return {"sweep": plan["sweep"], "episodes": plan["episodes"], "estimate_usd": plan["estimate_usd"],
            "estimate_source": plan["estimate_source"], "design_limit": ((plan["sweep"] or {}).get("design_mde") or {}).get("mde")}


def money_in(text: str) -> set[Decimal]:
    return {Decimal(found.strip("$ ").replace(",", "")) for found in MONEY.findall(text)}


def no_cap_world(worlds: Any, priced: bool) -> Any:
    world = worlds(sweep=w.dry_run(total=ESTIMATE if priced else None, mde=LIMIT))
    accept(world, without_cap(world.fx.setup_text))
    return world


# --- F6.116 -------------------------------------------------------------------------------------------


@pytest.mark.server
@pytest.mark.parametrize("reason", REASONS)
def test_f6_116_a_plan_on_an_unaccepted_file_holds_the_dry_run_and_every_figure(worlds: Any, reason: str) -> None:
    """F6.116: a `baseline` plan on a setup file that is unaccepted, for each of the four
    reasons, is made, `ready: false`, `setup_unaccepted` with its `next`, and holds Prove's
    dry-run document whole under `sweep` and the same `episodes`, `estimate_usd`,
    `estimate_source` and design limit as the plan on the file accepted. O24 on it answers
    `refused`, `not_ready`, and no job exists."""
    asked = {"kind": "baseline", "cap_usd": "5.00"}
    accepted = worlds(sweep=w.dry_run(total=ESTIMATE, mde=LIMIT))
    wanted = figures(accepted.api.post(plans_path(accepted), asked).must_be(201).json)
    assert wanted["sweep"] is not None and wanted["episodes"] and wanted["estimate_usd"] == ESTIMATE and wanted["design_limit"], wanted
    world = unaccepted(worlds, reason, sweep=w.dry_run(total=ESTIMATE, mde=LIMIT))
    jobs = [j["name"] for j in world.jobs()]
    plan = world.api.post(plans_path(world), asked).must_be(201).json
    assert plan["ready"] is False
    assert plan["not_ready"]["reason"] == "setup_unaccepted" and plan["not_ready"]["sentence"] == UNACCEPTED, plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    assert figures(plan) == wanted, "the plan on the unaccepted file does not hold what the plan on the accepted file holds"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert plan["job"] is None and world.plan(plan["name"])["job"] is None
    assert [j["name"] for j in world.jobs()] == jobs and world.sweeps(dry=False) == [], "something was started"


@pytest.mark.server
@pytest.mark.parametrize("reason", REASONS)
def test_f6_116_the_plan_tool_gives_an_unaccepted_plans_figures_and_says_them(worlds: Any, reason: str) -> None:
    """F6.116: the `plan` tool's `conversations`, `cost` and `can_catch` are present and filled
    from the plan's figures, with `not_ready` beside them. After the plan's own sentence the
    tool says the size, the cost and the limit, and then the approval sentence."""
    world = unaccepted(worlds, reason, sweep=w.dry_run(total=ESTIMATE, mde=LIMIT))
    (made,) = world.mcp(("plan", {"kind": "baseline", "cap_usd": "5.00"}))
    doc = made.doc
    plan = world.plan(doc["lists"]["name"])
    assert made.is_error is False and doc["result"] == "not_ready" and doc["started"] is False
    assert doc["not_ready"]["reason"] == "setup_unaccepted" and doc["not_ready"]["next"] == doc["approve_with"]["command"]
    assert doc["conversations"]["total"] == plan["episodes"] and plan["episodes"] > 0
    assert sum(side["conversations"] for side in doc["conversations"]["sides"]) == plan["episodes"]
    # `measured_at`: the day of the plan's costliest measured conversation, null with none.
    costliest = (plan["measure"] or {}).get("costliest")
    assert doc["cost"] == {"estimate_usd": ESTIMATE, "source": plan["estimate_source"], "cap_usd": "5.00",
                           "basis": plan["sweep"]["cost"]["agent_basis"],
                           "measured_at": costliest["at"][:10] if costliest else None}, doc["cost"]
    assert Decimal(str(doc["can_catch"]["points"])) == Decimal(str(plan["sweep"]["design_mde"]["mde"])) == Decimal(LIMIT)
    assert doc["can_catch"]["source"] == "sweep.design_mde.mde"
    said = s.sentences(doc["answer"])
    assert said[:2] == [s.NOT_READY, UNACCEPTED] and said[-1] == s.APPROVAL, said
    assert len(said) == 6, said
    assert said[2].startswith(f"{s.count(plan['episodes'])} conversations") and "baseline" not in said[2], said[2]
    assert said[3] == s.ESTIMATED.format(estimate=s.money(ESTIMATE), cap=s.money("5.00"))
    assert said[4] == s.CAN_CATCH.format(points=s.points(LIMIT))


# --- F6.117 -------------------------------------------------------------------------------------------


@pytest.mark.server
@pytest.mark.parametrize("priced", [True, False], ids=["priced", "not-priced"])
def test_f6_117_a_plan_with_no_cap_is_made_and_priced_and_is_not_ready(worlds: Any, priced: bool) -> None:
    """F6.117: a `baseline` plan with no `cap_usd` sent, on a file holding no cap, is made (201,
    not 400). Prove's dry run is asked with no `--max-cost`; `estimate_usd` is its
    `cost.total_usd`, or `null`; `cap_usd` is `null`; the plan is not ready, `no_cap`, with the
    no-cap sentence as its own; and no job exists. (It catches a plan with no cap refused with
    400.)"""
    world = no_cap_world(worlds, priced)
    jobs, dry = [j["name"] for j in world.jobs()], len(world.sweeps(dry=True))
    plan = world.api.post(plans_path(world), {"kind": "baseline"}).must_be(201).json
    asked = world.sweeps(dry=True)[dry:]
    assert asked, "Prove's dry run was not asked"
    assert not [command for command in asked if "--max-cost" in command], asked
    assert plan["cap_usd"] is None
    total = plan["sweep"]["cost"]["total_usd"]
    if priced:
        assert plan["estimate_usd"] == ESTIMATE and Decimal(str(total)) == Decimal(ESTIMATE)
    else:
        assert plan["estimate_usd"] is None and total is None
    assert plan["episodes"] == plan["sweep"]["plan"]["rollouts"] > 0
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_cap", plan["not_ready"]
    assert plan["not_ready"]["sentence"] == NO_CAP, plan["not_ready"]
    assert plan["not_ready"]["next"] == f"poisson approve {plan['name']}"
    world.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    assert world.plan(plan["name"])["job"] is None and [j["name"] for j in world.jobs()] == jobs
    assert world.sweeps(dry=False) == [], "a sweep ran"


@pytest.mark.server
@pytest.mark.parametrize("priced", [True, False], ids=["priced", "not-priced"])
def test_f6_117_the_cost_sentence_of_a_plan_with_no_cap_is_the_no_cap_form(worlds: Any, priced: bool) -> None:
    """F6.117: the `plan` tool's cost sentence for a plan with no cap is "Estimated at
    ${estimate}. No cap is set: setup asks you for one.", or "Not priced: Prove gave no estimate
    for this run. No cap is set: setup asks you for one.". The plan is not ready, `no_cap`, and
    its own sentence, said before the size, is the no-cap sentence. Nowhere in the lab's words is
    there "capped at", a "$0", or a money figure that is not Prove's estimate; the tool's
    `cost.cap_usd` is `null`."""
    world = no_cap_world(worlds, priced)
    (made,) = world.mcp(("plan", {"kind": "baseline"}))
    doc = made.doc
    assert made.is_error is False and doc["result"] == "not_ready", doc.get("refusal")
    assert doc["not_ready"]["reason"] == "no_cap" and doc["not_ready"]["sentence"] == NO_CAP, doc["not_ready"]
    assert doc["cost"]["cap_usd"] is None and doc["cost"]["estimate_usd"] == (ESTIMATE if priced else None), doc["cost"]
    said = s.sentences(doc["answer"])
    wanted = ESTIMATED_NO_CAP.format(estimate=s.money(ESTIMATE)) if priced else NOT_PRICED_NO_CAP
    assert said[3] == wanted, said
    assert said[:2] == [s.NOT_READY, NO_CAP] and said[-1] == s.APPROVAL and len(said) == 6, said
    words = s.answer_text(doc["answer"])
    assert "capped at" not in words.lower() and "its cap" not in words.lower(), words
    assert money_in(words) == ({Decimal(ESTIMATE)} if priced else set()), MONEY.findall(words)


@pytest.mark.server
@pytest.mark.parametrize("bad", [5, 5.5, "-5.00", "+5.00", "5.0000001", "5e2", "5.", "", "five"])
def test_f6_117_a_cap_of_the_wrong_type_or_form_is_still_a_bad_request(worlds: Any, bad: Any) -> None:
    """F6.117's last sentence: on the same file with no cap, a `cap_usd` sent of the wrong type or
    form is 400 `bad_request`, and no plan is made."""
    world = no_cap_world(worlds, True)
    before = [p["name"] for p in world.plans()]
    world.api.post(plans_path(world), {"kind": "baseline", "cap_usd": bad}).must_be_error(400, "bad_request")
    assert [p["name"] for p in world.plans()] == before


@pytest.mark.server
def test_f6_117_a_cap_sent_with_a_file_that_holds_none_is_used_as_before(worlds: Any) -> None:
    """A cap sent with a file that holds none is the plan's cap. Prove's dry run is asked
    once and never under the cap: no command carries `--max-cost`. The plan has a cap, so it is
    not `no_cap`; the file is still unaccepted, so the plan is still not ready."""
    world = no_cap_world(worlds, True)
    dry = len(world.sweeps(dry=True))
    plan = world.api.post(plans_path(world), {"kind": "baseline", "cap_usd": "3.25"}).must_be(201).json
    assert plan["cap_usd"] == "3.25" and plan["estimate_usd"] == ESTIMATE
    asked = world.sweeps(dry=True)[dry:]
    assert len(asked) == 1, asked
    assert not [command for command in asked if "--max-cost" in command], asked
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_unaccepted"


# --- the no-cap row, on the plan block a person sees -------------------------------------------


def a_no_cap_block(shown: str, priced: bool) -> None:
    assert CAP_ROW.search(shown), f"no cap row reading the no-cap sentence:\n{shown[-1500:]}"
    low = shown.lower()
    assert "cap not set" not in low and "capped at" not in low and not re.search(r"cap\s+\$", low), shown[-1500:]
    assert money_in(shown) == ({Decimal(ESTIMATE)} if priced else set()), MONEY.findall(shown)
    if not priced:
        assert "not priced" in low, shown[-1500:]


@pytest.mark.commands
@pytest.mark.parametrize("priced", [True, False], ids=["priced", "not-priced"])
def test_f6_117_poisson_approve_shows_a_no_cap_plan_with_a_cap_row_and_no_cap_figure(worlds: Any, priced: bool) -> None:
    """The no-cap row: `poisson approve NAME` on a plan with no cap prints the plan with
    no cap figure and no "cap not set", and a `cap` row reading "No cap is set: setup asks you
    for one."; the only money figure is Prove's estimate, and there is none when Prove gave no
    price. With its input on a pipe it accepts nothing and starts nothing."""
    world = no_cap_world(worlds, priced)
    plan = world.api.post(plans_path(world), {"kind": "baseline"}).must_be(201).json
    done = world.command("approve", plan["name"])
    a_no_cap_block(done.out, priced)
    assert world.plan(plan["name"])["job"] is None and world.sweeps(dry=False) == []


@pytest.mark.commands
@pytest.mark.parametrize("priced", [True, False], ids=["priced", "not-priced"])
def test_f6_117_the_chats_plan_shows_a_no_cap_plan_with_a_cap_row_and_no_cap_figure(worlds: Any, priced: bool) -> None:
    """The no-cap row, in the chat: `/plan baseline` on a file with no cap makes the
    plan and shows the same block: the `cap` row, no cap figure, and no money figure but Prove's
    estimate."""
    world = no_cap_world(worlds, priced)
    before = [p["name"] for p in world.plans()]
    done = world.chat("/plan baseline", "/exit")
    (made,) = [p for p in world.plans() if p["name"] not in before]
    assert made["cap_usd"] is None and made["ready"] is False
    start = done.out.find(made["name"])
    assert start >= 0, f"the plan is not shown:\n{done.out[-1500:]}"
    a_no_cap_block(done.out[start:], priced)
    assert world.sweeps(dry=False) == []


@pytest.mark.commands
def test_f6_117_a_plan_with_a_cap_still_shows_its_cap_and_no_cap_row(world: Any) -> None:
    """The other side of the no-cap row: a plan with a cap shows the cap's figure, and no row
    says that no cap is set."""
    plan = world.api.post(plans_path(world), {"kind": "baseline", "cap_usd": "5.00"}).must_be(201).json
    done = world.command("approve", plan["name"])
    assert s.money("5.00") in done.out and NO_CAP not in done.out, done.out[-1500:]
