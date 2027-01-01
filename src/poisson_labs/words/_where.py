"""Where runs die, from a run's or a comparison's `where` answer: Trace's `where/1` for each
side, with Trace's own `steps` and, for the one conversation asked by name, its `timings`;
Trace's `compare/1` when a hazard ratio was asked; the comparison for the scenario's figure;
and a run's row and a comparison's row item for the conversation worth opening.

Every count is one of Trace's or Prove's. Trace's `cannot_say` sentences are printed as they
are. Trace's own `sentence` is not printed: it may hold the run's labels. No key that starts
with `_` is read.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from . import _text as text
from ._clean import clean
from ._found import found, mover_line
from ._lines import panel_limit
from ._numbers import fmt
from ._objects import Answer, Line, Row
from ._read import count, get, newer_version, reads, unread
from ._refs import (
    API_WHERE,
    COMPARE,
    WHERE,
    Names,
    allowed,
    cells_of,
    change_route,
    change_words,
    config_of,
    event_of,
    how_sure,
    items,
    mappings,
    moved_elsewhere,
    name_of,
    number,
    scenario_of,
    scenario_route,
    string,
    success_of,
    things,
    undeclared_line,
)
from ._verdict import catch_text, readable, unreadable

CHOSEN = ("worse", "moved", "none_moved", "baseline")


def _trace_steps(side: Any) -> list[Mapping[str, Any]]:
    """Trace's own `steps` of one side: each with its number and its counts."""
    return [step for step in mappings(get(get(side, "where"), "steps")) if count(get(step, "step")) is not None]


def _died(step: Any) -> int:
    return count(get(get(step, "ends"), "died")) or 0


def _item(side: Any, row: Any) -> tuple[Mapping[str, Any] | None, str | None]:
    """The conversation's item of Trace's `timings`, found by its `config_hash` and
    `replicate_index`; or, when Trace did not list it, Trace's `why` word."""
    timings = get(get(side, "where"), "timings")
    key = (get(row, "config_hash"), get(row, "replicate"))
    if key[0] is None or count(key[1]) is None:
        return None, None
    for item in mappings(get(timings, "items")):
        if (get(item, "config_hash"), get(item, "replicate_index")) == key:
            return item, None
    for item in mappings(get(timings, "not_listed")):
        if (get(item, "config_hash"), get(item, "replicate_index")) == key:
            return None, string(get(item, "why"))
    return None, None


def _leaf(item: Any, step: int | None) -> Mapping[str, Any] | None:
    """The conversation's leaf at a step; with no step given, its last."""
    leaves = [leaf for leaf in mappings(get(item, "steps")) if count(get(leaf, "step")) is not None]
    if step is None:
        return max(leaves, key=lambda leaf: get(leaf, "step"), default=None)
    return next((leaf for leaf in leaves if get(leaf, "step") == step), None)


def _past(low: float, high: float | None, asked: float) -> tuple[bool, bool]:
    """Whether a range's upper end is past a rise of the size asked, and its lower end past a fall
    of it, by the comparison Trace's verdict makes. An end that is open is past every size."""
    return high is None or high > asked, low <= 0 or 1 / low > asked


def _end(value: float, asked: float | None) -> str:
    """An end of a range, to two decimals. It has more where two would put it on another side of
    0, of 1 or of the size asked than Trace's own number is on, up to every digit of it."""
    def side(end: float) -> tuple[bool, ...]:
        return end > 0, end > 1, end < 1, *(() if asked is None else _past(end, end, asked))

    return next((shown for shown in (f"{value:.{places}f}" for places in range(2, 8)) if side(float(shown)) == side(value)),
                f"{Decimal(repr(value)):f}")


def _counted_way(held: Any) -> str | None:
    """Which way the failures went, by Trace's counts: fewer in the baseline than Trace expected of
    it is more often in the change. Counts that differ by the rounding of a sum are level."""
    observed, expected = (number(get(held, key)) for key in ("observed_a", "expected_a"))
    if observed is None or expected is None or observed < 0 or expected < 0:
        return None
    if math.isclose(observed, expected, rel_tol=1e-12):
        return text.COUNTS_LEVEL
    return text.FAILS_MORE if observed < expected else text.FAILS_LESS


