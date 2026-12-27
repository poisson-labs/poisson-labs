"""An answer that says scenarios were not seen says in how many conversations, and of which days.

The figures are those of the scenarios the walk says were not seen, and of no other: how many
there are, how many conversations their recorded runs are, and the UTC days of the first of those
runs and the last. A run that did not show a scenario reaching the change says what that run did,
and it may be of older code, so no sentence says the change cannot reach it.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
from f7_world import World, git, lines, write

#: Minutes from the first run's time, 2026-11-21 at 08:00 UTC, to the same time a day later.
DAY = 24 * 60


def line_of(result: Any) -> str:
    """The answer's one line on what was not seen."""
    held = [line for line in result.words.lines if line.about == "not_seen"]
    assert len(held) == 1, s.abouts(result)
    assert held[0].next is None
    return str(held[0].sentence)


def outcomes(result: Any) -> dict[str, str]:
    return {row["scenario"]: row["outcome"] for row in s.doc_of(result)["walk"]["scenarios"]}


def test_the_count_and_the_days_are_those_of_the_scenarios_not_seen_and_of_no_other(root: Path) -> None:
    """The scenario that is reached has more runs than the other two together, from a day before
    theirs to a day after: not one of its figures is in the line."""
    world, _ = cases.registered(root)
    s.write_runs(
        world,
        s.run_facts("refund_request", 45, ["quote_refund"])
        + s.run_facts("refund_request", 45, ["quote_refund"], start=2 * DAY)
        + s.run_facts("order_lookup", 31, ["get_order"], start=DAY)
        + s.run_facts("small_talk", 33, ["faq_lookup"], start=DAY + 60),
    )
    result = s.answered(s.ask(world, s.node("billing")))
    assert outcomes(result) == {"refund_request": "reached", "order_lookup": "not_seen", "small_talk": "not_seen"}
    assert line_of(result) == (
        "2 scenarios were not seen to reach this change, in 64 conversations recorded 2026-11-22. "
        "That is what those runs showed, and they may be of older code."
    )


def test_the_first_day_and_the_last_are_both_said_whichever_scenario_each_is_of(root: Path) -> None:
    """One scenario holds the first run of all and the other the last."""
    world, _ = cases.registered(root)
    s.write_runs(
        world,
        s.run_facts("refund_request", 30, ["quote_refund"], start=DAY)
        + s.run_facts("order_lookup", 30, ["get_order"])
        + s.run_facts("small_talk", 1, ["faq_lookup"], start=DAY)
        + s.run_facts("small_talk", 30, ["faq_lookup"], start=2 * DAY),
    )
    result = s.answered(s.ask(world, s.node("billing")))
    assert line_of(result) == (
        "2 scenarios were not seen to reach this change, in 61 conversations recorded 2026-11-21 to 2026-11-23. "
        "That is what those runs showed, and they may be of older code."
    )


def test_a_count_of_one_scenario_is_said_in_the_singular(root: Path) -> None:
    world, _ = cases.registered(root)
    s.write_runs(
        world,
        s.run_facts("refund_request", 30, ["quote_refund"])
        + s.run_facts("order_lookup", 30, ["get_order"])
        + s.run_facts("order_lookup", 5, ["get_order"], start=DAY),
    )
    result = s.answered(s.ask(world, s.node("billing")))
    assert outcomes(result) == {"refund_request": "reached", "order_lookup": "not_seen", "small_talk": "unknown"}
    assert line_of(result) == (
        "1 scenario was not seen to reach this change, in 35 conversations recorded 2026-11-21 to 2026-11-22. "
        "That is what those runs showed, and they may be of older code."
    )


