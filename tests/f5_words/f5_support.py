"""What F5's tests share: the lab's words module, F7's results to word, plain views of an
answer, and a watch that closes the clock, the files and the network.

Nothing here imports `poisson_labs.words` when it is imported, so the tests collect before the
module exists. `conftest.py` imports it at the start of every test, inside the test's own call,
which is how a test fails while the module is missing.

**F7's results.** F5 words what F7 returns. The tests take those two ways. `Catalogue` runs the
built F7 once on F7's own frozen cases (`tests/f7_downstream/f7_cases.py`: 43 questions that are
answered and 20 that DWN1 refuses, on small git checkouts). `answered` and `refused` build
F7's own objects by hand, for what the catalogue cannot give: nine names in a list, a count left
out, a name with a control character in it.

**What the build may read of an answer.** The downstream answer reads `words.headline`,
`words.lines`, `lists`, `ran`, and the envelope's `schema`. A hand-built answer's envelope holds
little else, so a build that reads a count out of the envelope fails here.
"""

from __future__ import annotations

import contextlib
import datetime as datetime_module
import importlib
import json
import os
import re
import sys
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

import f5_text as text

LAB_MODULE = "poisson_labs.words"
F7_MODULE = "poisson_labs.downstream"
SCHEMA = "poisson.downstream/1"

# --- the lab ----------------------------------------------------------------------------------------


def lab() -> Any:
    """`poisson_labs.words`, imported when a test first needs it."""
    return importlib.import_module(LAB_MODULE)


def f7() -> Any:
    """`poisson_labs.downstream` (F7, built): its objects are what F5 is handed."""
    return importlib.import_module(F7_MODULE)


# --- F7's results, built by hand --------------------------------------------------------------------

HEADLINE = "This file reaches 1 agent and 2 tools. Of 3 scenarios: 1 reached, 1 not seen in recorded runs, 1 not known."
RAN = "poisson-graph downstream --file prompts/refunds.md --setup poisson.toml --environment local --no-layer --min-runs 30"
LINES = (
    ("reached", "1 scenario is reached.", None),
    (
        "not_seen",
        "1 scenario was not seen to reach this change, in 31 conversations recorded 2026-08-21. That is what those runs "
        "showed, and they may be of older code.",
        None,
    ),
    ("unknown_no_runs", "1 scenario: not known. No run has been recorded.", None),
)
HERE_COMMAND = "poisson mcp install --here NAME"
REPO_COMMAND = "poisson mcp install --repo NAME=FOLDER"
ACCEPT_COMMAND = "poisson mcp install --accept"


def changed(node: str, status: str = "connected", **more: Any) -> dict[str, Any]:
    return {"node": node, "status": status, **more}


def reach(node: str, kind: str | None, **more: Any) -> dict[str, Any]:
    return {"node": node, "kind": kind, **more}


def scenario(name: str, outcome: str, runs: int | None, **more: Any) -> dict[str, Any]:
    """One of F7's scenario items. `reaching` is a count the words layer does not read: it is made
    distinct, so a build that lets it into a row or the allowed set is seen."""
    reason = {"reached": None, "not_seen": None, "unknown": "no_runs"}.get(outcome)
    return {"scenario": name, "outcome": outcome, "reason": reason, "runs": runs, "reaching": None, **more}


def off_map(name: str, *nearest: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "reason": "no_match", "nearest": tuple(nearest), **more}


def path(repo_path: str, **more: Any) -> dict[str, Any]:
    return {"path": repo_path, "repo_described": True, **more}


def envelope(schema: Any = SCHEMA, **more: Any) -> str:
    """A document with DWN1's schema id and little else (see the module's note)."""
    return json.dumps({"schema": schema, "id": "made-up", **more})


CHANGED = (changed("prompt:refunds-prompt"),)
REACHES = (reach("agent:cs-agents", "agent"), reach("tool:lookup_flight", "tool"), reach("tool:quote_refund", "tool"))
SCENARIOS = (
    scenario("refund_request", "reached", 24),
    scenario("seat_change", "not_seen", 31),
    scenario("lost_bag", "unknown", None),
)


