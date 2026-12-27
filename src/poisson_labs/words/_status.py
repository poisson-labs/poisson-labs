"""A pull request's commit status: Prove's verdict in one line, and the lab's own fixed lines for
every ending that has no verdict.

A status line is plain text of at most 140 characters (the lab's own rule). The
word, its counts and the limit are Prove's, from the comparison's `diff/1`; the lab adds the
scenarios it did not run, a count of records. Nothing here says what to do.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from . import _text as text
from ._clean import clean
from ._lines import unchanged_without_limit
from ._numbers import fmt, points_up
from ._read import count, get, reads
from ._refs import event_of, success_of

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


def status_line(comparison: Mapping[str, Any]) -> str | None:
    """The line for a comparison (the comparison document, Prove's `diff/1` inside it): Prove's
    word first, its counts, the first scenario that moved in a bracket, the limit (rounded up, as
    `limit_sentence` gives it), and how many scenarios were not run.

    With no limit to state, the line says why: unchanged scenarios with no detection limit, by
    their count, or every scenario moved.

    `None` for a comparison with no verdict, one stopped at the cap, a word that is not one of
    Prove's eight, or a document this version does not read. To fit 140 characters the bracket is
    dropped first; the word, the counts, the limit and `not run` are never cut."""
    if not reads(comparison, COMPARISON) or get(comparison, "stopped") == "cap":
        return None
    prove = get(comparison, "prove")
    if not reads(prove, DIFF):
        return None
    word = get(comparison, "verdict")
    if word not in text.PROVE_VERDICTS or get(prove, "verdict") not in (None, word):
        return None
    event, panel = event_of(prove)
    # With no success declared the line says so, unless it names the event it counts.
    undeclared = NO_SUCCESS if success_of(prove) is None and word not in text.NAMES_ITS_EVENT else ""
    if event is None:
        return f"{word}{NO_SUCCESS}" if get(prove, "by_event") else None  # only `app_error` is held
    # Prove says what the event is with `kind`: `failure`, `success`, or null for an event that
    # is neither. Every panel carries `n_safer` and `n_worse`, null when there is no kind, so
    # their presence says nothing. A document with no `kind` at all is read by those counts.
    if "kind" in panel:
        kinded = panel.get("kind") in ("failure", "success")
    else:
        kinded = count(panel.get("n_worse")) is not None and count(panel.get("n_safer")) is not None
    keys = ("n_safer", "n_worse", "n_unchanged") if kinded else ("n_higher", "n_lower", "n_unchanged")
    held = [count(panel.get(key)) for key in keys]
    if any(one is None for one in held):
        return None
    n = fmt("count", sum(held))  # type: ignore[arg-type]
    c = {key: fmt("count", count(panel.get(key)) or 0) for key in ("n_safer", "n_worse", "n_higher", "n_lower")}
    limit = panel.get("max_mde_unchanged")
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, (int, float, str, Decimal))):
        return None
    # A null limit: unchanged scenarios with no detection limit (Prove 0.7.2 counts them), or
    # every scenario moved.
    without, _ = unchanged_without_limit(panel)
    if limit is not None:
        end = f"; could not have seen under {points_up(limit)} pts"
    elif without:
        end = f"; no limit: {fmt('count', without)} unchanged {'scenario has' if without == 1 else 'scenarios have'} none"
    else:
        end = "; every scenario moved, so no limit"

    moved = None
    cells = panel.get("cells") if isinstance(panel.get("cells"), (list, tuple)) else []
    first = next((cell for cell in cells if isinstance(cell, Mapping) and get(cell, "verdict") not in (None, "unchanged")), None)
    if first is not None:
        scenario = get(get(first, "config"), "scenario")
        figures = [count(get(first, key)) for key in ("events_a", "events_b", "n_b")]
        if isinstance(scenario, str) and len(scenario) <= BRACKET_NAME and None not in figures:
            a, b, n_b = (fmt("count", one) for one in figures)  # type: ignore[arg-type]
            moved = f"{' '.join(clean(scenario).split())} {a} → {b} of {n_b}"
    k = _not_run(comparison)
    tail = (f"; {fmt('count', k)} not run" if k else "") + undeclared
    worse, safer = count(panel.get("n_worse")), count(panel.get("n_safer"))

    def line(bracket: str | None, name: str | None) -> str:
        b = f" ({bracket})" if bracket else ""
        # Prove's word is for every outcome it compared and the counts are one outcome's: a count
        # of 0 of what the word says happened is left out.
        if (word == "worse" and worse == 0) or (word == "safer" and safer == 0) or (word == "trade" and worse == 0):
            return f"{word}{end}{tail}"
        if word == "worse":
            return f"worse: {c['n_worse']} of {n} scenarios{b}{end}{tail}"
        if word == "safer":
            return f"safer: {c['n_safer']} of {n} scenarios{b}{end}{tail}"
        if word == "trade" and safer == 0:
            return f"trade: {c['n_worse']} worse of {n} scenarios{end}{tail}"
        if word == "trade":
            return f"trade: {c['n_worse']} worse and {c['n_safer']} safer of {n} scenarios{end}{tail}"
        if word == "no significant change":
            return f"no significant change: {n} scenarios{end}{tail}"
        if word == "too small to tell":
            if limit is None:
                return f"too small to tell: {n} scenarios{end}{tail}"
            return f"too small to tell: could not have seen under {points_up(limit)} pts; {n} scenarios{tail}"
        if word == "higher":
            return f"higher: {name} rate in {c['n_higher']} of {n} scenarios{b}{end}{tail}"
        if word == "lower":
            return f"lower: {name} rate in {c['n_lower']} of {n} scenarios{b}{end}{tail}"
        return f"mixed: {name} rate higher in {c['n_higher']} and lower in {c['n_lower']} of {n} scenarios{end}{tail}"

    named = " ".join(clean(event).split())
    long = line(moved, named)
    if len(long) <= LIMIT:
        return long
    short = line(None, named)
    if len(short) <= LIMIT:
        return short
    # The line is over 140 even with the bracket dropped: only an event's name can make it so.
    # The event's name is cut, and the word, the counts, the limit and `not run` stay whole.
    room = len(named) - (len(short) - LIMIT) - 1
    return line(None, named[: max(room, 1)] + "…")
