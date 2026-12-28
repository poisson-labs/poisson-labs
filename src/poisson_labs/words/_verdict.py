"""A verdict, nothing measured, the baseline, a scenario's figure and the statistics, from the
contract's comparison document with Prove's `diff/1` inside it, the comparison's check, the
system's baseline and one of the listed systems.

Every count is one of Prove's: nothing is added up from cells that Prove did not add up, and a
line whose figures the document does not hold is left out, never filled in.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from . import _text as text
from ._clean import clean, slot
from ._lines import panel_limit
from ._numbers import fmt, points_up
from ._objects import NOTHING_ALLOWED, Allowed, Answer, Line, Row
from ._read import count, get, marked, newer_version, reads, unread
from ._refs import (
    API_CHECK,
    BASELINE,
    CHECK,
    COMPARISON,
    DIFF,
    Names,
    allowed,
    cells_of,
    change_number,
    change_route,
    event_of,
    how_sure,
    items,
    moved,
    moved_line,
    number,
    scenario_of,
    string,
    things,
    undeclared_line,
)

MOVED_CAP = 8
KINDED = ("n_safer", "n_worse", "n_unchanged")
KINDLESS = ("n_higher", "n_lower", "n_unchanged")
LIMIT_KEYS = ("mde", "mde_rise", "mde_fall", "mde_rise_note", "mde_fall_note")


def readable(comparison: Any) -> bool:
    """Whether a comparison is one this version reads a verdict from: the contract's document,
    which the server read out, with Prove's `diff/1` inside it and one of Prove's eight words."""
    return (
        reads(comparison, COMPARISON)
        and get(comparison, "not_read") is None
        and reads(get(comparison, "prove"), DIFF)
        and get(comparison, "verdict") in text.PROVE_VERDICTS
    )


def unreadable(comparison: Any) -> Answer:
    """The answer for a comparison `readable` refuses: the sentence that pins Prove back when
    the server marked it `tool_too_new` or its `diff` document is at a higher major than this
    version reads, and the newer-version line for anything else."""
    if not reads(comparison, COMPARISON):
        return newer_version()
    if get(comparison, "not_read") is not None:
        return marked(get(comparison, "not_read"), DIFF)
    if not reads(get(comparison, "prove"), DIFF):
        return unread(get(comparison, "prove"), DIFF)
    return newer_version()


def _ran(comparison: Any) -> str | None:
    return string(get(comparison, "ran"))


def _stopped(comparison: Mapping[str, Any], names: bool) -> Answer:
    """Stopped by the cap: the word `stopped` and no verdict word anywhere. The
    line needs the conversations planned and the cap, which contract 1.1 does not carry; it is
    printed when the comparison holds them."""
    label = string(get(comparison, "label")) if names else None
    tested = get(comparison, "tested")
    done, planned = count(get(tested, "conversations")), count(get(tested, "planned"))
    spent, cap = get(tested, "cost_usd"), get(tested, "cap_usd")
    lines: list[Line] = []
    if done is not None and planned is not None and _money(spent) and _money(cap):
        said = text.STOPPED.format(k=fmt("count", done), N=things(planned, "conversation", "conversations"), spent=_money(spent), cap=_money(cap))
        lines.append(Line(text=said, tool=text.PROVE, about="stopped"))
    # Which change it was, what was simulated before the cap and who started it are still true
    # of it, and none of them is a verdict.
    measured, measured_names = _measured(comparison)
    for about, said_line in (("measured", measured), ("tested", _tested(comparison)), ("started", started_line(get(comparison, "started")))):
        if said_line is not None:
            lines.append(Line(text=said_line, tool=None, about=about))
    held = allowed(lines, names=(label, *measured_names))
    return Answer(kind="stopped", word="stopped", label=label, lines=tuple(lines), rows=(), next=None, open=change_route(comparison, names),
                  more=None, ran=_ran(comparison),
                  allowed=Allowed(numbers=held.numbers, verdict_words=(), bounds=(), names=held.names))  # fmt: skip


def _money(value: Any) -> str | None:
    if isinstance(value, str):
        return fmt("money", value) if value else None
    return None if number(value) is None else fmt("money", value)


def _measured(comparison: Mapping[str, Any]) -> tuple[str | None, list[str]]:
    """The measured line: the change's number, when it was measured (the comparison's
    `created_at` as given) and the commit the change's run ran on."""
    at = string(get(comparison, "created_at"))
    if at is None:
        return None, []
    held = change_number(get(comparison, "name"))
    line = text.MEASURED_NO_NUMBER.format(at=slot(at)) if held is None else text.MEASURED.format(number=held, at=slot(at))
    names = [at] if held is None else [at, f"#{held}"]
    commit = get(get(get(comparison, "runs"), "after"), "commit")
    sha = string(get(commit, "sha"))
    if sha is None:
        return line + text.NO_COMMIT, names
    short = clean(sha)[:7]
    return line + (text.ON_COMMIT_DIRTY if get(commit, "dirty") is True else text.ON_COMMIT).format(short=short), [*names, short]