def answered(
    *,
    headline: str = HEADLINE,
    lines: Iterable[tuple[str, str, str | None]] = LINES,
    whole: bool | None = None,
    changed: Iterable[Mapping[str, Any]] = CHANGED,
    reaches: Iterable[Mapping[str, Any]] = REACHES,
    scenarios: Iterable[Mapping[str, Any]] = SCENARIOS,
    not_on_map: Iterable[Mapping[str, Any]] = (),
    unmatched: Iterable[Mapping[str, Any]] = (),
    not_looked_at: Iterable[Mapping[str, Any]] = (),
    unplaced: Iterable[Mapping[str, Any]] = (),
    declared: Iterable[Mapping[str, Any]] = (),
    left_out: Mapping[str, int] | None = None,
    ran: str = RAN,
    document: str | None = None,
) -> Any:
    """One of F7's `Answered`, built from F7's own classes. The defaults are a made-up answer
    about a prompt file: one part changed, three reached, three scenarios."""
    d = f7()
    held = [d.Line(about=about, sentence=sentence, next=then) for about, sentence, then in lines]
    out = dict(left_out or {})

    def names(name: str, items: Iterable[Mapping[str, Any]]) -> Any:
        return d.NameList(items=tuple(dict(item) for item in items), left_out=out.get(name, 0))

    return d.Answered(
        envelope=envelope() if document is None else document,
        receipt="{}",
        words=d.Words(
            whole=not any(line.about in text.NOT_WHOLE for line in held) if whole is None else whole,
            headline=headline,
            lines=tuple(held),
        ),
        lists=d.Lists(
            changed=names("changed", changed),
            reaches=names("reaches", reaches),
            scenarios=names("scenarios", scenarios),
            not_on_map=names("not_on_map", not_on_map),
            unmatched_paths=names("unmatched_paths", unmatched),
            not_looked_at=names("not_looked_at", not_looked_at),
            unplaced=names("unplaced", unplaced),
            declared=names("declared", declared),
        ),
        ran=ran,
    )


REFUSED_SENTENCE = (
    "Poisson does not know which repo this checkout is, so it will not answer from the working tree or a "
    "pull request. It does not guess from a folder's name."
)


def refused(
    *,
    error: str = "refused",
    reason: str = "repo_unknown",
    sentence: str = REFUSED_SENTENCE,
    next: str | None = HERE_COMMAND,  # noqa: A002
    library: str | None = "RepoError: which repo is this checkout? (see 'here')",
    ran: str | None = "poisson-graph downstream --working-tree --setup poisson.toml --environment local",
) -> Any:
    """One of F7's `Refused`, built from F7's own class."""
    return f7().Refused(error=error, reason=reason, sentence=sentence, next=next, library=library, ran=ran)


def with_lists(result: Any, change: Any) -> Any:
    """The same answer with every item of its lists passed through `change(list_name, item)`."""
    d = f7()
    lists = result.lists
    fields = {}
    for name in ("changed", "reaches", "scenarios", "not_on_map", "unmatched_paths", "not_looked_at", "unplaced", "declared"):
        held = getattr(lists, name)
        fields[name] = d.NameList(items=tuple(change(name, dict(item)) for item in held.items), left_out=held.left_out)
    return d.Answered(
        envelope=result.envelope, receipt=result.receipt, words=result.words, lists=d.Lists(**fields), ran=result.ran
    )


def with_document(result: Any, document: str) -> Any:
    d = f7()
    return d.Answered(envelope=document, receipt=result.receipt, words=result.words, lists=result.lists, ran=result.ran)


# --- what the downstream answer's rows are, worked out apart from any build -----------------------


def count(n: int) -> str:
    return f"{n:,}"


def _runs(n: int | None) -> str:
    if n is None:
        return "runs not known"
    return f"{count(n)} run" if n == 1 else f"{count(n)} runs"


def _capped(label: str, values: list[str], left_out: int) -> list[tuple[str, tuple[str, ...]]]:
    """At most 8 values, then `and {n} more`, n being the further items and F7's `left_out`."""
    if not values:
        return []
    more = max(0, len(values) - text.ROW_CAP) + left_out
    shown = values[: text.ROW_CAP]
    if more:
        shown.append(f"and {count(more)} more")
    return [(label, tuple(shown))]


