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

from collections.abc import Mapping, Sequence
from typing import Any

from ._downstream import downstream
from . import _any_answer
from . import _demo
from . import _experiment
from . import _fix
from . import _verdict
from ._demo import let_through
from ._again import asks_of_earlier, could_be_back, open_in
from ._any_answer import ANY_ANSWER
from ._found import found
from ._stop import all_errored, call_limit, host_refused, refused_call
from ._experiment import stats as experiment_stats
from ._fix import fix_stats
from ._guard import guard, guard_no_numbers
from ._lines import lab_line, limit_sentence, older_server_line, panel_limit, unchanged_without_limit
from ._more import evidence, systems
from ._numbers import fmt, points_up
from ._pinned import pin_check, pin_plan, pinned, production_case, production_list, production_read
from ._objects import Allowed, Answer, Guarded, Line, Ref, Row, Worded
from ._refs import axes_of, change_number, config_of, event_of, figures, how_sure, how_sure_label, name_of, rows_of, success_of, went
from ._gate import gate
from ._status import status_line, status_note
from ._summary import summary
from ._text import FORBIDDEN, GLOSSARY, HOW_SURE, LEARN, RESOLVED, SCHEMAS
from ._verdict import catch_line, started_line, stats
from ._where import where, where_not_ready


def verdict(comparison: Mapping[str, Any], *, names: bool = True, check: Any = None, flips: Any = None) -> Answer:
    """The answer for one comparison (`_verdict.verdict`), and under it that its results only tell
    an answer from no answer, where they do."""
    return _any_answer.under(_verdict.verdict(comparison, names=names, check=check, flips=flips), _any_answer.said(comparison))


def change(comparison: Mapping[str, Any], *, names: bool = True, check: Any = None, since: Sequence[str] = (), earlier: Sequence[Any] = (),
           own: bool = False, whole: bool = False) -> Answer:
    """The same answer with what is known beside the document (`_verdict.change`): the files edited
    since the change was measured, the changes before it, and whether the demo made the run. `whole`
    has the limit in it whatever moved."""
    said = _verdict.change(comparison, names=names, check=check, since=since, earlier=earlier, own=own, whole=whole)
    return _any_answer.under(said, _any_answer.said(comparison))


def not_measured(*, baseline: Any = None, system: Any = None, names: bool = True) -> Answer:
    """What is said when no change has been measured (`_verdict.not_measured`), and what the
    baseline's results do not tell."""
    return _any_answer.under(_verdict.not_measured(baseline=baseline, system=system, names=names), _any_answer.of_baseline(baseline))


def baseline(baseline: Any, system: Any, *, names: bool = True) -> Answer:  # noqa: A002
    """The baseline's own answer (`_verdict.baseline`), and what its results do not tell."""
    return _any_answer.under(_verdict.baseline(baseline, system, names=names), _any_answer.of_baseline(baseline))


def experiment(record: Any, *, names: bool = True) -> Answer:
    """The answer of an experiment (`_experiment.experiment`), and what its results do not tell."""
    return _any_answer.under(_experiment.experiment(record, names=names), _any_answer.of_experiment(record))


def fix_check(fix: Any, comparison: Any, *, success: str | None = None, names: bool = True, broke: Any = None, since: Sequence[str] = ()) -> Answer:
    """The answer of a fix check (`_fix.fix_check`), and what its results do not tell, by the new
    side's run in its comparison. `broke` is the comparison of the change the fix is for, and
    `since` the files edited since the check."""
    said = _fix.fix_check(fix, comparison, success=success, names=names, broke=broke, since=since)
    return _any_answer.under(said, _any_answer.said(comparison))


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
    "ANY_ANSWER",
    "all_errored",
    "call_limit",
    "asks_of_earlier",
    "axes_of",
    "config_of",
    "could_be_back",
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
    "change",
    "change_number",
    "downstream",
    "event_of",
    "evidence",
    "experiment",
    "experiment_stats",
    "fix_check",
    "fix_stats",
    "fmt",
    "figures",
    "found",
    "gate",
    "guard",
    "guard_no_numbers",
    "how_sure",
    "how_sure_label",
    "lab_line",
    "let_through",
    "limit_sentence",
    "name_of",
    "not_measured",
    "older_server_line",
    "open_in",
    "panel_limit",
    "plan",
    "points_up",
    "rows_of",
    "started_line",
    "stats",
    "status_line",
    "status_note",
    "success_of",
    "summary",
    "systems",
    "unchanged_without_limit",
    "verdict",
    "went",
    "where",
    "where_not_ready",
]