def _tested(comparison: Mapping[str, Any]) -> str | None:
    """The tested line. A cost that is not recorded reads so, never `$0`."""
    tested = get(comparison, "tested")
    conversations = count(get(tested, "conversations"))
    if conversations is None:
        return None
    said = things(conversations, "conversation", "conversations")
    cost = _money(get(tested, "cost_usd"))
    return text.TESTED_NO_COST.format(conversations=said) if cost is None else text.TESTED.format(conversations=said, cost=cost)


def started_line(started: Any) -> str | None:
    """Who or what started it, from the kind of starter and the client word. A person's
    name, a plan's name and an id are never read into it. A starter the table does not have
    gives no line: it is not guessed."""
    if started is None:
        return text.NOT_RECORDED
    by = get(get(started, "by"), "id")
    client = get(started, "client")
    if by in text.MAKERS:
        line = text.STARTED.get((by, None))
    elif isinstance(by, str) and isinstance(client, str):
        line = text.STARTED.get(("person", client))
    else:
        line = None
    if line is None:
        return None
    return line + (text.FROM_A_PLAN if get(started, "plan") is not None else "") + "."


def _check(check: Any) -> str | None:
    """The check line, only when a `fail_on` is given and Prove's check says whether it passes.
    The `fail_on` is the repo's list, or the one word Prove's own document holds."""
    fail_on = get(check, "fail_on")
    if not (items(fail_on) or (isinstance(fail_on, str) and fail_on)):
        return None
    passed = get(get(check, "check"), "passed")
    if not isinstance(passed, bool):
        return None
    return text.CHECK_HOLDS if passed else text.CHECK_FAILS


def _let_through(comparison: Any, prove: Any) -> str | None:
    """The demo's line beside the limit: Prove's default, and the size this demo's design was
    let through at. Said only of a demo system's comparison (`demo.replicates`), and only where
    Prove's own document says the setting was recorded with both runs."""
    from ._demo import let_through

    demo = get(comparison, "demo")
    if not isinstance(demo, Mapping) or get(prove, "threshold_source") != "recorded":
        return None
    return let_through(get(prove, "threshold"), get(demo, "replicates"))


