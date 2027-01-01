"""What a comparison found, read once from Prove's `diff/1` for every surface that says it.

Prove marks a cell twice: with a word (`worse`, `safer`), and with whether the word counts toward
the comparison's verdict (`holm_one_sided`; `holm` before 0.7.1). Only a cell that counts is said to
have moved. One with a word that does not count is said to have moved, but not clearly enough.

A cell's own `events` and `n` are of every conversation of that side. Its test is on the pairs: the
conversations of one seed that gave an outcome on both sides. So the figures said are the pairs'
(`share_a`, `share_b`, `pairs`), and the conversations that gave none are said beside them.

A cell is of one configuration: a scenario and, where the sweep varies another axis, a value there.
Each is read on its own and called by both, `refund (locale fr)`, so that a line on one is not taken
for a line on the other. With the scenario as the only axis, a configuration is its scenario.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from . import _text as text
from ._lines import panel_limit
from ._numbers import fmt, points_up
from ._objects import Line
from ._read import count, get
from ._refs import (
    Config,
    Names,
    apart,
    axes_of,
    cells_of,
    config_of,
    counted,
    event_of,
    figures,
    how_sure,
    mappings,
    moved,
    moved_line,
    name_of,
    number,
    panels_of,
    rows_of,
    scenario_of,
    things,
    undeclared_line,
    went,
)

#: How many names one line holds before it counts the rest.
NAMED = 3
_KINDED = ("worse", "safer")


@dataclass(frozen=True)
class Mover:
    """One configuration that moved: its scenario, the outcome it moved on, Prove's word for it, Prove's
    cell, and what a line calls it."""

    scenario: str
    event: str
    way: str
    cell: Mapping[str, Any]
    name: str


@dataclass(frozen=True)
class Lost:
    """The conversations of one configuration that gave no outcome, on each side."""

    scenario: str
    before: int
    rows_before: int
    after: int
    rows_after: int
    name: str
    config: Config | None

    @property
    def all_before(self) -> bool:
        return 0 < self.rows_before == self.before

    @property
    def all_after(self) -> bool:
        return 0 < self.rows_after == self.after

    @property
    def gone(self) -> bool:
        """Whether a whole side of the scenario gave no outcome, so there is nothing to compare."""
        return bool(self.rows_before and self.rows_after) and (self.all_before or self.all_after)


@dataclass(frozen=True)
class Sides:
    """How a line names the two sides: a change's before and after, or an experiment's two."""

    before: str
    after: str
    not_before: str
    not_after: str
    then: str


OF_AN_EDIT = Sides("before the edit", "after the edit", "before", "after", "after it")
OF_A_CHANGE = Sides("before the change", "after the change", "before", "after", "after it")


@dataclass(frozen=True)
class Found:
    """A scenario here is one configuration of it, where the sweep varies another axis.

    `event` is the outcome the comparison is about and `compared` how many scenarios have a
    figure for it. `axes` are the axes beside the scenario that tell two configurations apart.
    `apart` are the names of the scenarios with nothing to compare, because no conversation of
    theirs gave an outcome on both sides. `events` are the outcomes read, in the order they are
    said. `moves` holds each one's moves that count, by its whole configuration, the comparison's
    own outcome first and then the others in Prove's order. `unclear` are the scenarios with a move on that
    outcome that does not count, and no other. `lost` are the scenarios with conversations that
    gave no outcome. A comparison of `app_error` alone, which is no outcome the setup declares, has no
    `event`: where a scenario moved on it, the figures are of `app_error`."""

    event: str | None
    panel: Mapping[str, Any]
    compared: int
    moves: Mapping[Config, tuple[Mover, ...]]
    unclear: tuple[Mover, ...]
    lost: tuple[Lost, ...]
    apart: tuple[str, ...] = ()
    events: tuple[str, ...] = ()
    axes: tuple[str, ...] = ()

    @property
    def gone(self) -> tuple[Lost, ...]:
        return tuple(one for one in self.lost if one.gone)

    @property
    def scenarios(self) -> int:
        """Every scenario the comparison ran: those with a figure, those with no result and those
        with nothing to compare."""
        return self.compared + len(self.gone) + len(self.apart)

    @property
    def movers(self) -> tuple[Mover, ...]:
        """One move for each scenario that moved: the one that made it worse, where one did, and
        else its first."""
        return tuple(next((one for one in held if one.way == "worse"), held[0]) for held in self.moves.values())

    @property
    def told(self) -> tuple[Mover, ...]:
        """The moves that have a line or a row of their own: one for each scenario or, where no
        outcome is declared, every one, since none of them says that the scenario got worse."""
        return tuple(one for held, first in zip(self.moves.values(), self.movers, strict=True) for one in ((first,) if first.way in _KINDED else held))

    def rates(self, word: str) -> dict[str, dict[str, tuple[Mover, ...]]]:
        """The moves of outcomes that are neither a success nor a failure, as the word `higher`,
        `lower` or `mixed` counts them: for each outcome, the scenarios by the way it went. Empty
        where the document does not hold what the word says."""
        ways = ("higher", "lower") if word == "mixed" else (word,)
        out: dict[str, dict[str, tuple[Mover, ...]]] = {}
        moves = [one for held in self.moves.values() for one in held if one.way in ways]
        for event in self.events:
            for way in ways:
                mine = tuple(one for one in moves if one.event == event and one.way == way)
                if mine:
                    out.setdefault(event, {})[way] = mine
        return out if all(any(way in held for held in out.values()) for way in ways) else {}

    @property
    def others(self) -> int:
        return max(0, self.compared - len(self.moves) - len(self.unclear))

    def of(self, way: str) -> tuple[Mover, ...]:
        """The scenarios that moved this way, one move for each. A scenario is worse if it got worse
        on any outcome. It is safer by its move on the comparison's own outcome or, with none
        there, by its first; one that also got worse is among them only where no other is."""
        if way == "worse":
            return tuple(one for one in self.movers if one.way == way)
        first = tuple(held[0] for held in self.moves.values() if held[0].way == way and not any(one.way == "worse" for one in held))
        return first or tuple(next(one for one in held if one.way == way) for held in self.moves.values() if any(one.way == way for one in held))


def found(prove: Any) -> Found:
    """What `prove`, a `diff/1`, found."""
    event, panel = event_of(prove)
    ordered = ([] if event is None else [(event, panel)]) + [(name, one) for name, one in panels_of(prove).items() if name != event]
    # Runs that declare no outcome a success or a failure are compared on each, and none leads.
    declared = any(get(one, "kind") in ("success", "failure") for _, one in ordered)
    leads = text.APP_ERROR if event is None else event
    held: dict[Config, list[Mover]] = {}
    unclear: list[Mover] = []
    axes = axes_of(rows_of(prove))
    for name, one in ordered:
        for cell in cells_of(one):
            scenario, config = scenario_of(cell), config_of(cell)
            if scenario is None or config is None or not moved(cell) or apart(cell):
                continue
            mover = Mover(scenario, name, str(get(cell, "verdict")), cell, name_of(cell, axes) or scenario)
            if counted(cell):
                # An outcome that is neither a success nor a failure tells nothing got worse.
                if name == event or mover.way in _KINDED or not declared:
                    held.setdefault(config, []).append(mover)
            elif name == leads and went(cell) is not None:
                unclear.append(mover)
    order = list(dict.fromkeys(config_of(cell) for _, one in ordered for cell in cells_of(one)))
    moves = {config: tuple(held[config]) for config in order if config in held}
    if event is None and moves:
        panel = panels_of(prove)[leads]
    none_shared = tuple(name_of(cell, axes) or "" for cell in cells_of(panel) if apart(cell))
    return Found(event=event, panel=panel, compared=len(cells_of(panel)) - len(none_shared), moves=moves,
                 unclear=tuple(one for one in unclear if (moves or event is not None) and config_of(one.cell) not in moves), lost=tuple(_lost(prove, axes)),
                 axes=axes, apart=none_shared,
                 events=tuple(name for name, _ in ordered))


def _lost(prove: Any, axes: Sequence[str]) -> list[Lost]:
    out = []
    for one in mappings(get(prove, "coverage")):
        scenario = scenario_of(one)
        rows_a, rows_b, none_a, none_b = (count(get(one, key)) or 0 for key in ("rows_a", "rows_b", "no_outcome_a", "no_outcome_b"))
        if scenario is not None and (none_a or none_b):
            out.append(Lost(scenario, none_a, rows_a, none_b, rows_b, name_of(one, axes) or scenario, config_of(one)))
    return out


# --- the sentences --------------------------------------------------------------------------------


def join(names: Sequence[str]) -> str:
    """`a`, `a and b`, `a, b and c`."""
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def few(names: Sequence[str]) -> str:
    """The first three names, and how many more there are."""
    if len(names) <= NAMED:
        return join(names)
    return f"{', '.join(names[:NAMED])} and {fmt('count', len(names) - NAMED)} more"


def _named(movers: Sequence[Mover], write: Names) -> str:
    # A name past the third is counted: it is neither written nor referred to.
    return few([write.scenario(one.name) if n < NAMED else "" for n, one in enumerate(movers)])


def _on(movers: Sequence[Mover], held: Found, write: Names) -> str:
    """` on app_error`, where every one of them moved on that outcome and it is not the
    comparison's own. Their lines say the outcome of each."""
    events = {one.event for one in movers}
    return "" if len(events) != 1 or held.event in events else f" on {write.outcome(movers[0].event)}"


