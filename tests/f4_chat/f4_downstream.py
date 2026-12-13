"""What F4's tests put round `poisson_labs.downstream.answer` (F7) in a child process.

The chat asks F7 in its own process. `f4_site/sitecustomize.py` lets the real
`poisson_labs.downstream` load and then hands the module to `install` here, which puts a
recorder in place of its `answer`. Everything else of F7 is the real thing: the answers handed
back are built from F7's own classes.

What a test sets, through the environment:

- `F4_F7_LOG`: a file that gets one JSON line for each call of `answer`: the arguments as given.
- `F4_DWN1_LOG`: a file that gets one JSON line for each call of poisson-graph's downstream
  function (DWN1), which the real F7 makes.
- `F4_F7_SCRIPT`: a JSON file holding a list. Each call takes the next entry, and the last one
  again when the list has run out. An entry is `"real"` (ask the real F7), `{"answered": {...}}`,
  `{"refused": {...}}` or `{"raise": NAME, "text": TEXT}`. With no script every call asks the
  real F7.

It imports nothing of the lab's until F7 itself has been imported.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from typing import Any

_LISTS = (
    "changed",
    "reaches",
    "scenarios",
    "not_on_map",
    "unmatched_paths",
    "not_looked_at",
    "unplaced",
    "declared",
)


def _entries() -> list[Any]:
    file = os.environ.get("F4_F7_SCRIPT")
    if not file:
        return ["real"]
    with open(file, encoding="utf-8") as held:
        return json.load(held) or ["real"]


def _note(line: Mapping[str, Any]) -> None:
    log = os.environ.get("F4_F7_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as out:
            out.write(json.dumps(line, default=repr) + "\n")


def _question(question: Any) -> Any:
    fields = getattr(question, "__dict__", None)
    if not isinstance(fields, dict):
        return repr(question)
    out = dict(fields)
    out["files"] = [list(one) if isinstance(one, tuple) else one for one in out.get("files", ())]
    return out


def install(f7: Any) -> None:
    real = f7.answer
    calls = {"n": 0}

    def built(entry: Mapping[str, Any]) -> Any:
        if "refused" in entry:
            held = {"error": "refused", "reason": "made_up", "sentence": "", "next": None, "library": None, "ran": None}
            return f7.Refused(**{**held, **entry["refused"]})
        told = entry["answered"]
        lists = told.get("lists", {})
        return f7.Answered(
            envelope=told.get("envelope", '{"schema": "poisson.downstream/1"}'),
            receipt=told.get("receipt", '{"schema": "poisson.downstream.receipt/1"}'),
            words=f7.Words(
                whole=told.get("whole", True),
                headline=told["headline"],
                lines=tuple(
                    f7.Line(about=one.get("about", "made_up"), sentence=one["sentence"], next=one.get("next"))
                    for one in told.get("lines", ())
                ),
            ),
            lists=f7.Lists(
                **{
                    name: f7.NameList(
                        items=tuple(lists.get(name, {}).get("items", ())),
                        left_out=lists.get(name, {}).get("left_out", 0),
                    )
                    for name in _LISTS
                }
            ),
            ran=told["ran"],
        )

    def answer(*args: Any, **kwargs: Any) -> Any:
        entries = _entries()
        entry = entries[min(calls["n"], len(entries) - 1)]
        calls["n"] += 1
        now = kwargs.get("now")
        _note(
            {
                "args": [repr(a) for a in args],
                "keys": sorted(kwargs),
                "project": None if "project" not in kwargs else os.fspath(kwargs["project"]),
                "setup": None if kwargs.get("setup") is None else os.fspath(kwargs["setup"]),
                "question": _question(kwargs.get("question")),
                "question_class": type(kwargs.get("question")).__module__ + "." + type(kwargs.get("question")).__name__,
                "now": None if now is None else now.isoformat(),
                "now_offset": None if now is None or now.utcoffset() is None else now.utcoffset().total_seconds(),
                "cwd": os.getcwd(),
            }
        )
        if entry == "real":
            return real(*args, **kwargs)
        if "raise" in entry:
            import builtins

            raise getattr(builtins, entry["raise"])(entry.get("text", "F4MARK-a-failure-inside-a-turn"))
        return built(entry)

    f7.answer = answer
    _watch_dwn1()


def _watch_dwn1() -> None:
    """Write down each call of poisson-graph's downstream function (DWN1), which F7 calls by
    its module's name."""
    log = os.environ.get("F4_DWN1_LOG")
    if not log:
        return
    import poisson_graph.downstream as dwn1

    inner = dwn1.downstream

    def downstream(*args: Any, **kwargs: Any) -> Any:
        with open(log, "a", encoding="utf-8") as out:
            out.write(json.dumps({"ask": type(kwargs.get("ask")).__name__}) + "\n")
        return inner(*args, **kwargs)

    dwn1.downstream = downstream
