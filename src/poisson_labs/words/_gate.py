"""Why Prove's check fails, read once from its `check/1` for every surface that says it.

From Prove 0.7.5 the document holds `failed_for`. A check fails for a change that counts the way its
rule names, and also where a scenario gave no result, where one had nothing to compare and, from
0.7.7, where no conversation of a side ended in an outcome its run declares. The last three are not
the repo's rule, and are never said to be. The list may gain a word. An older document has none, and
nothing is read into it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from . import _text as text
from ._clean import slot
from ._found import NAMED, Found, Sides, few
from ._read import count, get
from ._refs import Names, axes_of, cells_of, items, mappings, name_of, panels_of, rows_of, string

CHANGE, NO_RESULT, NO_PAIRS, NO_ANSWERS = "change", "no_outcome", "no_pairs", "no_answers"
KNOWN = (CHANGE, NO_RESULT, NO_PAIRS, NO_ANSWERS)


@dataclass(frozen=True)
class Gate:
    """`passed` is Prove's answer, `None` where there is none, and `reasons` what it gives for a
    check that fails. `silent` are the scenarios that gave no result, and `left_out` those the
    change's run did not hold at all, each as a line calls it. `unanswered` are, for each side, the
    scenarios in which no conversation ended in a declared outcome, and `whole` the sides where that
    is every one. `compared` are the sides where Prove says it of the conversations it could compare
    with the other side alone: others may have ended in one. `stopped` are the sides in which every
    conversation ended with the agent stopping on an error: a comparison with it says nothing of what
    the agent would have answered. A run too small for the check to fail has them too, and so has one
    that left a scenario out: there it is the side after alone, since how the baseline's conversations
    of that scenario ended is not in the document."""

    passed: bool | None = None
    reasons: tuple[str, ...] = ()
    silent: tuple[str, ...] = ()
    left_out: tuple[str, ...] = ()
    unanswered: Mapping[str, tuple[str, ...]] | None = None
    whole: tuple[str, ...] = ()
    compared: tuple[str, ...] = ()
    stopped: tuple[str, ...] = ()

    @property
    def no_answers(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(name for held in (self.unanswered or {}).values() for name in held))

    @property
    def no_figures(self) -> bool:
        """Whether it fails because conversations that were run gave nothing to read, which holds
        however small the run was."""
        return bool(self.silent or self.no_answers)

    @property
    def only_left_out(self) -> bool:
        """Whether all it fails for is scenarios that were not run, and nothing about those that were."""
        return self.reasons == (NO_RESULT,) and bool(self.left_out) and not self.silent

    @property
    def beyond_the_rule(self) -> bool:
        """Whether it fails for something that is not a change and not a scenario left out."""
        return self.no_figures or NO_PAIRS in self.reasons or bool(self.not_known)

    @property
    def not_known(self) -> tuple[str, ...]:
        return tuple(one for one in self.reasons if one not in KNOWN)


def _stopped(prove: Any) -> tuple[str, ...]:
    cells = cells_of(panels_of(prove).get(text.APP_ERROR))
    return tuple(side for side, run in (("before", "a"), ("after", "b"))
                 if cells and all(count(get(one, f"n_{run}")) and get(one, f"events_{run}") == get(one, f"n_{run}") for one in cells))


def gate(check: Any, prove: Any = None) -> Gate:
    """What the comparison's check document (the contract's, with Prove's `check/1` in it) says.
    `prove` is the comparison's `diff/1`, which holds how many conversations ended in each outcome."""
    held = get(check, "check")
    passed = get(held, "passed")
    if not isinstance(passed, bool):
        return Gate()
    reasons = tuple(one for one in items(get(held, "failed_for")) if isinstance(one, str) and one)
    if passed or not reasons:
        return Gate(passed=passed, stopped=_stopped(prove))
    rows = mappings(get(held, "coverage"))
    axes = axes_of([*rows, *rows_of(prove)])

    def name(row: Any) -> str | None:
        return name_of(row, axes)

    silent = left_out = compared = ()
    if NO_RESULT in reasons:
        lost = [one for one in rows if get(one, "comparable") is False and name(one) is not None]
        left_out = tuple(str(name(one)) for one in lost if get(one, "cause") == "only_a" and not count(get(one, "rows_b")))
        silent = tuple(said for one in lost if (said := str(name(one))) not in left_out)
    unanswered = {}
    if NO_ANSWERS in reasons:
        mine = mappings(get(held, "no_answers"))
        unanswered = {side: tuple(str(name(one)) for one in mine if get(one, "run") == run and name(one) is not None)
                      for side, run in (("before", "a"), ("after", "b"))}
        compared = tuple(side for side, run in (("before", "a"), ("after", "b"))
                         if any(get(one, "run") == run and get(one, "pairs") is not None for one in mine))
    whole = []
    for side, run in (("before", "a"), ("after", "b")):
        ran = [one for one in rows if count(get(one, f"rows_{run}"))]
        if unanswered.get(side) and all(name(one) in unanswered[side] or get(one, f"no_outcome_{run}") == get(one, f"rows_{run}") for one in ran):
            whole.append(side)
    said = Gate(passed, reasons, silent, left_out, unanswered, tuple(whole), compared, _stopped(prove) if CHANGE in reasons else ())
    return replace(said, stopped=tuple(side for side in _stopped(prove) if side == "after")) if said.only_left_out else said