def headline(word: str, held: Found, write: Names, *, than: str = "", between: str = "", what: str = "run") -> str | None:
    """The first line for Prove's word: how many scenarios moved, on which outcome where it is not
    the comparison's own, and their names. `than` and `between` name the two sides. `None` where the
    document does not hold what the word says."""
    of = things(held.scenarios, "scenario", "scenarios")
    if word in ("worse", "safer"):
        movers = held.of(word)
        if not movers:
            return None
        return f"{fmt('count', len(movers))} of {of} got {word}{_on(movers, held, write)}{than}: {_named(movers, write)}"
    if word == "trade":
        worse, safer = held.of("worse"), held.of("safer")
        if not worse:
            return None
        first = f"{fmt('count', len(worse))} of {of} got worse{_on(worse, held, write)}"
        if not safer:
            return f"{first}{than}: {_named(worse, write)}"
        first += f" and {fmt('count', len(safer))} got safer{_on(safer, held, write)}{than}: "
        if [one.name for one in worse] == [one.name for one in safer]:
            return first + _named(worse, write)
        return first + f"{_named(worse, write)} worse, {_named(safer, write)} safer"
    if word in text.NAMES_ITS_EVENT:
        return next((_rate(event, ways, of, write, than) for event, ways in held.rates(word).items()), None)
    if word == "no significant change" and held.compared:
        return f"{things(held.compared, 'scenario', 'scenarios')} showed no significant change{between or than}"
    if word == "too small to tell":
        return text.TOO_SMALL.format(what=what) + (between or than)
    return None


