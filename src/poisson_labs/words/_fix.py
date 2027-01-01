"""Fix and prove's words: a fix plan's lines, the answer of a fix check in two parts, each a
tool's, and what `/stats` prints after it.

The first part is Trace's. It leads with Trace's own word (`different`, `no significant
difference`, `too small to tell`) and never says a change is mended: every count, the gap and
the limit are read from Trace's `poisson-trace.fix-check/2` document and printed through the one
formatter, and no share is worked out here. The second part is Prove's: the lines `/verdict`
prints for the job's comparison, unchanged. A key of Trace's document that starts with `_` is
never read.

Only pure functions and strings: nothing here reads a file, the clock or the network.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from typing import Any

from . import _text as text
from . import _measure as measures
from ._again import NOT_CLEAR, Again, after_fix
from ._again import lines as again_lines
from ._clean import clean, slot
from ._found import Mover, few, found
from ._numbers import fmt, points_up
from ._objects import NOTHING_ALLOWED, Answer, Line, Row
from ._read import count, get, newer_version, reads
from ._refs import Names, allowed, items, mappings, number, string, success_of, things
from ._verdict import change, readable, since_line

PLAN = "poisson.api.plan/1"
FIX = "poisson.api.fix/1"
FIX_CHECK = "poisson-trace.fix-check/2"
SWEEP = "poisson-prove.sweep/1"
#: Trace's three words for a fix check, and its three for the direction.
VERDICTS: tuple[str, ...] = ("different", "no significant difference", "too small to tell")
DIRECTIONS: tuple[str, ...] = ("failed less in new", "failed more in new", "no direction")

# --- the reason words' sentences, fixed text ------------------------------------------------------

REASONS: Mapping[str, str] = {
    "no_detectable_change": "A fix check needs the size of change it has to be able to see. Give it in points with --detect.",
    "size_not_worked_out": "Prove did not give the number of conversations this check needs, so the size is not worked out.",
    "none_did_not_resolve": "Every conversation resolved in that run, so there is nothing for a fix check to look at.",
    "not_a_failing_scenario": "A scenario you named had no conversation that did not resolve in that run.",
    "no_baseline": "There is no baseline yet. A fix check also measures your change against it.",
    "old_commit_unknown": "The run that found these conversations did not run on a commit, so the old code is not known. "
                          "Name it with --base.",
    "old_commit_unknown_edit": "That edit was never committed, so the lab has no copy of the old code to run beside your fix. "
                               "/plan compare measures your fix against the baseline{back}. To run both sides, commit the version "
                               "with the bad edit and name that commit with --base.",
    "old_commit_unknown_demo": "The demo cannot show a fix check as it is laid down: its one change is not committed, so there is "
                               "no commit for the old code. The demo shows a comparison; a fix check is for a repo of your own.",
    "old_side_not_old_code": "The old commit does not hold this setup's entry point, so the old side would not run the old code.",
    "setup_changed": "Your change edits poisson.toml or a scenario file, so the two sides would not simulate the same scenarios.",
}
#: What a comparison would say of the scenarios the edit made worse, where there are any.
SAYS_WHETHER_BACK = " and says whether {scenarios} {are} back"
NEXT_BASELINE = "/plan baseline"
NEXT_COMPARE = text.NEXT_COMPARE
NEXT_BASELINE_AT = "/plan baseline --replicates {replicates}"


def never_committed(worse: Sequence[str]) -> str:
    """Why an edit that was measured and never committed has no old side to run, and what to do:
    `worse` names the scenarios it made worse."""
    back = SAYS_WHETHER_BACK.format(scenarios=few([slot(one) for one in worse]), are="is" if len(worse) == 1 else "are") if worse else ""
    return REASONS["old_commit_unknown_edit"].format(back=back)


# --- the plan's lines -----------------------------------------------------------------------------

PLAN_LINE = "a fix check of {system} on {where}, {old} + {new} conversations, {estimate}, cap {cap}"
PLAN_LINE_NO_COUNT = "a fix check of {system} on {where}, {estimate}, cap {cap}"
PLAN_NOT_READY = "This fix check is not ready to run."
NOT_PRICED = "not priced"
WHERE: Mapping[str, str] = {"this_machine": "this machine", "own_cloud": "your own cloud"}
OLD_CODE = "{short}, the commit {selecting} ran on (exported, read only)"
OLD_CODE_BASE = "{short}, the commit you named with --base (exported, read only)"
#: The same in the reference form, which a tool says: its argument is `base`, and it has no flag.
OLD_CODE_BASE_REF = "{short}, the commit given as base (exported, read only)"
RE_RUNS = "{scenarios} that did not resolve in {selecting}, on the old code and on your change, on the baseline's seeds"
NOT_THOSE_SEEDS = ", not the seeds those conversations ran on"
AND = "every scenario on your change, against {baseline}"
CAN_SEE = "a drop of {points} points on those {scenarios}, as you asked"
NOTE = "{baseline} ran on {theirs}, not {ours}: what changed between them is counted in the second answer too"
RECORDS = "the conversations on those {scenarios}, kept on this machine"
RECORDS_NOTHING = "nothing: {why}"
#: The sentence for each reason a job records nothing. A word the table does not have is said
#: as the last one.
RECORDS_WHY: Mapping[str, str] = {
    "cannot_record": "a model client in this system is built on an address written in its code, so its conversations cannot be recorded",
    "no_recorder": "this version of the lab has no recorder, so no conversation is kept",
}
RECORDS_WHY_OTHER = "this system's conversations cannot be recorded here"
CALLS = "the system's model, the simulated customer's model"

# --- the answer -----------------------------------------------------------------------------------

LEAD_MORE = "resolved more often on the {scenarios} that did not resolve in {selecting}"
LEAD_LESS = "resolved less often on the {scenarios} that did not resolve in {selecting}"
LEAD = "on the {scenarios} that did not resolve in {selecting}"
COUNTS = "did not resolve {old_failed} of {old_runs} on the old code and {new_failed} of {new_runs} on your change, {how}{gap} apart."
SIDE_BY_SIDE = "re-run side by side "
ON_BASELINE_SEEDS = "re-run on the baseline's seeds, side by side "
LIMIT = "This check catches a drop of {points} points or more at least 4 times in 5, and can miss a smaller one."
NO_LIMIT = "This check has no limit to give on these counts."
GUIDANCE = "Trace says {repeats} conversations per scenario on each side would let it see a drop of {points} points."
NO_GUIDANCE = "Trace found no number of conversations that reaches {points} points."
LEFT_OUT = "{scenarios} that did not resolve {were} left out, as you asked."
COMMIT_LINE = "{baseline} ran on {theirs}, not {ours}: what changed between them is counted here too."
CAP_NO_COMPARISON = "Stopped at the cap before both sides had run. There is no answer."
NEXT_PIN = "/pin {fix}"
NEXT_PLAN_FIX = "/plan fix --from {selecting} --detect {points}"
OLD_SIZE = " --old-size {repeats}"
NEXT_WHERE_RUN = "/where {scenario} --run {run}"
# The reference form's next steps name the MCP server's tools, and hold references, never names.
NEXT_PIN_REF = "pin, from {fix}, scenario {scenario}, seed {seed}"
NEXT_PLAN_FIX_REF = "plan, kind fix, failing_from {selecting}, max_mde {max_mde}"
OLD_SIZE_REF = ", old_replicates {repeats}"

# --- /stats after a fix check ---------------------------------------------------------------------

ASKED = "You asked to see a drop of {points} points."
DESIGN = "Prove's design for the {side} side could see a change of {points} points."
DESIGN_NONE = "Prove's design for the {side} side gives no size it could see."
SIDE_WORDS: Mapping[str, str] = {"old": "old", "new": "new"}


# --- reading --------------------------------------------------------------------------------------


def points_asked(max_mde: Any) -> str | None:
    """The size a person asked for, in points, as they gave it: `0.10` is `10`, `0.125` is
    `12.5`. `None` where the plan holds none."""
    if not isinstance(max_mde, str) or not max_mde:
        return None
    try:
        held = Decimal(max_mde) * 100
    except InvalidOperation:
        return None
    if not held.is_finite():
        return None
    return format(held.normalize(), "f") if held != 0 else "0"


def gap(seconds: Any) -> str | None:
    """How far apart the two sides ran, in Trace's own form (its report's): seconds under a
    minute, else whole minutes rounded down, with hours."""
    held = number(seconds)
    if held is None or held < 0:
        return None
    whole = int(held)
    if whole < 60:
        return f"{whole} s"
    hours, minutes = divmod(whole // 60, 60)
    return f"{hours:,} h {minutes} min" if hours else f"{minutes} min"


def short(sha: Any) -> str | None:
    held = string(sha)
    return None if held is None else clean(held)[:7]


def _commit_sha(block: Any) -> str | None:
    return string(get(get(block, "commit"), "sha"))


def money(value: Any) -> str | None:
    """A money string of the contract as a fixed line prints it. `None` where there is none."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return fmt("money", Decimal(value))
    except (InvalidOperation, ValueError):
        return None