def _how_they_ended(comparison: Any, side: str, names: bool) -> str:
    """Where a side's conversations are read: its run, by name where names are written."""
    run = string(get(get(get(comparison, "runs"), side), "name")) if names else None
    return text.HOW_THEY_ENDED.format(run="That run" if run is None else f"Run {slot(run)}")


def line(check: Any, comparison: Any, held: Found, write: Names, sides: Sides, *, names: bool) -> tuple[str, bool] | None:
    """The check's line, and whether it names the repo's rule.

    The rule is said only where the setup file lists a `fail_on`: with none, Prove's own document
    holds one word there, which is its own default and nobody's rule. The other reasons are said
    whether or not one is listed, since they are about no rule. So is a side in which every conversation
    stopped with an error, where the check passes because the run was too small for it to fail, or fails
    for nothing but the scenarios left out. Where a side has no answers, a scenario of that side that
    reads as worse is not said to fail the rule."""
    listed, one = bool(items(get(check, "fail_on"))), gate(check, get(comparison, "prove"))
    if one.passed is None:
        return None
    if one.passed or one.only_left_out:
        holds = text.CHECK_HOLDS if one.passed else text.CHECK_HOLDS_ON_THOSE_RUN
        dead = [text.ALL_STOPPED.format(side=getattr(sides, side), event=write.outcome(text.APP_ERROR)) for side in one.stopped]
        dead += [_how_they_ended(comparison, side, names) for side in one.stopped]
        return (" ".join([*dead, *([holds] if listed else [])]), listed) if dead or listed else None
    if not one.reasons:
        return (text.CHECK_FAILS, True) if listed else None

    def named(scenarios: Sequence[str]) -> str:
        # A name past the third is counted: it is neither written nor referred to.
        return few([write.scenario(name) if n < NAMED else "" for n, name in enumerate(scenarios)])

    worse = [mover.name for mover in held.of("worse")]
    ruled = listed and CHANGE in one.reasons and not one.stopped and not (worse and set(worse) <= set(one.no_answers))
    why: list[str] = []
    after: list[str] = []
    if one.silent:
        why.append(text.CHECK_NO_RESULT.format(names=named(one.silent)))
    for side, scenarios in (one.unanswered or {}).items():
        if not scenarios:
            continue
        of = "" if side in one.whole else f" of {named(scenarios)}"
        why.append(text.CHECK_NO_ANSWERS.format(of=of, side=getattr(sides, side),
                                                compared=text.COULD_BE_COMPARED if side in one.compared else ""))
        after.append(_how_they_ended(comparison, side, names))
    for side in one.stopped:
        why.append(text.CHECK_ALL_STOPPED.format(side=getattr(sides, side), event=write.outcome(text.APP_ERROR)))
        after.append(_how_they_ended(comparison, side, names))
    if NO_PAIRS in one.reasons and held.apart:
        why.append(text.CHECK_NO_PAIRS.format(names=named(held.apart)))
    said = [text.CHECK_FAILS] if ruled else []
    if why:
        said.append(f"{text.CHECK_ALSO if ruled else text.CHECK_BECAUSE} {' and because '.join(why)}.")
    said += after
    if one.not_known:
        said.append(text.CHECK_NOT_KNOWN.format(reasons=", ".join(slot(name) for name in one.not_known)))
    return (" ".join(said), ruled) if said else None