def _rate(event: str, ways: Mapping[str, tuple[Mover, ...]], of: str, write: Names, than: str) -> str:
    """How many scenarios had a higher or a lower rate of one outcome, and their names."""
    if len(ways) == 1:
        [(way, movers)] = ways.items()
        return f"{fmt('count', len(movers))} of {of} had a {way} {write.outcome(event)} rate{than}: {_named(movers, write)}"
    higher, lower = ways["higher"], ways["lower"]
    return (f"{fmt('count', len(higher))} of {of} had a higher {write.outcome(event)} rate and {fmt('count', len(lower))} a lower one{than}: "
            f"{_named(higher, write)} higher, {_named(lower, write)} lower")


def gone_line(held: Found, write: Names, sides: Sides) -> str | None:
    """The scenarios with no result, because a whole side of each ended in an error."""
    gone = held.gone
    if not gone:
        return None
    if all(one.all_after and not one.all_before for one in gone):
        when = sides.after
    elif all(one.all_before and not one.all_after for one in gone):
        when = sides.before
    else:
        when = f"{sides.before} or {sides.then}"
    names = few([write.scenario(one.name) if n < NAMED else "" for n, one in enumerate(gone)])
    return text.GONE.format(n=fmt("count", len(gone)), scenarios=things(held.scenarios, "scenario", "scenarios"), names=names, side=when)


