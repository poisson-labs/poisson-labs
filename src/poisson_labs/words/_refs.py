"""The two forms of a line, and what the answers built on a comparison or a run share: a
change's number, the event a comparison is about, Prove's "How sure" label, a scenario's
moved line, and an answer's allowed set.

The chat's form places a name in each slot. The reference form, which the MCP server sends,
writes each slot as a reference (`scenario 1`) and carries the names beside the lines as `Ref`s,
so no sentence of the lab's holds text from a file or a run. The counts, verdict words, limits
and labels are the same characters in both.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any
from urllib.parse import quote

from . import _text as text
from ._clean import clean, slot
from ._guard import numbers_in, verdict_words_in
from ._numbers import fmt
from ._objects import Allowed, Line, Ref
from ._read import count, get, unique

COMPARISON = "poisson.api.comparison/1"
DIFF = "poisson-prove.diff/1"
CHECK = "poisson-prove.check/1"
API_CHECK = "poisson.api.check/1"
LIST = "poisson.api.list/1"
BASELINE = "poisson.api.baseline/1"
API_WHERE = "poisson.api.where/1"
WHERE = "poisson-trace.where/1"
COMPARE = "poisson-trace.compare/1"
CONTENT = "poisson.api.content/1"

#: A change's number is the digits after the last `-compare-` of its comparison's name.
_NUMBERED = re.compile(r".+-compare-(\d+)", re.S)


class Names:
    """Writes each name slot of one answer: the name, cleaned and cut, in the chat's form; its
    reference in the reference form. References count from 1 within their kind, in the order
    they are first written."""

    def __init__(self, names: bool) -> None:
        self.names = bool(names)
        self._refs: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    def _write(self, kind: str, name: str) -> str:
        if self.names:
            return slot(name)
        held = self._refs.get((kind, name))
        if held is None:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            held = self._refs[(kind, name)] = f"{kind} {self._counts[kind]}"
        return held

    def scenario(self, name: str) -> str:
        return self._write("scenario", name)

    def step(self, name: str) -> str:
        """A step's or a tool's name."""
        return self._write("name", name)

    def system(self, name: str) -> str:
        return self._write("system", name)

    def outcome(self, name: str) -> str:
        """An outcome's name. The lab's own `resolved` is no name, and is printed as itself."""
        if name == text.RESOLVED:
            return name
        return self._write("outcome", name)

    @property
    def refs(self) -> tuple[Ref, ...]:
        return tuple(Ref(ref=ref, kind=kind, name=name) for (kind, name), ref in self._refs.items())


def things(n: int, one: str, many: str) -> str:
    """`{n things}`: a count and its noun, plural unless the count is 1."""
    return f"{fmt('count', n)} {one if n == 1 else many}"


def number(value: Any) -> float | int | Decimal | None:
    """A number as a document holds it. A reader that keeps a number as it was written gives a
    `Decimal`, and it is the same number."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    return value if value == value and abs(value) != float("inf") else None