def _none_or(held: Any, key: str, low: float, high: float) -> bool:
    """Whether a figure is absent or null, or a number from `low` to `high`."""
    value = number(get(held, key))
    return get(held, key) is None if value is None else low <= value <= high


def _range_line(held: Mapping[str, Any]) -> str | None:
    """The line of a comparison that says what decided it: the test did, the range did, or too few
    conversations did, or, where it is null, the test had nothing to go on. `None` where the
    document's parts do not go together, so that nothing is guessed."""
    phrase, decided = string(get(held, "verdict")), string(get(held, "decided_by"))
    if not _none_or(held, "p", 0, 1) or not _none_or(held, "hazard_ratio_level", 0, 1) or get(held, "hazard_ratio_level") in (0, 1):
        return None
    if phrase == "too small to tell" and get(held, "decided_by") is None:
        # With nothing to go on there is no range either.
        return text.TRACE_NO_VARIANCE if get(held, "hazard_ratio_lo") is None and get(held, "hazard_ratio_hi") is None else None
    template = text.TRACE_RANGED.get((phrase, decided))
    low, high, level, p = (number(get(held, key)) for key in ("hazard_ratio_lo", "hazard_ratio_hi", "hazard_ratio_level", "p"))
    # An upper end of null is Trace's word for none. One that is missing, or no number, is not.
    if template is None or low is None or (high is None and held.get("hazard_ratio_hi", "") is not None):
        return None
    low, high = float(low), None if high is None else float(high)
    if low < 0 or (high is not None and high < low):
        return None
    asked = size = None
    if phrase == "different":
        way = None if p is None else _counted_way(held)
        if (way == text.FAILS_MORE and high is not None and high <= 1) or (way == text.FAILS_LESS and low >= 1):
            return None
    else:
        given = number(get(held, "max_mde_hr"))
        if given is None or given <= 1:
            return None
        asked, size = float(given), f"{Decimal(str(given)).normalize():f}"       # as it was given: 1.5, and 2 for 2.0
        way = text.REACHES.get(_past(low, high, asked))
        if phrase == "no significant difference" and way is not None:
            return None
    if way is None and "{way}" in template:
        return None
    if high is None:
        said = text.RANGE_FROM.format(low=_end(low, asked) if low > 0 else "0")
    else:
        said = (text.RANGE if low > 0 else text.RANGE_FROM_0).format(low=_end(low, asked), high=_end(high, asked))
    return template.format(level="" if level is None else f"{float(level) * 100:.6g}% ", range=said, asked=size, way=way,
                           p=None if p is None else fmt("q", p))


def _trace_line(compare: Any) -> str | None:
    """Trace's comparison, in Trace's phrase and with Trace's own figures. `None` for a
    phrase that is none of Trace's three, or a document that does not hold the line's figures.

    A document that does not say what decided it is an earlier Trace's, whose limit did."""
    held = get(compare, "comparison")
    phrase = get(held, "verdict")
    if isinstance(held, Mapping) and "decided_by" in held:
        return _range_line(held)
    p, ratio, asked = (number(get(held, key)) for key in ("p", "mde_hazard_ratio", "max_mde_hr"))
    if not _none_or(held, "p", 0, 1):
        return None
    if phrase == "different":
        way = _counted_way(held)
        if way is None or p is None:
            return None
        if way == text.COUNTS_LEVEL:
            return text.TRACE_DIFFERENT_LEVEL.format(p=fmt("q", p))
        return text.TRACE_DIFFERENT.format(direction="earlier" if way == text.FAILS_MORE else "later", p=fmt("q", p))
    if phrase == "no significant difference" and p is not None and ratio is not None:
        return text.TRACE_NO_DIFFERENCE.format(p=fmt("q", p), hr=fmt("ratio", ratio))
    if phrase == "too small to tell" and ratio is not None and asked is not None:
        return text.TRACE_TOO_SMALL.format(hr=fmt("ratio", ratio), asked=fmt("ratio", asked))
    return None


