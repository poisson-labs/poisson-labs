"""A comparison covers every scenario unless asked, and "not seen" gives its dates.

The local server is the lab's own and the reach is the real change library's, worked out from
recorded runs (`f6p_recorded.py`). A plan is read where a person or a coding agent reads it: the
`plan` tool's answer, the chat, and `poisson approve`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

import f6p_recorded as r
import f6p_support as s
import f6p_world as w

pytestmark = pytest.mark.server

#: The five scenarios not seen, as their recorded runs are dated.
WHEN = s.recorded(*r.OF_NOT_SEEN)


@pytest.fixture
def recorded_world(tmp_path: Path) -> Iterator[Callable[..., Any]]:
    made: list[Any] = []

    def make(**options: Any) -> Any:
        made.append(r.Recorded(tmp_path / f"world-{len(made)}", **options))
        return made[-1]

    yield make
    for world in reversed(made):
        world.close()


@pytest.fixture
def recorded(recorded_world: Callable[..., Any]) -> Any:
    return recorded_world()


@pytest.fixture
def dated(recorded: Any) -> Any:
    """Runs of days of their own, and an edit that two scenarios are seen to reach."""
    recorded.dated()
    recorded.edit("agent/refunds.py", "\nLIMIT = 100")
    return recorded


def printed(world: Any, *asked: str) -> dict[str, tuple[dict[str, Any], str]]:
    """One plan asked for in the chat, and what the chat printed of it and `poisson approve` then
    does, each with the plan the server holds."""
    before = {plan["name"] for plan in world.plans()}
    chat = world.chat(" ".join(["/plan compare", *asked]))
    made = [plan for plan in world.plans() if plan["name"] not in before]
    assert len(made) == 1, chat.out
    terminal = world.command("approve", made[0]["name"])
    assert made[0]["name"] in terminal.out, terminal.out
    return {"chat": (made[0], chat.flat), "terminal": (made[0], terminal.flat)}


def of_the_tool(world: Any, **asked: Any) -> dict[str, Any]:
    (made,) = world.mcp(("plan", {"kind": "compare", **asked}))
    return made.doc


# --- what a comparison covers -------------------------------------------------------------------------


def test_a_comparison_after_the_agents_code_and_then_a_tool_changed_covers_every_scenario(recorded: Any) -> None:
    """Runs are recorded, the agent's own code is changed and committed, and a tool is changed.
    The runs still answer for the scenarios that did not call the tool, "not seen", and a
    comparison that names no scenarios covers those too: every scenario, and none left out."""
    recorded.edit("agent/app.py", "\nSTYLE = 'brief'")
    r.commit(recorded.folder, "a brief style")
    recorded.edit("agent/refunds.py", "\nLIMIT = 100")
    assert recorded.outcomes() == {**dict.fromkeys(r.REACHED, "reached"), **dict.fromkeys(r.NOT_KNOWN, "unknown"),
                                   **dict.fromkeys(r.NOT_SEEN, "not_seen")}
    plan = recorded.made("compare")
    assert sorted(plan["covers"]) == sorted(r.EIGHT)
    assert plan["leaves_out"] == [] and plan["ready"] is True, plan["not_ready"]


@pytest.mark.parametrize("asked", [{}, {"all": True}, {"scenarios": None}, {"arm": {"kind": "working_tree"}}], ids=str)
def test_a_comparison_with_no_choice_covers_every_scenario_and_holds_the_figures_of_those_not_seen(dated: Any, asked: dict[str, Any]) -> None:
    plan = dated.made("compare", **asked)
    assert dated.outcomes() == {**dict.fromkeys(r.REACHED, "reached"), **dict.fromkeys(r.NOT_KNOWN, "unknown"),
                                **dict.fromkeys(r.NOT_SEEN, "not_seen")}
    assert plan["covers"] == dated.scenarios and plan["leaves_out"] == [] and plan["ready"] is True, plan["not_ready"]
    held = plan["not_seen"]
    assert set(held) == {"scenarios", "conversations", "first_day", "last_day"}
    assert sorted(held["scenarios"]) == sorted(r.NOT_SEEN)
    assert (held["conversations"], held["first_day"], held["last_day"]) == r.OF_NOT_SEEN
    assert dated.plan(plan["name"])["not_seen"] == held


def test_the_smaller_comparison_covers_what_is_reached_or_not_known_and_names_the_rest(dated: Any) -> None:
    plan = dated.made("compare", all=False)
    assert plan["covers"] == [one for one in dated.scenarios if one in (*r.REACHED, *r.NOT_KNOWN)]
    assert plan["leaves_out"] == [{"scenario": one, "outcome": "not_seen"} for one in dated.scenarios if one in r.NOT_SEEN]
    assert plan["ready"] is True, plan["not_ready"]
    assert (plan["not_seen"]["conversations"], plan["not_seen"]["first_day"], plan["not_seen"]["last_day"]) == r.OF_NOT_SEEN
    assert sorted(plan["not_seen"]["scenarios"]) == sorted(r.NOT_SEEN)


def test_with_a_baseline_of_fewer_scenarios_the_full_comparison_asks_for_a_new_one(worlds: Any) -> None:
    """The fixture's baseline ran four of its eight scenarios. A comparison of them all cannot use
    the same conversations: it says to make a new baseline, and covers the eight all the same, five
    of them not seen to reach the change. One that asks for no scenario by name covers the four
    the baseline ran, is ready, and names the other four as ones the baseline never ran."""
    world = worlds(mutate=w.envelope({**dict.fromkeys(r.EIGHT, "not_seen"), "order-status": "reached", "refund-simple": "reached",
                                      "sc-slow": "unknown"}))
    path = f"/systems/{r.q(world.system)}/plans"
    plan = world.api.post(path, {"kind": "compare", "all": True}).must_be(201).json
    assert plan["covers"] == world.scenarios and plan["leaves_out"] == []
    assert plan["not_ready"]["reason"] == "baseline_differs" and plan["not_ready"]["next"] == "/plan baseline"
    ran, never = world.scenarios[:4], world.scenarios[4:]
    plan = world.api.post(path, {"kind": "compare"}).must_be(201).json
    assert plan["ready"] is True and plan["covers"] == ran, plan["not_ready"]
    assert plan["leaves_out"] == [{"scenario": one, "outcome": "not_in_baseline"} for one in never]
    # What recorded runs did not show is said of the scenarios that are compared, and of no other.
    assert plan["not_seen"]["scenarios"] == ["refund-partial", "address-change"] and plan["not_seen"]["conversations"] == 78


# --- the line of a comparison that covers every scenario ----------------------------------------------


def test_the_full_comparisons_plan_says_once_what_was_not_seen_and_how_to_leave_it_out(dated: Any) -> None:
    """Each place names its own way to ask for the smaller comparison, and no other place's."""
    doc = of_the_tool(dated)
    assert doc["result"] == "planned", doc["not_ready"]
    assert s.sentences(doc["answer"]).count(s.in_plan(5, WHEN, s.BY_CALL)) == 1, s.sentences(doc["answer"])
    assert "--reached" not in s.answer_text(doc["answer"])
    for where, (plan, text) in printed(dated).items():
        assert plan["covers"] == dated.scenarios, where
        assert text.count(s.in_plan(5, WHEN, s.BY_COMMAND)) == 1, f"{where}: {text}"
        assert text.count("not seen") == 2 and "left out" not in text and "leaves out" not in text, f"{where}: {text}"
        assert "all: false" not in text, where


