"""An experiment's words: its plan's lines, and its answer.

An experiment runs the same scenarios on two sides, `a` and `b`, in one job, and Prove compares
the two fresh runs. The plan's lines say what would run. The answer leads with Prove's own
verdict word and names both sides, side `a` first on the row that says what is compared and in
every count; no line says which side to take. Every count and the limit are read from Prove's
`poisson-prove.diff/1` document, through the one formatter.

The question a person typed is data. It is shown as a quoted label, cut at 200 characters, and
is never part of a sentence: no line reads a word or a number out of it.

Only pure functions and strings: nothing here reads a file, the clock or the network.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from . import _measure as measures
from . import _plan as plan_words
from . import _text as text
from ._clean import clean, slot
from ._fix import WHERE, money, points_asked
from ._lines import panel_limit
from ._numbers import fmt, points_up
from ._objects import NOTHING_ALLOWED, Allowed, Answer, Line, Row
from ._read import count, get, newer_version, reads
from ._refs import DIFF, Names, allowed, cells_of, event_of, how_sure, items, moved, moved_line, number, scenario_of, string, things, undeclared_line

PLAN = "poisson.api.plan/1"
EXPERIMENT = "poisson.api.experiment/1"
SWEEP = "poisson-prove.sweep/1"
KIND = "experiment"

# --- the reason words' sentences, fixed text --------------------------------------------------------

REASONS: Mapping[str, str] = {
    "no_detectable_change": "An experiment needs the size of change it has to be able to see. Give it in points with --detect.",
    "size_not_worked_out": "Prove did not give the number of conversations this experiment needs, so the size is not worked out.",
    "unknown_scenario": "A scenario you named is not in poisson.toml.",
    "no_scenario_reaches": "No scenario reaches that part, so there is nothing to simulate.",
    "arm_not_for_experiment": "A replayed run cannot be one side of an experiment.",
    "same_arms": "The two sides are the same, so there is nothing to compare.",
}

# --- the arms' labels -------------------------------------------------------------------------------

WORKING_TREE = "your working tree"
CODE_AT = "the code at {ref}"
MODEL = "the model {model}"
LOCAL_MODEL = "the local model {model}"
#: The same, where a name is written as a reference: the reference says what kind of thing it is.
LOCAL_REF = "local {model}"

# --- the plan's lines -------------------------------------------------------------------------------

PLAN_LINE = "an experiment on {system}, 2 × {n} conversations, {estimate}, cap {cap}"
PLAN_LINE_NO_COUNT = "an experiment on {system}, {estimate}, cap {cap}"
PLAN_LINE_NO_CAP = "no cap"
PLAN_NOT_READY = "This experiment is not ready to run."
NOT_PRICED = "not priced"
ASKED_CUT = 200
COMPARES = "{a} against {b}, side by side"
SCENARIOS_REACH = "{n} that {reach} {part}, or whose reach is not known"
#: The same where a kept plan leaves out one whose reach is not known.
SCENARIOS_REACH_ALONE = "{n} that {reach} {part}"
SCENARIOS_NAMED = "{n} that you named"
SCENARIOS_EVERY = "{n} in poisson.toml, every one"
CAN_SEE = "a change of {points} {unit}, as you asked"
CALLS = "the system's model, the simulated customer's model"
CALLS_WITH = "the system's model, {models}, the simulated customer's model"

# --- the answer -------------------------------------------------------------------------------------

#: The lead for each of Prove's eight words. The two with no change name the sides with
#: `between`, side `a` first, so neither side is read as the one the other is measured against.
WITH = " with {b} than with {a}"
BETWEEN = " between {a} and {b}"
TOO_SMALL = ", and this run was too small to tell"
STOPPED = "Stopped at the cap while the second side ran. There is no verdict."


def asked(question: Any) -> str | None:
    """A question as a quoted label: whole up to 200 characters, cut there with an ellipsis
    past that. `None` where there is no question."""
    if not isinstance(question, str) or not question:
        return None
    held = question if len(question) <= ASKED_CUT else question[:ASKED_CUT] + "…"
    return f'"{clean(held)}"'


class _Write(Names):
    """The name slots of an experiment's lines: a model's and a ref's, beside the ones every
    answer has."""

    def model(self, name: str) -> str:
        return self._write("model", name)

    def ref(self, name: str) -> str:
        return self._write("ref", name)


def arm_label(arm: Any, write: _Write) -> str | None:
    """One side's label, in the arm's own words. `None` for an arm that is not one of the four
    an experiment takes."""
    kind = get(arm, "kind")
    if kind == "working_tree":
        return WORKING_TREE
    if kind == "ref" and string(get(arm, "ref")):
        return CODE_AT.format(ref=write.ref(str(get(arm, "ref"))))
    model = string(get(arm, "model"))
    if kind == "model" and model:
        return MODEL.format(model=write.model(model)) if write.names else write.model(model)
    if kind == "local" and model:
        return LOCAL_MODEL.format(model=write.model(model)) if write.names else LOCAL_REF.format(model=write.model(model))
    return None


def _arm_names(*arms: Any) -> list[str]:
    return [held for arm in arms for held in (string(get(arm, "ref")), string(get(arm, "model"))) if held]


def _ran(value: Any) -> str | None:
    if isinstance(value, str):
        return clean(value) or None
    return " · ".join(clean(one) for one in items(value) if isinstance(one, str)) or None


# --- the plan ---------------------------------------------------------------------------------------


def plan(plan: Any, *, names: bool = True) -> Answer:  # noqa: A002 - the one name every plan's lines are asked by
    """An experiment plan's lines: the plan line, then one row for each thing the plan says, in
    order `asked`, `compares`, `scenarios`, `leaves out`, `can see`, `calls`, `measured`, `where`. A
    plan that is not ready says its reason's sentence and its next step, and none of these rows."""
    if not reads(plan, PLAN) or get(plan, "kind") != KIND:
        return newer_version()
    write = _Write(names)
    block = get(plan, "experiment")
    system = string(get(plan, "system"))
    where = WHERE.get(get(plan, "where"), WHERE["this_machine"])
    said_ran = _ran(get(plan, "ran"))
    arms = get(block, "arms")
    a, b = get(arms, "a"), get(arms, "b")
    question = string(get(block, "question"))
    held_names: list[Any] = [system, *_arm_names(a, b)]

    not_ready = get(plan, "not_ready")
    if get(plan, "ready") is not True or isinstance(not_ready, Mapping):
        lines = [Line(text=PLAN_NOT_READY, tool=None, about="not_ready")]
        sentence = string(get(not_ready, "sentence"))
        not_seen, part = plan_words.figures(plan), string(get(plan, "from_node"))
        if get(not_ready, "reason") == "no_scenario_reaches" and not_seen is not None and part is not None:
            # The server's sentence names the part. It is written again here, where a name may be a reference.
            sentence = plan_words.no_scenario_reaches(not_seen, write.step(part))
            held_names.append(part)
        if sentence is not None:
            lines.append(Line(text=clean(sentence), tool=None, about="reason"))
        named = [one for one in items(get(not_ready, "names")) if isinstance(one, str)]
        rows = [Row(label="named", values=tuple(clean(one) for one in named))] if named and names else []
        # A plan that is not measured names the smoke that measures it, with no scenario's name.
        next_ = measures.smoke_next(not_ready) or string(get(not_ready, "next"))
        return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=next_ if names else None,
                      open=None, more=None, ran=said_ran, allowed=allowed(lines, names=[*held_names, *named]), refs=write.refs)

    sides = get(plan, "sides")
    side = get(sides, "a")
    rollouts = count(get(get(side, "plan"), "rollouts")) if reads(side, SWEEP) else None
    estimate = money(get(plan, "estimate_usd"))
    cap = money(get(plan, "cap_usd"))
    figures = {"system": write.system(system) if system else "", "estimate": NOT_PRICED if estimate is None else f"~{estimate}",
               "cap": cap or PLAN_LINE_NO_CAP}
    first = PLAN_LINE_NO_COUNT.format(**figures) if rollouts is None else PLAN_LINE.format(n=fmt("count", rollouts), **figures)
    lines = [Line(text=first, tool=None, about="plan")]

    rows: list[Row] = []
    shown = asked(question) if names else None
    if shown is not None:
        rows.append(Row(label="asked", values=(shown,)))
    label_a, label_b = arm_label(a, write), arm_label(b, write)
    if label_a is not None and label_b is not None:
        rows.append(Row(label="compares", values=(COMPARES.format(a=label_a, b=label_b),)))
    scenarios = [one for one in items(get(block, "scenarios")) if isinstance(one, str)]
    held_names += scenarios
    part = string(get(plan, "from_node"))
    n = fmt("count", len(scenarios))
    if part is not None:
        held_names.append(part)
        alone = any(get(one, "outcome") == "unknown" for one in items(get(plan, "leaves_out")))
        said = (SCENARIOS_REACH_ALONE if alone else SCENARIOS_REACH).format(n=n, reach="reaches" if len(scenarios) == 1 else "reach",
                                                                          part=write.step(part))
    elif items(get(plan, "scenarios")):
        said = SCENARIOS_NAMED.format(n=n)
    else:
        said = SCENARIOS_EVERY.format(n=n)
    rows.append(Row(label="scenarios", values=(said,)))
    left_out = plan_words.reach_line(plan, plan_words.IN_CHAT, part=write.step(part)) if part is not None else None
    if left_out is not None:
        rows.append(Row(label="leaves out", values=(left_out,)))
    points = points_asked(get(block, "max_mde"))
    if points is not None:
        rows.append(Row(label="can see", values=(CAN_SEE.format(points=points, unit="point" if points == "1" else "points"),)))
    swapped = list(dict.fromkeys(str(get(arm, "model")) for arm in (a, b) if get(arm, "kind") in ("model", "local") and string(get(arm, "model"))))
    rows.append(Row(label="calls", values=(CALLS_WITH.format(models=", ".join(write.model(one) for one in swapped)) if swapped else CALLS,)))
    measured = measures.row(plan)
    if measured is not None:
        rows.append(Row(label="measured", values=(measured,)))
    rows.append(Row(label="where", values=(where,)))
    return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=None, open=None, more=None,
                  ran=said_ran, allowed=allowed(lines, names=held_names), refs=write.refs)