def _worth_line(item: Any, why: str | None, seed: int) -> str | None:
    """How the conversation worth opening ended, the step it ended at, how long that step
    took (a change of unit, never a sum) and the kind of the span round it."""
    if item is None:
        return None if why is None else text.NOT_LISTED.format(seed=seed, why=clean(why))
    leaf = _leaf(item, None)
    template = text.WORTH.get(get(item, "end"))  # type: ignore[arg-type]
    if leaf is None or template is None:
        return None
    took = number(get(leaf, "duration_ns"))
    took_words = text.NO_END if took is None else text.TOOK.format(duration=fmt("duration", Decimal(str(took)) / Decimal(10**9)))
    line = template.format(seed=seed, step=get(leaf, "step"), took=took_words)
    parent = get(leaf, "parent_id")
    kind = next((get(one, "kind") for one in mappings(get(item, "parents")) if parent is not None and get(one, "span_id") == parent), None)
    if kind == "agent":
        line += text.INSIDE_AGENT
    elif kind in text.SPAN_KINDS:
        line += text.INSIDE.format(kind=kind)
    return line


def _pair_line(pair: Any, success: str) -> str:
    before = get(pair, "before")
    if not isinstance(before, Mapping):
        return text.PAIR_NONE
    if get(before, "outcome") == success:
        return text.PAIR_RESOLVED
    # A row holds the name of the step it ended at. The step is said only where the row holds
    # its number: a name is never put in the line.
    at = count(get(before, "ended_at"))
    return text.PAIR_NOT if at is None else text.PAIR_NOT_AT.format(step=at)