def test_one_scenario_not_seen_is_said_in_the_singular(recorded: Any) -> None:
    refund = ["lookup_order", "issue_refund"]
    recorded.dated({**{one: (refund, 30, "2026-11-02", "2026-12-20") for one in r.EIGHT},
                    "sc-costly": (["lookup_order"], 34, "2026-12-12", "2026-12-12")})
    recorded.edit("agent/refunds.py", "\nLIMIT = 100")
    when = s.recorded(34, "2026-12-12")
    doc = of_the_tool(recorded)
    assert s.sentences(doc["answer"]).count(s.in_plan(1, when, s.BY_CALL)) == 1, s.sentences(doc["answer"])
    for where, (_, text) in printed(recorded).items():
        assert text.count(s.in_plan(1, when, s.BY_COMMAND)) == 1, f"{where}: {text}"
    doc = of_the_tool(recorded, all=False)
    assert s.sentences(doc["answer"]).count(s.left_out(1, when)) == 1, s.sentences(doc["answer"])
    for where, (_, text) in printed(recorded, "--reached").items():
        assert text.count(s.left_out(1, when)) == 1, f"{where}: {text}"


def test_with_nothing_not_seen_a_plan_holds_neither_the_line_nor_the_way(dated: Any) -> None:
    """The agent's own code edited and not committed: every scenario is reached, or not known."""
    assert dated.made("compare")["not_seen"] is not None
    dated.edit("agent/app.py", "\nSTYLE = 'brief'")
    assert "not_seen" not in dated.outcomes().values()
    plan = dated.made("compare")
    assert plan["covers"] == dated.scenarios and plan["leaves_out"] == [] and plan["not_seen"] is None
    said = s.answer_text(of_the_tool(dated)["answer"])
    for text in (said, *(text for _, text in printed(dated).values())):
        assert "not seen" not in text and "To leave" not in text and "--reached" not in text and "all: false" not in text, text


