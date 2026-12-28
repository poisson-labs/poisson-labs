"""Lane U: the status line and the summary when an unchanged scenario has no detection limit.

From poisson-prove 0.7.2 a `diff/1` panel's `max_mde_unchanged` is also null when a scenario that
showed no significant change has no detection limit in either direction; `n_unchanged_without_limit`
counts them and `max_mde_unchanged_cell` names the first. The summary says so, and the status
where nothing moved, never that every scenario moved. With a count of 0, or no count (0.7.1 and
older), every scenario moved, and neither says a limit.
"""

from __future__ import annotations

from typing import Any

import pytest

import f10_text as t
import test_f10_status as status

pytestmark = pytest.mark.unit

EVERY_MOVED = "; every scenario moved, so no limit"
NO_LIMIT = "Every scenario moved significantly, so there is no scenario left to state a limit from."


def words() -> Any:
    import poisson_labs.words as module

    return module


def without_limit(word: str = "worse", *, k: Any = 1, first: int | None = 1, **how: Any) -> dict[str, Any]:
    """O33's document whose Prove panel is 0.7.2's with `k` unchanged scenarios with no limit, the
    first being the panel's cell at `first`. `k="absent"` leaves the key out, as 0.7.1 does."""
    doc = status.comparison(word, **how)
    panel = next(iter(doc["prove"]["by_event"].values()))
    panel["max_mde_unchanged"] = None
    panel["max_mde_unchanged_cell"] = None if first is None else panel["cells"][first]["config_hash"]
    if k != "absent":
        panel["n_unchanged_without_limit"] = k
    return doc


def scenario_at(doc: dict[str, Any], at: int) -> str:
    return next(iter(doc["prove"]["by_event"].values()))["cells"][at]["config"]["scenario"]


# --- the status line -------------------------------------------------------------------------------


@pytest.mark.parametrize("word", t.VERDICT_WORDS)
def test_the_status_says_unchanged_scenarios_have_no_limit(word: str) -> None:
    doc = without_limit(word, k=2, scenarios=("order-status", "refund-simple", "sc-slow", "lost-bag"), first=2)
    line = words().status_line(doc)
    assert isinstance(line, str)
    # The line of a word that says something moved has no limit in it, and none to be without.
    assert ("; no limit: 2 unchanged scenarios have none" in line) is (word in t.SAYS_ITS_LIMIT), line
    assert "every scenario moved" not in line
    assert len(line) <= 140


def test_the_status_says_one_unchanged_scenario_has_no_limit() -> None:
    line = words().status_line(without_limit("no significant change", k=1))
    assert line.endswith("; no limit: 1 unchanged scenario has none"), line


def test_the_status_keeps_not_run_after_the_limit() -> None:
    line = words().status_line(without_limit("no significant change", k=1, not_run=3))
    assert line.endswith("; no limit: 1 unchanged scenario has none; 3 not run"), line


def test_too_small_to_tell_says_unchanged_scenarios_have_no_limit() -> None:
    line = words().status_line(without_limit("too small to tell", k=3))
    assert line == f"too small to tell: 3 scenarios; no limit: 3 unchanged scenarios have none", line


@pytest.mark.parametrize("k", (0, None, "absent"))
@pytest.mark.parametrize("word", ("worse", "no significant change", "mixed"))
def test_the_status_says_no_limit_at_all_with_a_count_of_0_or_no_count(word: str, k: Any) -> None:
    doc = without_limit(word, k=k)
    line = words().status_line(doc)
    assert line == t.status_line(doc), line
    assert EVERY_MOVED not in line and "limit" not in line and "pts" not in line


# --- the summary -----------------------------------------------------------------------------------


def summary_of(comparison: dict[str, Any]) -> str:
    return words().summary({"system": "cs-agents", "kind": "check", "posted": True, "ending": {"state": "success"},
                            "comparison": comparison})


def test_the_summary_says_an_unchanged_scenario_has_no_limit_in_both_places() -> None:
    doc = without_limit("worse", k=1, first=1)
    name = scenario_at(doc, 1)
    said = summary_of(doc)
    line = f"`{name}` showed no significant change but has no detection limit, so there is no limit to state for this run."
    first, rest = said.split(t.PARTS[0], 1)
    assert line in first, said
    assert line in rest.split(t.PARTS[3], 1)[1], said
    assert NO_LIMIT not in said


@pytest.mark.parametrize("k", (0, "absent"))
def test_the_summary_says_no_limit_at_all_with_a_count_of_0_or_no_count(k: Any) -> None:
    said = summary_of(without_limit("worse", k=k))
    assert NO_LIMIT not in said and "catches a change of" not in said, said
    assert "no detection limit" not in said