def rows_of(result: Any) -> list[tuple[str, tuple[str, ...]]]:
    """The downstream answer's data rows for one of F7's answers, in order, each only when its
    list has items. The values' form is the chat's stand-in's: a name, then ` · ` and what goes
    with it."""
    lists = result.lists
    rows: list[tuple[str, tuple[str, ...]]] = []
    rows += _capped(
        "changed",
        [item["node"] + ("" if item["status"] == "connected" else f" · {item['status']}") for item in lists.changed.items],
        lists.changed.left_out,
    )
    rows += _capped(
        "reaches",
        [item["node"] + (f" · {item['kind']}" if item["kind"] else "") for item in lists.reaches.items],
        lists.reaches.left_out,
    )
    rows += _capped(
        "scenarios",
        [f"{item['scenario']} · {text.OUTCOME_WORDS[item['outcome']]} · {_runs(item['runs'])}" for item in lists.scenarios.items],
        lists.scenarios.left_out,
    )
    rows += _capped(
        "not on map",
        [item["name"] + (f" · nearest {', '.join(item['nearest'])}" if item["nearest"] else "") for item in lists.not_on_map.items],
        lists.not_on_map.left_out,
    )
    rows += _capped("unmatched", [item["path"] for item in lists.unmatched_paths.items], lists.unmatched_paths.left_out)
    return rows


def names_of(result: Any) -> list[str]:
    """Every name the downstream answer reads out of F7's lists, shown or not."""
    lists = result.lists
    held = [item["node"] for item in lists.changed.items] + [item["node"] for item in lists.reaches.items]
    held += [item["scenario"] for item in lists.scenarios.items]
    for item in lists.not_on_map.items:
        held.append(item["name"])
        held.extend(item["nearest"])
    held += [item["path"] for item in lists.unmatched_paths.items]
    return held


def sentences_of(result: Any) -> list[str]:
    return [result.words.headline, *(line.sentence for line in result.words.lines)]


# --- plain views of what F5 returns -----------------------------------------------------------------


def lines_of(answer: Any) -> list[tuple[str, str | None]]:
    return [(line.text, line.tool) for line in answer.lines]


def rows_in(answer: Any) -> list[tuple[str, tuple[str, ...]]]:
    return [(row.label, tuple(row.values)) for row in answer.rows]


def allowed_of(answer: Any) -> dict[str, Any]:
    """The allowed set as four sets: the order of each is not held."""
    allowed = answer.allowed
    return {
        "numbers": {tuple(one) for one in allowed.numbers},
        "verdict_words": set(allowed.verdict_words),
        "bounds": {tuple(one) for one in allowed.bounds},
        "names": set(allowed.names),
    }


def view(answer: Any) -> dict[str, Any]:
    """Everything an answer holds, as plain values, so two answers can be compared whole."""
    return {
        "kind": answer.kind,
        "word": answer.word,
        "label": answer.label,
        "lines": lines_of(answer),
        "rows": rows_in(answer),
        "next": answer.next,
        "open": answer.open,
        "more": answer.more,
        "ran": answer.ran,
        "allowed": allowed_of(answer),
    }


def said(answer: Any) -> list[str]:
    """Every piece of text an answer shows a person, but the command it ran."""
    held = [value for value in (answer.word, answer.label, answer.next, answer.open, answer.more) if value]
    held += [line.text for line in answer.lines]
    for row in answer.rows:
        held.append(row.label)
        held.extend(row.values)
    return held


# --- answers built by hand, for the guard -----------------------------------------------------------


