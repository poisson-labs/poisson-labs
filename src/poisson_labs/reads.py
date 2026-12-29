"""What the chat's `/verdict`, `/where` and `/stats` and the MCP server's read tools read, and
the rules that choose it. One set of rules, so the two surfaces read the same documents and
print the same figures.

Every function takes the lab's API client and asks only the contract's read calls. What the
local server refuses is raised as `Refused`, with the server's own words; nothing here words an
answer.

- **Which change.** With none named, the newest comparison the server lists. A name is asked as
  given. A number (`3`, `#3`) is matched against the numbers of the comparisons listed, and is
  never asked as a name.
- **Which scenario.** On a change with none named: the first cell in Prove's order whose verdict
  is `worse`; with none, the first that moved; with none, the whole run.
- **The conversation worth opening.** The first by seed of the run's rows that ended at the step
  without resolving.
- **Which outcome counts as resolved.** The one the setup declares, `[outcomes] success`, whatever
  its name; "not resolved" is any other. A comparison's Prove document names it. A run alone has
  no such document, and the setup is asked.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs import words
from poisson_labs.client import CONTRACT, Api, Reply

#: The server's own sentence for a name it does not hold. The client writes it for a change's
#: number that no comparison has: that number is never asked of the server as a name.
NOT_FOUND = "There is no record of that name."
NOT_ANSWERING = "The local server did not start, so there is nothing to read yet."
NOT_ANSWERING_NEXT = "poisson up --foreground"
#: The line the chat and the where tool put above Trace's `cannot_say` sentences: Trace says what
#: it cannot say in its own words, and none of its sentences says that it is one.
CANNOT_SAY = "What Trace cannot say"

_NUMBER = re.compile(r"#?([0-9]{1,9})")


class Refused(Exception):
    """The local server did not answer the question: a contract error document, passed through
    with its own `error`, `reason`, `sentence` and `next`; or no answer at all. `result` is the
    result word a surface gives it: `refused`, or `unavailable`."""

    def __init__(self, result: str, error: str, reason: str | None, sentence: str, next: str | None = None) -> None:  # noqa: A002
        super().__init__(error)
        self.result, self.error, self.reason, self.sentence, self.next = result, error, reason, sentence, next


def refused(reply: Reply | None) -> Refused:
    """What a reply that is no answer is raised as."""
    if reply is None:
        return Refused("unavailable", "unavailable", "server_not_started", NOT_ANSWERING, NOT_ANSWERING_NEXT)
    doc = reply.doc if isinstance(reply.doc, Mapping) else {}
    error = doc.get("error") if isinstance(doc.get("error"), str) else None
    sentence = doc.get("sentence") if isinstance(doc.get("sentence"), str) else None
    reason = doc.get("reason") if isinstance(doc.get("reason"), str) else None
    next_ = doc.get("next") if isinstance(doc.get("next"), str) else None
    if error is None or sentence is None:
        return Refused("unavailable", "unavailable", "server_not_started", NOT_ANSWERING, NOT_ANSWERING_NEXT)
    if error == "not_in_this_version":
        # An older server: the lab's own line, naming the contract version the call needs.
        return Refused("refused", error, reason, words.older_server_line(CONTRACT), None)
    return Refused("unavailable" if reply.status == 503 or error == "unavailable" else "refused", error, reason, sentence, next_)


def need(reply: Reply | None) -> Reply:
    """An answer, or `Refused`."""
    if reply is None or not reply.ok:
        raise refused(reply)
    return reply


def not_found() -> Refused:
    return Refused("refused", "not_found", None, NOT_FOUND, None)


def is_number(change: str) -> int | None:
    """A change given by its number on this machine: `3` or `#3`."""
    found = _NUMBER.fullmatch(change.strip())
    return int(found[1]) if found else None


def setup_success(setup: Any) -> str | None:
    """`[outcomes] success` in the server's answer for a system's setup."""
    for key in ("parsed", "outcomes", "success"):
        setup = setup.get(key) if isinstance(setup, Mapping) else None
    return setup if isinstance(setup, str) and setup else None


def success_outcome(api: Api, system: str, comparison: Any = None) -> str:
    """The outcome that counts as resolved: the one the comparison's Prove document declares, or
    the setup's where there is no comparison or its document declares none; `resolved` when the
    setup cannot be read or names none."""
    declared = words.success_of(comparison.get("prove")) if isinstance(comparison, Mapping) else None
    if declared is None:
        reply = api.setup(system)
        declared = setup_success(reply.doc) if reply is not None and reply.ok else None
    return declared or words.RESOLVED


# --- which system ---------------------------------------------------------------------------------


def system_named(api: Api, name: str) -> tuple[Reply, list[Any], Mapping[str, Any] | None]:
    """The systems list's answer, every system it lists, and the one of that name (or `None`)."""
    first, listed = api.all_systems()
    first = need(first)
    found = next((one for one in listed if isinstance(one, Mapping) and one.get("name") == name), None)
    return first, listed, found


