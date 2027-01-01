"""A comparison where poisson.toml holds a customer the baseline never ran.

A person adds a feature and a customer for it. The comparison covers the customers the baseline
ran, and says of the new one, on the plan and beside the answer, that it was not compared and why.

The local server is the lab's own, through its loader, and the chat, `poisson approve` and
`poisson mcp` are child processes. Prove is stood in: its comparison says that the first scenario
of the four got worse.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

import pytest

import f6p_backend as b
import f6p_recorded as r
import f6p_support as s
import f6p_world as w
from f0_support import q

pytestmark = pytest.mark.server

FOUR = ("refund-simple", "refund-partial", "order-status", "address-change")
NEW = "tray-credit"
OTHER = "seat-swap"
NEVER_RAN = "not_in_baseline"

ON_THE_PLAN = f"{NEW}. The baseline never ran it, so it is not compared."
WAY_IN = "To compare it too: commit poisson.toml, set your change aside, run /plan baseline, bring your change back, then run /plan compare."
IN_THE_TOOL = "1 scenario is left out: the baseline never ran it, so it is not compared."
WAY_IN_THE_TOOL = ("To compare it too, the person commits poisson.toml, sets the change aside, takes a baseline, brings the change "
                   "back, and the comparison is planned again.")
IN_THE_ANSWER = f"{NEW} was not compared: the baseline never ran it."


def of(text: str, scenarios: Sequence[str]) -> str:
    """The fixture's setup file with these scenarios and no others: its own as it has them, and a
    new one with an input of its own."""
    head, *blocks = re.split(r"(?=^\[\[scenarios\]\]\n)", text, flags=re.M)
    last, rest = re.match(r"(\[\[scenarios\]\]\n(?:(?!\[)[^\n]+\n)+\n?)(.*)", blocks[-1], flags=re.S).groups()  # type: ignore[union-attr]
    held = {re.search(r'^id = "(.+)"$', block, flags=re.M).group(1): block for block in (*blocks[:-1], last)}  # type: ignore[union-attr]
    kept = [held.get(name, f'[[scenarios]]\nid = "{name}"\ninput = {{ order_id = "21" }}\n\n') for name in scenarios]
    values = ", ".join(f'"{name}"' for name in scenarios)
    out, put = re.subn(r'^values = \["refund-simple".*\]$', f"values = [{values}]", head + "".join(kept) + rest, flags=re.M)
    assert put == 1, "the fixture's scenario axis has moved"
    return out


def accept(world: Any, scenarios: Sequence[str], more: str = "") -> None:
    """The setup file with these scenarios, as a person accepts it."""
    text = of(world.fx.setup_text, scenarios)
    if more:
        text = text.replace("\n[[rule]]\n", f"\n{more}\n[[rule]]\n", 1)
        assert more in text
    world.api.put(f"/systems/{q(world.system)}/setup", {"text": text}).must_be(200)


def made(world: Any, **asked: Any) -> dict[str, Any]:
    return world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "compare", **asked}).must_be(201).json


def ran(world: Any, plan: str) -> str:
    """The plan started at a terminal as its printed command says, to its end."""
    term = world.terminal("approve", plan)
    assert term.until(w.RUN_IT), term.text
    term.type("y")
    return term.end(90).flat


@pytest.fixture
def walked(worlds: Any) -> Any:
    """Four customers, a baseline of them, and then a fifth in the file."""
    world = worlds(sweep=w.dry_run(cells=4))
    accept(world, FOUR)
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "baseline"}).must_be(201).json
    assert plan["ready"] is True, plan["not_ready"]
    assert world.wait(world.start(plan["name"]).must_be(202).json["name"])["status"] == "done"
    accept(world, (*FOUR, NEW))
    return world


# --- the walk -------------------------------------------------------------------------------------------


@pytest.mark.commands
def test_following_the_printed_steps_ends_in_worse_and_names_the_customer_that_was_not_compared(walked: Any) -> None:
    """A person asks for the comparison and does only what is printed: the plan is approved by its
    name with a yes, and `/verdict` read."""
    shown = walked.chat("/plan compare").flat
    command = re.search(r"plan (\S+-compare-\d+) · compare of \S+ · every scenario the baseline ran", shown)
    assert command is not None and "not ready" not in shown, shown
    assert ON_THE_PLAN in shown and WAY_IN in shown, shown
    assert walked.plan(command.group(1))["covers"] == list(FOUR)

    ended = ran(walked, command.group(1))
    assert ON_THE_PLAN in ended and WAY_IN in ended, ended
    assert "1 of 4 scenarios got worse: refund-simple" in ended and IN_THE_ANSWER in ended, ended
    said = walked.chat("/verdict").flat
    assert "1 of 4 scenarios got worse: refund-simple" in said and IN_THE_ANSWER in said, said


@pytest.mark.commands
def test_no_significant_change_is_never_said_without_the_customer_that_was_not_compared(walked: Any) -> None:
    doc = b.diff(verdict="no significant change", sentence="resolved: no significant change", scenarios=FOUR)
    panel = doc["by_event"]["resolved"]
    panel.update(n_worse=0, n_lower=0, n_unchanged=4)
    panel["cells"][0].update(events_b=22, verdict="unchanged", holm=False)
    walked.lay_diff(doc)
    plan = made(walked)
    ended = ran(walked, plan["name"])
    held = "4 scenarios showed no significant change"
    assert held in ended and IN_THE_ANSWER in ended, ended
    (tool, job) = walked.mcp(("verdict", {}), ("job", {"job": plan["name"]}))
    for where, lines in (("chat", [walked.chat("/verdict").flat]), ("verdict", s.sentences(tool.doc["answer"])),
                         ("job", s.sentences(job.doc["answer"]))):
        text = " ".join(lines)
        # Right after it, but for the tool's own line on which change it read; and before the limit.
        assert re.search(held + r"\.? (?:This answer reads change [^.]*\. )?(?:tray-credit|scenario \d) was not compared: the baseline never ran it\. "
                         r"This run catches", text), f"{where}: {text}"


# --- the plan -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("asked", [{}, {"scenarios": None}, {"all": None}], ids=str)
def test_asked_for_no_customer_by_name_the_plan_covers_those_the_baseline_ran(walked: Any, asked: dict[str, Any]) -> None:
    plan = made(walked, **asked)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["covers"] == list(FOUR) and plan["same_conversations"] is True
    assert plan["leaves_out"] == [{"scenario": NEW, "outcome": NEVER_RAN}]


@pytest.mark.parametrize("asked", [{"all": True}, {"scenarios": [*FOUR, NEW]}, {"scenarios": [NEW]}], ids=["all", "named", "alone"])
def test_a_new_customer_asked_for_is_not_ready_and_asks_for_a_new_baseline(walked: Any, asked: dict[str, Any]) -> None:
    plan = made(walked, **asked)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs" and plan["not_ready"]["next"] == "/plan baseline"
    assert NEW in plan["covers"] and all(one["outcome"] != NEVER_RAN for one in plan["leaves_out"])


@pytest.mark.commands
def test_compare_all_in_the_chat_still_asks_for_a_new_baseline(walked: Any) -> None:
    text = walked.chat("/plan compare --all").flat
    assert "/plan baseline" in text and WAY_IN not in text and "poisson approve" not in text, text


def test_with_no_customer_in_common_the_comparison_asks_for_a_new_baseline(walked: Any) -> None:
    # The file's one rule for named customers names two that are gone.
    text = of(walked.fx.setup_text, (NEW, OTHER)).replace('scenarios = ["refund-simple", "refund-partial"]', f'scenarios = ["{NEW}"]')
    walked.api.put(f"/systems/{q(walked.system)}/setup", {"text": text}).must_be(200)
    plan = made(walked)
    assert plan["covers"] == [NEW, OTHER] and plan["leaves_out"] == []
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs" and plan["not_ready"]["next"] == "/plan baseline"


def test_a_customer_whose_text_changed_is_compared(walked: Any) -> None:
    text = of(walked.fx.setup_text, (*FOUR, NEW)).replace('new_address = "1 Made-up Street"', 'new_address = "2 Made-up Street"')
    walked.api.put(f"/systems/{q(walked.system)}/setup", {"text": text}).must_be(200)
    plan = made(walked)
    assert plan["covers"] == list(FOUR) and [one["scenario"] for one in plan["leaves_out"]] == [NEW]


def test_a_new_customer_with_a_rule_of_its_own_does_not_hold_the_comparison_back(walked: Any) -> None:
    """A rule that names only customers the baseline never ran scores none of those compared."""
    rule = f'[[rule]]\noutcome = "wrong_refund"\nwhen = "tool_called"\nvalue = "issue_refund"\nscenarios = ["{NEW}"]\n'
    accept(walked, (*FOUR, NEW), more=rule)
    plan = made(walked)
    assert plan["ready"] is True, plan["not_ready"]
    job = walked.wait(walked.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job


#: Another axis beside the customer, as the setup file has one.
SECOND_AXIS = '[axes.tone]\ntype = "categorical"\nvalues = ["plain", "warm"]\napply = { env = "DESK_TONE" }\n'
#: As a pull request's check asks for the customers a change reaches.
AS_THE_CHECK = {"where": "this_machine", "arm": {"kind": "working_tree"}, "cap_usd": "4.00", "scenarios": list(FOUR)}
#: The ways to ask for the four customers the baseline ran, where the change reaches those four.
THE_FOUR = pytest.mark.parametrize("asked", [{}, {"scenarios": list(FOUR)}, {"all": False}, AS_THE_CHECK],
                                   ids=["no choice", "by name", "the smaller one", "as a check does"])


def its_rule(*scenarios: str) -> str:
    named = f"scenarios = {json.dumps(scenarios)}\n" if scenarios else ""
    return f'[[rule]]\noutcome = "wrong_refund"\nwhen = "tool_called"\nvalue = "issue_refund"\n{named}'


@pytest.fixture(params=["", SECOND_AXIS], ids=["one axis", "two axes"])
def reached(worlds: Any, request: pytest.FixtureRequest) -> Any:
    """As `walked`, where the change is known to reach the four and not the fifth. The setup file is
    accepted by `world.accepted`, which keeps the second axis."""
    world = worlds(sweep=w.dry_run(cells=4), mutate=w.envelope({**dict.fromkeys(FOUR, "reached"), NEW: "not_seen"}))

    def accepted(scenarios: Sequence[str], *rules: str) -> None:
        accept(world, scenarios, more="\n".join([*rules, *([request.param] if request.param else [])]))

    world.accepted = accepted
    accepted(FOUR)
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "baseline"}).must_be(201).json
    assert plan["ready"] is True, plan["not_ready"]
    assert world.wait(world.start(plan["name"]).must_be(202).json["name"])["status"] == "done"
    return world


def kept(world: Any, name: str) -> dict[str, Any]:
    """The plan as it is answered when it is asked for again."""
    return world.api.get(f"/plans/{q(name)}").must_be(200).json


@THE_FOUR
def test_a_rule_for_a_new_customer_alone_holds_nothing_back_however_the_others_were_chosen(reached: Any, asked: dict[str, Any]) -> None:
    """And whatever the plan says of why the new customer is left out: that the baseline never ran it,
    or that the change does not reach it."""
    reached.accepted((*FOUR, NEW), its_rule(NEW))
    plan = made(reached, **asked)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["covers"] == list(FOUR)
    assert plan["leaves_out"] == [{"scenario": NEW, "outcome": "not_seen" if asked else NEVER_RAN}]
    again = kept(reached, plan["name"])
    assert again["ready"] is True, again["not_ready"]
    job = reached.wait(reached.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done", job


@THE_FOUR
@pytest.mark.parametrize("new", ["reached", "not_seen"])
def test_a_rule_that_was_there_for_a_customer_the_baseline_left_out_stays_in_what_is_compared(worlds: Any, asked: dict[str, Any], new: str) -> None:
    """The baseline was asked for four of the five customers in the file, and the fifth had a rule of
    its own. A sixth then comes with one too: of the two, only the sixth's is new."""
    world = worlds(sweep=w.dry_run(cells=4), mutate=w.envelope({**dict.fromkeys(FOUR, "reached"), OTHER: "not_seen", NEW: new}))
    accept(world, (*FOUR, OTHER), more=its_rule(OTHER))
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "baseline", "scenarios": list(FOUR)}).must_be(201).json
    assert world.wait(world.start(plan["name"]).must_be(202).json["name"])["status"] == "done"
    accept(world, (*FOUR, OTHER, NEW), more="\n".join([its_rule(OTHER), its_rule(NEW)]))
    plan = made(world, **asked)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["covers"] == list(FOUR) and kept(world, plan["name"])["ready"] is True


