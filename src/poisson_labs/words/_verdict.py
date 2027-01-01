"""A verdict, nothing measured, the baseline, a scenario's figure and the statistics, from the
contract's comparison document with Prove's `diff/1` inside it, the comparison's check, the
system's baseline and one of the listed systems.

Every count is one of Prove's: nothing is added up from cells that Prove did not add up, and a
line whose figures the document does not hold is left out, never filled in.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from . import _text as text
from ._again import again, part_back
from ._again import lines as again_lines
from ._clean import clean, slot
from ._found import OF_A_CHANGE, OF_AN_EDIT, Found, facts, few, found, lines_of, with_limit
from ._lines import panel_limit
from ._numbers import fmt, points_up
from ._objects import NOTHING_ALLOWED, Allowed, Answer, Line, Row
from ._plan import NOT_IN_BASELINE, was_not_compared
from ._read import count, get, marked, newer_version, reads, unread
from ._refs import (
    API_CHECK,
    BASELINE,
    CHECK,
    COMPARISON,
    DIFF,
    Names,
    allowed,
    apart,
    cells_of,
    change_number,
    change_route,
    event_of,
    items,
    number,
    rates,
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


def _stopped(comparison: Mapping[str, Any], names: bool, write: Names) -> Answer:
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
    new = [one for one in items(get(tested, NOT_IN_BASELINE)) if isinstance(one, str)]
    if new:
        lines.append(Line(text=was_not_compared(new, write), tool=None, about="not_in_baseline"))
    # Which change it was, what was simulated before the cap and who started it are still true
    # of it, and none of them is a verdict.
    measured, measured_names = _measured(comparison)
    for about, said_line in (("measured", measured), ("tested", _tested(comparison)), ("started", started_line(get(comparison, "started")))):
        if said_line is not None:
            lines.append(Line(text=said_line, tool=None, about=about))
    held = allowed(lines, names=(label, *new, *measured_names))
    return Answer(kind="stopped", word="stopped", label=label, lines=tuple(lines), rows=(), next=None, open=change_route(comparison, names),
                  more=None, ran=_ran(comparison),
                  allowed=Allowed(numbers=held.numbers, verdict_words=(), bounds=(), names=held.names), refs=write.refs)  # fmt: skip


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


def started_line(started: Any, *, demo: bool = False) -> str | None:
    """Who or what started it, from the kind of starter and the client word. A person's
    name, a plan's name and an id are never read into it. A starter the table does not have
    gives no line: it is not guessed. `demo` is whether the demo's own command made the run:
    then the demo started it, whoever is on its record."""
    if demo:
        return text.STARTED_BY_THE_DEMO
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
    """The check line, only when the setup file lists a `fail_on` and Prove's check says whether
    it passes. With none in the file, Prove's own document holds one word there, which is its own
    default and nobody's rule."""
    if not items(get(check, "fail_on")):
        return None
    passed = get(get(check, "check"), "passed")
    if not isinstance(passed, bool):
        return None
    return text.CHECK_HOLDS if passed else text.CHECK_FAILS


def let_through_line(comparison: Any) -> Line | None:
    """The demo's line beside the limit: Prove's default, and the size this demo's design was
    let through at. Said only of a demo system's comparison (`demo.replicates`), and only where
    Prove's own document says the setting was recorded with both runs."""
    from ._demo import let_through

    demo, prove = get(comparison, "demo"), get(comparison, "prove")
    if not isinstance(demo, Mapping) or get(prove, "threshold_source") != "recorded":
        return None
    said = let_through(get(prove, "threshold"), get(demo, "replicates"))
    return None if said is None else Line(text=said, tool=text.PROVE, about="let_through")


def verdict(comparison: Mapping[str, Any], *, names: bool = True, check: Any = None, flips: Any = None) -> Answer:
    """The answer for one comparison, from its own document and its check. `flips` is the
    comparison's rows, and adds no line. `change` is the same answer with what is known beside
    the document."""
    del flips
    return change(comparison, names=names, check=check)


