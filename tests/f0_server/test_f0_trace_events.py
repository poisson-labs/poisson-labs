"""The server names the failures when it asks Trace where runs die.

Real Trace (0.1.0 onward) refuses `where` and `compare` with no `--event` when no `trace.toml`
gives the failures (exit 2), and refuses an `--event` that no conversation of the run ended with
(exit 1). The server keeps no `trace.toml`, so every such command it builds names the outcomes
the system's setup lists as failures, `[outcomes] failure`, one `--event` each, in the file's
order, then `app_error`, which is a failure of every setup, and only those the run it reads
carries. A run none of whose conversations failed has
nothing to place: Trace is not run, and the answer says so with the server's own step counts.

Real Trace's two refusals are played by `trace_as_it_is.py`, beside this file, in front of the
frozen stand-in.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from f0_support import Lab, edit_rows, q, value_of

HERE = Path(__file__).resolve().parent
SWAP = "cs-agents-compare-12"
BEFORE, AFTER = "cs-agents-base-1", "cs-agents-arm-12"
#: The contract fixture's `[outcomes] failure`, in its file's order.
FAILURES = ["wrong_refund", "escalated"]


def as_it_is(lab: Lab) -> None:
    """Put real Trace's refusals in front of the frozen stand-in, for this lab."""
    command = lab.tools.bin / "poisson-trace"
    command.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "trace_as_it_is.py"}" "$@"\n', encoding="utf-8")
    command.chmod(0o755)


def outcome(run: str, old: str | None, new: str) -> Any:
    """A fixture whose run's conversations that ended `old` (every one, with `None`) ended `new`."""
    def change(rows: list[dict]) -> None:
        for row in rows:
            if old is None or row["outcome"] == old:
                row["outcome"] = new

    return edit_rows(run, change)


def both(*mutations: Any) -> Any:
    def mutate(folder: Path) -> None:
        for one in mutations:
            one(folder)

    return mutate


def trace(lab: Lab, verb: str) -> list[list[str]]:
    return [c for c in lab.ran("poisson-trace") if verb in c]


def test_where_names_each_failure_of_the_setup_as_an_event(lab: Lab) -> None:
    """O36 runs `poisson-trace where` with one `--event` for each outcome the setup lists as a
    failure, in the file's order, real Trace answers, and `ran` shows the events."""
    as_it_is(lab)
    assert {row["outcome"] for row in lab.rows(lab.captured)} >= set(FAILURES)
    reply = lab.api.get(f"/runs/{q(lab.captured)}/where").must_be(200).json
    ran = trace(lab, "where")
    assert len(ran) == 1 and value_of(ran[0], "--event") == FAILURES, ran
    assert reply["captured"] is True and reply["where"]["schema"] == "poisson-trace.where/1"
    assert reply["ran"].startswith("poisson-trace where ") and "--event wrong_refund --event escalated" in reply["ran"]


def test_compare_and_both_sides_name_the_failures(lab: Lab) -> None:
    """O37 names them on each side's `where` and on `compare`."""
    as_it_is(lab)
    reply = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "0.8"}).must_be(200).json
    wheres, compares = trace(lab, "where"), trace(lab, "compare")
    assert len(wheres) == 2 and len(compares) == 1
    assert all(value_of(c, "--event") == FAILURES for c in wheres + compares), wheres + compares
    assert reply["before"]["where"] is not None and reply["after"]["where"] is not None
    assert reply["compare"]["schema"] == "poisson-trace.compare/1"
    assert reply["ran"].startswith("poisson-trace compare ") and "--event wrong_refund --event escalated" in reply["ran"]


