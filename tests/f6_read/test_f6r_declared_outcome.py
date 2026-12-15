"""The read tools count as resolved the outcome the setup declares as its success.

On a change that outcome is in Prove's own document; on a run alone, which has none, it is
`[outcomes] success` in the setup the server reads. A system that names it `completed` gets the
same answers as one that names it `resolved`.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import f5_documents as d
import f6r_support as s
from f6r_backend import World, worse_world
from f6r_support import Lab

SCENARIO, ARM = "refund_request", "cs-agents-arm-3"
NAMES = ("resolved", "completed", "order_placed")


def named(success: str) -> World:
    """The worse world, with its success outcome under another name everywhere the lab reads it."""
    world = worse_world()
    world.success = success
    for rows in world.rows.values():
        for row in rows:
            row["outcome"] = success if row["outcome"] == "resolved" else row["outcome"]
    failure = d.panel("app_error", [d.cell(name, before=(0, 12), after=(0, 12), mde=0.0512) for name in d.SCENARIOS], kind="failure")
    for comparison in world.comparisons[d.SYSTEM]:
        held = comparison["prove"]["by_event"]["resolved"]
        comparison["prove"].update(events=["app_error", success], by_event={"app_error": failure, success: {**held, "event": success}})
    return world


@pytest.fixture(params=NAMES)
def lab(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Any]:
    held = Lab(tmp_path, named(request.param))
    held.success = request.param  # type: ignore[attr-defined]
    yield held
    held.close()


def test_the_verdict_lists_the_seeds_that_stopped_resolving(lab: Any) -> None:
    doc = lab.one("verdict", {}).doc
    assert doc["answer"]["headline"].startswith("1 of 4 scenarios got worse"), doc["answer"]
    item = next(one for one in doc["lists"]["scenarios"]["items"] if one["scenario"] == SCENARIO)
    assert (item["before"], item["after"]) == ({"events": 11, "n": 12}, {"events": 4, "n": 12})
    assert len(item["did_not_resolve_on_same_seeds"]) == 7, item


@pytest.mark.parametrize("given", [{}, {"run": ARM}])
def test_the_evidence_counts_the_declared_success(lab: Any, given: dict[str, str]) -> None:
    doc = lab.one("evidence", {"scenario": SCENARIO, **given}).doc
    assert doc["answer"]["headline"].startswith("8 of 12 conversations in scenario 1 did not resolve"), doc["answer"]
    assert [one["seed"] for one in doc["lists"]["conversations"]["items"]] == list(range(105, 113))
    resolved = lab.one("evidence", {"scenario": SCENARIO, "outcome": "resolved", **given}).doc
    assert [one["seed"] for one in resolved["lists"]["conversations"]["items"]] == [101, 102, 103, 104]


@pytest.mark.parametrize("given", [{}, {"run": ARM, "scenario": SCENARIO}])
def test_the_conversation_worth_opening_is_one_that_did_not_resolve(tmp_path: Path, given: dict[str, str]) -> None:
    """A conversation with the declared success that ended at the same step, under an earlier seed,
    is not the one worth opening."""
    world = named("completed")
    world.add_rows(ARM, [d.row(ARM, SCENARIO, 40, 100, "completed", ended_at="issue_refund")], {"issue_refund": 2})
    held = Lab(tmp_path, world)
    try:
        doc = held.one("where_runs_die", given).doc
        assert doc["lists"]["worth_opening"]["seed"] == 105, doc["lists"]["worth_opening"]
        if not given:
            assert "In the baseline the same seed resolved." in s.sentences(doc["answer"])
    finally:
        held.close()


def test_the_setup_is_read_only_for_a_run_alone(lab: Any) -> None:
    """On a change Prove's document names the outcome, so nothing more is asked."""
    for tool in ("verdict", "where_runs_die", "evidence"):
        lab.forget()
        lab.one(tool, {} if tool != "evidence" else {"scenario": SCENARIO})
        assert "O9" not in lab.backend.asked