def made(
    kind: str,
    word: str | None,
    lines: Sequence[str],
    *,
    tool: str | None,
    numbers: Iterable[tuple[str, str]] = (),
    verdict_words: Iterable[str] = (),
    bounds: Iterable[tuple[str, str]] = (),
    names: Iterable[str] = (),
    rows: Iterable[tuple[str, Sequence[str]]] = (),
    label: str | None = None,
    next: str | None = None,  # noqa: A002
    more: str | None = None,
) -> Any:
    """An answer of F5's own classes with a stated allowed set. It is how the guard is given a
    kind of answer built by hand, not by the layer's own functions."""
    w = lab()
    return w.Answer(
        kind=kind,
        word=word,
        label=label,
        lines=tuple(w.Line(text=line, tool=tool) for line in lines),
        rows=tuple(w.Row(label=name, values=tuple(values)) for name, values in rows),
        next=next,
        open=None,
        more=more,
        ran=None,
        allowed=w.Allowed(
            numbers=tuple(numbers), verdict_words=tuple(verdict_words), bounds=tuple(bounds), names=tuple(names)
        ),
    )


def with_names(answer: Any, *names: str) -> Any:
    """The same answer with more allowed names, as the chat adds the question's words."""
    import dataclasses

    allowed = dataclasses.replace(answer.allowed, names=tuple(answer.allowed.names) + tuple(names))
    return dataclasses.replace(answer, allowed=allowed)


def passes(sentences: Sequence[str], answer: Any) -> None:
    """The guard shows these sentences, exactly as given."""
    guarded = lab().guard(sentences, answer)
    assert guarded.shown is not None, f"dropped ({guarded.reason}): {list(sentences)!r}"
    assert tuple(guarded.shown) == tuple(sentences), f"the sentences were changed: {guarded.shown!r}"
    assert guarded.reason is None, f"shown, with a reason: {guarded.reason!r}"


def dropped(sentences: Sequence[str], answer: Any, check: int) -> None:
    """The guard drops these sentences whole, for this check's reason."""
    guarded = lab().guard(sentences, answer)
    assert guarded.shown is None, f"shown: {list(sentences)!r}"
    assert guarded.reason == text.REASONS[check], f"{list(sentences)!r}: the reason is {guarded.reason!r}, not check {check}'s"


# --- F7's frozen cases, run once --------------------------------------------------------------------


class Catalogue:
    """F7's own cases, asked of the built F7 once for the whole run: `answers` by case name
    (43), and `refusals` (20), each DWN1's or the lab's own."""

    def __init__(self, root: Path) -> None:
        import f7_cases
        from f7_world import GIT_ENV

        self.answers: dict[str, Any] = {}
        self.refusals: dict[str, Any] = {}
        builders: list[tuple[str, Any, bool]] = [(name, build, False) for name, build in f7_cases.ANSWERS.items()]
        builders += [(name, row[0], True) for name, row in f7_cases.REFUSALS.items()]
        for name, build, is_refusal in builders:
            folder = Path(os.path.realpath(root)) / name
            (folder / "system-tmp").mkdir(parents=True)
            (folder / "home").mkdir()
            with pytest.MonkeyPatch.context() as patch:
                for variable in ("TMPDIR", "TEMP", "TMP"):
                    patch.setenv(variable, str(folder / "system-tmp"))
                patch.setenv("HOME", str(folder / "home"))
                patch.setenv("XDG_CONFIG_HOME", str(folder / "home" / ".config"))
                for variable in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "GIT_TERMINAL_PROMPT"):
                    patch.setenv(variable, GIT_ENV[variable])
                for variable in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CEILING_DIRECTORIES"):
                    patch.delenv(variable, raising=False)
                patch.chdir(folder)
                case = build(folder, patch) if is_refusal else build(folder)
                result = case.ask()
            if is_refusal:
                assert isinstance(result, f7().Refused), f"{name}: F7 answered"
                self.refusals[name] = result
            else:
                assert isinstance(result, f7().Answered), f"{name}: F7 refused: {result!r}"
                self.answers[name] = result


def answer_names() -> list[str]:
    import f7_cases

    return list(f7_cases.ANSWERS)


def refusal_names() -> list[str]:
    import f7_cases

    return list(f7_cases.REFUSALS)


# --- the watch: the clock, the files and the network closed ------------------------------------------


class Closed(BaseException):
    """Raised when a function that must be pure reads the clock, a file or the network. It is
    not an `Exception`, so a build cannot catch it by accident and carry on."""