def verdict(comparison: Mapping[str, Any], *, names: bool = True, check: Any = None, flips: Any = None) -> Answer:
    """The answer for one comparison: the verdict line for Prove's word, a line for each
    scenario that moved, the others, the limit, what was not run or not compared; then when it
    was measured, what was simulated, who started it and whether Prove's check fails on it.

    `check` is the comparison's check. `flips` is the comparison's rows, and adds no line. With
    `names=False` every name slot is a reference and the names are in `refs`.

    A document in a schema this version does not read, a comparison the server did not read out,
    or a verdict word that is not one of Prove's eight, gives no verdict word: for a document of
    Prove's at a higher major than this version reads, the sentence that pins Prove back; for
    anything else, the newer-version line."""
    del flips
    if not reads(comparison, COMPARISON):
        return newer_version()
    if get(comparison, "not_read") is not None:
        return marked(get(comparison, "not_read"), DIFF)
    ran = _ran(comparison)
    if get(comparison, "stopped") == "cap":
        return _stopped(comparison, names)
    prove = get(comparison, "prove")
    if not reads(prove, DIFF):
        return unread(prove, DIFF)
    if isinstance(check, Mapping):
        if not reads(check, API_CHECK):
            return newer_version(ran=ran)
        if not (get(check, "check") is None or reads(get(check, "check"), CHECK)):
            return unread(get(check, "check"), CHECK, ran=ran)
    word = get(comparison, "verdict")
    if word not in text.PROVE_VERDICTS:
        return newer_version(ran=ran)

    write = Names(names)
    label = string(get(comparison, "label"))
    event, panel = event_of(prove)
    counts = {key: count(get(panel, key)) for key in (*KINDED, "n_higher", "n_lower")}
    after = f' after "{slot(label)}"' if label and names else ""
    numbers: list[tuple[str, str]] = []
    held_names: list[Any] = [label, event]
    said_words: list[Any] = [word]
    bounds: list[tuple[str, str]] = []

    def total(keys: tuple[str, ...]) -> int | None:
        held = [counts[key] for key in keys]
        return None if any(one is None for one in held) else sum(held)  # type: ignore[arg-type]

    n = total(KINDED) if total(KINDED) is not None else total(KINDLESS)
    scenarios = None if n is None else things(n, "scenario", "scenarios")
    c = {key: None if value is None else fmt("count", value) for key, value in counts.items()}

    # --- the verdict line. Prove's word is for every outcome it compared and the counts are one
    #     outcome's, so a count of 0 does not mean that nothing got worse: it is never said.
    first = None
    if scenarios is not None:
        if word == "worse" and counts["n_worse"]:
            first = f"{c['n_worse']} of {scenarios} got worse{after}"
        elif word == "safer" and counts["n_safer"]:
            first = f"{c['n_safer']} of {scenarios} got safer{after}"
        elif word == "trade" and counts["n_worse"] and counts["n_safer"] == 0:
            first = f"{c['n_worse']} of {scenarios} got worse{after}"
        elif word == "trade" and counts["n_worse"] and counts["n_safer"]:
            first = f"{c['n_worse']} of {scenarios} got worse and {c['n_safer']} got safer{after}"
        elif word == "no significant change":
            first = f"{scenarios} showed no significant change{after}"
        elif word == "too small to tell":
            first = f"{scenarios} showed no significant change{after}, and this run was too small to tell"
        elif word == "higher" and c["n_higher"] and event:
            first = f"{c['n_higher']} of {scenarios} had a higher {write.outcome(event)} rate{after}"
        elif word == "lower" and c["n_lower"] and event:
            first = f"{c['n_lower']} of {scenarios} had a lower {write.outcome(event)} rate{after}"
        elif word == "mixed" and c["n_higher"] and c["n_lower"] and event:
            first = f"{c['n_higher']} of {scenarios} had a higher {write.outcome(event)} rate and {c['n_lower']} a lower one{after}"

    # --- one line per scenario that moved, in Prove's order of the cells
    moved_lines: list[str] = []
    moved_names: list[str] = []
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
        if len(moved_names) >= MOVED_CAP:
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
    if len(moved_names) > MOVED_CAP:
        more = text.MORE_MOVED if names else text.MORE_MOVED_REF
        lines.append(Line(text=more.format(n=fmt("count", len(moved_names) - MOVED_CAP)), tool=text.PROVE, about="more_moved"))
    # --- the others
    if moved_names and counts["n_unchanged"]:
        lines.append(Line(text=text.OTHERS.format(n=c["n_unchanged"]), tool=text.PROVE, about="others"))
    # --- the limit, from the one function that words it. It leads when the run was too small
    #     to tell.
    said_limit = panel_limit(panel, scenario=write.scenario)
    if said_limit is not None:
        held = get(panel, "max_mde_unchanged")
        limit = Line(text=said_limit, tool=text.PROVE, about="limit")
        if held is not None:
            bounds.append((points_up(held), "limit"))
            numbers.append((points_up(held), "points"))
        lines.insert(0, limit) if word == "too small to tell" else lines.append(limit)
        # On a demo system, where Prove says the gate's setting was the one both runs kept:
        # what its design was let through at, on the line after the limit.
        through = _let_through(comparison, prove)
        if through is not None:
            lines.insert(lines.index(limit) + 1, Line(text=through, tool=text.PROVE, about="let_through"))
    # --- what was not run, not compared, and how far the setup was behind
    not_run = get(get(comparison, "tested"), "not_run")
    not_run = len(not_run) if isinstance(not_run, (list, tuple)) else count(not_run)
    if not_run:
        lines.append(Line(text=f"{things(not_run, 'scenario', 'scenarios')} {'was' if not_run == 1 else 'were'} not run.", tool=text.PROVE, about="not_run"))
    left_out = [name for name in items(get(prove, "left_out")) if isinstance(name, str)]
    if left_out:
        held_names += left_out
        if names:
            said = text.NOT_COMPARED.format(names=", ".join(slot(name) for name in left_out))
        else:
            written = [write.outcome(name) for name in left_out]
            said = text.NOT_COMPARED_REF.format(n=things(len(left_out), "outcome", "outcomes"), first=written[0], last=written[-1])
        lines.append(Line(text=said, tool=text.PROVE, about="not_compared"))
    behind = count(get(comparison, "setup_behind"))
    if behind:
        lines.append(Line(text=f"Setup was {things(behind, 'change', 'changes')} behind when this ran.", tool=text.PROVE, about="setup_behind"))
    # --- the four lines after: measured, tested, started, check
    measured, measured_names = _measured(comparison)
    held_names += measured_names
    for about, said_line in (("measured", measured), ("tested", _tested(comparison)), ("started", started_line(get(comparison, "started")))):
        if said_line is not None:
            lines.append(Line(text=said_line, tool=None, about=about))
    checked = _check(check)
    if checked is not None:
        lines.append(Line(text=checked, tool=text.PROVE, about="check"))
        held_names.append("fail_on")

    # --- what the guard accepts: every number printed, every number in the fields read above,
    #     and Prove's own sentence for the comparison, which is the tool's.
    numbers += [(printed, "count") for printed in c.values() if printed is not None]
    sentence = string(get(comparison, "sentence"))
    if names:
        next_ = text.NEXT_WHERE.format(scenario=clean(moved_names[0])) if moved_names else None
    else:
        next_ = text.NEXT_WHERE_REF.format(scenario=write.scenario(moved_names[0])) if moved_names else None
    return Answer(
        kind="verdict",
        word=word,
        label=label if names else None,
        lines=tuple(lines),
        rows=(),
        next=next_,
        open=change_route(comparison, names),
        more=text.MORE_STATS if names else None,
        ran=ran,
        allowed=allowed(lines, names=held_names, words=said_words, numbers=numbers, bounds=bounds, also=[sentence] if sentence else ()),
        refs=write.refs,
    )