def _rollouts(sweep: Any) -> int | None:
    return count(get(get(sweep, "plan"), "rollouts")) if reads(sweep, SWEEP) else None


class _Write(Names):
    """The name slots of a fix's lines: a run's, a fix check's and the baseline's, beside the
    ones every answer has."""

    def run(self, name: str) -> str:
        return self._write("run", name)

    def fix(self, name: str) -> str:
        return self._write("fix", name)


# --- the plan -------------------------------------------------------------------------------------


def plan(plan: Any, *, names: bool = True) -> Answer:  # noqa: A002 - public name
    """A fix plan's lines: the plan line, then one row for each thing the plan says.
    A plan that is not ready says its reason's sentence and its next step, and no figure."""
    if not reads(plan, PLAN) or get(plan, "kind") != "fix":
        return newer_version()
    write = _Write(names)
    block = get(plan, "fix")
    system = string(get(plan, "system"))
    where = WHERE.get(get(plan, "where"), WHERE["this_machine"])
    ran = get(plan, "ran")
    said_ran = " · ".join(clean(one) for one in items(ran) if isinstance(one, str)) or None if not isinstance(ran, str) else clean(ran)
    held_names: list[Any] = [system]

    not_ready = get(plan, "not_ready")
    if get(plan, "ready") is not True or isinstance(not_ready, Mapping):
        lines = [Line(text=PLAN_NOT_READY, tool=None, about="not_ready")]
        sentence = string(get(not_ready, "sentence"))
        if sentence is not None:
            lines.append(Line(text=clean(sentence), tool=None, about="reason"))
        named = [one for one in items(get(not_ready, "names")) if isinstance(one, str)]
        rows = [Row(label="named", values=tuple(clean(one) for one in named))] if named and names else []
        # A plan that is not measured names the smoke that measures it, with no scenario's name.
        next_ = measures.smoke_next(not_ready) or string(get(not_ready, "next"))
        return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=next_ if names else None,
                      open=None, more=None, ran=said_ran, allowed=allowed(lines, names=[*held_names, *named]), refs=write.refs)

    selecting = string(get(get(block, "failing_from"), "name"))
    baseline = string(get(get(block, "baseline"), "name"))
    held_names += [selecting, baseline]
    scenarios = [one for one in items(get(block, "scenarios")) if isinstance(one, str)]
    those = things(len(scenarios), "scenario", "scenarios")
    sides = get(plan, "sides")
    old, new = _rollouts(get(sides, "old")), _rollouts(get(sides, "new"))
    estimate = money(get(plan, "estimate_usd"))
    cap = money(get(plan, "cap_usd"))
    figures = {"system": write.system(system) if system else "", "where": where,
               "estimate": NOT_PRICED if estimate is None else f"~{estimate}", "cap": cap or ""}
    if old is not None and new is not None:
        first = PLAN_LINE.format(old=fmt("count", old), new=fmt("count", new), **figures)
    else:
        first = PLAN_LINE_NO_COUNT.format(**figures)
    lines = [Line(text=first, tool=None, about="plan")]

    rows: list[Row] = []
    ours = _commit_sha_of(get(block, "old_commit"))
    if ours is not None:
        if get(get(block, "old_commit"), "from") == "base" or selecting is None:
            rows.append(Row(label="old code", values=((OLD_CODE_BASE if names else OLD_CODE_BASE_REF).format(short=short(ours)),)))
        else:
            rows.append(Row(label="old code", values=(OLD_CODE.format(short=short(ours), selecting=write.run(selecting)),)))
    if selecting is not None:
        re_runs = RE_RUNS.format(scenarios=those, selecting=write.run(selecting))
        rows.append(Row(label="re-runs", values=(re_runs + (NOT_THOSE_SEEDS if get(block, "same_seeds") is False else ""),)))
    if baseline is not None:
        rows.append(Row(label="and", values=(AND.format(baseline=write.run(baseline)),)))
    points = points_asked(get(block, "max_mde"))
    if points is not None:
        rows.append(Row(label="can see", values=(CAN_SEE.format(points=points, scenarios=those),)))
    theirs = _commit_sha(get(block, "baseline"))
    if baseline is not None and ours is not None and theirs is not None and theirs != ours:
        rows.append(Row(label="note", values=(NOTE.format(baseline=write.run(baseline), theirs=short(theirs), ours=short(ours)),)))
    if get(block, "records") is True:
        rows.append(Row(label="records", values=(RECORDS.format(scenarios=those),)))
    else:
        why = RECORDS_WHY.get(get(block, "records_reason"), RECORDS_WHY_OTHER)
        rows.append(Row(label="records", values=(RECORDS_NOTHING.format(why=why),)))
    rows.append(Row(label="calls", values=(CALLS,)))
    measured = measures.row(plan)
    if measured is not None:
        rows.append(Row(label="measured", values=(measured,)))
    rows.append(Row(label="where", values=(where,)))
    return Answer(kind="plan", word="plan", label=None, lines=tuple(lines), rows=tuple(rows), next=None, open=None, more=None,
                  ran=said_ran, allowed=allowed(lines, names=held_names), refs=write.refs)