@THE_FOUR
def test_a_rule_written_later_for_a_customer_the_baseline_left_out_holds_nothing_back(worlds: Any, asked: dict[str, Any]) -> None:
    """The fifth customer was in the file when the baseline was asked for the other four, and had no rule yet."""
    world = worlds(sweep=w.dry_run(cells=4), mutate=w.envelope({**dict.fromkeys(FOUR, "reached"), OTHER: "not_seen"}))
    accept(world, (*FOUR, OTHER))
    plan = world.api.post(f"/systems/{q(world.system)}/plans", {"kind": "baseline", "scenarios": list(FOUR)}).must_be(201).json
    assert world.wait(world.start(plan["name"]).must_be(202).json["name"])["status"] == "done"
    accept(world, (*FOUR, OTHER), more=its_rule(OTHER))
    plan = made(world, **asked)
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["covers"] == list(FOUR) and kept(world, plan["name"])["ready"] is True


@pytest.mark.parametrize("asked", [{"all": True}, {"scenarios": [*FOUR, NEW]}], ids=["all", "named"])
def test_a_new_customer_asked_for_with_a_rule_of_its_own_still_asks_for_a_new_baseline(reached: Any, asked: dict[str, Any]) -> None:
    reached.accepted((*FOUR, NEW), its_rule(NEW))
    plan = made(reached, **asked)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs" and plan["covers"] == [*FOUR, NEW]


