"""The lab's words layer: every sentence a surface prints, built from each tool's machine
output; the fixed lines whose wording does not move; the glossary and the teaching notes; the
number formatter; and the guard that lets a model's sentence through only when every number,
bound, verdict word and name in it is in the tool's output.

- A **fixed line** is built by a template from a tool's document and is never reworded. The
  verdict, every number and every bound are always in fixed lines.
- A **worded line** is at most two sentences a model wrote. It is shown only when the guard
  passes it, whole, and is marked as the model's.
- The downstream layer's sentences are reused, character for character.
- One limit sentence everywhere: `limit_sentence`, read from Prove's panel by `panel_limit`.

Every function is pure: its output depends only on its arguments. No call reads a file, the
clock or the network, and the package depends on the standard library only. One thing is held
from outside: the installed versions of Prove, Trace and poisson-graph, read once when the
package is loaded, for the sentence that pins a tool back when its document is newer than the
lab reads and no server has already built that sentence (`_too_new`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._downstream import downstream
from . import _demo
from . import _experiment
from . import _fix
from ._demo import let_through
from ._stop import all_errored, call_limit, host_refused, refused_call
from ._experiment import experiment
from ._fix import fix_check, fix_stats
from ._guard import guard, guard_no_numbers
from ._lines import lab_line, limit_sentence, older_server_line, panel_limit, unchanged_without_limit
from ._more import evidence, systems
from ._numbers import fmt, points_up
from ._pinned import pin_check, pin_plan, pinned, production_case, production_list, production_read
from ._objects import Allowed, Answer, Guarded, Line, Ref, Row, Worded
from ._refs import change_number, event_of, how_sure, how_sure_label, success_of
from ._status import status_line, status_note
from ._summary import summary
from ._text import FORBIDDEN, GLOSSARY, HOW_SURE, LEARN, RESOLVED, SCHEMAS
from ._verdict import baseline, catch_line, not_measured, started_line, stats, verdict
from ._where import where, where_not_ready



def plan(plan: Any, *, names: bool = True) -> Answer:  # noqa: A002 - the one name every plan's lines are asked by
    """A plan's lines, for the kinds whose plans have lines of their own: a fix check's, a demo
    recording's, a pin's and an experiment's. Any other document is answered as one this version
    does not read."""
    if isinstance(plan, Mapping) and plan.get("kind") == _demo.KIND:
        return _demo.plan(plan, names=names)
    if isinstance(plan, Mapping) and plan.get("kind") == "pin":
        return pin_plan(plan)
    if isinstance(plan, Mapping) and plan.get("kind") == _experiment.KIND:
        return _experiment.plan(plan, names=names)
    return _fix.plan(plan, names=names)


__all__ = [
    "all_errored",
    "call_limit",
    "host_refused",
    "refused_call",
    "pin_check",
    "pin_plan",
    "pinned",
    "production_case",
    "production_list",
    "production_read",
    "FORBIDDEN",
    "GLOSSARY",
    "HOW_SURE",
    "LEARN",
    "RESOLVED",
    "SCHEMAS",
    "Allowed",
    "Answer",
    "Guarded",
    "Line",
    "Ref",
    "Row",
    "Worded",
    "baseline",
    "catch_line",
    "change_number",
    "downstream",
    "event_of",
    "evidence",
    "experiment",
    "fix_check",
    "fix_stats",
    "fmt",
    "guard",
    "guard_no_numbers",
    "how_sure",
    "how_sure_label",
    "lab_line",
    "let_through",
    "limit_sentence",
    "not_measured",
    "older_server_line",
    "panel_limit",
    "plan",
    "points_up",
    "started_line",
    "stats",
    "status_line",
    "status_note",
    "success_of",
    "summary",
    "systems",
    "unchanged_without_limit",
    "verdict",
    "where",
    "where_not_ready",
]