def _commit_sha_of(old_commit: Any) -> str | None:
    return string(get(old_commit, "sha"))


# --- the answer of a fix check --------------------------------------------------------------------


def read(fix: Any) -> bool:
    """Whether a fix record is one this version reads an answer from: the contract's record,
    which the server read out, with Trace's document inside it in the schema this version
    knows, and Trace's own words for the verdict and the direction."""
    return (reads(fix, FIX) and get(fix, "not_read") is None and reads(get(fix, "trace"), FIX_CHECK)
            and get(fix, "verdict") in VERDICTS and get(fix, "direction") in DIRECTIONS)


def _trace_lines(fix: Mapping[str, Any], write: _Write) -> list[Line]:
    """Trace's part: the lead and the counts as one line, the limit where Trace found no
    difference, the guidance under *too small to tell* (none where Trace gives no number and its
    limit already meets the size asked), and what was left out by the person's choice."""
    trace = get(fix, "trace")
    word, direction = get(fix, "verdict"), get(fix, "direction")
    scenarios = things(len(items(get(fix, "scenarios"))), "scenario", "scenarios")
    selecting = string(get(get(fix, "failing_from"), "name"))
    slots = {"scenarios": scenarios, "selecting": write.run(selecting) if selecting else ""}
    if word == "different" and direction == "failed less in new":
        said = LEAD_MORE.format(**slots)
    elif word == "different" and direction == "failed more in new":
        said = LEAD_LESS.format(**slots)
    else:
        said = LEAD.format(**slots)
    rows = get(trace, "rows")
    figures = [count(get(get(rows, side), key)) for side in ("old", "new") for key in ("failed", "runs")]
    apart = gap(get(trace, "gap_seconds"))
    if all(one is not None for one in figures) and apart is not None:
        old_failed, old_runs, new_failed, new_runs = (fmt("count", one) for one in figures)
        how = ON_BASELINE_SEEDS if get(fix, "same_seeds") is False else SIDE_BY_SIDE
        said += ": " + COUNTS.format(old_failed=old_failed, old_runs=old_runs, new_failed=new_failed, new_runs=new_runs, how=how, gap=apart)
    lines = [Line(text=said, tool=text.TRACE, about="fix_check")]

    if word != "different":
        lines.append(_limit(trace))
    if word == "too small to tell":
        points = points_asked(get(fix, "max_mde"))
        repeats = count(get(get(trace, "guidance"), "repeats"))
        if points is not None and (repeats is not None or not _limit_meets(trace, get(fix, "max_mde"))):
            guidance = NO_GUIDANCE.format(points=points) if repeats is None else GUIDANCE.format(repeats=fmt("count", repeats), points=points)
            lines.append(Line(text=guidance, tool=text.TRACE, about="guidance"))
    left_out = count(get(fix, "left_out_by_choice"))
    if left_out:
        more = "1 more scenario" if left_out == 1 else f"{fmt('count', left_out)} more scenarios"
        lines.append(Line(text=LEFT_OUT.format(scenarios=more, were="was" if left_out == 1 else "were"), tool=text.TRACE, about="left_out"))
    return lines