@THE_FOUR
@pytest.mark.parametrize("scored", [(NEW, "order-status"), ()], ids=["one that is compared too", "every one"])
def test_a_rule_that_also_scores_one_that_is_compared_holds_it_back_however_they_were_chosen(
        reached: Any, asked: dict[str, Any], scored: tuple[str, ...]) -> None:
    reached.accepted((*FOUR, NEW), its_rule(*scored))
    plan = made(reached, **asked)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs", plan["not_ready"]
    assert plan["covers"] == list(FOUR)


@pytest.mark.parametrize("named", [f'scenarios = ["{NEW}", "order-status"]\n', ""], ids=["one that ran too", "every one"])
def test_a_new_rule_for_a_customer_the_baseline_ran_still_holds_the_comparison_back(walked: Any, named: str) -> None:
    accept(walked, (*FOUR, NEW), more=f'[[rule]]\noutcome = "wrong_refund"\nwhen = "tool_called"\nvalue = "issue_refund"\n{named}')
    plan = made(walked)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs", plan["not_ready"]


def test_a_plan_made_again_keeps_what_it_was_asked(walked: Any) -> None:
    def again(plan: dict[str, Any]) -> dict[str, Any]:
        return walked.api.post(f"/plans/{q(plan['name'])}/revise", {"cap_usd": "4.00"}).must_be(201).json

    short = again(made(walked))
    assert short["ready"] is True and short["covers"] == list(FOUR), short["not_ready"]
    full = again(made(walked, all=True))
    assert full["covers"] == [*FOUR, NEW] and full["not_ready"]["reason"] == "baseline_differs"


