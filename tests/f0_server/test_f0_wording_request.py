"""What the wording call gives a model is the answer's lines and rows, never the tool's document.

The request a model words from holds the fixed lines and the record's fields as data, and is
dropped unasked when it is longer than the model's limit. The server gave the whole comparison
as the fields, Prove's own document with it, which for any real comparison is far past that
limit: no model was ever asked, and a change's page never showed a model-worded sentence. The
fields are now the rows of the answer the words layer builds for the comparison, as the chat
gives them.

In process, on the server's own request builder.
"""

from __future__ import annotations

import types
from typing import Any

LINES = ("1 of 3 scenarios got worse", "This run catches a change of 47.2 points or more at least 4 times in 5, and can miss a smaller one.")


def comparison() -> dict[str, Any]:
    """A comparison whose Prove document is as large as a real one's."""
    cells = [{"config": {"scenario": f"scenario-{n}"}, "verdict": "unchanged", "p": 0.5, "rate_a": 0.9, "rate_b": 0.9,
              "note": "x" * 400} for n in range(120)]
    return {"schema": "poisson.api.comparison/1", "id": "cmp_1", "name": "desk-compare-1", "verdict": "worse", "sentence": "worse",
            "prove": {"schema": "poisson-prove.diff/1", "by_event": {"resolved": {"cells": cells}}}, "files": ["agent/app.py"]}


def told() -> Any:
    rows = (types.SimpleNamespace(label="scenarios", values=("on_time_complaint", "flow1_seat_change")),
            types.SimpleNamespace(label="files", values=("agent/app.py",)))
    return types.SimpleNamespace(rows=rows)


def test_the_request_holds_the_answers_rows_and_not_the_tools_document() -> None:
    from poisson_labs.server import _calls as calls

    request = calls.word_request(comparison(), LINES, told())
    assert tuple(request.lines) == LINES and request.tool == "poisson-prove"
    assert dict(request.fields) == {"scenarios": ["on_time_complaint", "flow1_seat_change"], "files": ["agent/app.py"]}


def test_a_real_sized_comparison_is_within_what_a_model_is_asked() -> None:
    from poisson_labs.model import _text
    from poisson_labs.server import _calls as calls

    request = calls.word_request(comparison(), LINES, told())
    said = _text.word_user_text(request)
    assert said is not None and len(said) <= _text.WORD_CHARACTERS
    assert all(line in said for line in LINES) and "on_time_complaint" in said and "x" * 50 not in said


def test_with_no_answer_built_the_request_holds_the_lines_and_no_fields() -> None:
    from poisson_labs.server import _calls as calls

    request = calls.word_request(comparison(), LINES, None)
    assert dict(request.fields) == {} and tuple(request.lines) == LINES
