"""`/where` heads Trace's `cannot_say` sentences with the lab's own line.

Trace's `cannot_say` sentences are its limits, in its own words, and none of them says that it
is one. The chat prints one line of the lab's own above them, "What Trace cannot say"; the
sentences stay verbatim and in Trace's order. `/verdict` prints no such line.

The chat runs on the real `poisson_labs.words` against a stand-in local server (`f4_verdict_where.py`).
"""

from __future__ import annotations

import pytest

pytest.register_assert_rewrite("f4_verdict_where")

from f4_verdict_where import Lab, answer, holds  # noqa: E402
import f5_documents as d  # noqa: E402
from f4_support import squeeze  # noqa: E402

pytest_plugins = ("f4_verdict_where",)

HEADING = "What Trace cannot say"


def test_where_prints_the_line_just_above_traces_sentences(lab: Lab) -> None:
    lab.quiet()
    text = "\n".join(answer(lab.script("/where")))
    holds(text, [HEADING, *d.CANNOT_SAY])
    whole = squeeze(text)
    at, first = whole.find(squeeze(HEADING)), whole.find(squeeze(d.CANNOT_SAY[0]))
    assert whole.count(squeeze(HEADING)) == 1 and whole[at + len(squeeze(HEADING)) : first].strip() == "", text


def test_verdict_prints_no_such_line(lab: Lab) -> None:
    lab.quiet()
    assert HEADING not in squeeze("\n".join(answer(lab.script("/verdict"))))