def test_with_every_scenario_not_seen_the_full_plan_does_not_offer_one_with_nothing_in_it(recorded: Any) -> None:
    recorded.dated({one: (["lookup_order"], 30, "2026-12-10", "2026-12-15") for one in r.EIGHT})
    recorded.edit("agent/refunds.py", "\nLIMIT = 100")
    when = s.recorded(240, "2026-12-10", "2026-12-15")
    doc = of_the_tool(recorded)
    assert doc["result"] == "planned", doc["not_ready"]
    assert s.sentences(doc["answer"]).count(s.in_plan(8, when, None)) == 1, s.sentences(doc["answer"])
    for where, (plan, text) in printed(recorded).items():
        assert plan["covers"] == recorded.scenarios and plan["ready"] is True, where
        assert text.count(s.in_plan(8, when, None)) == 1 and "To leave" not in text, f"{where}: {text}"


# --- the smaller comparison ---------------------------------------------------------------------------


def test_the_smaller_comparisons_plan_says_once_what_it_left_out_of_how_many_and_when(dated: Any) -> None:
    doc = of_the_tool(dated, all=False)
    assert doc["result"] == "planned", doc["not_ready"]
    assert s.sentences(doc["answer"]).count(s.left_out(5, WHEN)) == 1, s.sentences(doc["answer"])
    assert sorted(set(s.names_in(doc["lists"]["leaves_out"]["items"])) & set(r.EIGHT)) == sorted(r.NOT_SEEN)
    for where, (plan, text) in printed(dated, "--reached").items():
        assert sorted(plan["covers"]) == sorted((*r.REACHED, *r.NOT_KNOWN)), where
        assert text.count(s.left_out(5, WHEN)) == 1, f"{where}: {text}"
        assert "in this plan" not in text and "To leave" not in text, f"{where}: {text}"


def test_the_smaller_comparison_with_nothing_in_it_says_why_and_names_the_full_one(recorded: Any) -> None:
    """Only the smaller one ends so: the comparison with no choice is ready, on the same runs."""
    recorded.dated({one: (["lookup_order"], 30, "2026-12-10", "2026-12-15") for one in r.EIGHT})
    recorded.edit("agent/refunds.py", "\nLIMIT = 100")
    why = ("No scenario was seen to reach this change, in 240 conversations recorded 2026-12-10 to 2026-12-15, "
           "so the smaller comparison has nothing to run.")
    plan = recorded.made("compare", all=False)
    assert plan["covers"] == [] and plan["ready"] is False
    assert (plan["not_ready"]["reason"], plan["not_ready"]["sentence"], plan["not_ready"]["next"]) == ("reaches_none", why, "/plan compare")
    recorded.start(plan["name"]).must_be_error(409, "refused", "not_ready")
    doc = of_the_tool(recorded, all=False)
    assert doc["result"] == "not_ready" and doc["not_ready"]["next"] == "/plan compare"
    assert s.sentences(doc["answer"]) == [s.NOT_READY, why, s.APPROVAL]
    _, text = printed(recorded, "--reached")["chat"]
    assert text.count(why) == 1 and re.search(r"next /plan compare(?! --)", text), text
    full = recorded.made("compare")
    assert full["ready"] is True and full["covers"] == recorded.scenarios, full["not_ready"]


@pytest.mark.parametrize("asked", ["/plan compare --all --reached", "/plan compare --reached --all", "/plan compare --reached --reached",
                                   "/plan baseline --reached", "/plan smoke --reached"])
def test_a_choice_asked_two_ways_or_of_another_plan_makes_none_and_says_the_forms(worlds: Any, asked: str) -> None:
    world = worlds()
    before = [plan["name"] for plan in world.plans()]
    text = world.chat(asked).flat
    assert [plan["name"] for plan in world.plans()] == before
    assert "/plan compare --reached" in text and "/plan compare --all" in text, text