# --- which change ---------------------------------------------------------------------------------


def listed_changes(api: Api, system: str) -> tuple[Reply, list[Mapping[str, Any]]]:
    """The comparisons of a system, newest first."""
    first, held = api.all_comparisons(system)
    first = need(first)
    return first, [one for one in held if isinstance(one, Mapping) and isinstance(one.get("name"), str)]


def change_name(listed: list[Mapping[str, Any]], change: str | None) -> str | None:
    """The comparison a question is about: the newest when none is named (`None` when none is
    listed); the comparison of that number; or the name as given."""
    if change is None:
        return listed[0]["name"] if listed else None
    number = is_number(change)
    if number is None:
        return change
    for one in listed:
        if words.change_number(one["name"]) == number:
            return one["name"]
    raise not_found()


def baseline_of(api: Api, system: str) -> Reply | None:
    """The system's baseline, or `None` when the system has no baseline yet."""
    reply = api.baseline(system)
    if reply is not None and reply.status == 404 and reply.get("reason") == "no_baseline":
        return None
    return need(reply)


# --- a fix check ----------------------------------------------------------------------------------


#: What leads the line that says whether a fix brought its scenarios back.
FIX_CHECK = "fix check"


@dataclasses.dataclass
class Fix:
    """What a fix check's answer is worded from: the fix's record, and the document of the fix's
    own comparison, `None` when the job made none or the server no longer lists it. With no fix
    check on the system, `fix` is `None`. `success` is the setup's success outcome, read where
    there is no comparison to name it."""

    fix: Reply | None = None
    comparison: Reply | None = None
    success: str | None = None
    #: The comparison of the change the fix is for, where the fix was planned from a change.
    broke: Reply | None = None
    #: The files edited in the system's folder since the fix was measured.
    since: list[str] = dataclasses.field(default_factory=list)

    def answer(self, *, names: bool = True) -> words.Answer:
        """The fix check's answer, which the chat, the terminal and the tool say."""
        assert self.fix is not None
        return words.fix_check(self.fix.doc, None if self.comparison is None else self.comparison.doc, success=self.success, names=names,
                               broke=None if self.broke is None else self.broke.doc, since=self.since)

    def parts(self, answer: words.Answer) -> list[tuple[str | None, str | None, list[str]]]:
        """The answer's lines in their parts, each with the word that leads it and its tool:
        whether the scenarios are back leads with the check's own name, and each part under it with
        its tool's word, Trace's for the first and Prove's for the second. After a run the cap
        stopped no verdict's word leads any."""
        theirs = words.verdict(self.comparison.doc).word if self.comparison is not None else None
        out: list[tuple[str | None, str | None, list[str]]] = []
        for line in answer.lines:
            lead = "stopped" if answer.word == "stopped" else FIX_CHECK if line.about == "again" else \
                answer.word if line.tool == "Trace" else theirs if line.tool == "Prove" else None
            if not out or out[-1][:2] != (lead, line.tool):
                out.append((lead, line.tool, []))
            out[-1][2].append(line.text)
        return out