@pytest.mark.parametrize("zone", ["UTC", "Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_a_day_is_the_day_in_utc_wherever_the_machine_is(zone: str, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The last run ends at 23:59 UTC of one day, which is the next day or still the morning of it
    where the machine's clock says so."""
    world, _ = cases.registered(root)
    s.write_runs(
        world,
        s.run_facts("order_lookup", 30, ["get_order"], start=16 * 60 - 30) + s.run_facts("refund_request", 30, ["quote_refund"]),
    )
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        said = line_of(s.answered(s.ask(world, s.node("billing"))))
    finally:
        monkeypatch.undo()
        time.tzset()
    assert "in 30 conversations recorded 2026-11-21. " in said


def test_past_40_scenarios_the_line_still_counts_every_one_not_seen(root: Path) -> None:
    """The list of names is cut at 40. The first run of all and the last are of scenarios past it."""
    many = [f"scenario_{n:02d}" for n in range(46)]
    world, _ = cases.registered(root, scenarios=many)
    facts = [fact for one in many[:44] for fact in s.run_facts(one, 30, ["get_order"], start=DAY)]
    s.write_runs(
        world,
        facts
        + s.run_facts("scenario_44", 30, ["get_order"])
        + s.run_facts("scenario_45", 30, ["get_order"], start=2 * DAY),
    )
    result = s.answered(s.ask(world, s.node("billing")))
    assert set(outcomes(result).values()) == {"not_seen"}
    assert result.lists.scenarios.left_out == 6
    assert line_of(result) == (
        "46 scenarios were not seen to reach this change, in 1380 conversations recorded 2026-11-21 to 2026-11-23. "
        "That is what those runs showed, and they may be of older code."
    )


def edited_service(world: World, others: dict[str, Path]) -> str:
    file = others["billing-service"] / "app" / "core.py"
    write(file, lines(4, "edited"))
    return str(file)


@pytest.mark.parametrize("asked", ["node", "files", "working_tree"])
def test_the_line_is_the_same_whichever_way_the_change_is_asked_about(asked: str, root: Path) -> None:
    world, others = cases.registered(root)
    s.write_runs(world, s.run_facts("refund_request", 30, ["quote_refund"]) + s.run_facts("order_lookup", 30, ["get_order"]))
    file = edited_service(world, others)
    question = {"node": lambda: s.node("billing"), "files": lambda: s.files(file), "working_tree": s.working_tree}[asked]()
    result = s.answered(s.ask(world, question))
    assert outcomes(result)["order_lookup"] == "not_seen"
    assert line_of(result) == (
        "1 scenario was not seen to reach this change, in 30 conversations recorded 2026-11-21. "
        "That is what those runs showed, and they may be of older code."
    )


def test_the_line_is_there_when_a_scenario_was_not_seen_and_only_then(root: Path) -> None:
    world, _ = cases.registered(root)
    few = s.run_facts("refund_request", 30, ["quote_refund"]) + s.run_facts("small_talk", 5, ["faq_lookup"])
    s.write_runs(world, few)
    result = s.answered(s.ask(world, s.node("billing")))
    assert "not_seen" not in outcomes(result).values()
    assert "not_seen" not in s.abouts(result)
    assert not any("not seen to reach" in said or "recorded 2026-11-21." in said for said in s.sentences(result))
    s.write_runs(world, few + s.run_facts("order_lookup", 30, ["get_order"]))
    assert "in 30 conversations recorded 2026-11-21. " in line_of(s.answered(s.ask(world, s.node("billing"))))


def test_a_scenario_not_seen_keeps_the_word_the_change_library_gave_it(root: Path) -> None:
    """The lab writes the days and changes no outcome: its document is the change library's own
    for the same question, and its list holds the same word for every scenario."""
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    result = s.answered(s.ask(world, s.node("billing")))
    assert result.envelope == s.dwn().to_json(s.SPY.real_downstream(**s.SPY.calls[-1]))
    listed = {row["scenario"]: row["outcome"] for row in s.lists_of(result)["scenarios"]["items"]}
    assert listed == outcomes(result) == {"refund_request": "reached", "order_lookup": "not_seen", "small_talk": "unknown"}
    assert result.words.headline.endswith("1 reached, 1 not seen in recorded runs, 1 not known.")
    assert line_of(result).startswith("1 scenario was not seen to reach this change, in 30 conversations recorded 2026-11-21. ")


def test_an_uncommitted_edit_to_the_agent_leaves_nothing_not_seen_and_nothing_dated(root: Path) -> None:
    """With the agent's own code edited and not committed, its recorded runs are of other code for
    certain: a scenario they did not show reaching the change is not known, and is not called "not
    seen" with a date beside it. The same edit undone gives the dated line again."""
    world, _ = cases.registered(root)
    cases.usual_runs(world)
    clean = line_of(s.answered(s.ask(world, s.node("billing"))))
    assert "in 30 conversations recorded 2026-11-21. " in clean
    write(world.home / "agent" / "tools.py", lines(13, "tool"))
    edited = s.answered(s.ask(world, s.node("billing")))
    assert outcomes(edited) == {"refund_request": "reached", "order_lookup": "unknown", "small_talk": "unknown"}
    assert "not_seen" not in s.abouts(edited) and "core_time_now" in s.abouts(edited)
    git(world.home, "checkout", "--", "agent/tools.py")
    assert line_of(s.answered(s.ask(world, s.node("billing")))) == clean


def test_the_line_never_says_the_change_cannot_reach_a_scenario() -> None:
    from poisson_labs.downstream import _sentences

    said, then = _sentences.LINES["not_seen"]
    assert then is None
    for gone in ("not reach", "cannot", "clear", "could not", "proof", "none reached", "affected"):
        assert gone not in said, gone
    for held in ("not seen to reach", "what those runs showed", "may be of older code"):
        assert held in said, held