def test_a_smaller_plan_made_again_is_still_the_smaller_one(dated: Any) -> None:
    """A plan is made again for another cap, for a day passed, or once a host is agreed to. None of
    those is a person asking for every scenario."""
    plan = dated.made("compare", all=False)
    again = dated.api.post(f"/plans/{r.q(plan['name'])}/revise", {"cap_usd": "4.00"}).must_be(201).json
    assert again["name"] != plan["name"] and again["cap_usd"] == "4.00"
    assert again["covers"] == plan["covers"] and again["leaves_out"] == plan["leaves_out"] and again["not_seen"] == plan["not_seen"]
    third = dated.api.post(f"/plans/{r.q(again['name'])}/revise", {}).must_be(201).json
    assert third["covers"] == plan["covers"]
    full = dated.api.post(f"/plans/{r.q(third['name'])}/revise", {"all": True}).must_be(201).json
    assert full["covers"] == dated.scenarios and full["leaves_out"] == []


def test_a_full_plan_made_again_is_still_the_full_one(dated: Any) -> None:
    plan = dated.made("compare")
    again = dated.api.post(f"/plans/{r.q(plan['name'])}/revise", {"cap_usd": "4.00"}).must_be(201).json
    assert again["covers"] == dated.scenarios and again["leaves_out"] == [] and again["not_seen"] == plan["not_seen"]


# --- a comparison of another change than the working tree's ----------------------------------------------


@pytest.mark.parametrize("arm", [{"kind": "model", "model": "gpt-5.2-mini"}, {"kind": "ref", "ref": "HEAD"}], ids=lambda arm: arm["kind"])
@pytest.mark.parametrize("asked", [{}, {"all": False}], ids=str)
def test_the_working_trees_edits_say_nothing_of_a_comparison_of_a_model_or_a_commit(dated: Any, arm: dict[str, Any], asked: dict[str, Any]) -> None:
    """What recorded runs show is asked of the working tree's edits. A comparison of another model,
    or of a commit, is of another change: it covers every scenario, and has no such line."""
    plan = dated.made("compare", arm=arm, **asked)
    assert plan["covers"] == dated.scenarios and plan["leaves_out"] == [] and plan["not_seen"] is None
    said = s.answer_text(of_the_tool(dated, arm=arm, **asked)["answer"])
    assert "not seen" not in said and "left out" not in said, said


# --- more scenarios than an answer lists ----------------------------------------------------------------


def test_a_system_of_more_scenarios_than_an_answer_lists_has_every_one_counted(recorded_world: Callable[..., Any]) -> None:
    """An answer lists forty scenarios and says how many more there are. What a comparison covers,
    and the figures of what was not seen, are of all of them."""
    more = tuple(f"kept-{n:02d}" for n in range(45))
    world = recorded_world(more=more)
    world.dated({**r.DATED, **{one: (["lookup_order"], 30, "2026-12-11", "2026-12-13") for one in more}})
    world.edit("agent/refunds.py", "\nLIMIT = 100")
    when = s.recorded(160 + 45 * 30, "2026-12-10", "2026-12-15")
    assert "1,510 conversations" in when
    plan = world.made("compare")
    assert sorted(plan["covers"]) == sorted((*r.EIGHT, *more)) and sorted(plan["not_seen"]["scenarios"]) == sorted((*r.NOT_SEEN, *more))
    plan = world.made("compare", all=False)
    assert sorted(plan["covers"]) == sorted((*r.REACHED, *r.NOT_KNOWN)) and len(plan["leaves_out"]) == 50
    said = s.sentences(of_the_tool(world)["answer"])
    assert said.count(s.in_plan(50, when, s.BY_CALL)) == 1, said
    said = s.sentences(of_the_tool(world, all=False)["answer"])
    assert said.count(s.left_out(50, when)) == 1, said


# --- scenarios a person named ---------------------------------------------------------------------------


def test_a_comparison_of_named_scenarios_says_how_many_it_leaves_out_and_of_which_the_reach_is_not_known(dated: Any) -> None:
    """The person chose them, so nothing offers the smaller comparison. Six are left out: one that
    is reached, one not known, and four of the five not seen."""
    named = ["refund-simple", "sc-slow"]
    plan = dated.made("compare", scenarios=named)
    assert plan["covers"] == [one for one in dated.scenarios if one in named] and len(plan["leaves_out"]) == 6
    line = ("6 scenarios are left out, as asked. Whether the change reaches 1 of them is not known. "
            f"5 scenarios were not seen to reach this change, {WHEN}. Those runs may be of older code.")
    said = s.sentences(of_the_tool(dated, scenarios=named)["answer"])
    assert said.count(line) == 1, said
    # The terminal's plan names the scenarios that run, as the person did.
    text = dated.command("approve", plan["name"]).flat
    assert f"compare of {dated.system} · refund-simple, sc-slow" in text and "--reached" not in text and "clear" not in text, text
    # One left out whose reach is not known: "it", and no word of what was not seen.
    others = [one for one in dated.scenarios if one != "sc-flaky"]
    said = s.sentences(of_the_tool(dated, scenarios=others)["answer"])
    assert said.count("1 scenario is left out, as asked. Whether the change reaches it is not known.") == 1, said
    assert "not seen" not in " ".join(said)


