"""O37's `compare_not_read` says why a change's `compare` is null, and the where answer says the
true reason. When Trace was asked to compare one scenario and gave no comparison, the line is not
"Trace was not asked": it says Trace could not compare that scenario's conversations. Without the
key (an older server) or with `not_asked`, the not-asked line stands.
"""

from __future__ import annotations

from typing import Any

import pytest

import f5_documents as d
import f5_fixed_text as t
from test_f5_where import _item, _where

NOT_COMPARED = "Trace could not compare where this scenario's conversations end on the two sides."


def doc(reason: str | None, *, key: bool = True) -> dict[str, Any]:
    held = d.worse_where(timings_of=_item())
    if key:
        held["compare_not_read"] = None if reason is None else {"reason": reason, "found": None}
    return held


@pytest.mark.parametrize("names", [True, False])
def test_trace_refused_is_its_own_line_and_not_the_not_asked_line(names: bool) -> None:
    lines = t.said(_where(doc=doc("trace_refused"), names=names))
    assert lines[4] == NOT_COMPARED and t.NOT_ASKED not in lines, lines
    assert t.tools(_where(doc=doc("trace_refused"), names=names))[NOT_COMPARED] == t.TRACE


@pytest.mark.parametrize("given", ["not_asked", "absent", "another word"])
def test_otherwise_the_not_asked_line_stands(given: str) -> None:
    held = doc(None, key=False) if given == "absent" else doc(given)
    lines = t.said(_where(doc=held))
    assert lines[4] == t.NOT_ASKED and NOT_COMPARED not in lines, lines