def test_the_smaller_comparison_keeps_its_rule_over_the_customers_that_are_left(worlds: Any) -> None:
    """The fixture's baseline ran four of its eight scenarios. Of what the change reaches, or may
    reach, one is a scenario the baseline never ran."""
    ran_, never = r.EIGHT[:4], "sc-slow"
    reached = {**dict.fromkeys(r.EIGHT, "not_seen"), "order-status": "reached", "refund-simple": "reached", never: "unknown"}
    world = worlds(mutate=w.envelope(reached))
    plan = made(world, all=False)
    assert plan["ready"] is True and plan["covers"] == ["refund-simple", "order-status"], plan["not_ready"]
    assert plan["leaves_out"] == [{"scenario": one, "outcome": NEVER_RAN if one == never else "not_seen"}
                                  for one in world.scenarios if one not in plan["covers"]]
    text = world.command("approve", plan["name"]).flat
    assert "5 scenarios are left out, as asked." in text and f"{never}. The baseline never ran it, so it is not compared." in text, text
    # Where the change reaches none that the baseline ran, there is nothing to compare yet.
    world = worlds(mutate=w.envelope({**dict.fromkeys(ran_, "not_seen"), **dict.fromkeys(r.EIGHT[4:], "unknown")}))
    plan = made(world, all=False)
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "baseline_differs" and plan["covers"] == list(r.EIGHT[4:])


# --- the coding agent's tools -----------------------------------------------------------------------------


def test_the_plan_tool_says_what_is_left_out_and_why_and_holds_no_name(walked: Any) -> None:
    (call,) = walked.mcp(("plan", {"kind": "compare"}))
    doc = call.doc
    assert doc["result"] == "planned", doc["not_ready"]
    said = " ".join(s.sentences(doc["answer"]))
    assert said.count(IN_THE_TOOL) == 1 and said.count(WAY_IN_THE_TOOL) == 1 and NEW not in said, said
    (left,) = doc["lists"]["leaves_out"]["items"]
    assert NEW in s.names_in([left]) and left["outcome"] == NEVER_RAN


def test_two_new_customers_are_said_in_the_plural(walked: Any) -> None:
    accept(walked, (*FOUR, NEW, OTHER))
    plan = made(walked)
    assert [one["scenario"] for one in plan["leaves_out"]] == [NEW, OTHER]
    text = walked.command("approve", plan["name"]).flat
    assert f"{NEW} and {OTHER}. The baseline never ran them, so they are not compared. To compare them too: " in re.sub(r" to add ", " ", text), text
    walked.wait(walked.start(plan["name"]).must_be(202).json["name"])
    said = walked.chat("/verdict").flat
    assert f"{NEW} and {OTHER} were not compared: the baseline never ran them." in said, said
    comparison = walked.api.get(f"/comparisons/{q(plan['name'])}").must_be(200).json
    assert comparison["tested"]["not_run"] == [NEW, OTHER] and comparison["tested"][NEVER_RAN] == [NEW, OTHER]
