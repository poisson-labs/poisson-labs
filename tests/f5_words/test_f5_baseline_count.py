"""The baseline's resolved line, read from Prove 0.6.0's count.

Prove 0.6.0 prints a finished sweep's `outcomes`: `by_name`, and `successes` and `failures`,
each a whole number, or `null` when the run declares no outcome of that kind. The line is
"{system} resolved {k} of {N conversations}.", `k` the successes and `N` the sweep's `rows`. Where
the count is not a whole number the line is left out, never filled in.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t


def outcomes(successes: Any, failures: Any = 3) -> dict[str, Any]:
    return {"outcomes": {"by_name": {"resolved": successes or 0, "wrong_refund": failures or 0},
                         "successes": successes, "failures": failures}}


@pytest.mark.parametrize("names", [True, False])
def test_the_line_reads_successes_and_rows(names: bool) -> None:
    held = d.baseline(prove={**d.sweep(192), **outcomes(180, 12)})
    answer = t.lab().baseline(held, d.system(state="baseline", changed_parts=["prompt:refunds"]), names=names)
    who = d.SYSTEM if names else "The system"
    assert t.said(answer) == [f"{who} resolved 180 of 192 conversations.", "1 part changed since the baseline."]
    assert answer.lines[0].tool == t.PROVE


@pytest.mark.parametrize("successes", [None, "180", 180.0, True, -1])
def test_with_no_whole_count_the_line_is_left_out(successes: Any) -> None:
    held = d.baseline(prove={**d.sweep(192), **outcomes(successes)})
    answer = t.lab().baseline(held, d.system(state="baseline"))
    assert not any("resolved" in line for line in t.said(answer))


def test_one_conversation_is_said_as_one() -> None:
    held = d.baseline(prove={**d.sweep(1), **outcomes(1, 0)})
    assert t.said(t.lab().baseline(held, d.system(state="baseline")))[0] == f"{d.SYSTEM} resolved 1 of 1 conversation."


def test_more_resolved_than_kept_is_not_said() -> None:
    held = d.baseline(prove={**d.sweep(48), **outcomes(49, 0)})
    assert not any("resolved" in line for line in t.said(t.lab().baseline(held, d.system(state="baseline"))))