def fix_check(api: Api, system: str, name: str | None = None) -> Fix:
    """A fix check by its name or id, or, with none named, the newest the server lists.
    It asks the system's fix list, the fix's record, its comparison and the one of the change it is
    for, and, for a fix that made recordings and no comparison, the setup. Where the folder does not
    stand as the fix left it, it asks whether a change was measured after it, and what it edited."""
    if name is None:
        listed = need(api.fixes(system))
        items = listed.get("items") if isinstance(listed.get("items"), list) else []
        newest = next((one.get("name") for one in items if isinstance(one, Mapping) and isinstance(one.get("name"), str)), None)
        if newest is None:
            return Fix()
        name = newest
    fix = need(api.fix(name))
    comparison = fix.get("comparison")
    held = api.comparison(comparison) if isinstance(comparison, str) and comparison else None
    made = Fix(fix, held if held is not None and held.ok else None)
    source = fix.get("failing_from")
    of, run = (source.get(key) for key in ("name", "run")) if isinstance(source, Mapping) else (None, None)
    # A fix is planned from a change or from a run alone, whose name is the run's own.
    if made.comparison is not None and isinstance(of, str) and of and of != run:
        broke = api.comparison(of)
        made.broke = broke if broke is not None and broke.ok else None
    if made.comparison is not None:
        made.since = _since(api, system, made.comparison.doc)
    if made.comparison is None and fix.get("recorded"):
        made.success = success_outcome(api, system)
    return made


# --- a verdict ------------------------------------------------------------------------------------


@dataclasses.dataclass
class Verdict:
    """What a verdict is worded from. With no comparison measured, `comparison` is `None` and
    `baseline` is the system's baseline, or `None` when there is none."""

    listed: list[Mapping[str, Any]]
    comparison: Reply | None = None
    check: Reply | None = None
    pairs: Reply | None = None
    pair_items: list[Any] = dataclasses.field(default_factory=list)
    baseline: Reply | None = None
    beside: Beside = dataclasses.field(default_factory=lambda: Beside())

    def answer(self, *, names: bool = True) -> words.Answer:
        """The change's own answer, which every surface on this machine says."""
        assert self.comparison is not None
        return words.change(self.comparison.doc, names=names, check=None if self.check is None else self.check.doc, **self.beside.said())


@dataclasses.dataclass
class Beside:
    """What a change's answer says that is not in its own document: the files edited since it was
    measured, the changes before it, newest first, and whether the demo's command made its run."""

    since: list[str] = dataclasses.field(default_factory=list)
    earlier: list[Any] = dataclasses.field(default_factory=list)
    own: bool = False

    def said(self) -> dict[str, Any]:
        return {"since": self.since, "earlier": self.earlier, "own": self.own}


def earlier_changes(comparison: Any, listed: list[Mapping[str, Any]], read: Callable[[str], Any]) -> list[Any]:
    """The changes before this one that say whether a scenario is back, newest first, each asked
    for by its name. None is asked for where a scenario got worse in this one, and none past the
    last that could have made one worse or past the one every scenario is found in."""
    at = next((n for n, one in enumerate(listed) if one.get("name") == _named(comparison)), None)
    if at is None or not words.could_be_back(comparison):
        return []
    waiting, out = list(listed[at + 1:]), []
    while any(one.get("verdict") in ("worse", "trade") for one in waiting) and words.open_in(comparison, out):
        then = read(str(waiting.pop(0).get("name")))
        if then is not None:
            out.append(then)
    return out


