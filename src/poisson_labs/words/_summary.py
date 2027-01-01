"""A pull request check's summary: the whole answer as Markdown, in four parts, from the same
records the commit status was built from. The words layer's fixed lines and the downstream
layer's sentences are used unchanged; no model words any of it.

A name read from a file (a scenario, a part, a change's label, a run) is printed only inside a
code span, with any backtick in it replaced, so no name can become a link, an image, a heading, a
mention or HTML; angle brackets and ampersands outside code spans are escaped.
Every list shows at most 40 items and counts the rest; a summary over 900,000 bytes is cut at a
list's row with one fixed line.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any

from . import _plan as plan_words
from . import _text as text
from ._clean import clean, slot
from ._found import found, names_in
from ._lines import panel_limit
from ._numbers import fmt
from ._read import count, get
from ._refs import apart, axes_of, cells_of, config_of, figures, name_of, rows_of
from ._status import BASELINE_COMMAND
from ._verdict import verdict

LIST_CAP = 40
SIZE_CAP = 900_000
REST = "The rest is in the result file."
PARTS = ("### 1. What changed", "### 2. What was simulated", "### 3. What it found", "### 4. What held the same")
OUTCOMES = {"reached": "reached", "not_seen": "not seen in recorded runs", "unknown": "not known"}
NOT_POSTED = "The commit status could not be posted: GitHub refused it three times. What the check found is below."
SAME = "The same {n} conversations, by scenario and seed, before and after."
NOT_PAIRED = "Before and after were not the same conversations, so there is no verdict."
BEHIND = "The baseline ran {n} before this pull request's base: what changed in them is counted here too."
ALSO_EDITS = ("This pull request also edits poisson.yml. The check ran under the base branch's copy; "
              "the edit takes effect once it is on the base branch.")
STARTED_BY = "Started by the Poisson workflow"
BY_HAND = "a person started it by hand"
OPEN_IT = ("Open it on your own machine: download poisson-result from this run's Artifacts, then  \n"
           "`poisson open poisson-result.zip`")
TEXT_HELD = ("This result file holds your system's prompts and outputs, and anyone who can read this "
             "repository can download it.")
#: The one more sentence after a no-verdict line, where there is a next step.
NEXT: Mapping[str, str] = {
    "no_baseline": f"To make one: `{BASELINE_COMMAND}`.",
    "baseline_not_on_branch": f"To make one on this branch: `{BASELINE_COMMAND}`.",
    "scoring_changed": (f"Measure it on the default branch, once these rules are there: `{BASELINE_COMMAND}`. It costs one baseline, and every "
                        "pull request is then compared with it. A baseline measured on this pull request's own branch costs as much and does "
                        "not end this check: a check reads only a baseline whose commit its base branch holds."),
    "stopped_cap": "The rest of the plan runs when a person runs this workflow again.",
    "stopped": "The rest of the plan runs when a person runs this workflow again.",
    "over_cap": "The cap is the base branch's poisson.yml's; a person changes it there.",
    "over_month_cap": "This month's cap is the base branch's poisson.yml's; a person changes it there.",
    "fork": "A maintainer starts it with Run workflow, giving this pull request's number.",
}
BASELINE_DONE = "The baseline finished."
_UNREAD = re.compile(r"(?P<before>The rules? on )(?P<tools>.+)(?P<after> could not be read: [^:]+)")
TOO_SMALL_NEXT = "A larger baseline is the next step: more conversations for each scenario."


# --- Markdown that holds names as data ------------------------------------------------------------


def code(name: Any, *, cell: bool = False) -> str:
    """A name as a code span: cleaned, on one line, its backticks replaced. In a table's cell a
    `|` is escaped too, so it cannot end the cell."""
    held = " ".join(clean(name).replace("`", "'").split()) or " "
    if cell:
        held = held.replace("|", "\\|")
    return f"`{held}`"


def plain(said: str) -> str:
    """Text that is not a name: angle brackets and ampersands escaped."""
    return said.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def spanned(line: str, names: Iterable[str]) -> str:
    """One of the words layer's fixed lines with every name in it put in a code span. The longest
    name is placed first, and a name is found as the line placed it: whole, cleaned, or cut."""
    found: set[str] = set()
    for name in names:
        if isinstance(name, str) and name:
            found.update(one for one in (name, clean(name), slot(name)) if one.strip())
    taken = [False] * len(line)
    marks: list[tuple[int, int]] = []
    for name in sorted(found, key=len, reverse=True):
        start = line.find(name)
        while start >= 0:
            end = start + len(name)
            if not any(taken[start:end]):
                marks.append((start, end))
                for i in range(start, end):
                    taken[i] = True
            start = line.find(name, start + 1)
    out, at = [], 0
    for start, end in sorted(marks):
        out.append(plain(line[at:start]))
        out.append(code(line[start:end]))
        at = end
    out.append(plain(line[at:]))
    return "".join(out)


def things(n: int, one: str, many: str | None = None) -> str:
    return f"{fmt('count', n)} {one if n == 1 else (many or one + 's')}"


def money(value: Any) -> str:
    """A money string as a fixed line prints it: `$2.00`, `$0.61`; at least two places."""
    held = Decimal(str(value))
    held = held.quantize(Decimal("0.01")) if held == held.quantize(Decimal("0.01")) else held.normalize()
    return f"${format(held, 'f')}"


def month_left(estimate: Any, left: Any, cap: Any) -> str:
    """The figures behind a check not run for the month's cap, on one line: the estimate when a
    plan was made, what is left of the month, and the month's cap. The status line holds none."""
    rest = f"{money(left)} is left of {money(cap)} for this month."
    return rest if estimate is None else f"Estimated at {money(estimate)}, and {rest}"


