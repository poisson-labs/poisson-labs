"""Whether a scenario that an earlier change made worse is back, is not clearly back, or is still worse.

One rule for the chat, the terminal, the page and the tool. The scenarios are those a comparison ran
and did not find worse; each is looked for in the changes before it that were measured against the
same baseline run, newest first, and the first of them that says how it stood answers: if it was
worse there, it is back. One in which it was not clearly back does not say, and the change that made
it worse is looked for behind it. After a fix check the question is asked of one change alone, the
one the fix is for, and the answer can also be that a scenario is still worse.

A scenario is back only where the run shows it: Prove marks it worse on no outcome, and on every
outcome that the earlier change made worse it is nearer to the baseline than to that change, with
each of its conversations that gave no result counted against it. Halfway is not back. Where the run
does not show it, or was too small to tell, it is not clearly back.

A scenario that a comparison does find worse, and that the change before it left further still from
the baseline, has come part of the way back: what it was there is said beside its line.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from . import _text as text
from ._found import Found, Mover, found
from ._numbers import fmt
from ._objects import Line
from ._read import count, get, reads
from ._refs import COMPARISON, DIFF, Names, apart, cell_for, cells_of, change_number, figures, panels_of, scenario_of, string, went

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


def asks_of_earlier(comparison: Any) -> bool:
    """Whether the changes before a comparison have more to say of it: what is back where nothing
    got worse, and else what a scenario that did was before."""
    held = _found(comparison)
    return held is not None and held.compared > 0


def open_in(comparison: Any, earlier: Sequence[Any]) -> bool:
    """Whether the `earlier` changes asked so far leave open how a scenario of the comparison stood:
    none of them made it worse, and none shows it as good as the baseline."""
    held = _found(comparison)
    if held is None:
        return False
    if held.of("worse"):
        ran = {name for one in earlier if _same_baseline(comparison, one) for name in _scenarios(_found(one))}
        return not set(_worse(held)) <= ran
    waiting = _scenarios(held)
    for one in earlier:
        then = _found(one)
        if then is not None and _same_baseline(comparison, one):
            waiting -= set(_worse(then)) | {name for name in _scenarios(then) & waiting if _as_good(one, then, name)}
    return bool(waiting)


def again(comparison: Any, earlier: Iterable[Any]) -> tuple[Again, ...]:
    """The scenarios that are back, by `earlier`, the changes before this one, newest first. None
    where a scenario got worse in this one."""
    held = _found(comparison)
    if held is None or not could_be_back(comparison):
        return ()
    waiting = _scenarios(held)
    between: dict[str, list[tuple[Any, Found]]] = {}
    out: dict[str, Again] = {}
    for one in earlier:
        then = _found(one)
        if then is None or not _same_baseline(comparison, one):
            continue
        worse = _worse(then)
        for scenario in _scenarios(then) & waiting:
            if scenario not in worse:
                between.setdefault(scenario, []).append((one, then))
                continue
            waiting.discard(scenario)
            # Each change since that ran it has to have left it short of back, or it was back by then.
            since = (_by_the_run(later, by, one, worse[scenario]) for later, by in between.get(scenario, ()))
            if any(said is None or said.state != NOT_CLEAR for said in since):
                continue
            now = _by_the_run(comparison, held, one, worse[scenario])
            if now is not None:
                out[scenario] = now
    return tuple(out[scenario] for scenario in _order(held) if scenario in out)


def part_back(comparison: Any, earlier: Iterable[Any], write: Names) -> dict[str, Line]:
    """For each scenario the comparison found worse, by its name, the line that says it was worse
    still in the newest earlier change that ran it. A scenario that was not has none."""
    held = _found(comparison)
    if held is None:
        return {}
    waiting = {one.scenario: one for one in held.of("worse")}
    out: dict[str, Line] = {}
    for one in earlier:
        then = _found(one)
        if then is None or not _same_baseline(comparison, one):
            continue
        for scenario in _scenarios(then) & set(waiting):
            mover = waiting.pop(scenario)
            was = next((move for move in _worse(then).get(scenario, ()) if move.event == mover.event), None)
            now, before = figures(mover.cell), None if was is None else figures(was.cell)
            if now is None or before is None:
                continue
            base, here, there = (Fraction(n, of) for n, of in (now[:2], now[2:], before[2:]))
            if abs(there - base) > abs(here - base):
                number = change_number(string(get(one, "name")))
                out[scenario] = Line(tool=text.PROVE, about="part_back", text=text.PART_BACK.format(
                    scenario=write.scenario(scenario), lower="lower" if there < here else "higher", event=write.outcome(mover.event),
                    then=fmt("count", before[2]), then_of=fmt("count", before[3]),
                    change=text.AN_EARLIER_CHANGE if number is None else text.CHANGE.format(number=number)))
    return out


def after_fix(comparison: Any, broke: Any) -> tuple[Again, ...]:
    """The scenarios that `broke`, the change a fix is for, made worse: what each is by the fix's
    own comparison. One the comparison has no figure for is left out."""
    held, then = _found(comparison), _found(broke)
    if held is None or then is None or not _same_baseline(comparison, broke):
        return ()
    still = _worse(held)
    said = []
    for scenario, broken in _worse(then).items():
        if scenario in still:
            # On an outcome the change made worse, where one of them still is.
            events = [one.event for one in still[scenario]]
            event = next((one.event for one in broken if one.event in events), events[0])
            said.append(_said(comparison, broke, scenario, event, STILL_WORSE))
        else:
            said.append(_by_the_run(comparison, held, broke, broken))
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


def _as_good(comparison: Any, held: Found, scenario: str) -> bool:
    """Whether a comparison shows a scenario as good as the baseline on every outcome, so that it is
    back whichever change made it worse. An outcome with no count, or that is neither a success nor
    a failure, does not show it."""
    if scenario in _unclear(comparison, held):
        return False
    lost = next((one.after for one in held.lost if one.scenario == scenario), 0)
    for panel in panels_of(get(comparison, "prove")).values():
        kind, cell = get(panel, "kind"), cell_for(panel, scenario)
        if cell is None:
            continue
        base, base_of, now, of = (count(get(cell, key)) for key in ("events_a", "n_a", "events_b", "n_b"))
        if kind not in ("success", "failure") or base is None or now is None or not base_of or not of:
            return False
        ahead = Fraction(now + (lost if kind == "failure" else 0), of + lost) - Fraction(base, base_of)
        if (ahead < 0) if kind == "success" else (ahead > 0):
            return False
    return True


def _worse(held: Found) -> dict[str, tuple[Mover, ...]]:
    """Each scenario a comparison found worse, with every outcome it got worse on."""
    out = {scenario: tuple(one for one in moves if one.way == "worse") for scenario, moves in held.moves.items()}
    return {scenario: moves for scenario, moves in out.items() if moves}


def _cell(comparison: Any, event: str, scenario: str) -> Mapping[str, Any] | None:
    return cell_for(panels_of(get(comparison, "prove")).get(event), scenario)


def _by_the_run(comparison: Any, held: Found, broke: Any, broken: Sequence[Mover]) -> Again | None:
    """What a scenario that this comparison does not count as worse is, by the outcomes `broken` that
    the change `broke` made worse. It is said on the first of them, or on the first that is not back."""
    scenario = broken[0].scenario
    lost = next((one.after for one in held.lost if one.scenario == scenario), 0)
    far = next((one for one in broken if not _nearer(_cell(comparison, one.event, scenario), lost, one.cell)), None)
    clear = far is None and scenario not in _unclear(comparison, held)
    order = [one.event for one in ((far, *broken) if far is not None else broken)]
    said = (_said(comparison, broke, scenario, event, BACK if clear else NOT_CLEAR) for event in order)
    return next((one for one in said if one is not None), None)


def _nearer(cell: Any, lost: int, then: Any) -> bool:
    """Whether a scenario's share of an outcome is nearer to the baseline's than to its share in the
    change that made it worse, whose cell is `then`. Each of the `lost` conversations, which gave no
    result, is counted as one that went the way that change went."""
    base_events, base_of, events, of = (count(get(cell, key)) for key in ("events_a", "n_a", "events_b", "n_b"))
    bad = figures(then)
    if bad is None or events is None or base_events is None or not base_of or not of:
        return False
    against = lost if went(then) == "rose" else 0
    now, base, worse = Fraction(events + against, of + lost), Fraction(base_events, base_of), Fraction(bad[2], bad[3])
    return abs(now - base) < abs(now - worse)


def _said(comparison: Any, broke: Any, scenario: str, event: str, state: str) -> Again | None:
    now, then = (figures(_cell(one, event, scenario)) for one in (comparison, broke))
    if now is None or then is None:
        return None
    return Again(scenario, event, state, now, then, string(get(broke, "name")))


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