def _since(api: Api, system: str, comparison: Any) -> list[str]:
    """`edited_since` for a comparison read by its name alone: the system's changes are asked for
    only where the folder does not stand as its run left it."""
    from poisson_labs.client import folder_of

    folder = folder_of(system)
    if folder is None or not _moved_on(comparison, folder):
        return []
    try:
        _, listed = listed_changes(api, system)
    except Refused:
        return []
    return edited_since(comparison, listed, folder, lambda: _kept(api, comparison))


def _kept(api: Api, comparison: Any) -> Any:
    """The files of the edit kept with a comparison, or `None` where none can be read."""
    reply = api.diff(str(_named(comparison)))
    return reply.doc.get("files") if reply is not None and reply.ok and isinstance(reply.doc, Mapping) else None


def _moved_on(comparison: Any, folder: Path) -> bool:
    """Whether a change measured the system's folder itself, and the folder no longer stands as
    that run left it."""
    from poisson_labs.server import _measured

    runs = comparison.get("runs") if isinstance(comparison, Mapping) else None
    after = (runs.get("after") if isinstance(runs, Mapping) else None) or {}
    arm = comparison.get("arm") if isinstance(comparison, Mapping) else None
    if not isinstance(arm, Mapping) or arm.get("kind") != "working_tree" or not all(after.get(key) for key in _measured.NEEDED):
        return False
    return not _measured.stands(dict(after), folder)


def edited_since(comparison: Any, listed: list[Mapping[str, Any]], folder: Path | None, kept: Callable[[], Any]) -> list[str]:
    """The files edited in the system's folder since a change was measured, for the newest change
    listed, where what it measured was the folder itself. `kept` reads the edit kept with it, and is
    asked only where the folder does not stand as that run left it."""
    from poisson_labs.server import _edits

    newest = bool(listed) and listed[0].get("name") == _named(comparison)
    if folder is None or not newest or not _moved_on(comparison, folder):
        return []
    runs = comparison["runs"]
    return _edits.since(folder, dict(runs["after"]), (runs.get("before") or {}).get("commit"), kept())


def demo_own(plan: Any) -> bool:
    """Whether a plan is one `poisson demo` makes and starts itself on a demo system: the command's
    own baseline or comparison, with no key to use and nothing to pay. The dashboard's `demoOwn` is
    the same rule."""
    if not isinstance(plan, Mapping) or plan.get("made_by") != "cli" or plan.get("kind") not in ("baseline", "compare"):
        return False
    try:
        free = plan.get("estimate_usd") not in (None, "") and Decimal(str(plan["estimate_usd"])) == 0
    except ArithmeticError:
        return False
    return free and not plan.get("keys")


def ended(api: Api, system: str, comparison: Any, *, names: bool = True) -> words.Answer:
    """The answer for the change a job just measured, by its comparison's document. The system's
    changes are asked for only where a scenario could be back, or where the folder has moved on:
    another change can be newer than the one whose job ended last."""
    from poisson_labs.client import folder_of

    listed = [comparison]
    folder = folder_of(system)
    if words.could_be_back(comparison) or (folder is not None and _moved_on(comparison, folder)):
        try:
            _, listed = listed_changes(api, system)
        except Refused:
            pass
    return words.change(comparison, names=names, **beside(api, system, comparison, listed).said())


def beside(api: Api, system: str, comparison: Any, listed: list[Mapping[str, Any]]) -> Beside:
    """What is known beside a change's document. Each call is made only where its answer could be
    said, and one that is not answered says nothing."""
    from poisson_labs.client import folder_of

    def doc(reply: Reply | None) -> Any:
        return reply.doc if reply is not None and reply.ok else None

    started = comparison.get("started") if isinstance(comparison, Mapping) else None
    plan = started.get("plan") if isinstance(started, Mapping) else None
    own = isinstance(comparison.get("demo"), Mapping) and isinstance(plan, str) and demo_own(doc(api.plan(plan)))
    return Beside(since=edited_since(comparison, listed, folder_of(system), lambda: _kept(api, comparison)),
                  earlier=earlier_changes(comparison, listed, lambda name: doc(api.comparison(name))), own=own)