# --- nothing measured, and the baseline -----------------------------------------------------------


def _resolved_line(baseline_doc: Any, system: Any, names: bool) -> Line | None:
    """The resolved line, from Prove's own count: a finished `sweep/1` (Prove 0.6.0) holds
    `outcomes.successes`, the conversations that ended in a success, beside `rows`, the
    conversations kept. Where either is not a whole number (Prove 0.5.0 prints no `outcomes`; a
    run that declares no success prints `null`), or the count is more than the rows, the line is
    left out, never filled in."""
    prove = get(baseline_doc, "prove")
    resolved = count(get(get(prove, "outcomes"), "successes"))
    kept = count(get(prove, "rows"))
    if resolved is None or kept is None or resolved > kept:
        return None
    if names:
        who = string(get(system, "name")) or string(get(get(baseline_doc, "run"), "system"))
        if not who:
            return None
        who = clean(who)
    else:
        who = text.THE_SYSTEM
    line = text.BASELINE_RESOLVED.format(system=who, k=fmt("count", resolved), conversations=things(kept, "conversation", "conversations"))
    return Line(text=line, tool=text.PROVE, about="resolved")


def _no_version_line(run: Any, names: bool) -> Line | None:
    """Why a full run has no agent version, when it is for files a person can name in the setup
    or leave as they are while a run goes on. Any other reason is told where the run is asked
    for. With no names, a file is told by its place in the list."""
    reason, behind = get(run, "not_versioned"), get(run, "not_versioned_files")
    n, listed = count(get(behind, "count")), [one for one in items(get(behind, "first")) if isinstance(one, str)]
    if reason not in ("files_not_named", "version_changed") or n is None or not listed or n < len(listed):
        return None
    shown = [clean(one) if names else f"file {at}" for at, one in enumerate(listed[: text.FILES_SHOWN], 1)]
    if n > len(shown):
        first = f"{', '.join(shown)} and {fmt('count', n - len(shown))} more"
    else:
        first = " and ".join([", ".join(shown[:-1]), shown[-1]]) if n > 1 else shown[0]
    template = text.VERSION_CHANGED if reason == "version_changed" else text.FILE_NOT_NAMED if n == 1 else text.FILES_NOT_NAMED
    return Line(text=template.format(n=fmt("count", n), first=first), tool=None, about="no_version")