def string(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def items(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


def mappings(value: Any) -> list[Mapping[str, Any]]:
    return [one for one in items(value) if isinstance(one, Mapping)]


def change_number(name: Any) -> int | None:
    """A change's number on this machine, from its comparison's name: the digits
    after the last `-compare-`. A name with no such ending has no number."""
    found = _NUMBERED.fullmatch(name) if isinstance(name, str) else None
    return int(found[1]) if found else None


def change_words(comparison: Any) -> str:
    """`change #3`; for a change with no number, `this change`."""
    held = change_number(get(comparison, "name"))
    return text.THIS_CHANGE if held is None else text.CHANGE.format(number=held)


def change_route(comparison: Any, names: bool) -> str | None:
    """The change's page as a route below the system: its number; with none, its
    name in the chat's form and its id, which is no name, in the reference form."""
    held = change_number(get(comparison, "name"))
    if held is None:
        part = string(get(comparison, "name" if names else "id"))
        if part is None:
            return None
        return text.OPEN_CHANGE.format(change=quote(part, safe=""))
    return text.OPEN_CHANGE.format(change=held)


def scenario_route(scenario: str) -> str:
    return text.OPEN_SCENARIO.format(scenario=quote(scenario, safe=""))


def how_sure(q: Any) -> str | None:
    """Prove's own rule: the first label whose bound `q` is strictly below."""
    q = number(q)
    if q is None:
        return None
    return next((label for bound, label in text.HOW_SURE if q < bound), None)


def how_sure_label(q: Any) -> str | None:
    """What a moved line prints after "How sure:": the label, or `no label (q = 0.200)`; `None`
    where the cell holds no `q`."""
    if number(q) is None:
        return None
    return how_sure(q) or f"no label (q = {fmt('q', q)})"


def panels_of(prove: Any) -> dict[str, Mapping[str, Any]]:
    """Prove's figures for each event of a `diff/1`, in the order of its `events`. Each name in
    `events` is an outcome a person declared, whatever it begins with. A key that starts with `_`
    and is not among them is a note of the tool's own, and is not read."""
    by_event = get(prove, "by_event")
    if not isinstance(by_event, Mapping):
        return {}
    held = [name for name in by_event if isinstance(name, str) and isinstance(by_event[name], Mapping)]
    listed = [name for name in items(get(prove, "events")) if isinstance(name, str) and name in held]
    return {name: by_event[name] for name in (*listed, *(name for name in held if not name.startswith("_")))}


def success_of(prove: Any) -> str | None:
    """The outcome a comparison's runs declared as their success, whatever its name: the event
    whose panel Prove gives the `kind` `success`. A document that gives no event that kind and
    holds one named `resolved`, not declared a failure, is read by that name. `None` when no
    success is declared."""
    panels = panels_of(prove)
    declared = next((name for name, panel in panels.items() if get(panel, "kind") == "success"), None)
    if declared is not None:
        return declared
    return text.RESOLVED if text.RESOLVED in panels and get(panels[text.RESOLVED], "kind") != "failure" else None


def event_of(prove: Any) -> tuple[str | None, Mapping[str, Any]]:
    """The event a comparison is about, and Prove's figures for it: the declared success. With
    none declared, the first event Prove lists that is not `app_error`, and the answer says so
    (`undeclared_line`); `app_error`, a crash of the system's own, never stands in for it."""
    panels = panels_of(prove)
    event = success_of(prove) or next((name for name in panels if name != text.APP_ERROR), None)
    return (None, {}) if event is None else (event, panels[event])


def undeclared_line(prove: Any, write: Names, *, moved: bool = False) -> str | None:
    """The line that says no success outcome is declared, and which outcome is counted in its
    place. `None` when one is declared, and for a document that holds no event's figures. With no
    outcome but `app_error` there is none to count, unless a scenario `moved` on it."""
    if success_of(prove) is not None or not panels_of(prove):
        return None
    event = event_of(prove)[0] or (text.APP_ERROR if moved else None)
    return text.NO_SUCCESS_NONE if event is None else text.NO_SUCCESS.format(event=write.outcome(event))


def moved_elsewhere(prove: Any) -> bool:
    """Whether a scenario moved, by Prove's count, in an event other than the one the comparison
    is about."""
    event, _ = event_of(prove)
    return any(counted(cell) for name, panel in panels_of(prove).items() if name != event for cell in cells_of(panel))


def cells_of(panel: Any) -> list[Mapping[str, Any]]:
    """An event's cells, in Prove's order."""
    return mappings(get(panel, "cells"))


def scenario_of(cell: Any) -> str | None:
    return string(get(get(cell, "config"), "scenario"))


#: What one configuration is told by: its value on every axis of the sweep, the scenario's among them.
Config = frozenset[tuple[str, Any]]


def config_of(cell: Any) -> Config | None:
    """The whole configuration a cell is of, or `None` for a cell of no scenario. Two are one where
    every axis has the same value, in whatever order and however a number was read."""
    held = get(cell, "config")
    if scenario_of(cell) is None:
        return None
    return frozenset((str(axis), _value(value)) for axis, value in held.items())


def _value(value: Any) -> tuple[str, Any]:
    plain = number(value)
    return ("text", f"{type(value).__name__} {value}") if plain is None else ("number", Decimal(str(plain)))


def cell_for(panel: Any, config: Config | None) -> Mapping[str, Any] | None:
    """An event's cell of one whole configuration. A scenario's name is not enough to find one: with a
    second axis, such as a locale, it has a cell for each value."""
    return next((cell for cell in cells_of(panel) if config is not None and config_of(cell) == config), None)


def rows_of(prove: Any) -> list[Mapping[str, Any]]:
    """Every row of a document of Prove's that is of one configuration: its cells and its coverage."""
    return [*(cell for panel in panels_of(prove).values() for cell in cells_of(panel)), *mappings(get(prove, "coverage"))]


def axes_of(rows: Iterable[Any]) -> tuple[str, ...]:
    """The axes other than the scenario on which these rows differ: what tells two rows of one
    scenario apart. None where the scenario is the only one that varies."""
    held: dict[str, set[Any]] = {}
    configs = [config for config in (config_of(one) for one in rows) if config is not None]
    for config in configs:
        for axis, value in config:
            held.setdefault(axis, set()).add(value)
    whole = {axis for axis in held if all(any(name == axis for name, _ in config) for config in configs)}
    return tuple(sorted(axis for axis, values in held.items() if axis != "scenario" and (len(values) > 1 or axis not in whole)))


class CellName(str):
    """What a line calls one configuration of a scenario, and which configuration that is. The values
    `1` and `"1"` of an axis print alike: two names with the same text are one only where they are of
    one configuration, so a reference, a count or an item kept by name is never of the other cell."""

    config: Config | None

    def __new__(cls, text: str, config: Config | None = None) -> CellName:
        made = super().__new__(cls, text)
        made.config = config
        return made

    def __eq__(self, other: object) -> bool:
        return str.__eq__(self, other) is True and (not isinstance(other, CellName) or self.config == other.config)

    def __ne__(self, other: object) -> bool:
        return not self == other

    __hash__ = str.__hash__

    def __str__(self) -> str:
        return self


def name_of(cell: Any, axes: Sequence[str]) -> str | None:
    """What a line calls a cell: its scenario and, where the sweep varied another axis too, its value
    there, as `refund (locale fr)`."""
    scenario, config = scenario_of(cell), get(cell, "config")
    if scenario is None:
        return None
    said = [f"{axis} {_plain(config[axis])}" for axis in axes if axis in config]
    return CellName(f"{scenario} ({', '.join(said)})", config_of(cell)) if said else scenario


def _plain(value: Any) -> str:
    """An axis's value as the page writes it too: `true`, and `1` for 1.0."""
    if isinstance(value, bool):
        return json.dumps(value)
    return str(int(value)) if number(value) is not None and value == int(value) else str(value)


def moved(cell: Any) -> bool:
    """Whether Prove says the scenario of this cell moved: its verdict is a word, and not
    `unchanged`."""
    word = get(cell, "verdict")
    return isinstance(word, str) and word != "unchanged"


def counted(cell: Any) -> bool:
    """Whether Prove counts a cell that moved toward the comparison's verdict: `holm_one_sided`,
    or `holm` in a document from before 0.7.1. A cell with neither is counted by its word."""
    if not moved(cell):
        return False
    held = next((get(cell, key) for key in ("holm_one_sided", "holm") if isinstance(get(cell, key), bool)), True)
    return held is True


def apart(cell: Any) -> bool:
    """Whether the two sides of a cell have no conversation in common: Prove pairs them by their
    seed, and none gave an outcome on both. There is nothing to compare, whatever its word."""
    return count(get(cell, "pairs")) == 0


def figures(cell: Any) -> tuple[int, int, int, int] | None:
    """How many of how many conversations ended in the cell's outcome, before and after: of the
    pairs, the conversations that gave an outcome on both sides, which are what Prove tested; of
    every conversation where the cell is of no pairs. `None` where it does not hold the counts,
    and where its pairs are not every conversation and it does not hold a side's share of them."""
    held = [count(get(cell, key)) for key in ("events_a", "n_a", "events_b", "n_b")]
    if any(one is None for one in held) or not held[1] or not held[3]:
        return None
    pairs = count(get(cell, "pairs"))
    if pairs is not None and not pairs == held[1] == held[3]:
        shares = _shares(cell)
        if not pairs or any(one is None for one in shares):
            return None
        a, b = (Decimal(str(one)) * pairs for one in shares)
        whole_a, whole_b = int(a.to_integral_value()), int(b.to_integral_value())
        # A share of other conversations than the pairs is no whole number of them.
        if abs(a - whole_a) < Decimal("0.01") and abs(b - whole_b) < Decimal("0.01"):
            return whole_a, pairs, whole_b, pairs
    return held[0], held[1], held[2], held[3]  # type: ignore[return-value]


def _shares(cell: Any) -> list[float | int | Decimal | None]:
    """Prove's share of the pairs that ended in the cell's outcome, before and after."""
    return [number(get(get(cell, side), "value")) for side in ("share_a", "share_b")]


def rates(cell: Any) -> list[float | int | Decimal | None]:
    """The two shares that the cell's test and interval are of: of the pairs, where it has them,
    and else each side's own."""
    shares = _shares(cell)
    return [number(get(cell, key)) for key in ("rate_a", "rate_b")] if any(one is None for one in shares) else shares


def went(cell: Any) -> str | None:
    """Which way the share of a cell's conversations went, `fell` or `rose`: by its counts and,
    where it does not hold them, by Prove's `direction`."""
    held = figures(cell)
    if held is None:
        return {"lower": "fell", "higher": "rose"}.get(str(get(cell, "direction")))
    a, n_a, b, n_b = held
    return "fell" if b * n_a < a * n_b else "rose"


def moved_line(cell: Any, *, scenario: str, event: str, gloss: str = "") -> str | None:
    """The moved line, for one cell that moved: how many before and after (`figures`), and how
    sure Prove is. `scenario` and `event` are already written for the form, and `gloss` is a
    sentence on the event, where it needs one. `None` where the cell does not hold the counts."""
    held = figures(cell)
    if held is None:
        return None
    a, n_a, b, n_b = held
    line = (
        f"{scenario}: {event} {went(cell)} from {fmt('count', a)} of {fmt('count', n_a)} "
        f"to {fmt('count', b)} of {fmt('count', n_b)}.{gloss}"
    )
    sure = how_sure_label(get(cell, "q"))
    return line if sure is None else f"{line} How sure: {sure}."


def allowed(lines: Sequence[Line], *, names: Iterable[Any] = (), words: Iterable[Any] = (), numbers: Iterable[tuple[str, str]] = (),
            bounds: Iterable[tuple[str, str]] = (), also: Iterable[str] = ()) -> Allowed:
    """What the guard accepts for an answer: every number its lines
    print, every verdict word or phrase its own lines hold, and the names it was built from.
    `also` is text of the tool's own that is not printed, such as Prove's sentence."""
    texts = [line.text for line in lines]
    held_numbers = list(numbers)
    for one in (*texts, *also):
        held_numbers += numbers_in(one)
    held_words = [word for word in words if isinstance(word, str) and word in text.VERDICT_WORDS]
    held_words += verdict_words_in([*texts, *also])
    held_names = [name for name in names if isinstance(name, str) and name]
    held_names += [clean(name) for name in held_names]
    return Allowed(numbers=unique(held_numbers), verdict_words=unique(held_words), bounds=unique(bounds), names=unique(held_names))