class _Out:
    """The summary as blocks; a table's rows are each a block, so the cut falls between them."""

    def __init__(self) -> None:
        self.blocks: list[tuple[str, bool]] = []

    def line(self, said: str) -> None:
        self.blocks.append((said + "\n", False))

    def gap(self) -> None:
        self.blocks.append(("\n", False))

    def table(self, head: Sequence[str], rows: Sequence[Sequence[str]], more: int = 0) -> None:
        """At most 40 rows, then a line that counts the rest."""
        if not rows:
            return
        self.line("| " + " | ".join(head) + " |")
        self.line("|" + "|".join("---" for _ in head) + "|")
        for row in rows[:LIST_CAP]:
            self.blocks.append(("| " + " | ".join(row) + " |\n", True))
        rest = max(0, len(rows) - LIST_CAP) + more
        if rest:
            self.gap()
            self.line(f"and {fmt('count', rest)} more")
        self.gap()

    def text(self) -> str:
        whole = "".join(said for said, _ in self.blocks)
        if len(whole.encode("utf-8")) <= SIZE_CAP:
            return whole
        room = SIZE_CAP - len(("\n" + REST + "\n").encode("utf-8")) - 4
        kept, size = [], 0
        for said, _ in self.blocks:
            size += len(said.encode("utf-8"))
            if size > room:
                break
            kept.append(said)
        return "".join(kept) + "\n" + REST + "\n"


# --- the summary ------------------------------------------------------------------------------------


def _names_of(comparison: Mapping[str, Any]) -> list[str]:
    """Every name the fixed lines for this comparison can hold: the label, the event, the scenarios
    of Prove's cells, and what Prove left out."""
    names: list[str] = []
    label = get(comparison, "label")
    if isinstance(label, str):
        names.append(label)
    prove = get(comparison, "prove")
    names += names_in(prove)
    left_out = get(prove, "left_out")
    names += [one for one in left_out if isinstance(one, str)] if isinstance(left_out, list) else []
    return names


def _unread_rule(said: str) -> str:
    """The job's sentence on rules that could not be read, with each tool it names ("a", "a and b",
    "a, b and c") in a code span."""
    held = _UNREAD.fullmatch(said)
    if held is None:
        return code(said)
    parts = re.split(r"(, | and )", held["tools"])
    return plain(held["before"]) + "".join(part if n % 2 else code(part) for n, part in enumerate(parts)) + plain(held["after"])