def _named(comparison: Any) -> str | None:
    held = comparison.get("name") if isinstance(comparison, Mapping) else None
    return held if isinstance(held, str) else None


def verdict(api: Api, system: str, change: str | None, *, check: bool = True, pairs: bool = True, more: bool = True) -> Verdict:
    """The system's comparisons, then the change chosen, its check, its rows for the seeds of its
    conversations, and what is known beside its document (`more`); the baseline when no change has
    been measured."""
    _, listed = listed_changes(api, system)
    name = change_name(listed, change)
    if name is None:
        return Verdict(listed=listed, baseline=baseline_of(api, system))
    made = Verdict(listed=listed, comparison=need(api.comparison(name)))
    held = made.comparison.get("name") if isinstance(made.comparison.get("name"), str) else name
    if check:
        made.check = need(api.check(held))
    if pairs:
        first, made.pair_items = api.pairs(held)
        made.pairs = need(first)
    if more:
        made.beside = beside(api, system, made.comparison.doc, listed)
    return made


# --- where runs die -------------------------------------------------------------------------------


@dataclasses.dataclass
class Where:
    """What a where answer is worded from. `kind` is `change`, `run`, or `none_yet` when nothing
    has been measured and there is no baseline. `doc` is the change's or the run's where answer,
    in the named form when a conversation is worth opening, else as first asked. `not_ready` is
    set when Trace cannot look at the one scenario asked: then nothing was read, and `whole_run`
    names the run whose whole-run reading can be asked instead."""

    kind: str
    name: str | None = None
    number: int | None = None
    scenario: str | None = None
    chosen: str | None = None
    comparison: Reply | None = None
    doc: Reply | None = None
    worth: dict[str, Any] | None = None
    not_ready: bool = False
    whole_run: str | None = None


def choose_scenario(comparison: Any) -> tuple[str | None, str]:
    """Which scenario of a comparison is shown when none is named, and the word for why."""
    _, panel = words.event_of(comparison.get("prove") if isinstance(comparison, Mapping) else None)
    cells = [cell for cell in (panel.get("cells") or ()) if isinstance(cell, Mapping)] if isinstance(panel.get("cells"), (list, tuple)) else []

    def named(cell: Mapping[str, Any]) -> str | None:
        config = cell.get("config")
        held = config.get("scenario") if isinstance(config, Mapping) else None
        return held if isinstance(held, str) and held else None

    for cell in cells:
        if cell.get("verdict") == "worse" and named(cell):
            return named(cell), "worse"
    for cell in cells:
        if isinstance(cell.get("verdict"), str) and cell.get("verdict") != "unchanged" and named(cell):
            return named(cell), "moved"
    return None, "none_moved"


def the_step(side: Any) -> int | None:
    """Trace's number of the step most conversations ended at without resolving, the earliest
    on a tie, from Trace's own `steps`; `None` when none did, or no steps were captured."""
    trace = side.get("where") if isinstance(side, Mapping) else None
    steps = trace.get("steps") if isinstance(trace, Mapping) else None
    best: tuple[int, int] | None = None
    for one in steps if isinstance(steps, list) else ():
        if not isinstance(one, Mapping) or isinstance(one.get("step"), bool) or not isinstance(one.get("step"), int):
            continue
        ends = one.get("ends")
        died = ends.get("died") if isinstance(ends, Mapping) else None
        if isinstance(died, bool) or not isinstance(died, int) or died <= 0:
            continue
        if best is None or died > best[0] or (died == best[0] and one["step"] < best[1]):
            best = (died, one["step"])
    return None if best is None else best[1]


def _no_filter(reply: Reply | None) -> bool:
    """The server's refusal of a read of one scenario that Trace cannot scope."""
    return reply is not None and reply.status == 409 and reply.get("reason") == "no_scenario_filter"


