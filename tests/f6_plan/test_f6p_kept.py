"""Plans and a comparison kept with no figures of what was not seen, opened.

The files (`f6p_kept.py`) were written by the released 0.1.4. They name the scenarios a plan leaves
out, and hold no count of conversations and no day for them. Each place still shows such a plan:
"in recorded runs", and no figure and no day, since none can be given. The dashboard's pages for the same files are in
`tests/f0_dashboard/test_d_not_seen_dates.py`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import f6p_kept as k
import f6p_support as s
import f6p_world as w

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
LINE = ("5 scenarios are left out. They were not seen to reach this change in recorded runs. Those runs may be of older code.")


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Any]:
    made = w.World(tmp_path / "world", mutate=k.clock)
    try:
        k.lay(made)
        yield made
    finally:
        made.close()


def said_of(plan: dict[str, Any]) -> list[str]:
    """The `plan` tool's sentences for a plan as it was kept."""
    from poisson_labs import mcp_plan

    return mcp_plan.plan_sentences(plan)


def test_the_kept_files_hold_no_figures_of_what_was_not_seen(world: Any) -> None:
    """What the tests below rest on: no file holds the key, one plan's five left out were all not
    seen, and the experiment's six are those five and one whose reach is not known."""
    for name in (k.WAITING, k.RAN, k.NAMED, k.EVERY, k.ON_A_PART):
        assert "not_seen" not in k.plan(name), name
    assert [one["outcome"] for one in k.plan(k.WAITING)["leaves_out"]] == ["not_seen"] * 5
    assert sorted(one["outcome"] for one in k.plan(k.ON_A_PART)["leaves_out"]) == ["not_seen"] * 5 + ["unknown"]


@pytest.mark.server
def test_a_kept_plan_is_served_with_nothing_known_of_when(world: Any) -> None:
    """`not_seen` is `null`, or missing, which reads as `null`. What the plan covers and leaves
    out is as it was kept."""
    for name in (k.WAITING, k.NAMED, k.EVERY, k.ON_A_PART):
        kept, now = k.plan(name), world.plan(name)
        assert now.get("not_seen") is None, name
        assert (now["covers"], now["leaves_out"], now["episodes"]) == (kept["covers"], kept["leaves_out"], kept["episodes"]), name


@pytest.mark.server
def test_a_kept_smaller_plan_says_in_recorded_runs_and_gives_no_day(world: Any) -> None:
    text = world.command("approve", k.WAITING).flat
    assert text.count(LINE) == 1, text
    (line,) = re.findall(r"leaves out .*?older code\.", text)
    assert DAY.findall(line) == [] and "conversations recorded" not in text and "None" not in text, text
    told = said_of(k.plan(k.WAITING))
    assert told.count(LINE) == 1 and not any("None" in one or "conversations recorded" in one for one in told), told
    assert said_of({**k.plan(k.WAITING), "not_seen": None}) == told


@pytest.mark.server
@pytest.mark.parametrize("name", [k.NAMED, k.EVERY])
def test_a_kept_plan_of_named_scenarios_or_of_every_one_says_nothing_was_not_seen(world: Any, name: str) -> None:
    text = world.command("approve", name).flat
    assert name in text and "not seen" not in text and "--reached" not in text and "None" not in text, text
    told = " ".join(said_of(k.plan(name)))
    assert "not seen" not in told and "None" not in told, told


@pytest.mark.server
def test_a_kept_experiment_that_left_out_a_scenario_of_unknown_reach_is_not_said_to_have_covered_it(world: Any) -> None:
    """One of the six it leaves out is of unknown reach. Nothing says that one was not seen, or
    that such scenarios are covered."""
    text = world.command("approve", k.ON_A_PART).flat
    told = " ".join(said_of(k.plan(k.ON_A_PART)))
    for said in (text, told):
        assert "not seen" not in said and "whose reach is not known" not in said and "None" not in said, said
    assert "all scenarios" not in text and "refunds-api" in text, text


def test_a_kept_experiments_answer_counts_those_that_reach_the_part_alone() -> None:
    """The words layer's answer for the same plan, as it is where its model has a price and the
    plan is ready. Its two scenarios reach the part, and the one of unknown reach was left out, so
    the row does not say such scenarios are among them."""
    from poisson_labs import words

    ready = {**k.plan(k.ON_A_PART), "ready": True, "not_ready": None}
    held = {row.label: " ".join(row.values) for row in words.plan(ready).rows}
    assert held["scenarios"] == "2 that reach refunds-api", held
    assert "not known" not in " ".join(held.values()) and "not seen" not in " ".join(held.values()), held


@pytest.mark.server
def test_a_kept_comparison_still_opens(world: Any) -> None:
    document = world.api.get(f"/comparisons/{k.RAN}").must_be(200).json
    assert document["tested"]["not_run"] == [one["scenario"] for one in k.plan(k.RAN)["leaves_out"]]
    (call,) = world.mcp(("verdict", {}))
    assert call.doc["result"] != "refused", call.doc
    assert "None" not in " ".join(s.sentences(call.doc["answer"]))