def summary(report: Mapping[str, Any]) -> str:
    """The summary of one system's check or baseline, from what the run read.

    `report` holds: `system`; `ending` (`state`, `description`, `reason`); `posted` (whether
    the final status was taken); `kind` (`check` or `baseline`); `comparison` (the
    comparison's document) and `check` (its check's); `log_line`, the job's last line where it
    broke; `downstream` (`headline`, `lines` as `(about, sentence)` pairs, `whole`) or `None`;
    `changed`, `reaches` and `scenarios`, the downstream lists as `(items, left_out)`; `head`,
    `baseline` (`name`, `commit`) and `behind`; `simulated` (`run`, `of`, `conversations`,
    `spent`, `cap`, `seconds`); `same`; `not_run` as `(name, outcome)` pairs, with `not_seen`, how
    many conversations did not show them reaching the change and when; `month` (`spent`, `cap`); `edits_workflow`; `started` (`event`, `run`, `attempt`); `ran`, the commands as
    lines; `text`; and, each where the job's result says it, `call_limit`, `rule_unread` and
    `any_answer`."""
    out = _Out()
    system = str(report.get("system") or "")
    if report.get("posted") is False:
        out.line(NOT_POSTED)          # rule: when the final status was not taken, the first line says so
        out.gap()
    out.line(f"## poisson / {plain(system)}")
    out.gap()
    ending = report.get("ending") or {}
    comparison = report.get("comparison") or {}
    reason = ending.get("reason")
    told = verdict(comparison, check=report.get("check") or None) if reason is None and comparison else None
    names = _names_of(comparison) if comparison else []

    # --- the first block: the verdict's fixed lines, or the ending's own line and its next step
    if told is not None and told.word in text.PROVE_VERDICTS and told.lines:
        for i, line in enumerate(told.lines):
            lead = f"**{told.word}** · " if i == 0 else ""
            out.line(f"{lead}{spanned(line.text, names)} · {line.tool or 'the lab'}")
            out.gap()
        if told.word == "too small to tell":
            # The chat's own next step: where conversations were lost, a larger run loses its own.
            out.line(TOO_SMALL_NEXT if told.next in (None, text.NEXT_BASELINE) else f"next  poisson, then {code(told.next)}")
            out.gap()
    else:
        said = str(ending.get("description") or "")
        out.line(plain(said) if said else BASELINE_DONE if report.get("kind") == "baseline" else "")
        out.gap()
        if reason in NEXT:
            out.line(NEXT[reason])
            out.gap()
        if reason == "not_paired":
            out.line(NOT_PAIRED)
            out.gap()
        if isinstance(report.get("log_line"), str):
            out.line(f"The job's last log line: {code(report['log_line'])}")
            out.gap()
        if isinstance(report.get("refusal"), str):
            out.line(plain(report["refusal"]))
            out.gap()

    # --- 1. What changed
    out.line(PARTS[0])
    downstream = report.get("downstream")
    if isinstance(downstream, Mapping):
        for about, sentence in downstream.get("lines") or ():
            if about in _NOT_WHOLE:
                out.line(plain(sentence))
                out.gap()
        out.line(f"{plain(downstream.get('headline') or '')} · poisson-graph")
        out.gap()
        for about, sentence in downstream.get("lines") or ():
            if about not in _NOT_WHOLE:
                out.line(plain(sentence))
                out.gap()
        items, more = report.get("changed") or ((), 0)
        out.table(("part changed", "how it reaches"), [(code(one.get("node"), cell=True), plain(str(one.get("status") or "")))
                                                       for one in items], more)
        items, more = report.get("reaches") or ((), 0)
        out.table(("part reached", "kind"), [(code(one.get("node"), cell=True), plain(str(one.get("kind") or "not known")))
                                             for one in items], more)
        items, more = report.get("scenarios") or ((), 0)
        rows = []
        for one in items:
            runs, reaching = count(one.get("runs")), count(one.get("reaching"))
            rows.append((code(one.get("scenario"), cell=True), OUTCOMES.get(str(one.get("outcome")), "not known"),
                         "not known" if runs is None else fmt("count", runs),
                         "not known" if reaching is None else fmt("count", reaching)))
        out.table(("scenario", "outcome", "recorded runs", "runs that reach this change"), rows, more)
    elif report.get("kind") == "baseline":
        out.line("A baseline asks nothing about a pull request.")
        out.gap()
    else:
        out.line("What this pull request reaches was not asked.")
        out.gap()
    baseline = report.get("baseline")
    if isinstance(report.get("head"), str) and isinstance(baseline, Mapping) and baseline.get("name"):
        on = f", which ran on {code(baseline['commit'])}" if isinstance(baseline.get("commit"), str) else ""
        out.line(f"Head {code(report['head'])} against the baseline {code(baseline['name'])}{on}.")
        out.gap()
    for note in ("no_version", "call_limit", "rule_unread", "any_answer"):
        if isinstance(report.get(note), str):
            out.line(_unread_rule(report[note]) if note == "rule_unread" else plain(report[note]))
            out.gap()
    behind = count(report.get("behind"))
    if behind:
        out.line(BEHIND.format(n=things(behind, "commit")))
        out.gap()
    if report.get("edits_workflow"):
        out.line(ALSO_EDITS)
        out.gap()

    # --- 2. What was simulated
    out.line(PARTS[1])
    same = count(report.get("same"))
    if reason == "not_paired":
        out.line(NOT_PAIRED)
        out.gap()
    elif same:
        out.line(SAME.format(n=fmt("count", same)))
        out.gap()
    simulated = report.get("simulated")
    if isinstance(simulated, Mapping):
        run, of = count(simulated.get("run")), count(simulated.get("of"))
        said = []
        if run is not None and of is not None:
            said.append(f"{fmt('count', run)} of {things(of, 'scenario')}")
        if count(simulated.get("conversations")) is not None:
            said.append(things(simulated["conversations"], "conversation"))
        line = ", ".join(said) + (", on your runner." if said else "")
        if simulated.get("spent") is not None and simulated.get("cap") is not None:
            line += f" {money(simulated['spent'])} of the {money(simulated['cap'])} cap"
            line += f", in {fmt('duration', simulated['seconds'])}." if simulated.get("seconds") is not None else "."
        if line.strip():
            out.line(line.strip())
            out.gap()
    else:
        out.line("Nothing was simulated.")
        out.gap()
    not_run = list(report.get("not_run") or ())
    if not_run:
        out.line(plan_words.left_out(len(not_run), report.get("not_seen"), what="this pull request", asked="by this workflow's setting"))
        out.gap()
        out.table(("scenario not run", "why"), [(code(name, cell=True), OUTCOMES.get(str(outcome), "not known")) for name, outcome in not_run])
    month = report.get("month")
    if isinstance(month, Mapping) and month.get("left") is not None and month.get("cap") is not None:
        out.line(month_left(month.get("estimate"), month["left"], month["cap"]))
        out.gap()
    if isinstance(month, Mapping) and month.get("spent") is not None and month.get("cap") is not None:
        out.line(f"{money(month['spent'])} of {money(month['cap'])} spent by this workflow this month on this runner.")
        out.gap()

    # --- 3. What it found, and 4. what held the same: the scenarios as the first lines count them
    held = found(get(comparison, "prove")) if told is not None and told.word in text.PROVE_VERDICTS else None
    event = None if held is None else held.event
    out.line(PARTS[2])
    if held is not None and held.movers:
        # The outcome is named where a scenario moved on another than the comparison's own.
        if any(one.event != event for one in held.told):
            rows = [(row[0], code(one.event, cell=True), *row[1:]) for one, row in ((one, _cell_row(one.cell, one.name)) for one in held.told)]
            out.table(("scenario", "outcome", "before", "after", "how sure"), rows)
        else:
            out.table(("scenario", "before", "after", "how sure"), [_cell_row(one.cell, one.name) for one in held.movers])
    elif held is not None:
        out.line("No scenario moved significantly.")
        out.gap()
    else:
        out.line("A baseline has no verdict: it is what a change is measured against." if report.get("kind") == "baseline"
                 else "There is no verdict.")
        out.gap()
    out.line(PARTS[3])
    if held is not None:
        axes = axes_of(rows_of(get(comparison, "prove")))
        out.table(("scenario", "before", "after"), [_cell_row(cell, name_of(cell, axes))[:3] for cell in cells_of(held.panel)
                                                   if config_of(cell) not in held.moves and not apart(cell)])
    if held is not None:
        said_limit = panel_limit(held.panel, axes=held.axes)
        if said_limit is not None:
            out.line(spanned(said_limit, names))
            out.gap()

    # --- what follows the four parts
    started = report.get("started") or {}
    line = f"{STARTED_BY} · {plain(str(started.get('event') or ''))} · run {started.get('run')}, attempt {started.get('attempt')}"
    if started.get("event") == "workflow_dispatch":
        line += f" · {BY_HAND}"
    out.line(line)
    out.gap()
    for one in report.get("ran") or ():
        out.line(f"ran   {code(one)}  ")
    out.gap()
    out.line(OPEN_IT)
    if report.get("text"):
        out.gap()
        out.line(TEXT_HELD)
    return out.text()


_NOT_WHOLE = frozenset({"repo_not_described", "unplaced", "not_looked_at_not_known", "not_looked_at_not_a_checkout", "not_looked_at_other_repo"})


def _cell_row(cell: Mapping[str, Any], name: str | None) -> tuple[str, str, str, str]:
    held = figures(cell)
    side = ["not known", "not known"] if held is None else [f"{fmt('count', a)} of {fmt('count', n)}" for a, n in (held[:2], held[2:])]
    q = get(cell, "q")
    sure = "no label"
    try:
        held = float(q)
        sure = next((label for bound, label in text.HOW_SURE if held < bound), "no label")
    except (TypeError, ValueError):
        pass
    return code(name, cell=True), side[0], side[1], sure