def _limit_meets(trace: Any, max_mde: str) -> bool:
    """Whether Trace's limit is at or below the size asked, the two compared as they were given.
    Trace then gives no number of conversations because its range decided, not because none
    reaches the size."""
    drop = number(get(get(trace, "limits"), "drop"))
    return drop is not None and Decimal(str(drop)) <= Decimal(max_mde)


def _limit(trace: Any) -> Line:
    drop = number(get(get(trace, "limits"), "drop"))
    return Line(text=NO_LIMIT if drop is None else LIMIT.format(points=points_up(drop)), tool=text.TRACE, about="limit")


def _second_part(fix: Mapping[str, Any], comparison: Any, write: _Write, names: bool) -> list[Line]:
    """Prove's part: the lines `/verdict` prints for the job's comparison, their text unchanged,
    each marked as its part is; then, when the baseline did not run on the old commit, the one
    line that says so. Both parts number their references with one writer."""
    if not isinstance(comparison, Mapping):
        return []
    theirs = change(comparison, names=names, write=write)
    lines = [Line(text=line.text, tool=text.PROVE, about=line.about, next=line.next) for line in theirs.lines]
    baseline = string(get(get(fix, "baseline"), "name"))
    ours, base_sha = _commit_sha(get(fix, "old")), _commit_sha(get(fix, "baseline"))
    if baseline is not None and ours is not None and base_sha is not None and ours != base_sha:
        lines.append(Line(text=COMMIT_LINE.format(baseline=write.run(baseline), theirs=short(base_sha), ours=short(ours)),
                          tool=text.PROVE, about="baseline_commit"))
    return lines