def where(doc: Any, *, comparison: Any = None, chosen: str | None = None, worth: Any = None, scenario: str | None = None,
          names: bool = True) -> Answer:
    """The answer to "where do my runs die": the step most of the conversations that did not
    resolve ended at, the baseline beside it, the scenario's figure, Trace's comparison, what
    Trace cannot say, and one conversation worth opening.

    `doc` is a run's `where` answer, or a comparison's (a change, whose side read is the
    change's), in the named form. `comparison` is the comparison's document. `chosen` says the
    caller chose the scenario by rule: `worse`, `moved`, `none_moved` or `baseline`. `worth` is
    `{"row": the run's row, "pair": the comparison's row item or None}`. `scenario` is the
    scenario read, or `None` for the whole run."""
    if not reads(doc, API_WHERE):
        return newer_version()
    on_change = isinstance(get(doc, "after"), Mapping)
    side = get(doc, "after") if on_change else doc
    before = get(doc, "before") if on_change else None
    compare = get(doc, "compare") if on_change else None
    for held in (side, before):
        if isinstance(get(held, "where"), Mapping) and not reads(get(held, "where"), WHERE):
            return unread(get(held, "where"), WHERE)
    if comparison is not None and not readable(comparison):
        return unreadable(comparison)
    trace_line = None
    if isinstance(compare, Mapping):
        if not reads(compare, COMPARE):
            return unread(compare, COMPARE)
        trace_line = _trace_line(compare)
        if trace_line is None:
            return newer_version()
    scenario = scenario if isinstance(scenario, str) and scenario else None
    write = Names(names)
    ran = string(get(doc, "ran"))
    row = get(worth, "row")
    seed = count(get(row, "seed"))
    lines: list[Line] = []
    # The guard reads "1.5-fold" as a name, so the size Trace's line says is one the answer holds.
    held_names: list[Any] = [scenario, *(word for word in (trace_line or "").split() if word.endswith("-fold"))]
    said_words: list[Any] = []
    rows: tuple[Row, ...] = ()
    next_: str | None = None

    def who() -> str:
        return text.THIS_RUN if scenario is None else write.scenario(scenario)

    # 1. The choice, only when the caller chose by rule.
    if chosen in CHOSEN and (scenario is not None or chosen in ("none_moved", "baseline")):
        said = text.CHOSEN[chosen].format(scenario=who(), change=change_words(comparison))
        event = event_of(get(comparison, "prove"))[0]
        if chosen == "none_moved" and event is not None and moved_elsewhere(get(comparison, "prove")):
            said = text.NONE_MOVED_ON.format(event=write.outcome(event), change=change_words(comparison))
            held_names.append(event)
        lines.append(Line(text=said, tool=None, about="chosen"))

    def done() -> Answer:
        if comparison is not None:
            open_ = scenario_route(scenario) if names and scenario is not None else change_route(comparison, names)
        else:
            open_ = scenario_route(scenario) if names and scenario is not None else text.OPEN_CHANGES
        return Answer(kind="where", word="ended", label=None, lines=tuple(lines), rows=rows, next=next_, open=open_,
                      more=text.MORE_STATS if names and on_change else None, ran=ran,
                      allowed=allowed(lines, names=held_names, words=said_words), refs=write.refs)  # fmt: skip

    # No steps captured: the one line, and the setting that turns capture on.
    if get(side, "captured") is False:
        next_ = string(get(side, "setting"))
        lines.append(Line(text=text.NO_STEPS, tool=text.TRACE, about="no_steps", next=next_))
        return done()

    # 2. The step: the one with the most conversations that ended there without resolving, the
    #    earliest on a tie, from Trace's own `steps`.
    steps = _trace_steps(side)
    n = sum(_died(step) for step in steps)
    if not steps and not isinstance(get(side, "where"), Mapping):
        return done()
    if n == 0:
        lines.append(Line(text=text.NOBODY.format(scenario=who()), tool=text.TRACE, about="step"))
        return done()
    at = max(steps, key=lambda step: (_died(step), -get(step, "step")))
    step = get(at, "step")
    item, why = _item(side, row) if seed is not None else (None, None)
    # The name is the server's own `steps[]` item for that step, which counts from 0 where
    # Trace counts from 1. The kind is the leaf's at that step in the conversation
    # worth opening; a handoff between agents has Trace's own word in place of its kind's.
    name = next((string(get(one, "name")) for one in mappings(get(side, "steps")) if get(one, "step") == step - 1), None)
    leaf = _leaf(item, step)
    named_handoff = name is not None and (name == text.HANDOFF or (name.startswith(text.HANDOFF_TO) and len(name) > len(text.HANDOFF_TO)))
    handoff = leaf is not None and (get(leaf, "label") == text.HANDOFF or (get(leaf, "kind") == "tool" and named_handoff))
    kind = None if leaf is None else text.HANDOFF if handoff else text.KIND_WORDS.get(get(leaf, "kind"), text.KIND_OTHER)  # type: ignore[arg-type]
    said = text.STEP.format(died=fmt("count", _died(at)), conversations=things(n, "conversation", "conversations"), scenario=who(), step=step)
    if name is not None:
        held_names.append(name)
        # A handoff whose name already opens with the word is said by its name alone.
        template = text.STEP_NAMED_REF if not names else text.STEP_ITSELF if handoff and named_handoff else text.STEP_NAMED
        said += template.format(name=write.step(name), kind=kind or text.KIND_OTHER)
    elif kind is not None:
        said += text.STEP_KIND.format(kind=kind)
    else:
        said += "."
    lines.append(Line(text=said, tool=text.TRACE, about="step"))

    # 3. The baseline beside it: each figure that side's own `steps` value. A step the baseline
    #    never reached is Trace's 0.
    if on_change and isinstance(get(before, "where"), Mapping):
        beside = next((one for one in _trace_steps(before) if get(one, "step") == step), None)
        lines.append(Line(text=text.BESIDE.format(step=step, after=fmt("count", count(get(at, "reached")) or 0),
                                                  before=fmt("count", count(get(beside, "reached")) or 0),
                                                  died=fmt("count", _died(beside))), tool=text.TRACE, about="before"))  # fmt: skip

    # 4. The scenario's figure: its moved line, on the outcome it moved on, or what Prove could
    #    catch in it; for the whole run, the run's limit; on a run with no comparison, that there
    #    is no figure. It moved where Prove counts the move, as in the verdict's own lines.
    if comparison is not None:
        event, panel = event_of(get(comparison, "prove"))
        held = found(get(comparison, "prove"))
        moves = [one for one in held.told if one.scenario == scenario]
        figures_said = [(one, said_move) for one, said_move in ((one, mover_line(one, write)) for one in moves) if said_move is not None]
        if scenario is None:
            said_limit = panel_limit(panel, scenario=write.scenario, axes=held.axes)
            if said_limit is not None:
                lines.append(Line(text=said_limit, tool=text.PROVE, about="limit"))
        for one, said_move in figures_said:
            held_names += [one.event, one.name]
            said_words += [one.way, how_sure(get(one.cell, "q"))]
            lines.append(Line(text=said_move, tool=text.PROVE, about="figure"))
        # Each configuration of the scenario that did not move has its own line.
        told = {config_of(one.cell) for one, _ in figures_said}
        for cell in cells_of(panel) if event is not None and scenario is not None else ():
            if scenario_of(cell) != scenario or config_of(cell) in told:
                continue
            name = name_of(cell, held.axes) or scenario
            held_names += [event, name]
            said_words += [get(cell, "verdict"), how_sure(get(cell, "q"))]
            figure = catch_text(cell, scenario=write.scenario(name), event=write.outcome(str(event)))
            lines.append(Line(text=figure, tool=text.PROVE, about="figure"))
        # The line says which outcome is counted, so it is not said beside counts of another.
        undeclared = undeclared_line(get(comparison, "prove"), write) if all(one.event == event for one, _ in figures_said) else None
        if undeclared is not None:
            lines.append(Line(text=undeclared, tool=text.PROVE, about="no_success"))
            held_names.append(event)
    elif scenario is not None:
        lines.append(Line(text=catch_text(None, scenario=write.scenario(scenario), event=""), tool=text.PROVE, about="figure"))

    # 5. Trace's comparison, on a change only: its line, or that it was not asked.
    if on_change:
        compare_why = get(get(doc, "compare_not_read"), "reason")
        lines.append(Line(text=trace_line or (text.TRACE_NOT_COMPARED if compare_why == "trace_refused" else text.NOT_ASKED), tool=text.TRACE,
                          about="trace_comparison"))

    # 6. What Trace cannot say: each sentence as it is, in Trace's order.
    for sentence in items(get(get(side, "where"), "cannot_say")):
        if isinstance(sentence, str) and sentence:
            lines.append(Line(text=clean(sentence), tool=text.TRACE, about="cannot_say"))

    # 7. The conversation worth opening, and on a change its pair.
    if seed is not None:
        worth_line = _worth_line(item, why, seed)
        if worth_line is not None:
            lines.append(Line(text=worth_line, tool=text.TRACE, about="worth"))
            if on_change:
                lines.append(Line(text=_pair_line(get(worth, "pair"), success_of(get(comparison, "prove")) or text.RESOLVED), tool=None, about="pair"))
        if names:
            rows = (Row(label=text.WORTH_ROW, values=(f"seed {seed}",)),)
        elif scenario is not None:
            next_ = text.NEXT_EVIDENCE_REF.format(scenario=write.scenario(scenario), seed=seed)
    return done()