# --- an experiment on one part --------------------------------------------------------------------------

#: What each place calls the part. The tool's sentences hold no name a repo declares: a number
#: stands for it, and the answer's list says which name that is.
PART_IN = {"chat": "refunds-api", "terminal": "refunds-api", "tool": "name 1"}
EXPERIMENT = {"kind": "experiment", "arms": {"b": {"kind": "ref", "ref": "HEAD"}}, "max_mde": "0.60"}


def experiments(world: Any, part: str) -> dict[str, tuple[dict[str, Any], str]]:
    """The same experiment asked for in each place, with the plan the server then holds."""
    out: dict[str, tuple[dict[str, Any], str]] = {}
    before = {plan["name"] for plan in world.plans()}
    chat = world.chat(f"/plan experiment ref:HEAD --detect 60 --part {part}")
    (made,) = [plan for plan in world.plans() if plan["name"] not in before]
    out["chat"] = (made, chat.flat)
    out["terminal"] = (made, world.command("approve", made["name"]).flat)
    (call,) = world.mcp(("plan", {**EXPERIMENT, "from_node": part}))
    out["tool"] = (world.plan(call.doc["plan"]["name"]), s.answer_text(call.doc["answer"]))
    return out


def test_an_experiment_on_one_part_covers_what_reaches_it_or_is_not_known_and_dates_the_rest(dated: Any) -> None:
    for where, (plan, text) in experiments(dated, "refunds-api").items():
        line = s.left_out(5, WHEN, PART_IN[where])
        assert sorted(plan["covers"]) == sorted((*r.REACHED, *r.NOT_KNOWN)), where
        assert sorted(one["scenario"] for one in plan["leaves_out"]) == sorted(r.NOT_SEEN), where
        assert (plan["not_seen"]["conversations"], plan["not_seen"]["first_day"], plan["not_seen"]["last_day"]) == r.OF_NOT_SEEN, where
        assert text.count(line) == 1, f"{where}: {text}"
        assert "whose reach is not known" in text and "all scenarios" not in text, f"{where}: {text}"


def test_an_experiment_on_a_part_no_scenario_was_seen_to_reach_says_so_and_covers_none(recorded: Any) -> None:
    recorded.dated({one: (["lookup_order"], 30, "2026-12-10", "2026-12-15") for one in r.EIGHT})
    why = ("No scenario was seen to reach {}, in 240 conversations recorded 2026-12-10 to 2026-12-15, "
           "so there is nothing to simulate.").format
    for where, (plan, text) in experiments(recorded, "refunds-api").items():
        assert plan["covers"] == [] and plan["ready"] is False, where
        assert (plan["not_ready"]["reason"], plan["not_ready"]["sentence"]) == ("no_scenario_reaches", why("refunds-api")), where
        assert text.count(why(PART_IN[where])) == 1, f"{where}: {text}"


def test_an_experiment_with_no_part_covers_every_scenario_and_has_no_such_line(dated: Any) -> None:
    plan = dated.made("experiment", **{key: value for key, value in EXPERIMENT.items() if key != "kind"})
    assert plan["covers"] == dated.scenarios and plan["leaves_out"] == [] and plan["not_seen"] is None
    (call,) = dated.mcp(("plan", EXPERIMENT))
    assert "not seen" not in s.answer_text(call.doc["answer"])


# --- what the edit reaches, asked on its own ------------------------------------------------------------


def test_asked_what_an_edit_reaches_the_chat_and_the_tool_date_what_was_not_seen(dated: Any) -> None:
    line = (f"5 scenarios were not seen to reach this change, {WHEN}. That is what those runs showed, and they may be of older code.")
    (call,) = dated.mcp(("downstream", {"ask": "working_tree"}))
    for where, text in (("chat", dated.chat("/downstream").flat), ("tool", " ".join(s.sentences(call.doc["answer"])))):
        assert text.count(line) == 1, f"{where}: {text}"