def change(
    comparison: Mapping[str, Any],
    *,
    names: bool = True,
    check: Any = None,
    since: Sequence[str] = (),
    earlier: Sequence[Any] = (),
    own: bool = False,
    whole: bool = False,
    write: Names | None = None,
) -> Answer:
    """The answer for one comparison: the scenarios an earlier change made worse that are back;
    the first line for Prove's word, which names what moved; a line for each scenario that moved,
    the conversations lost to errors, the moves that do not count, the others; the limit, where
    nothing moved; what was not run or not compared; then when it was measured, what was
    simulated, who started it and whether Prove's check fails on it.

    `check` is the comparison's check. `since` names the files edited since the change was
    measured, `earlier` holds the comparisons before this one, newest first, and `own` says that
    the demo's own command made the run. `whole` is for the change's page, which holds the limit
    beside the statistics and gets both from one answer: the limit is then in the lines whatever
    moved. With `names=False` every name slot is a reference and the
    names are in `refs`; `write` is the writer to number them with.

    A document in a schema this version does not read, a comparison the server did not read out,
    or a verdict word that is not one of Prove's eight, gives no verdict word: for a document of
    Prove's at a higher major than this version reads, the sentence that pins Prove back; for
    anything else, the newer-version line."""
    if not reads(comparison, COMPARISON):
        return newer_version()
    if get(comparison, "not_read") is not None:
        return marked(get(comparison, "not_read"), DIFF)
    ran = _ran(comparison)
    if get(comparison, "stopped") == "cap":
        return _stopped(comparison, names, Names(names) if write is None else write)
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

    write = Names(names) if write is None else write
    label = string(get(comparison, "label"))
    held = found(prove)
    sides = OF_A_CHANGE if get(get(comparison, "arm"), "kind") in ("model", "ref") else OF_AN_EDIT
    after = f' after "{slot(label)}"' if label and names else ""
    lines = again_lines(again(comparison, earlier), write)
    lines += lines_of(word, prove, held, write, sides, names=names, than=after, cap=MOVED_CAP)
    lines += part_back(comparison, earlier, write).values()
    if since and lines:
        lines[0] = dataclasses.replace(lines[0], text=since_line(lines[0].text, since, names))
    # What was not compared stands with what was found, so the one is never read without the other.
    new = [one for one in items(get(get(comparison, "tested"), NOT_IN_BASELINE)) if isinstance(one, str)]
    if new:
        lines.append(Line(text=was_not_compared(new, write), tool=None, about="not_in_baseline"))
    # On a demo system, where Prove says the gate's setting was the one both runs kept: what its
    # design was let through at, on the line after the limit.
    lines = with_limit(lines, word, held, write, beside=let_through_line(comparison), whole=whole)
    # --- what was not run, not compared, and how far the setup was behind
    held_names, said_words, numbers, bounds = facts(prove, held)
    held_names += new
    not_run = get(get(comparison, "tested"), "not_run")
    not_run = len([one for one in not_run if one not in new]) if isinstance(not_run, (list, tuple)) else count(not_run)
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
    held_names += [label, *since, *measured_names]
    started = started_line(get(comparison, "started"), demo=own)
    for about, said_line in (("measured", measured), ("tested", _tested(comparison)), ("started", started)):
        if said_line is not None:
            lines.append(Line(text=said_line, tool=None, about=about))
    checked = _check(check)
    if checked is not None:
        lines.append(Line(text=checked, tool=text.PROVE, about="check"))
        held_names.append("fail_on")

    # --- what the guard accepts: every number printed, every number in the fields read above,
    #     and Prove's own sentence for the comparison, which is the tool's.
    sentence = string(get(comparison, "sentence"))
    next_, note = _next(word, held, write, names, bool(since))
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
        allowed=allowed(lines, names=held_names, words=[word, *said_words], numbers=numbers, bounds=bounds, also=[sentence] if sentence else ()),
        refs=write.refs,
        next_note=note,
    )


def since_line(first: str, files: Sequence[str], names: bool) -> str:
    """The first line, with the files edited since the change was measured."""
    if names:
        said = few([slot(name) for name in files])
    else:
        said = things(len(files), "file", "files")
    return f"{first.removesuffix('.')}. {text.SINCE.format(files=said, have='has' if len(files) == 1 else 'have')}"


def _next(word: str, held: Found, write: Names, names: bool, since: bool) -> tuple[str | None, str | None]:
    """What comes next, and what is said beside it. The folder as it is now, where a file was
    edited since; the conversations of the first scenario that got worse, else of the first that
    moved, else of one that lost its conversations; a larger baseline, where the run was too small; and with
    nothing moved, the next edit."""
    if since:
        return (text.NEXT_COMPARE if names else text.NEXT_COMPARE_REF), None
    ends = next((one.scenario for one in (*held.of("worse"), *held.movers, *held.gone)), None)
    if ends is None and word == "too small to tell" and held.lost:
        ends = max(held.lost, key=lambda one: one.before + one.after).scenario
    if ends is not None:
        return (text.NEXT_WHERE.format(scenario=clean(ends)) if names else text.NEXT_WHERE_REF.format(scenario=write.scenario(ends))), None
    if word == "too small to tell":
        return (text.NEXT_BASELINE if names else text.NEXT_BASELINE_REF), None
    if word == "no significant change":
        return (text.NEXT_COMPARE if names else text.NEXT_COMPARE_REF), text.AFTER_YOUR_NEXT_EDIT
    return None, None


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
    """A level as a percentage, to two decimals at most."""
    held = number(value)
    if held is None:
        return None
    return f"{(Decimal(str(held)) * 100).quantize(Decimal('0.01')).normalize():f}%"


