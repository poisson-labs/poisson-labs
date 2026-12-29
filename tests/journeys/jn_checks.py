"""What the journeys' tests share: the builds a test waits on, and the readings every journey's
checks make (a verdict's limit, the words no screen may use, the planted markers).

Every figure a check compares is read from the run's own Prove or Trace document, or from the
lab's record of it; none is written here (JN.8).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from decimal import ROUND_HALF_EVEN, Decimal, ROUND_CEILING
from typing import Any

import jn_machine as m

# --- what a test waits on --------------------------------------------------------------------------------

FIRST_RUN = "the lab's first-run build"
JOURNEYS = "the journeys build"


def waits(build: str, what: str) -> str:
    """The sentence a `waits` mark carries: the build, then what it must make."""
    return f"{build}: {what}"


# --- the funnel ---------------------------------------------------------------------------------------------

#: One row of a funnel as a page draws it: the step's number, its name, how many reached it and how
#: many ended there (`trace.js`'s `funnelRow`, read as the row's text).
FUNNEL_ROW = re.compile(r"^\s*(\d+)\s+(.+?)\s+(?:\d[\d,]* reached|not given)\s+(\d[\d,]*) ended here", re.S)

#: How a row that groups several steps ends its name: its most common step, then how many others.
OTHERS = re.compile(r" and \d+ others?$")


def funnel_rows(funnel: dict[str, Any] | None) -> list[tuple[str, str, int]]:
    """Each row of a funnel that gives its ended count: `(step, name, ended here)`, in the
    funnel's order. The name is the row's most common step, without "and N others". A row whose
    count is not given is left out."""
    rows = []
    for step in (funnel or {}).get("steps") or []:
        found = FUNNEL_ROW.match(step.get("text") or "")
        if found is not None:
            name = OTHERS.sub("", found.group(2).strip())
            rows.append((found.group(1), name, int(found.group(3).replace(",", ""))))
    return rows


def ended_step(funnel: dict[str, Any] | None) -> str | None:
    """The name of the step the funnel says the conversations ended at: the row with the most
    "N ended here", above zero. Every row says "N ended here", zeros included, so the first row
    that says it names nothing. `None` when no row counts one."""
    counted = [row for row in funnel_rows(funnel) if row[2] > 0]
    if not counted:
        return None
    most = max(row[2] for row in counted)
    return next(name for _, name, ended in counted if ended == most)


# --- the sentences every journey looks for ------------------------------------------------------------------

#: The sentence of what Poisson does: the first screen's one sentence.
WHAT_IT_DOES = "Poisson tells you whether a change made your system better or worse, and how sure the measurement is."
#: Any limit, however worded: a sentence of what a run could or could not have seen or caught.
ANY_LIMIT = re.compile(r"catches a change of|could not have seen a change|could (?:have )?caught? a change|smallest (?:fall|rise|change) it could", re.I)
LIMIT = re.compile(r"This run catches a change of ([0-9]+(?:\.[0-9]+)?) points or more at least 4 times in 5, and can miss a smaller one\.")
#: Prove's words for a run in which something moved. Their limit is asked for: `/stats` in the
#: chat, "How sure" on the change's page. Under the other two words it is part of the answer.
MOVED = ("worse", "safer", "trade", "higher", "lower", "mixed")
#: Where such an answer says its limit is: the chat's `more` row, or the link to the change's page.
WHERE_ITS_LIMIT_IS = re.compile(r"(?m)^\s*(?:more\s+/stats\b|open\s+http\S+/changes/\d+)")
GATE = re.compile(r"Prove's default asks a design to catch a change of ([0-9]+(?:\.[0-9]+)?) points; this demo's ([0-9]+) "
                  r"conversations a scenario a side were let through at ([0-9]+(?:\.[0-9]+)?) points\.")
#: The words no screen or result may hold (JN.7).
BANNED = ("ship", "block", "safe", "pass", "fixed", "episode")
#: The two paid lines shown while their calls are reserved: a change's printable memo and the
#: team's shared setup. Any other paid line is a feature whose call is reserved, and stays unshown.
SHOWN_PAID = ("A printable memo for this change.", "One setup the team shares.")
#: Changes' paid line for the history across machines: a reserved call, shown today.
HISTORY_PAID = "Every change from every machine and pull request, over 30 days."
#: Words of a sign-in, which no journey shows.
LOGIN_WORDS = ("login", "log in", "sign in", "sign up")


def paid_lines(views) -> list[tuple[str, str]]:
    """Each paid line a journey's pages showed, by the view it was read in."""
    return [(str(v.get("tag")), line) for v in views for line in (v.get("pieces") or {}).get("paid-line") or []]


def reserved_paid(views, *, history: bool) -> list[tuple[str, str]]:
    """The paid lines on a reserved call: all but the two shown, with or without the history line."""
    return [(tag, line) for tag, line in paid_lines(views)
            if not any(shown in line for shown in SHOWN_PAID) and (history or HISTORY_PAID not in line)]


#: A dollar amount, as a proposal would suggest one.
MONEY_SUGGESTED = re.compile(r"\$\s?[0-9]")
SERVER_STARTED = re.compile(r"started the (?:lab's )?local server at localhost:(\d+)")


