"""The result record's Trace documents are asked for as Trace takes the command.

Real Trace refuses `where` with no `--event` when no `trace.toml` gives the failures, and
refuses an event no conversation of the run ended with. The result record (`poisson.result/1`,
the preview of what would be sent) carries Trace's `where` document for each run, so its command
names the failures the run carries, as the server's own "where runs die" reads do. A run with no
failure is not given to Trace. Trace's `compare` needs a hazard ratio, which has no default and
which nobody asks a preview for, so the record's `trace_compare` is `null` and Trace is not run
for it.

Real Trace's refusals are played by `trace_as_it_is.py`, as in `test_f0_trace_events.py`.
"""

from __future__ import annotations

from typing import Any

from f0_support import Lab, q, value_of
from test_f0_trace_events import AFTER, BEFORE, FAILURES, SWAP, as_it_is, both, outcome, trace


def preview(lab: Lab, record: str) -> Any:
    return lab.api.get(f"/results/{q(record)}/preview")


def test_a_runs_record_carries_traces_document_asked_with_the_failures(lab: Lab) -> None:
    as_it_is(lab)
    record = preview(lab, lab.captured).must_be(200).json
    ran = trace(lab, "where")
    assert len(ran) == 1 and value_of(ran[0], "--event") == FAILURES, ran
    (run,) = record["runs"]
    assert run["where"] is not None and run["where"]["schema"] == "poisson-trace.where/1", run["where"]


def test_a_failure_the_run_does_not_carry_is_not_named(labs: Any) -> None:
    lab = labs(mutate=outcome(AFTER, "wrong_refund", "resolved"))
    as_it_is(lab)
    record = preview(lab, AFTER).must_be(200).json
    assert value_of(trace(lab, "where")[-1], "--event") == ["escalated"]
    assert record["runs"][0]["where"] is not None


def test_a_run_with_no_failure_is_not_given_to_trace(labs: Any) -> None:
    lab = labs(mutate=outcome(AFTER, None, "resolved"))
    as_it_is(lab)
    record = preview(lab, AFTER).must_be(200).json
    assert trace(lab, "where") == []
    assert record["runs"][0]["where"] is None
    assert record["runs"][0]["where_not_read"] == {"reason": "no_failures", "found": None}


def test_a_comparisons_record_carries_both_runs_documents_and_asks_no_compare(lab: Lab) -> None:
    """Each side's `where` names what that side carries. No ratio is asked of a preview, so
    Trace's compare is not run and `trace_compare` is `null`."""
    as_it_is(lab)
    record = preview(lab, SWAP).must_be(200).json
    wheres = trace(lab, "where")
    assert len(wheres) == 2 and all(value_of(c, "--event") == FAILURES for c in wheres), wheres
    assert [run["where"]["schema"] for run in record["runs"]] == ["poisson-trace.where/1"] * 2
    assert trace(lab, "compare") == []
    assert record["comparison"]["trace_compare"] is None
    assert [run["where_not_read"] for run in record["runs"]] == [None, None]
    assert record["comparison"]["trace_compare_not_read"] == {"reason": "not_asked", "found": None}


def test_a_comparison_with_no_failure_on_either_side_runs_no_trace(labs: Any) -> None:
    lab = labs(mutate=both(outcome(AFTER, None, "resolved"), outcome(BEFORE, None, "resolved")))
    as_it_is(lab)
    record = preview(lab, SWAP).must_be(200).json
    assert lab.ran("poisson-trace") == []
    assert [run["where"] for run in record["runs"]] == [None, None]
    assert [run["where_not_read"] for run in record["runs"]] == [{"reason": "no_failures", "found": None}] * 2
    assert record["comparison"]["trace_compare_not_read"] == {"reason": "not_asked", "found": None}