# --- the answer -------------------------------------------------------------------------------------


def read(record: Any) -> bool:
    """Whether an experiment's record is one this version reads an answer from: the contract's
    record, which the server read out, with Prove's `diff/1` inside it and one of Prove's eight
    words."""
    return (reads(record, EXPERIMENT) and get(record, "not_read") is None and reads(get(record, "prove"), DIFF)
            and get(record, "verdict") in text.PROVE_VERDICTS)


def experiment(record: Any, *, names: bool = True) -> Answer:
    """The answer of an experiment, from its record: the question as a quoted label when there
    is one, then Prove's verdict line with both sides' labels, a line for each scenario that
    moved with side `a`'s count first, the others, and the limit. With `names=False` every name
    slot is a reference, the names are in `refs`, and the question is left out: it is data.

    A record in a schema this version does not read gives the newer-version line. So does a
    record whose Prove document the server did not read out, with no verdict word. An experiment
    the cap stopped has the word `stopped` and no verdict word."""
    if not reads(record, EXPERIMENT):
        return newer_version()
    write = _Write(names)
    label = asked(get(record, "question")) if names else None
    ran = _ran(get(record, "ran"))
    arms = get(record, "arms")
    a, b = get(arms, "a"), get(arms, "b")

    if get(record, "stopped") == "cap":
        return Answer(kind="experiment", word="stopped", label=label, lines=(Line(text=STOPPED, tool=None, about="stopped"),), rows=(),
                      next=None, open=None, more=None, ran=ran, allowed=NOTHING_ALLOWED)
    if not read(record):
        # Prove's document is not one this version reads, or its word is not one of Prove's
        # eight: no word, no lead and no count are said of it.
        return Answer(kind="experiment", word=None, label=label, lines=(_not_read_line(get(record, "not_read")),),
                      rows=(), next=None, open=None, more=None, ran=ran, allowed=NOTHING_ALLOWED)

    word = get(record, "verdict")
    prove = get(record, "prove")
    event, panel = event_of(prove)
    counts = {key: count(get(panel, key)) for key in ("n_safer", "n_worse", "n_unchanged", "n_higher", "n_lower")}
    c = {key: None if value is None else fmt("count", value) for key, value in counts.items()}

    def total(keys: tuple[str, ...]) -> int | None:
        held = [counts[key] for key in keys]
        return None if any(one is None for one in held) else sum(held)  # type: ignore[arg-type]

    kinded = total(("n_safer", "n_worse", "n_unchanged"))
    n = kinded if kinded is not None else total(("n_higher", "n_lower", "n_unchanged"))
    scenarios = None if n is None else things(n, "scenario", "scenarios")
    label_a, label_b = arm_label(a, write), arm_label(b, write)

    first = None
    if scenarios is not None and label_a is not None and label_b is not None:
        than = WITH.format(a=label_a, b=label_b)
        between = BETWEEN.format(a=label_a, b=label_b)
        # A count of 0 is never said: the word is for every outcome Prove compared, the counts one's.
        if word == "worse" and counts["n_worse"]:
            first = f"{c['n_worse']} of {scenarios} got worse{than}"
        elif word == "safer" and counts["n_safer"]:
            first = f"{c['n_safer']} of {scenarios} got safer{than}"
        elif word == "trade" and counts["n_worse"] and counts["n_safer"] == 0:
            first = f"{c['n_worse']} of {scenarios} got worse{than}"
        elif word == "trade" and counts["n_worse"] and counts["n_safer"]:
            first = f"{c['n_worse']} of {scenarios} got worse and {c['n_safer']} got safer{than}"
        elif word == "no significant change":
            first = f"{scenarios} showed no significant change{between}"
        elif word == "too small to tell":
            first = f"{scenarios} showed no significant change{between}{TOO_SMALL}"
        elif word == "higher" and c["n_higher"] and event:
            first = f"{c['n_higher']} of {scenarios} had a higher {write.outcome(event)} rate{than}"
        elif word == "lower" and c["n_lower"] and event:
            first = f"{c['n_lower']} of {scenarios} had a lower {write.outcome(event)} rate{than}"
        elif word == "mixed" and c["n_higher"] and c["n_lower"] and event:
            first = f"{c['n_higher']} of {scenarios} had a higher {write.outcome(event)} rate and {c['n_lower']} a lower one{than}"

    # One line for each scenario that moved, in Prove's order of the cells, side `a`'s count first.
    numbers: list[tuple[str, str]] = []
    held_names: list[Any] = [event, *_arm_names(a, b)]
    said_words: list[Any] = [word]
    bounds: list[tuple[str, str]] = []
    moved_lines: list[str] = []
    moved_names: list[str] = []
    cap = 8
    for cell in cells_of(panel):
        scenario = scenario_of(cell)
        held_names.append(scenario)
        said_words += [get(cell, "verdict"), how_sure(get(cell, "q"))]
        numbers += [(fmt("count", one), "count") for one in (count(get(cell, key)) for key in ("events_a", "n_a", "events_b", "n_b")) if one is not None]
        q = number(get(cell, "q"))
        if q is not None:
            numbers.append((fmt("q", q), "q"))
        if scenario is None or not moved(cell) or not event:
            continue
        if len(moved_names) >= cap:
            # Past the eighth it is counted, and neither written nor referred to.
            if moved_line(cell, scenario="", event="") is not None:
                moved_names.append(scenario)
            continue
        line = moved_line(cell, scenario=write.scenario(scenario), event=write.outcome(event))
        if line is not None:
            moved_lines.append(line)
            moved_names.append(scenario)

    lines: list[Line] = [] if first is None else [Line(text=first, tool=text.PROVE, about="verdict")]
    undeclared = None if first is not None and word in text.NAMES_ITS_EVENT else undeclared_line(prove, write)
    if undeclared is not None:
        lines.append(Line(text=undeclared, tool=text.PROVE, about="no_success"))
    lines += [Line(text=line, tool=text.PROVE, about="moved") for line in moved_lines]
    if len(moved_names) > cap:
        more = text.MORE_MOVED if names else text.MORE_MOVED_REF
        lines.append(Line(text=more.format(n=fmt("count", len(moved_names) - cap)), tool=text.PROVE, about="more_moved"))
    if moved_names and counts["n_unchanged"]:
        lines.append(Line(text=text.OTHERS.format(n=c["n_unchanged"]), tool=text.PROVE, about="others"))
    # The limit, said of an experiment. It leads when the run was too small to tell.
    said_limit = panel_limit(panel, of="experiment", scenario=write.scenario)
    if said_limit is not None:
        held = get(panel, "max_mde_unchanged")
        limit = Line(text=said_limit, tool=text.PROVE, about="limit")
        if held is not None:
            bounds.append((points_up(held), "limit"))
            numbers.append((points_up(held), "points"))
        lines.insert(0, limit) if word == "too small to tell" else lines.append(limit)

    numbers += [(printed, "count") for printed in c.values() if printed is not None]
    sentence = string(get(record, "sentence"))
    held_allowed: Allowed = allowed(lines, names=held_names, words=said_words, numbers=numbers, bounds=bounds, also=[sentence] if sentence else ())
    return Answer(kind="experiment", word=word, label=label, lines=tuple(lines), rows=(), next=None, open=None,
                  more=text.MORE_STATS if names else None, ran=ran, allowed=held_allowed, refs=write.refs)


__all__ = ["REASONS", "arm_label", "asked", "experiment", "plan", "slot"]


def _not_read_line(not_read: Any) -> Line:
    """The line for an experiment whose Prove document was not read: for a newer `diff`
    document (`tool_too_new`) the one sentence that names both ids and pins Prove back, the
    server's when it gave one; for anything else the newer-version line."""
    from . import _too_new

    if get(not_read, "reason") == _too_new.REASON:
        given = get(not_read, "sentence")
        said = given if isinstance(given, str) and given and clean(given) == given else _too_new.sentence(get(not_read, "found"), DIFF)
        if said is not None:
            return Line(text=said, tool=None, about="tool_too_new")
    return Line(text=text.NEWER_VERSION, tool=None, about="newer_version")