def _could_see(cell: Mapping[str, Any], way: str) -> tuple[str, str | None]:
    """What the run could see of a rise or a fall, in words, and the limit it holds, rounded up."""
    figure = number(get(cell, f"mde_{way}"))
    if figure is not None:
        return text.COULD_SEE.format(way=way, points=points_up(figure)), points_up(figure)
    note = string(get(cell, f"mde_{way}_note"))
    if note is None:
        return text.NO_FIGURE.format(way=way), None
    return (text.NO_ROOM_FOR if note == text.NO_ROOM else text.COULD_NOT_SEE).format(way=way), None


def stats(comparison: Mapping[str, Any], *, names: bool = True) -> Answer:
    """The held numbers of one comparison, printed only when asked: one row per cell of the
    event, in Prove's order, then the test's name and the two runs."""
    if reads(comparison, COMPARISON) and get(comparison, "not_read") is None and get(comparison, "stopped") == "cap":
        return _stopped(comparison, names, Names(names))
    if not readable(comparison):
        return unreadable(comparison)
    runs = [string(get(get(get(comparison, "runs"), side), "name")) for side in ("before", "after")]
    through = let_through_line(comparison)
    return figures_behind(get(comparison, "verdict"), get(comparison, "prove"), runs, Names(names), and_with_it=() if through is None else (through,),
                          open_=change_route(comparison, names), ran=_ran(comparison))


def figures_behind(word: Any, prove: Any, runs: Sequence[str | None], write: Names, *, of: str = "run", and_with_it: Sequence[Line] = (),
                   open_: str | None = None, ran: str | None = None) -> Answer:
    """What `/stats` prints of one `diff/1`, a change's or an experiment's: its cells' figures, the
    test and the two `runs`, and the limit, said of what ran (`of`), where the answer with the
    verdict `word` leaves it out. `and_with_it` stands under the limit."""
    _, panel = event_of(prove)
    rows: list[Row] = []
    numbers: list[tuple[str, str]] = []
    bounds: list[tuple[str, str]] = []
    held_names: list[Any] = []
    for cell in cells_of(panel):
        scenario = scenario_of(cell)
        figures = [*rates(cell), *(number(get(cell, key)) for key in ("q", "p", "ci_lo", "ci_hi"))]
        level = _level(get(cell, "ci_level"))
        if scenario is None or level is None or apart(cell) or any(one is None for one in figures):
            continue
        rate_a, rate_b, lo, hi = (fmt("points", figures[n]) for n in (0, 1, 4, 5))
        q, p = fmt("q", figures[2]), fmt("q", figures[3])
        (up, up_limit), (down, down_limit) = _could_see(cell, "rise"), _could_see(cell, "fall")
        rows.append(Row(label=write.scenario(scenario),
                        values=(f"{rate_a} → {rate_b} points  q {q}  p {p}  interval {lo} to {hi} ({level})  {up}, {down}",)))  # fmt: skip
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
    if all(runs):
        rows.append(Row(label="runs", values=tuple(clean(name) for name in runs)))  # type: ignore[arg-type]
        held_names += runs
    event, _ = event_of(prove)
    undeclared = undeclared_line(prove, write)
    lines = () if undeclared is None else (Line(text=undeclared, tool=text.PROVE, about="no_success"),)
    # What the run can miss, where the verdict leaves it to be asked for.
    limit = get(panel, "max_mde_unchanged")
    said_limit = panel_limit(panel, of=of) if limit is not None and word not in text.SAYS_ITS_LIMIT else None
    if said_limit is not None:
        lines += (Line(text=said_limit, tool=text.PROVE, about="limit"), *and_with_it)
        bounds.append((points_up(limit), "limit"))
        numbers.append((points_up(limit), "points"))
    held = allowed(lines, names=[*held_names, event] if lines else held_names, numbers=numbers, bounds=bounds)
    return Answer(kind="stats", word="stats", label=None, lines=lines, rows=tuple(rows), next=None, open=open_,
                  more=None, ran=ran, allowed=held, refs=write.refs)  # fmt: skip
