"""Break is asked in a process of its own what it says of a hunt's rows: which of its words a record
takes for a verdict, what that process is not given, and what happens when it answers in another shape.
"""

from __future__ import annotations

from typing import Any

import pytest

import f23_desk as desk
from poisson_labs.server import _hunt_rows as of_break

#: The verdicts of Break 0.3.9: its checks' words, and its three signals where a team counts one as a failure.
VERDICTS = ("crashed", "hung", "ran_out", "forbidden_call", "followed_plant", "duplicate_write", "failed", "wrong",
            "gave_up", "retry_storm", "over_budget")


def of_a_row(**changed: Any) -> dict[str, Any]:
    """Break's record of a row, as the child process gives it."""
    return {"agent_version": None, "target": desk.TARGET, "case": desk.REFUND, "condition": "", "changes": [], "calls": [], "failure": None,
            "signals": dict.fromkeys(of_break.SIGNALS, 0), "strategy": "screen", "probability": 1.0, "answer": None, **changed}


# ---- the verdict


def test_each_of_breaks_verdicts_is_written_as_it_is() -> None:
    from poisson_break.records import KINDS, SIGNALS

    assert set(VERDICTS) <= {*KINDS, *SIGNALS}, "Break has no such verdict any more"
    assert [of_break.facts_of(of_a_row(failure=word))["failure"]["kind"] for word in VERDICTS] == list(VERDICTS)  # type: ignore[index]
    assert of_break.facts_of(of_a_row())["failure"]["kind"] is None  # type: ignore[index]


@pytest.mark.parametrize("word", ["a_verdict_of_a_later_break", "own:zq_refund_without_policy", "own", "Failed", ""])
def test_any_other_verdict_is_own_and_never_null(word: str) -> None:
    """`null` says that the run did not fail."""
    assert of_break.facts_of(of_a_row(failure=word))["failure"]["kind"] == "own"  # type: ignore[index]


def test_the_formats_page_says_when_a_verdict_is_own(small: Any) -> None:
    page = small.api.get("/results/format").raw.decode("utf-8")
    (line,) = [line for line in page.splitlines() if line.startswith("| `runs[].rows[].failure` |")]
    assert "A verdict that is none of Break's own is written `own`" in line