def not_seen_line(plan: dict[str, Any]) -> str:
    """What a comparison that covers every scenario says of those recorded runs did not show
    reaching the change, from its plan's own figures: how many, in how many conversations, and the
    first day and the last. How to ask for the smaller one follows it, in each surface's words."""
    seen = plan["not_seen"]
    one = len(seen["scenarios"]) == 1
    days = " to ".join(dict.fromkeys((seen["first_day"], seen["last_day"])))
    return (f"{len(seen['scenarios'])} {'scenario was' if one else 'scenarios were'} not seen to reach this change, in "
            f"{seen['conversations']:,} conversations recorded {days}. {'It is' if one else 'They are'} in this plan. "
            f"To leave {'it' if one else 'them'} out:")


def points(fraction: Any) -> str:
    """A fraction as the lab words points: one decimal place, a whole number without one."""
    value = (Decimal(str(fraction)) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN)
    return str(value.quantize(Decimal("1"))) if value == value.to_integral() else str(value)


def limit_points(fraction: Any) -> str:
    """A limit as the lab words it: points to one decimal, rounded up, so a limit is never shown
    smaller than it is."""
    return str((Decimal(str(fraction)) * 100).quantize(Decimal("0.1"), rounding=ROUND_CEILING))


def find(doc: Any, key: str) -> Iterator[Any]:
    """Every value held under `key`, at any depth."""
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k == key:
                yield v
            yield from find(v, key)
    elif isinstance(doc, list):
        for v in doc:
            yield from find(v, key)


def limit_of(diff: dict[str, Any], event: str = "resolved") -> str:
    """The limit sentence's figure, from the comparison's own `diff/1`: the smallest change of the
    event's rate the run could have seen."""
    held = ((diff.get("by_event") or {}).get(event) or {})
    value = held.get("max_mde_unchanged")
    assert value is not None, f"diff/1 holds no limit for {event}: {json.dumps(held)[:600]}"
    return limit_points(value)


def gate_of(diff: dict[str, Any]) -> tuple[str, str]:
    """The power-gate line's two figures: the conversations a scenario a side, and the threshold
    in points, from the comparison's own `diff/1`."""
    threshold = diff.get("threshold")
    assert threshold is not None, "diff/1 holds no threshold"
    sides = {row.get("rows_b") for row in diff.get("coverage") or [] if row.get("comparable")}
    assert len(sides) == 1, f"diff/1's comparable scenarios do not hold one count a side: {sides}"
    return str(sides.pop()), points(threshold)


def verdict_lines(text: str, words: Iterable[str]) -> list[str]:
    """The lines of a text that show a verdict word as a verdict: alone at the line's start, or as
    the answer's first word."""
    found = []
    for line in text.splitlines():
        bare = line.strip()
        for word in words:
            if bare == word or re.match(rf"^{re.escape(word)}\s{{2,}}\S", bare) or re.match(rf"^{re.escape(word)}$", bare):
                found.append(line)
    return found


#: "block" in the senses that are not a verdict: a part of the setup file, and a run that is not
#: held back. Only the verdict word is banned.
BLOCK_NOT_A_VERDICT = re.compile(
    r"\bblock by block\b|\b(?:this|each|that|the|a|one|two|three|four|every|next|last|its|which) blocks?\b"
    r"|\bblocks? (?:\d+|one|two|three|four)\b|\bnever blocks? a run\b|\bblocks? in order\b",
    re.I,
)


def banned_in(text: str) -> list[str]:
    """Each banned word as a word of its own in a text, with the line it is on: a word inside
    another word or name (`safer`, `guardrail_blocked`) is not counted, nor "block" where it names
    a part of the setup file or says a run is not held back."""
    hits = []
    for line in text.splitlines():
        for word in BANNED:
            said = BLOCK_NOT_A_VERDICT.sub("", line) if word == "block" else line
            if re.search(rf"(?<![\w-]){word}(?:s|es|d|ed|ped|ping|ing)?(?![\w-])", said, re.I):
                hits.append(f"{word}: {line.strip()[:200]}")
    return hits


def markers_in(blob: str) -> list[str]:
    """Every planted marker's value, or the marker stem, found in a text."""
    found = [name for name, value in {**m.MARKERS, **m.DOTENV_MARKERS}.items() if value in blob]
    if m.MARKER_STEM in blob and not found:
        found.append(m.MARKER_STEM)
    return found


def chat_answer(text: str, after: str) -> str:
    """What the chat printed after a line typed, without the input area's redraws."""
    at = text.rfind(after)
    tail = text[at + len(after):] if at >= 0 else text
    return "\n".join(line for line in tail.splitlines() if not line.startswith(("›", "─")) and "· no model" not in line)


def strings_of(doc: Any) -> Iterator[str]:
    """Every string value in a document, keys aside: what a result says, not how it is keyed."""
    if isinstance(doc, str):
        yield doc
    elif isinstance(doc, dict):
        for v in doc.values():
            yield from strings_of(v)
    elif isinstance(doc, list):
        for v in doc:
            yield from strings_of(v)