def _next(fix: Mapping[str, Any], write: _Write, comparison: Any, again: Sequence[Again], names: bool, success: str) -> str | None:
    """What comes next: where the conversations of a scenario that is still worse, or is not clearly
    back, end; a pinned test after a change that resolved more often, from a conversation the fix
    recorded resolving on the new side; the plan revised with
    Trace's number after *too small to tell*; else where the new side's runs end."""
    worse = found(get(comparison, "prove")).of("worse") if readable(comparison) else ()
    look: Sequence[Mover | Again] = worse or [one for one in again if one.state == NOT_CLEAR]
    if look:
        first = next((one for one in look if one.scenario in items(get(fix, "scenarios"))), look[0])
        return text.NEXT_WHERE.format(scenario=clean(first.scenario)) if names else text.NEXT_WHERE_REF.format(scenario=write.scenario(first.name))
    word, direction = get(fix, "verdict"), get(fix, "direction")
    name = string(get(fix, "name"))
    selecting = string(get(get(fix, "failing_from"), "name"))
    scenarios = [one for one in items(get(fix, "scenarios")) if isinstance(one, str)]
    points = points_asked(get(fix, "max_mde"))
    if word == "different" and direction == "failed less in new" and name is not None:
        resolved = next((one for one in mappings(get(fix, "recorded")) if get(one, "side") == "new" and get(one, "outcome") == success), None)
        if resolved is not None and names:
            return NEXT_PIN.format(fix=clean(name))
        if resolved is not None:
            return NEXT_PIN_REF.format(fix=write.fix(name), scenario=write.scenario(get(resolved, "scenario")), seed=clean(get(resolved, "seed")))
    repeats = count(get(get(get(fix, "trace"), "guidance"), "repeats"))
    if word == "too small to tell" and repeats is not None and selecting is not None and points is not None:
        if names:
            return NEXT_PLAN_FIX.format(selecting=clean(selecting), points=points) + OLD_SIZE.format(repeats=repeats)
        return NEXT_PLAN_FIX_REF.format(selecting=write.run(selecting), max_mde=clean(get(fix, "max_mde"))) + OLD_SIZE_REF.format(repeats=repeats)
    if not scenarios:
        return None
    if not names:
        return text.NEXT_WHERE_REF.format(scenario=write.scenario(scenarios[0]))
    run = string(get(get(fix, "new"), "run"))
    return text.NEXT_WHERE.format(scenario=clean(scenarios[0])) if run is None else NEXT_WHERE_RUN.format(scenario=clean(scenarios[0]), run=clean(run))


