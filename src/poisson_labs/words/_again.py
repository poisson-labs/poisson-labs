"""Whether a scenario that an earlier change made worse is back, is not clearly back, or is still worse.

One rule for the chat, the terminal, the page and the tool. The scenarios are those a comparison ran
and did not find worse; each is looked for in the changes before it that were measured against the
same baseline run, newest first, and the first of them that ran it answers: if it was worse there,
it is back. After a fix check the question is asked of one change alone, the one the fix is for, and
the answer can also be that a scenario is still worse.

A scenario is back only where the run shows it. Where Prove marks it worse and does not count the
mark, or finds the whole run too small to tell, it is not clearly back.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import _text as text
from ._found import Found, Mover, found
from ._numbers import fmt
from ._objects import Line
from ._read import get, reads
from ._refs import COMPARISON, DIFF, Names, apart, cell_for, cells_of, change_number, figures, panels_of, scenario_of, string

#: What a scenario is by a comparison, in the order its lines are said.
STILL_WORSE, NOT_CLEAR, BACK = "still worse", "not clearly back", "back"
_ORDER = (STILL_WORSE, NOT_CLEAR, BACK)


@dataclass(frozen=True)
class Again:
    """One scenario: its counts now, the baseline's beside them, and what they were in the change
    that made it worse. `state` is one of the three words above."""

    scenario: str
    event: str
    state: str
    now: tuple[int, int, int, int]
    then: tuple[int, int, int, int]
    change: str | None


def could_be_back(comparison: Any) -> bool:
    """Whether the question is worth asking of a comparison: Prove's document is there and nothing
    got worse in it."""
    held = _found(comparison)
    return held is not None and held.compared > 0 and not held.of("worse")


def open_in(comparison: Any, earlier: Sequence[Any]) -> bool:
    """Whether a scenario of the comparison is in none of the `earlier` changes asked so far."""
    held = _found(comparison)
    if held is None:
        return False
    ran = {name for one in earlier if _same_baseline(comparison, one) for name in _scenarios(_found(one))}
    return not _scenarios(held) <= ran


def again(comparison: Any, earlier: Iterable[Any]) -> tuple[Again, ...]:
    """The scenarios that are back, by `earlier`, the changes before this one, newest first. None
    where a scenario got worse in this one."""
    held = _found(comparison)
    if held is None or not could_be_back(comparison):
        return ()
    waiting, unclear = set(_scenarios(held)), _unclear(comparison, held)
    out: dict[str, Again] = {}
    for one in earlier:
        then = _found(one)
        if then is None or not _same_baseline(comparison, one):
            continue
        worse = {mover.scenario: mover for mover in then.of("worse")}
        for scenario in _scenarios(then) & waiting:
            waiting.discard(scenario)
            if scenario in worse:
                said = _said(comparison, one, worse[scenario], NOT_CLEAR if scenario in unclear else BACK)
                if said is not None:
                    out[scenario] = said
    return tuple(out[scenario] for scenario in _order(held) if scenario in out)


def after_fix(comparison: Any, broke: Any) -> tuple[Again, ...]:
    """The scenarios that `broke`, the change a fix is for, made worse: what each is by the fix's
    own comparison. One the comparison has no figure for is left out."""
    held, then = _found(comparison), _found(broke)
    if held is None or then is None or not _same_baseline(comparison, broke):
        return ()
    worse, unclear = {mover.scenario for mover in held.of("worse")}, _unclear(comparison, held)
    said = [_said(comparison, broke, mover, STILL_WORSE if mover.scenario in worse else NOT_CLEAR if mover.scenario in unclear else BACK)
            for mover in then.of("worse")]
    return tuple(one for one in said if one is not None)


def lines(said: Sequence[Again], write: Names) -> list[Line]:
    """One line for each: the still worse first, then what is not clearly back."""
    return [Line(text=_line(one, write), tool=text.PROVE, about="again") for one in sorted(said, key=lambda one: _ORDER.index(one.state))]


# --- parts ----------------------------------------------------------------------------------------


def _found(comparison: Any) -> Found | None:
    prove = get(comparison, "prove")
    if not reads(comparison, COMPARISON) or get(comparison, "not_read") is not None or not reads(prove, DIFF):
        return None
    return found(prove)


def _same_baseline(comparison: Any, other: Any) -> bool:
    mine, theirs = (string(get(get(get(one, "runs"), "before"), "name")) for one in (comparison, other))
    return mine is not None and mine == theirs


def _order(held: Found | None) -> list[str]:
    """The scenarios a comparison answers for, in Prove's order. One whose sides have no
    conversation in common is not among them."""
    return [] if held is None else [name for name in (scenario_of(cell) for cell in cells_of(held.panel) if not apart(cell)) if name]


def _scenarios(held: Found | None) -> set[str]:
    return set(_order(held))


def _unclear(comparison: Any, held: Found) -> set[str]:
    """The scenarios this comparison does not show to be back, though none is worse by a mark that
    counts: those Prove marks worse, on any outcome, and every one where the run was too small."""
    if get(comparison, "verdict") == "too small to tell":
        return _scenarios(held)
    cells = [cell for panel in panels_of(get(comparison, "prove")).values() for cell in cells_of(panel)]
    return {name for name in (scenario_of(cell) for cell in cells if get(cell, "verdict") == "worse") if name is not None}


def _said(comparison: Any, broke: Any, mover: Mover, state: str) -> Again | None:
    panel: Mapping[str, Any] = panels_of(get(comparison, "prove")).get(mover.event, {})
    now, then = figures(cell_for(panel, mover.scenario)), figures(mover.cell)
    if now is None or then is None:
        return None
    if state == BACK and now[2] * then[3] == then[2] * now[3]:
        # The same share of its conversations as in the change that made it worse: nothing came back.
        return None
    return Again(mover.scenario, mover.event, state, now, then, string(get(broke, "name")))


def _line(one: Again, write: Names) -> str:
    base, base_of, now, of = one.now
    _, _, then, then_of = one.then
    held = change_number(one.change)
    slots = {
        "scenario": write.scenario(one.scenario), "event": write.outcome(one.event), "now": fmt("count", now), "of": fmt("count", of),
        "then": fmt("count", then), "then_of": fmt("count", then_of),
        "baseline": fmt("count", base) if base_of == of else f"{fmt('count', base)} of {fmt('count', base_of)}",
        "change": text.AN_EARLIER_CHANGE if held is None else text.CHANGE.format(number=held),
    }
    # An outcome that rose to make it worse is back when it is down again, which "as many as" does not say.
    fell = one.then[2] * one.then[1] < one.then[0] * one.then[3]
    if one.state != BACK:
        said = text.STILL_WORSE if one.state == STILL_WORSE else text.NOT_CLEARLY_BACK
    elif fell and now * base_of >= base * of:
        said = text.BACK
    else:
        said = text.NOT_WORSE
    return said.format(**slots)
