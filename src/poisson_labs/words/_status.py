"""A pull request's commit status: Prove's verdict in one line, and the lab's own fixed lines for
every ending that has no verdict.

A status line is plain text of at most 140 characters (the lab's own rule). The
word, its counts and the limit are Prove's, from the comparison's `diff/1`; the lab adds the
scenarios it did not run, a count of records. Nothing here says what to do.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from . import _text as text
from ._clean import clean
from ._found import Mover, found, join
from ._gate import gate
from ._lines import unchanged_without_limit
from ._numbers import fmt, points_up
from ._read import count, get, reads
from ._refs import figures, number, success_of, things

#: The lab's bound on a status description.
LIMIT = 140
#: A scenario name longer than this never enters the bracket.
BRACKET_NAME = 40
COMPARISON = "poisson.api.comparison/1"
DIFF = "poisson-prove.diff/1"

#: The end of a line whose comparison declares no success outcome.
NO_SUCCESS = "; no success outcome declared"

BASELINE_COMMAND = "gh workflow run poisson.yml -f run=baseline"

#: Each reason, its GitHub state and its line. A slot is filled by `status_note`.
NOTES: Mapping[str, tuple[str, str]] = MappingProxyType({
    "starting": ("pending", "checking what this pull request reaches"),
    "running": ("pending", "simulating {conversations} of {scenarios}, capped at ${cap}"),
    "no_baseline": ("pending", "not ready: no baseline on this branch. Run: " + BASELINE_COMMAND),
    "baseline_not_on_branch": ("pending", "not ready: the baseline ran on a commit this branch does not hold. Run: " + BASELINE_COMMAND),
    "stopped_cap": ("pending", "stopped at the cap after {done} of {conversations}, ${spent} of ${cap}. There is no verdict."),
    "no_estimate": ("pending", "not run: this check has no cost estimate, so it cannot be held to the cap. Nothing was spent."),
    "over_cap": ("pending", "not run: estimated at ${estimate}, over the ${cap} cap in poisson.yml. Nothing was spent."),
    "over_month_cap": ("pending", "not run: over this month's cap in poisson.yml. Nothing was spent."),
    "fork": ("pending", "not run: a pull request from a fork runs only when a maintainer starts it."),
    "setup_changed": ("pending", "not run: this pull request edits poisson.toml or a scenario file, so before and after would differ."),
    "scoring_changed": ("pending", "not run: the scoring rules are not the ones the baseline was scored with. Measure a new baseline. Nothing was spent."),
    "not_paired": ("pending", "no verdict: before and after were not the same conversations."),
    "no_key": ("pending", "not ready: the runner has no {variable}."),
    "not_on_base": ("pending", "not run: poisson.yml is not on the base branch yet. Nothing was spent."),
    "settings_not_read": ("pending", "not run: the caps in the base branch's poisson.yml could not be read. Nothing was spent."),
    "hosted_runner": ("pending", "not run: Poisson runs on your own runner, never on a GitHub-hosted one."),
    "superseded": ("pending", "stopped: a newer commit of this pull request is being checked."),
    "stopped": ("pending", "stopped. {done} of {conversations} finished and are kept. There is no verdict."),
    "reaches_none": ("success", "not run: this pull request reaches no scenario on the system map. Nothing was spent."),
    # The same ending where recorded runs answer for the scenarios: of how many conversations, and when.
    "none_seen": ("success", "not run: no scenario was seen to reach this pull request, in {conversations}, {days}. Nothing was spent."),
})  # fmt: skip
#: The closed list of reasons: the reasons above, and `wrong_commit`, a check that broke.
REASONS: tuple[str, ...] = (*NOTES, "wrong_commit")
WRONG_COMMIT = "The checkout is not the pull request's head commit with nothing else in it, so it was not simulated."
DID_NOT_FINISH = "did not finish: "
NO_SENTENCE = "the job's last log line is in the run's summary."
#: A baseline's line while it runs. Its line when done is the words layer's resolved line, read
#: from Prove 0.6.0's count in the baseline's own document.
BASELINE_RUNNING = "simulating a baseline: {conversations}, capped at ${cap}"
#: A runner's first baseline is not measured: the smoke that measures it runs first, once.
MEASURING_FIRST = "measuring first: simulating {conversations}, capped at ${cap}"
MEASURED_FIRST = "measured first, then "
#: A first baseline that is not run after the smoke that measured it: money was spent, so its line
#: does not end as the lines above do. Its cap is what the smoke left of the workflow's own.
NOTHING_SPENT = "Nothing was spent."
MEASURING_SPENT = "Measuring first spent ${spent}."
OVER_CAP_LEFT = "not run: estimated at ${estimate}, over the ${left} left of the ${cap} cap in poisson.yml. "
NO_CAP_LEFT = "not run: nothing is left of the ${cap} cap in poisson.yml. "

_MONEY = re.compile(r"[0-9]+(\.[0-9]+)?")
_SLOTS = ("conversations", "scenarios", "done", "cap", "spent", "estimate", "left", "month_cap", "variable", "days")


def _things(n: Any, one: str, many: str) -> str:
    held = count(n)
    if held is None:
        raise TypeError(f"a count is a whole number, zero or above: {n!r}")
    return f"{fmt('count', held)} {one if held == 1 else many}"


def _money(value: Any) -> str:
    """A money string of the contract, as written: `2.00`, `0.61`, `999999.99`. A
    `Decimal` is written out in full, never with an exponent."""
    if isinstance(value, Decimal):
        held = format(value, "f")
    elif isinstance(value, (str, int)) and not isinstance(value, bool):
        held = str(value)
    else:
        raise TypeError(f"money is a money string: {value!r}")
    if not _MONEY.fullmatch(held):
        raise ValueError(f"money is a money string: {value!r}")
    return held


def _count(value: Any) -> str:
    held = count(value)
    if held is None:
        raise TypeError(f"a count is a whole number, zero or above: {value!r}")
    return fmt("count", held)


def status_note(reason: str, **fields: Any) -> str:
    """The line for a reason with no verdict, its slots filled: `conversations`, `scenarios`,
    `done` (counts), `cap`, `spent`, `estimate`, `left`, `month_cap` (money strings), `days` (one
    day, or the first and the last), and `variable` (a key's name, never its value). `wrong_commit` gives the whole line of a check
    that broke. A reason not in `REASONS` is a `ValueError`; a slot the line needs and was not
    given is a `TypeError`."""
    if reason == "wrong_commit":
        return cut(DID_NOT_FINISH + WRONG_COMMIT)
    if not isinstance(reason, str) or reason not in NOTES:
        raise ValueError(f"status_note has no reason {reason!r}; the reasons are {', '.join(REASONS)}")
    extra = [name for name in fields if name not in _SLOTS]
    if extra:
        raise TypeError(f"status_note({reason!r}) has no {', '.join(extra)}")
    line = NOTES[reason][1]
    filled = {
        "conversations": lambda v: _things(v, "conversation", "conversations"),
        "scenarios": lambda v: _things(v, "scenario", "scenarios"),
        "done": _count,
        "cap": _money, "spent": _money, "estimate": _money, "left": _money, "month_cap": _money,
        "variable": lambda v: clean(v), "days": lambda v: clean(v),
    }
    for name, make in filled.items():
        slot = "{" + name + "}"
        if slot in line:
            if fields.get(name) is None:
                raise TypeError(f"status_note({reason!r}) needs {name}")
            line = line.replace(slot, make(fields[name]))
    return line


def state_of(reason: str) -> str:
    """GitHub's state for a reason in `NOTES`: `pending` for all but `reaches_none` and
    `none_seen`, which are `success`; `error` for `wrong_commit`."""
    if reason == "wrong_commit":
        return "error"
    return NOTES[reason][0]


def did_not_finish(sentence: str | None) -> str:
    """A check that broke. The server's, the plan's, the downstream layer's or Prove's sentence,
    verbatim, cut at 140 with nothing appended; with none, the line that points to the summary."""
    said = sentence if isinstance(sentence, str) and sentence.strip() else NO_SENTENCE
    return cut(DID_NOT_FINISH + " ".join(clean(said).split()))


def baseline_running(conversations: Any, cap: Any) -> str:
    return BASELINE_RUNNING.format(conversations=_things(conversations, "conversation", "conversations"), cap=_money(cap))


def measuring_first(conversations: Any, cap: Any) -> str:
    return MEASURING_FIRST.format(conversations=_things(conversations, "conversation", "conversations"), cap=_money(cap))


def measured_first(line: str) -> str:
    """A baseline's green line after the step measured first: the baseline's own line after
    the words that say so, or those words alone when there is no line."""
    return cut(MEASURED_FIRST + line) if line else "measured first."


def after_measuring(reason: str, *, spent: Any, estimate: Any = None, left: Any = None, cap: Any = None) -> str:
    """The line for a first baseline that is not run after the smoke that measured it: `reason` is
    `over_cap`, `over_month_cap` or `no_estimate`, `spent` what the smoke spent. For `over_cap`,
    `cap` is the workflow's cap and `left` what the smoke left of it, `None` for nothing."""
    end = MEASURING_SPENT.format(spent=_money(spent))
    if reason != "over_cap":
        return status_note(reason).removesuffix(NOTHING_SPENT) + end
    if left is None:
        return NO_CAP_LEFT.format(cap=_money(cap)) + end
    return OVER_CAP_LEFT.format(estimate=_money(estimate), left=_money(left), cap=_money(cap)) + end


def cut(line: str) -> str:
    return line[:LIMIT]


# --- a verdict ------------------------------------------------------------------------------------


def _not_run(comparison: Mapping[str, Any]) -> int:
    held = get(get(comparison, "tested"), "not_run")
    if isinstance(held, (list, tuple)):
        return len(held)
    return count(held) or 0


def check_state(comparison: Mapping[str, Any], check: Any) -> str:
    """GitHub's state for a comparison with a verdict: `failure` where Prove's check fails and
    `success` where it does not. `pending` where Prove gave no check, and where the run was too
    small to tell; but one whose check fails because conversations gave nothing to read, a
    scenario with no result or a side with no answers, is `failure` whatever the run's size. A
    check that was asked for fewer scenarios than the baseline has is read on those: the ones left
    out are counted in the line as not run, and make no check fail."""
    held = gate(check)
    if held.passed is None or (get(comparison, "verdict") == "too small to tell" and not held.no_figures):
        return "pending"
    return "success" if held.passed or held.only_left_out else "failure"


def status_line(comparison: Mapping[str, Any], check: Any = None) -> str | None:
    """The line for a comparison (the comparison document, Prove's `diff/1` inside it): Prove's
    word first, how many scenarios moved and on which outcome where it is not the comparison's own,
    the first of them in a bracket, the conversations lost to errors, and how many scenarios were
    not run. `check` is the comparison's check: where it fails because no conversation of a side
    ended in a declared outcome, or for a reason this version does not know, the line says so, and
    where that is every scenario of a side it is said in place of what moved. So it is where every
    conversation of a side ended in `app_error`, whether the check fails for it, the run was too
    small for it to fail, or a scenario was left out of the run.
    Where nothing moved, or the run was too small to tell, the limit is part of the answer
    and is said, rounded up as `limit_sentence` gives it, where it is a number; with no limit to state and unchanged
    scenarios that have none, their count is.

    `None` for a comparison with no verdict, one stopped at the cap, a word that is not one of
    Prove's eight, or a document this version does not read. To fit 140 characters the bracket is
    dropped first, then an outcome's name is cut; the word, the counts, the limit and `not run`
    never are."""
    if not reads(comparison, COMPARISON) or get(comparison, "stopped") == "cap":
        return None
    prove = get(comparison, "prove")
    if not reads(prove, DIFF):
        return None
    word = get(comparison, "verdict")
    if word not in text.PROVE_VERDICTS or get(prove, "verdict") not in (None, word):
        return None
    held = found(prove)
    # With no success declared the line says so, unless it names the event it counts.
    undeclared = NO_SUCCESS if success_of(prove) is None and word not in text.NAMES_ITS_EVENT else ""
    if held.event is None and not held.moves:
        return f"{word}{NO_SUCCESS}" if get(prove, "by_event") else None  # only `app_error` is held
    if not held.scenarios:
        return None
    limit = number(held.panel.get("max_mde_unchanged"))

    why = gate(check, prove)
    if why.stopped:
        k = _not_run(comparison)
        return (f"{word}: every conversation {' and '.join(why.stopped)} the change ended in app_error; "
                + things(held.scenarios, "scenario", "scenarios") + (f"; {fmt('count', k)} not run" if k else ""))
    if why.whole and not why.compared:
        k = _not_run(comparison)
        return (f"{word}: no conversation {' or '.join(why.whole)} the change ended in an outcome poisson.toml declares; "
                + things(held.scenarios, "scenario", "scenarios") + (f"; {fmt('count', k)} not run" if k else ""))
    lost = sum(one.before + one.after for one in held.lost if not one.gone)
    tail = f"; {fmt('count', len(held.gone))} gave no result" if held.gone else ""
    tail += f"; {fmt('count', len(why.no_answers))} had no declared outcome{' to compare' if why.compared else ''}" if why.no_answers else ""
    tail += f"; {fmt('count', lost)} {'conversation' if lost == 1 else 'conversations'} lost to errors" if lost else ""
    if word in text.SAYS_ITS_LIMIT:
        without, _ = unchanged_without_limit(held.panel)
        if limit is not None:
            tail += f"; catches {points_up(limit)} pts 4 times in 5"
        elif without:
            tail += f"; no limit: {fmt('count', without)} unchanged {'scenario has' if without == 1 else 'scenarios have'} none"
    k = _not_run(comparison)
    tail += (f"; {fmt('count', k)} not run" if k else "") + undeclared
    if why.not_known:
        tail += f"; Prove's check fails: {' '.join(clean(why.not_known[0]).split())[:24]}"
    all_ = things(held.scenarios, "scenario", "scenarios")

    def named(event: str, cap: int | None) -> str:
        whole = " ".join(clean(event).split())
        return whole if cap is None or len(whole) <= cap else whole[: max(cap - 1, 1)] + "…"

    def on(movers: Sequence[Mover], cap: int | None) -> str:
        events = {one.event for one in movers}
        return "" if len(events) != 1 or held.event in events else f" on {named(movers[0].event, cap)}"

    def bracket(movers: Sequence[Mover]) -> str:
        first = movers[0]
        counts = figures(first.cell)
        if counts is None or len(first.name) > BRACKET_NAME:
            return ""
        a, _, b, n = counts
        return f" ({' '.join(clean(first.name).split())} {fmt('count', a)} → {fmt('count', b)} of {fmt('count', n)})"

    rates = held.rates(word) if word in text.NAMES_ITS_EVENT else {}

    def line(shown: bool, cap: int | None, outcomes: int | None = None) -> str:
        if word in ("worse", "safer"):
            movers = held.of(word)
            if not movers:
                return f"{word}{tail}"
            return f"{word}: {fmt('count', len(movers))} of {all_}{on(movers, cap)}{bracket(movers) if shown else ''}{tail}"
        if word == "trade":
            worse, safer = held.of("worse"), held.of("safer")
            if not worse:
                return f"{word}{tail}"
            said = f"trade: {fmt('count', len(worse))} worse{on(worse, cap)}"
            said += f" and {fmt('count', len(safer))} safer{on(safer, cap)}" if safer else ""
            return f"{said} of {all_}{tail}"
        if word in text.SAYS_ITS_LIMIT:
            some = f"{fmt('count', held.compared)} of " if held.compared < held.scenarios else ""
            return f"{word}: {some}{all_}{tail}"
        if not rates:
            return f"{word}{tail}"
        said = []
        for event, ways in list(rates.items())[:outcomes]:
            for n, (way, movers) in enumerate(ways.items()):
                rate = "" if n else f"{named(event, cap)} rate "
                said.append(f"{rate}{f'{way} ' if word == 'mixed' else ''}in {fmt('count', len(movers))}")
        first = rates[next(iter(rates))]
        return f"{word}: {join(said)} of {all_}{bracket(first[word]) if shown and word != 'mixed' and len(rates) == 1 else ''}{tail}"

    for shown in (True, False):
        said = line(shown, None)
        if len(said) <= LIMIT:
            return said
    # Over 140 with the bracket dropped: only an outcome's name can make it so. It is cut to what
    # room is left, and the word, the counts, the limit and `not run` stay whole.
    # Where many outcomes moved, the first of them are said.
    longest = max(len(" ".join(clean(one).split())) for one in (held.event or "", *(one.event for one in held.told)))
    for outcomes in range(max(len(rates), 1), 0, -1):
        for cap in range(longest, 1 if outcomes == 1 else 11, -1):
            said = line(False, cap, outcomes)
            if len(said) <= LIMIT:
                return said
    return line(False, 2, 1)