def where_not_ready(*, scenario: str | None, run: str | None = None, names: bool = True) -> Answer:
    """What `/where` and `where_runs_die` say when Trace cannot look at the one scenario asked:
    the server refused the read because the run holds several scenarios and Trace has no way to
    read one of them. The answer is not ready, and says so in plain words; the next line offers
    the reading of the whole run, named as the whole run. Nothing is read, so nothing is passed
    off as one scenario's result.

    `run` is the run whose whole-run reading is offered. In the chat's form `next` is the
    command for it; in the reference form the run's name is data, and `next` says which tool
    reads it."""
    write = Names(names)
    lines = [Line(text=text.NOT_READY.format(scenario=write.scenario(scenario) if scenario else text.THIS_RUN), tool=None, about="not_ready"),
             Line(text=text.WHOLE_RUN, tool=None, about="whole_run")]
    next_: str | None = None
    if run:
        next_ = text.NEXT_WHOLE_RUN.format(run=clean(run)) if names else text.NEXT_WHOLE_RUN_REF
    return Answer(kind="where", word=text.NOT_READY_WORD, label=None, lines=tuple(lines), rows=(), next=next_,
                  open=scenario_route(scenario) if names and scenario else text.OPEN_CHANGES, more=None, ran=None,
                  allowed=allowed(lines, names=(scenario, run)), refs=write.refs)  # fmt: skip


__all__ = ["scenario_of", "where", "where_not_ready"]
