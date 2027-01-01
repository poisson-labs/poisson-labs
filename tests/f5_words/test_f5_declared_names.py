"""An outcome is told by the name its setup gave it, whatever letter the name begins with.

Prove lists the outcomes it compared in `events`. A name in that list is an outcome a person
declared, and is never left out of an answer. A key beside them that begins with `_` and is not in
the list is a note of the tool's own, and is read nowhere.
"""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

import f5_fixed_text as t
from laid_documents import SCENARIOS, lay, quiet, say
from test_f5_one_answer import lines, summary


def trade(safer: str, worse: str) -> dict[str, Any]:
    """`resolved` held on every scenario. On `refund` one failure fell and another rose."""
    held = quiet()
    by_event = held["prove"]["by_event"]
    failure = by_event.pop("unresolved")
    for name in (safer, worse):
        by_event[name] = {**copy.deepcopy(failure), "event": name, "kind": "failure"}
        for scenario in SCENARIOS:
            lay(held, name, scenario, 20, 20)
    held["prove"]["events"] = ["resolved", safer, worse]
    lay(held, safer, "refund", 90, 10, "safer", counts=True)
    lay(held, worse, "refund", 10, 90, "worse", counts=True)
    return say(held, "trade")


def renamed(value: Any, names: dict[str, str]) -> Any:
    text = json.dumps(value, default=str)
    for old, new in names.items():
        text = text.replace(old, new)
    return json.loads(text)


@pytest.mark.parametrize("names", [("_late", "_lost"), ("_late", "lost"), ("late", "_lost"), ("__late", "_")])
def test_a_failure_whose_name_begins_with_an_underscore_is_told_as_any_other(names: tuple[str, str]) -> None:
    lab, plain, held = t.lab(), trade("late", "lost"), trade(*names)
    answer, like = lab.verdict(held), lab.verdict(plain)
    assert lines(like, "verdict") and len(lines(like, "moved")) == 1 and like.next == "/where refund"
    back = {f"on {name}": f"on {word}" for name, word in zip(names, ("late", "lost"))} | {f"refund: {names[1]} ": "refund: lost "}
    assert (answer.word, renamed([line.text for line in answer.lines], back), answer.next) == (like.word, [line.text for line in like.lines], like.next)
    assert names[1] in " ".join(lines(answer, "verdict", "moved"))
    assert lab.status_line(held) == (lab.status_line(plain) or "").replace("on lost", f"on {names[1]}").replace("on late", f"on {names[0]}")
    assert f"`{names[1]}`" in summary(held)


def test_a_success_whose_name_begins_with_an_underscore_is_the_one_compared() -> None:
    held = quiet()
    held["prove"]["by_event"]["_done"] = {**held["prove"]["by_event"].pop("resolved"), "event": "_done"}
    held["prove"]["events"] = ["_done", "unresolved"]
    lay(held, "_done", "refund", 109, 60, "worse", counts=True)
    say(held, "worse")
    assert lines(t.lab().verdict(held), "verdict", "moved") == [
        "1 of 4 scenarios got worse: refund", "refund: _done fell from 109 of 182 to 60 of 182. How sure: fairly sure."]


def test_a_key_of_the_tools_own_is_still_read_nowhere() -> None:
    held, plain = trade("late", "lost"), trade("late", "lost")
    held["prove"]["by_event"]["_note"] = {**copy.deepcopy(held["prove"]["by_event"]["lost"]), "event": "_note"}
    assert [line.text for line in t.lab().verdict(held).lines] == [line.text for line in t.lab().verdict(plain).lines]
    assert t.lab().status_line(held) == t.lab().status_line(plain)