def fix_check(fix: Any, comparison: Any, *, success: str | None = None, names: bool = True, broke: Any = None, since: Sequence[str] = ()) -> Answer:
    """The answer of a fix check. First whether each scenario that `broke`, the comparison of the
    change the fix is for, made worse is back, is not clearly back or is still worse; then its two
    parts, each marked with its tool. `fix` is the fix's record and `comparison` the comparison
    document for the job's comparison, or `None` when the job made none. `since` names the files edited since the fix was
    measured. `success` is the setup's success outcome where the caller read it; otherwise
    it is the one the comparison declares, and `resolved` where none does. With `names=False`
    every name slot is a reference and the names are in `refs`.

    A record in a schema this version does not read gives the newer-version line. A record
    whose Trace document the server did not read out has no word and no lead; its comparison is
    still worded. A check the cap stopped has the word `stopped` and no verdict word."""
    if not reads(fix, FIX):
        return newer_version()
    write = _Write(names)
    ran = get(fix, "ran")
    said_ran = " · ".join(clean(one) for one in items(ran) if isinstance(one, str)) or None
    name = string(get(fix, "name"))
    selecting = string(get(get(fix, "failing_from"), "name"))
    baseline = string(get(get(fix, "baseline"), "name"))
    held_names: list[Any] = [name, selecting, baseline, *[one for one in items(get(fix, "scenarios")) if isinstance(one, str)]]

    if get(fix, "stopped") == "cap":
        second = _second_part(fix, comparison, write, names)
        lines = second or [Line(text=CAP_NO_COMPARISON, tool=None, about="stopped")]
        points = points_asked(get(fix, "max_mde"))
        next_ = None
        if selecting is not None and points is not None:
            next_ = (NEXT_PLAN_FIX.format(selecting=clean(selecting), points=points) if names
                     else NEXT_PLAN_FIX_REF.format(selecting=write.run(selecting), max_mde=clean(get(fix, "max_mde"))))
        held = allowed(lines, names=held_names)
        return Answer(kind="fix_check", word="stopped", label=None, lines=tuple(lines), rows=(), next=next_, open=None, more=None,
                      ran=said_ran, allowed=type(held)(numbers=held.numbers, verdict_words=(), bounds=(), names=held.names),
                      refs=write.refs)

    again = after_fix(comparison, broke)
    lines = again_lines(again, write)
    if read(fix):
        word: str | None = get(fix, "verdict")
        first = _trace_lines(fix, write)
    else:
        # Trace's document is not one this version reads, or its word is not one of Trace's
        # three: no word, no lead and no count are said of it.
        word = None
        first = [_not_read_line(get(fix, "not_read"))]
    lines += [*first, *_second_part(fix, comparison, write, names)]
    next_ = _next(fix, write, comparison, again, names, success or success_of(get(comparison, "prove")) or text.RESOLVED) if word is not None else None
    if since:
        lines[0] = replace(lines[0], text=since_line(lines[0].text, since, names))
        next_ = text.NEXT_COMPARE if names else text.NEXT_COMPARE_REF
    held = allowed(lines, names=[*held_names, *since])
    return Answer(kind="fix_check", word=word, label=None, lines=tuple(lines), rows=(), next=next_, open=None,
                  more=text.MORE_STATS if names else None, ran=said_ran,
                  allowed=held if word is not None else NOTHING_ALLOWED, refs=write.refs)