def mover_line(one: Mover, write: Names) -> str | None:
    """The moved line of one scenario, on the outcome it moved on."""
    event = write.outcome(one.event)
    gloss = text.CRASHED.format(event=event) if one.event == text.APP_ERROR else ""
    return moved_line(one.cell, scenario=write.scenario(one.name), event=event, gloss=gloss)


def lost_lines(held: Found, write: Names, sides: Sides, *, cap: int) -> list[str]:
    """One line for each scenario that lost some of its conversations, down to `cap` of them, and
    then how many more did."""
    some = [one for one in held.lost if not one.gone]
    out = []
    for one in some[:cap]:
        name = write.scenario(one.name)
        if one.before and one.after:
            out.append(text.LOST_BOTH.format(a=fmt("count", one.before), scenario=name, rows_a=fmt("count", one.rows_before), before=sides.before,
                                             b=fmt("count", one.after), rows_b=fmt("count", one.rows_after), then=sides.then))
            continue
        k, rows, side, other = ((one.after, one.rows_after, sides.after, sides.not_before) if one.after
                                else (one.before, one.rows_before, sides.before, sides.not_after))
        out.append(text.LOST.format(k=fmt("count", k), scenario=name, rows=fmt("count", rows), side=side, other=other, are="is" if k == 1 else "are"))
    if len(some) > cap:
        out.append(text.MORE_LOST.format(scenarios=things(len(some) - cap, "more scenario", "more scenarios")))
    return out


def unclear_lines(held: Found, write: Names) -> list[str]:
    """The scenarios whose move Prove marks and does not count, a line for each way. The outcome
    `also` fell, or rose, where a move on it that counts went the same way."""
    out = []
    for way in dict.fromkeys(one.way for one in held.unclear):
        mine = [one for one in held.unclear if one.way == way]
        event, verb = mine[0].event, went(mine[0].cell)
        told = {went(one.cell) for one in held.told if one.event == event}
        out.append(text.UNCLEAR.format(event=write.outcome(event), also="also " if verb in told else "", verb=verb, names=_named(mine, write), way=way))
    return out


def others_line(held: Found) -> str | None:
    if not held.movers or not held.others:
        return None
    return text.OTHERS.format(n=fmt("count", held.others))


def lines_of(word: str, prove: Any, held: Found, write: Names, sides: Sides, *, names: bool, than: str = "", between: str = "",
             what: str = "run", cap: int = 8) -> list[Line]:
    """What was found, as an answer says it: the first line, what is declared, a line for each
    scenario that moved, the conversations lost to errors, the moves that do not count, the others.
    Where nothing got worse, the scenarios with no result come first. The limit is not here: each
    answer places it."""
    lines: list[Line] = []

    def add(said: str | None, about: str) -> None:
        if said is not None:
            lines.append(Line(text=said, tool=text.PROVE, about=about))

    # A reference is numbered in the order it is first written, so each line is written in its place.
    worse = bool(held.of("worse"))
    if not worse:
        add(gone_line(held, write, sides), "gone")
    first = headline(word, held, write, than=than, between=between, what=what)
    add(first, "verdict")
    if word in text.NAMES_ITS_EVENT:
        # Each further outcome that moved, in the same words.
        for event, ways in list(held.rates(word).items())[1:]:
            add(_rate(event, ways, things(held.scenarios, "scenario", "scenarios"), write, than), "verdict")
    if worse:
        add(gone_line(held, write, sides), "gone")
    if first is None or word not in text.NAMES_ITS_EVENT:
        add(undeclared_line(prove, write, moved=bool(held.moves)), "no_success")
    movers = held.movers
    shown = {one.name for one in movers[:cap]}
    for one in held.told:
        if one.name in shown:
            add(mover_line(one, write), "moved")
    if len(movers) > cap:
        add((text.MORE_MOVED if names else text.MORE_MOVED_REF).format(n=fmt("count", len(movers) - cap)), "more_moved")
    for said in lost_lines(held, write, sides, cap=cap):
        add(said, "lost")
    for said in unclear_lines(held, write):
        add(said, "unclear")
    add(others_line(held), "others")
    return lines


