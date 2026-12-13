"""How the journeys read a funnel's "ended here": the step its conversations ended at is the row
with the most, never the first row that says it. Every row of a funnel says "N ended here", zeros
included, so a reading that takes the first such row names step 1 whatever the funnel counts.

Nothing here runs a journey: the rows are written as a page draws them (`trace.js`'s
`funnelRow`, read as each row's text).
"""

from __future__ import annotations

import jn_checks as c


def row(step: int, name: str, reached: int | None, ended: int | None) -> dict[str, str]:
    cells = [str(step), name, "not given" if reached is None else f"{reached} reached",
             "not given" if ended is None else f"{ended} ended here", "the baseline: 517", "How they ended"]
    return {"step": str(step), "text": "\t".join(cells)}


#: A scenario's funnel as Trace counts it, with figures of the test's own (none is a run's): most end at
#: the refunds agent, a few at triage. A row is named by its most common step and how many others share it.
FUNNEL = {"steps": [row(1, "Relevance Guardrail", 517, 0), row(2, "Triage Agent", 517, 23), row(3, "handoff to Refunds and Compensation Agent", 494, 0),
                    row(4, "Refunds and Compensation Agent and 2 others", 494, 0), row(5, "issue_compensation", 494, 0),
                    row(6, "Refunds and Compensation Agent and 4 others", 494, 494)]}


def test_the_step_ended_at_is_the_row_with_the_most_ended_here() -> None:
    assert [ended for _, _, ended in c.funnel_rows(FUNNEL)] == [0, 23, 0, 0, 0, 494]
    assert c.ended_step(FUNNEL) == "Refunds and Compensation Agent"


def test_a_rows_step_is_its_most_common_name_without_the_others() -> None:
    """A row that groups several steps is drawn "<most common> and N others"; the conversation's
    own page names only the step itself."""
    assert [name for _, name, _ in c.funnel_rows(FUNNEL)][3:] == ["Refunds and Compensation Agent", "issue_compensation",
                                                                  "Refunds and Compensation Agent"]
    one = {"steps": [row(1, "Triage Agent and 1 other", 517, 517)]}
    assert c.ended_step(one) == "Triage Agent"


def test_a_funnel_that_counts_no_ending_names_no_step() -> None:
    """A funnel that drew 0 ended here on every row: the first row still says "ended here"."""
    zeros = {"steps": [row(n, name, 517, 0) for n, name in ((1, "Relevance Guardrail"), (2, "Triage Agent"), (3, "Refunds and Compensation Agent"))]}
    assert all("ended here" in step["text"] for step in zeros["steps"])
    assert c.ended_step(zeros) is None


def test_a_funnel_whose_counts_sit_on_the_wrong_row_names_that_row() -> None:
    """Each count drawn one row early: the most ended now sits on another step, which is named."""
    shifted = {"steps": [row(1, "Relevance Guardrail", 517, 23), row(2, "Triage Agent", 517, 0), row(3, "issue_compensation", 494, 494),
                         row(4, "Refunds and Compensation Agent", 494, 0)]}
    assert c.ended_step(shifted) == "issue_compensation"


def test_a_row_whose_count_is_not_given_is_passed_over() -> None:
    funnel = {"steps": [row(1, "Triage Agent", None, None), row(2, "Refunds and Compensation Agent", 517, 23)]}
    assert c.funnel_rows(funnel) == [("2", "Refunds and Compensation Agent", 23)]
    assert c.ended_step(funnel) == "Refunds and Compensation Agent"