def test_a_failure_no_conversation_of_the_run_ended_with_is_not_named(labs: Any) -> None:
    """Trace refuses an event the run does not carry, so a failure the setup lists and no
    conversation of the run ended with is left off that run's command."""
    lab = labs(mutate=outcome(AFTER, "wrong_refund", "resolved"))
    as_it_is(lab)
    assert "wrong_refund" not in {row["outcome"] for row in lab.rows(AFTER)}
    reply = lab.api.get(f"/runs/{q(AFTER)}/where").must_be(200).json
    assert value_of(trace(lab, "where")[-1], "--event") == ["escalated"]
    assert reply["where"] is not None and "wrong_refund" not in reply["ran"]
    # A comparison names what either run carries, as Trace's compare takes it.
    both_sides = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "0.8"}).must_be(200).json
    assert value_of(trace(lab, "compare")[-1], "--event") == FAILURES
    by_run = {c[c.index("where") + 1]: value_of(c, "--event") for c in trace(lab, "where")[1:]}
    assert sorted(by_run.values(), key=len) == [["escalated"], FAILURES], by_run
    assert both_sides["compare"] is not None


def test_a_conversation_that_ended_app_error_is_a_failure_trace_is_told_of(labs: Any) -> None:
    """`app_error` is a failure of every setup, listed or not, and the one Prove's gate is asked
    about too: when a conversation of the run ended with it, it is named after the setup's own."""
    lab = labs(mutate=outcome(AFTER, "resolved", "app_error"))
    as_it_is(lab)
    assert "app_error" in {row["outcome"] for row in lab.rows(AFTER)}
    reply = lab.api.get(f"/runs/{q(AFTER)}/where").must_be(200).json
    assert value_of(trace(lab, "where")[-1], "--event") == [*FAILURES, "app_error"]
    assert reply["where"] is not None
    # The other run has no such conversation, and is not asked about it.
    lab.api.get(f"/runs/{q(BEFORE)}/where").must_be(200)
    assert value_of(trace(lab, "where")[-1], "--event") == FAILURES


def test_a_run_none_of_whose_conversations_failed_runs_no_trace(labs: Any) -> None:
    """With no conversation ended in a failure there is no event Trace would take: Trace is not
    run, `where` is `null`, `ran` is `null`, and the server's own step counts are still served.
    The run's steps were captured, and the answer says so."""
    lab = labs(mutate=outcome(AFTER, None, "resolved"))
    as_it_is(lab)
    reply = lab.api.get(f"/runs/{q(AFTER)}/where").must_be(200).json
    assert trace(lab, "where") == []
    assert reply["captured"] is True and reply["setting"] is None and reply["where"] is None and reply["ran"] is None
    assert reply["steps"] and reply["steps"][0]["reached"] == len(lab.rows(AFTER))


def test_a_comparison_with_failures_on_one_side_only_is_still_compared(labs: Any) -> None:
    """The side with no failure has no `where` document; the other has its own, and Trace's
    compare is asked with the events the failing side carries."""
    lab = labs(mutate=outcome(AFTER, None, "resolved"))
    as_it_is(lab)
    reply = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "0.8"}).must_be(200).json
    assert reply["after"]["captured"] is True and reply["after"]["where"] is None and reply["after"]["steps"]
    assert reply["before"]["where"] is not None
    assert len(trace(lab, "where")) == 1 and len(trace(lab, "compare")) == 1
    assert value_of(trace(lab, "compare")[0], "--event") == FAILURES
    assert reply["compare"] is not None and reply["ran"].startswith("poisson-trace compare ")


def test_a_comparison_with_no_failure_on_either_side_runs_no_trace(labs: Any) -> None:
    lab = labs(mutate=both(outcome(AFTER, None, "resolved"), outcome(BEFORE, None, "resolved")))
    as_it_is(lab)
    reply = lab.api.get(f"/comparisons/{SWAP}/where", query={"max_mde_hr": "0.8"}).must_be(200).json
    assert lab.ran("poisson-trace") == []
    assert reply["compare"] is None and reply["ran"] is None
    assert all(reply[side]["captured"] is True and reply[side]["where"] is None and reply[side]["steps"] for side in ("before", "after"))