def _baseline_lines(baseline_doc: Any, system: Any, names: bool = True) -> list[Line]:
    """The baseline's lines: the resolved line, when Prove's document gives the count, then why
    the run has no agent version, when there is something to do about it, then the parts changed
    since the baseline. There is no figure for a scenario and no word of chance."""
    lines = [line for line in (_resolved_line(baseline_doc, system, names), _no_version_line(get(baseline_doc, "run"), names)) if line is not None]
    parts = [part for part in items(get(system, "changed_parts")) if part is not None]
    if parts:
        lines.append(Line(text=text.PARTS_CHANGED.format(parts=things(len(parts), "part", "parts")), tool=None, about="parts_changed"))
    return lines


def not_measured(*, baseline: Any = None, system: Any = None, names: bool = True) -> Answer:
    """What `/verdict` and the MCP `verdict` tool say when no change has been measured: with a
    baseline (the system's baseline answer), that none has been measured against it, the
    baseline's lines and the parts changed since; with none, that there is no baseline yet. No
    verdict word and no figure for a scenario. `next` is the plan that would measure it: the
    comparison's with a baseline, the baseline's with none."""
    if isinstance(baseline, Mapping):
        if not reads(baseline, BASELINE):
            return newer_version()
        lines = [Line(text=text.NOT_MEASURED, tool=None, about="not_measured"), *_baseline_lines(baseline, system, names)]
        next_ = text.NEXT_COMPARE
    else:
        lines = [Line(text=text.NO_BASELINE, tool=None, about="no_baseline")]
        next_ = text.NEXT_BASELINE
    who = string(get(system, "name")) if names else None
    held = allowed(lines, names=(who,)) if any(line.about == "resolved" for line in lines) else NOTHING_ALLOWED
    return Answer(kind="verdict", word="not measured", label=None, lines=tuple(lines), rows=(), next=next_, open=text.OPEN_CHANGES,
                  more=None, ran=None, allowed=held)  # fmt: skip


def baseline(baseline: Any, system: Any, *, names: bool = True) -> Answer:  # noqa: A002
    """The baseline's own answer."""
    if isinstance(baseline, Mapping) and not reads(baseline, BASELINE):
        return newer_version()
    lines = _baseline_lines(baseline, system, names)
    who = string(get(system, "name")) if names else None
    return Answer(kind="baseline", word="baseline", label=None, lines=tuple(lines), rows=(), next=None, open=text.OPEN_CHANGES,
                  more=None, ran=None, allowed=allowed(lines, names=(who,)))  # fmt: skip


# --- a scenario's figure --------------------------------------------------------------------------


def catch_text(cell: Any, *, scenario: str, event: str) -> str:
    """The figure's line for one cell, with the scenario and the event already written for the form.
    It reads the cell's `mde`, `mde_rise`, `mde_fall` and their two notes, and nothing else.
    Figures are limits: points, rounded up."""
    if not isinstance(cell, Mapping):
        return text.CATCH_NOT_MEASURED.format(scenario=scenario)
    both, rise, fall = (number(get(cell, key)) for key in ("mde", "mde_rise", "mde_fall"))
    if rise is not None and fall is not None:
        if Decimal(str(rise)) == Decimal(str(fall)):
            return text.CATCH_BOTH.format(scenario=scenario, L=points_up(rise))
        return text.CATCH_TWO.format(scenario=scenario, F=points_up(fall), R=points_up(rise), event=event)
    if rise is None and fall is None:
        if both is not None:
            return text.CATCH_BOTH.format(scenario=scenario, L=points_up(both))
        return text.CATCH_NONE.format(scenario=scenario)
    way, other, figure = ("rise", "fall", rise) if rise is not None else ("fall", "rise", fall)
    # Prove's note for the direction with no figure. Any note but "no room" (`none detectable`,
    # `cannot be flagged`, `no matched pairs`) reads as none detectable does.
    template = text.CATCH_ONE_NO_ROOM if get(cell, f"mde_{other}_note") == text.NO_ROOM else text.CATCH_ONE
    return template.format(scenario=scenario, way=way, other=other, X=points_up(figure), event=event)