def _not_read_line(not_read: Any) -> Line:
    """The line for a fix whose Trace document was not read: for a newer fix-check document
    (`tool_too_new`) the one sentence that names both ids and pins Trace back, the server's when
    it gave one; for anything else the newer-version line."""
    from . import _too_new
    from ._clean import clean as cleaned

    if get(not_read, "reason") == _too_new.REASON:
        given = get(not_read, "sentence")
        said = given if isinstance(given, str) and given and cleaned(given) == given else \
            _too_new.sentence_of("poisson-trace", get(not_read, "found"), FIX_CHECK)
        if said is not None:
            return Line(text=said, tool=None, about="tool_too_new")
    return Line(text=text.NEWER_VERSION, tool=text.TRACE, about="newer_version")


# --- /stats after a fix check ---------------------------------------------------------------------


def fix_stats(fix: Any, plan: Any, *, names: bool = True) -> Answer:  # noqa: A002 - public name
    """What `/stats` prints after a fix check: the size the person asked for and, beside it,
    Prove's design limit for each side; then what Trace cannot say, its own sentences whole and
    in its order. `plan` is the fix's plan, or `None`."""
    if not reads(fix, FIX):
        return newer_version()
    del names
    lines: list[Line] = []
    points = points_asked(get(fix, "max_mde"))
    if points is not None:
        lines.append(Line(text=ASKED.format(points=points), tool=None, about="asked"))
    sides = get(plan, "sides") if reads(plan, PLAN) else None
    for side in ("old", "new"):
        sweep = get(sides, side)
        if not reads(sweep, SWEEP):
            continue
        for key in ("design_mde", "design_paired"):
            design = get(sweep, key)
            if not isinstance(design, Mapping):
                continue
            mde = number(get(design, "mde"))
            said = DESIGN_NONE.format(side=SIDE_WORDS[side]) if mde is None else DESIGN.format(side=SIDE_WORDS[side], points=points_up(mde))
            if said not in [line.text for line in lines]:
                lines.append(Line(text=said, tool=text.PROVE, about="design"))
    if read(fix) and get(fix, "verdict") == "different":
        # Beside a difference Trace found, its limit is a figure to ask for.
        lines.append(_limit(get(fix, "trace")))
    if read(fix) or (reads(get(fix, "trace"), FIX_CHECK) and get(fix, "not_read") is None):
        for sentence in items(get(get(fix, "trace"), "cannot_say")):
            if isinstance(sentence, str) and sentence:
                lines.append(Line(text=clean(sentence), tool=text.TRACE, about="cannot_say"))
    ran = get(fix, "ran")
    said_ran = " · ".join(clean(one) for one in items(ran) if isinstance(one, str)) or None
    return Answer(kind="stats", word="stats", label=None, lines=tuple(lines), rows=(), next=None, open=None, more=None,
                  ran=said_ran, allowed=allowed(lines), refs=())