_CLOSED = False
_HOOKED = False
_FILE_EVENTS = ("open", "os.listdir", "os.scandir", "os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.chdir")
_PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.fork")
_CLOCK = (
    "time", "time_ns", "monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns",
    "process_time", "sleep",
)  # fmt: skip
#: These read the clock only when they are given no time: `datetime`'s own `strftime` calls
#: `time.strftime` with one, which reads nothing.
_CLOCK_WHEN_GIVEN_NO_TIME = {"localtime": 0, "gmtime": 0, "ctime": 0, "strftime": 1}


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if _CLOSED and (event in _FILE_EVENTS or event in _PROCESS_EVENTS or event.startswith("socket.")):
        raise Closed(f"a pure function did this: {event} {args!r:.120}")


def _no_clock(*args: Any, **kwargs: Any) -> Any:
    raise Closed("a pure function read the clock")


def _no_clock_unless_given(real: Any, at: int) -> Any:
    def call(*args: Any) -> Any:
        if len(args) <= at or args[at] is None:
            raise Closed("a pure function read the clock")
        return real(*args)

    return call


class _Instances(type):
    def __instancecheck__(cls, instance: Any) -> bool:
        return isinstance(instance, cls.__mro__[1])


_REAL_DATETIME = datetime_module.datetime
_REAL_DATE = datetime_module.date


class _NoNowDatetime(_REAL_DATETIME, metaclass=_Instances):
    now = utcnow = today = fromtimestamp = utcfromtimestamp = classmethod(_no_clock)  # type: ignore[assignment]


class _NoNowDate(_REAL_DATE, metaclass=_Instances):
    today = fromtimestamp = classmethod(_no_clock)  # type: ignore[assignment]


@contextlib.contextmanager
def closed() -> Iterator[None]:
    """While this is open, the clock, the filesystem, the network and other programs raise.

    Files, the network and programs are closed by a Python audit hook, which sees them before
    they happen however they are reached. The clock is closed by putting functions that raise in
    place of `time`'s, and classes whose `now` and `today` raise in place of `datetime`'s, in
    those two modules and in every name the lab's words module holds for them."""
    global _CLOSED, _HOOKED
    if not _HOOKED:
        sys.addaudithook(_hook)
        _HOOKED = True
    swaps: dict[int, Any] = {id(getattr(time, name)): _no_clock for name in _CLOCK if hasattr(time, name)}
    given = {name: _no_clock_unless_given(getattr(time, name), at) for name, at in _CLOCK_WHEN_GIVEN_NO_TIME.items()}
    swaps.update({id(getattr(time, name)): stand_in for name, stand_in in given.items()})
    swaps[id(_REAL_DATETIME)] = _NoNowDatetime
    swaps[id(_REAL_DATE)] = _NoNowDate
    with pytest.MonkeyPatch.context() as patch:
        for name in _CLOCK:
            if hasattr(time, name):
                patch.setattr(time, name, _no_clock)
        for name, stand_in in given.items():
            patch.setattr(time, name, stand_in)
        patch.setattr(datetime_module, "datetime", _NoNowDatetime)
        patch.setattr(datetime_module, "date", _NoNowDate)
        for module_name, module in list(sys.modules.items()):
            if module is None or not (module_name == LAB_MODULE or module_name.startswith(LAB_MODULE + ".")):
                continue
            for name, value in list(vars(module).items()):
                if id(value) in swaps and not name.startswith("__"):
                    patch.setattr(module, name, swaps[id(value)])
        _CLOSED = True
        try:
            yield
        finally:
            _CLOSED = False


# --- the lint -------------------------------------------------------------------------------------


def _whole(words: Iterable[str]) -> re.Pattern[str]:
    return re.compile(r"(?<![\w/])(" + "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True)) + r")(?![\w])", re.I)


_LINT = _whole(tuple(text.FORBIDDEN) + text.NEVER_PHRASES)


def forbidden_in(line: str, *, key: str | None = None) -> list[str]:
    """The forbidden words and the glossary's "never" phrases found in a line, as whole words,
    whatever their case. `key` is an interface key the line names as F7 writes it (`node`): the
    lint keeps it."""
    found = [hit.group(1).lower() for hit in _LINT.finditer(line)]
    return [word for word in found if word != key]