def catch_line(cell: Any, *, scenario: str, event: str, names: bool = True) -> Line:
    """The one writer of a scenario's figure, as `limit_sentence` is of the run's: what
    Prove could catch in that scenario, in the contract's words, from one cell of `diff/1`; that
    the run was too small to tell, when the cell holds no figure; or, for `None`, that there is
    no figure because no change has been measured."""
    write = Names(names)
    return Line(text=catch_text(cell, scenario=write.scenario(str(scenario)), event=write.outcome(str(event))), tool=text.PROVE, about="figure")


# --- the statistics -------------------------------------------------------------------------------


def _level(value: Any) -> str | None:
    held = number(value)
    if held is None:
        return None
    return f"{(Decimal(str(held)) * 100).normalize():f}%"


def _could_see(cell: Mapping[str, Any], way: str) -> tuple[str, str | None]:
    """What the run could see in one direction: the limit, rounded up, or Prove's own note."""
    figure = number(get(cell, f"mde_{way}"))
    if figure is not None:
        return points_up(figure), points_up(figure)
    note = string(get(cell, f"mde_{way}_note"))
    return (clean(note) if note else "no figure"), None


def stats(comparison: Mapping[str, Any], *, names: bool = True) -> Answer:
    """The held numbers of one comparison, printed only when asked: one row per cell of the
    event, in Prove's order, then the test's name and the two runs."""
    if reads(comparison, COMPARISON) and get(comparison, "not_read") is None and get(comparison, "stopped") == "cap":
        return _stopped(comparison, names)
    if not readable(comparison):
        return unreadable(comparison)
    prove = get(comparison, "prove")
    write = Names(names)
    _, panel = event_of(prove)
    rows: list[Row] = []
    numbers: list[tuple[str, str]] = []
    bounds: list[tuple[str, str]] = []
    held_names: list[Any] = []
    for cell in cells_of(panel):
        scenario = scenario_of(cell)
        figures = [number(get(cell, key)) for key in ("rate_a", "rate_b", "q", "p", "ci_lo", "ci_hi")]
        level = _level(get(cell, "ci_level"))
        if scenario is None or level is None or any(one is None for one in figures):
            continue
        rate_a, rate_b, lo, hi = (fmt("points", figures[n]) for n in (0, 1, 4, 5))
        q, p = fmt("q", figures[2]), fmt("q", figures[3])
        (up, up_limit), (down, down_limit) = _could_see(cell, "rise"), _could_see(cell, "fall")
        rows.append(Row(label=write.scenario(scenario),
                        values=(f"{rate_a} → {rate_b} points  q {q}  p {p}  interval {lo} to {hi} ({level})  could see {up} up, {down} down",)))  # fmt: skip
        numbers += [(rate_a, "points"), (rate_b, "points"), (lo, "points"), (hi, "points"), (q, "q"), (p, "q")]
        for limit in (up_limit, down_limit):
            if limit is not None:
                numbers.append((limit, "points"))
                bounds.append((limit, "limit"))
        held_names.append(scenario)
    method = string(get(prove, "method"))
    if method:
        rows.append(Row(label="test", values=(clean(method),)))
        held_names.append(method)
    runs = [string(get(get(get(comparison, "runs"), side), "name")) for side in ("before", "after")]
    if all(runs):
        rows.append(Row(label="runs", values=tuple(clean(name) for name in runs)))  # type: ignore[arg-type]
        held_names += runs
    event, _ = event_of(prove)
    undeclared = undeclared_line(prove, write)
    lines = () if undeclared is None else (Line(text=undeclared, tool=text.PROVE, about="no_success"),)
    held = allowed(lines, names=[*held_names, event] if lines else held_names, numbers=numbers, bounds=bounds)
    return Answer(kind="stats", word="stats", label=None, lines=lines, rows=tuple(rows), next=None, open=change_route(comparison, names),
                  more=None, ran=_ran(comparison), allowed=held, refs=write.refs)  # fmt: skip