def where(api: Api, system: str, *, scenario: str | None = None, change: str | None = None, run: str | None = None,
          max_mde_hr: str | None = None) -> Where:
    """What is read, and which scenario. Then one read of where the
    conversations ended; one of the run's rows that ended at the step, for the conversation
    worth opening; one more where read that names it, for its step times; and, on a change, one
    read of its pair."""
    made: Where
    if run is not None:
        made = Where(kind="run", name=run, scenario=scenario)
    else:
        _, listed = listed_changes(api, system)
        name = change_name(listed, change)
        if name is None:
            held = baseline_of(api, system)
            run_doc = held.get("run") if held is not None else None
            base = run_doc.get("name") if isinstance(run_doc, Mapping) else None
            if not isinstance(base, str):
                return Where(kind="none_yet")
            made = Where(kind="run", name=base, scenario=scenario, chosen="baseline")
        else:
            comparison = need(api.comparison(name))
            held_name = comparison.get("name") if isinstance(comparison.get("name"), str) else name
            made = Where(kind="change", name=held_name, number=words.change_number(held_name), scenario=scenario, comparison=comparison)
            if scenario is None:
                made.scenario, made.chosen = choose_scenario(comparison.doc)

    # The hazard ratio worth catching, as the request carries it. It is the caller's, given by
    # a person; nothing here supplies one. Trace compares a change with its baseline only.
    asked = max_mde_hr if made.kind == "change" else None
    after_run = made.name
    if made.kind == "change":
        runs = made.comparison.get("runs") if made.comparison is not None else None
        after = runs.get("after") if isinstance(runs, Mapping) else None
        after_run = after.get("name") if isinstance(after, Mapping) and isinstance(after.get("name"), str) else None

    def read(timings_of: str | None = None) -> Reply | None:
        assert made.name is not None
        if made.kind == "change":
            return api.where_change(made.name, scenario=made.scenario, timings_of=timings_of, max_mde_hr=asked)
        return api.where_run(made.name, scenario=made.scenario, timings_of=timings_of)

    first = read()
    if made.scenario is not None and _no_filter(first):
        made.not_ready, made.whole_run = True, after_run
        return made
    made.doc = need(first)
    side = made.doc.get("after") if made.kind == "change" else made.doc.doc
    step = the_step(side) if isinstance(side, Mapping) and side.get("captured") is not False else None
    if step is None or after_run is None:
        return made
    # The server's own step filter counts from 0, and Trace from 1.
    _, rows = api.rows(after_run, scenario=made.scenario, step=step - 1)
    success = success_outcome(api, system, None if made.comparison is None else made.comparison.doc)
    ended = [row for row in rows if isinstance(row, Mapping) and isinstance(row.get("seed"), int) and row.get("outcome") != success]
    if not ended:
        return made
    row = min(ended, key=lambda one: one["seed"])
    made.worth = {"row": row, "pair": None}
    if isinstance(row.get("config_hash"), str) and isinstance(row.get("replicate"), int):
        named = read(f"{row['config_hash']}:{row['replicate']}")
        if named is not None and named.ok:
            made.doc = named
    if made.kind == "change":
        of = row.get("scenario") if isinstance(row.get("scenario"), str) else made.scenario
        first_pairs, pairs = api.pairs(made.name, scenario=of)  # type: ignore[arg-type]
        need(first_pairs)
        made.worth["pair"] = next((one for one in pairs if isinstance(one, Mapping) and one.get("seed") == row["seed"]
                                   and one.get("scenario") == row.get("scenario")), None)
    return made


def where_answer(made: Where, *, names: bool) -> Any:
    """The words layer's answer for what `where` read."""
    if made.not_ready:
        return words.where_not_ready(scenario=made.scenario, run=made.whole_run, names=names)
    assert made.doc is not None
    return words.where(made.doc.doc, comparison=None if made.comparison is None else made.comparison.doc, chosen=made.chosen,
                       worth=made.worth, scenario=made.scenario, names=names)