def with_limit(lines: list[Line], word: str, held: Found, write: Names, *, of: str = "run", beside: Line | None = None, whole: bool = False) -> list[Line]:
    """The lines with the limit in its place. It is part of the answer where nothing moved and
    where the run was too small to tell; everywhere else it stands with the statistics, and is
    here only for a reader that asked for the `whole`. That unchanged scenarios have no limit at
    all is said whatever moved, and first where the run was too small to tell. `beside` goes with
    the limit wherever it is said."""
    stated = get(held.panel, "max_mde_unchanged") is not None
    if stated and not whole and word not in text.SAYS_ITS_LIMIT:
        return lines
    said = panel_limit(held.panel, of=of, scenario=write.scenario, axes=held.axes)
    if said is None:
        return lines
    limit = [Line(text=said, tool=text.PROVE, about="limit"), *([] if beside is None else [beside])]
    return [*limit, *lines] if not stated and word == "too small to tell" else [*lines, *limit]


def facts(prove: Any, held: Found) -> tuple[list[Any], list[Any], list[tuple[str, str]], list[tuple[str, str]]]:
    """What a model's sentence on the comparison may use, beside what its lines hold: the names,
    the words, the numbers and the bounds of Prove's document."""
    words: list[Any] = []
    numbers: list[tuple[str, str]] = []
    for cell in [cell for _, panel in _told(prove, held) for cell in cells_of(panel)]:
        words += [get(cell, "verdict"), how_sure(get(cell, "q"))]
        numbers += [(fmt("count", one), "count") for one in (count(get(cell, key)) for key in ("events_a", "n_a", "events_b", "n_b")) if one is not None]
        numbers += [(fmt("count", one), "count") for one in figures(cell) or ()]
        q = number(get(cell, "q"))
        if q is not None:
            numbers.append((fmt("q", q), "q"))
    for key in ("n_safer", "n_worse", "n_unchanged", "n_higher", "n_lower"):
        value = count(get(held.panel, key))
        if value is not None:
            numbers.append((fmt("count", value), "count"))
    bounds: list[tuple[str, str]] = []
    limit = get(held.panel, "max_mde_unchanged")
    if panel_limit(held.panel) is not None and limit is not None:
        bounds.append((points_up(limit), "limit"))
        numbers.append((points_up(limit), "points"))
    return names_in(prove), words, numbers, bounds


def _told(prove: Any, held: Found) -> list[tuple[str, Mapping[str, Any]]]:
    events = {held.event, *(one.event for moves in held.moves.values() for one in moves)}
    return [(name, panel) for name, panel in panels_of(prove).items() if name in events]


def names_in(prove: Any) -> list[Any]:
    """Every scenario and outcome a line of the comparison can name, and each configuration as a line
    calls it."""
    rows = rows_of(prove)
    axes = axes_of(rows)
    out: list[Any] = [*panels_of(prove), *(called for one in rows for called in (scenario_of(one), name_of(one, axes)))]
    return list(dict.fromkeys(one for one in out if isinstance(one, str)))
