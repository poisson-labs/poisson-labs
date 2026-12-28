"""When the entry changes kind, `[sweep]` goes with it.

A call entry is counted in calls, with room for the calls an agent with tools makes; a conversation entry is counted in turns,
with `[sweep] horizon` equal to `[conversation] horizon`. When the code's entry moves from one
kind to the other, the pending change for how the system is called used to rewrite `[entry]` and
`[conversation]` and leave `[sweep]` counting the old kind, a file the run's loader refuses or
counts wrongly.

The change now carries `[sweep]` too, when its `t_unit` and `horizon` are the values Poisson
writes for the kind the file has: they are set to the new kind's, and every other line between
the two tables is kept as it is. A `[sweep]` whose `t_unit` or `horizon` a person set to
something else is left alone, and the change says so in one line.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_desk as desk
import f9_support as s

CALL, CONVERSATION = "one", "two"


def _moved(tmp_path: Path, first: str, then: str, edit: Any = None) -> tuple[str, list[dict[str, Any]]]:
    """A desk whose accepted file was written for one kind of entry, and whose code now has the
    other: the file's text, and the pending changes for how the system is called."""
    repo = desk.desk(tmp_path / desk.SYSTEM, params=first)
    text = s.accepted_text(s.propose(repo.folder))
    if edit is not None:
        text = edit(text)
    desk.desk(repo.folder, params=then, checkout=False)
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    return text, [c for c in s.pending(repo.folder, None) if c["key"] == "system.entry"]


def _applied(text: str, change: dict[str, Any]) -> str:
    hunk = change["hunk"]
    assert hunk is not None and text.count(hunk["old"]) == 1, "the change is not placed on lines found exactly once"
    return text.replace(hunk["old"], hunk["new"], 1)


def _set(text: str, table: str, key: str, value: str) -> str:
    """One key of one table set by hand, the rest of its line kept."""
    lines = text.splitlines(keepends=True)
    inside = False
    for at, line in enumerate(lines):
        if line.strip().startswith("["):
            inside = line.strip() == f"[{table}]"
        elif inside and line.split("=", 1)[0].strip() == key:
            lines[at] = f"{key} = {value}\n"
            return "".join(lines)
    raise AssertionError(f"no {key} in [{table}]")


def _sweep_lines(change: dict[str, Any]) -> list[str]:
    return [one["value"] for one in change["evidence"] if isinstance(one["value"], str) and "[sweep]" in one["value"]]


def test_f9_a_call_entry_that_became_a_conversation_takes_sweep_to_turns(tmp_path: Path) -> None:
    text, changes = _moved(tmp_path, CALL, CONVERSATION)
    assert s.toml(text)["sweep"]["t_unit"] == "calls" and s.toml(text)["sweep"]["horizon"] == 20
    assert len(changes) == 1, changes
    before, after = s.toml(text), s.toml(_applied(text, changes[0]))
    assert after["entry"]["kind"] == "conversation" and "target" not in after["entry"]
    assert after["sweep"]["t_unit"] == "turns" and after["sweep"]["horizon"] == after["conversation"]["horizon"], after["sweep"]
    assert {k: v for k, v in after["sweep"].items() if k not in ("t_unit", "horizon")} == \
        {k: v for k, v in before["sweep"].items() if k not in ("t_unit", "horizon")}
    for kept in ("model", "capture", "hosts", "system", "scenarios", "outcomes", "cap"):
        assert after[kept] == before[kept], f"[{kept}] was changed with the entry"
    assert _sweep_lines(changes[0]) == []


def test_f9_a_conversation_entry_that_became_a_call_takes_sweep_to_calls(tmp_path: Path) -> None:
    text, changes = _moved(tmp_path, CONVERSATION, CALL)
    assert s.toml(text)["sweep"]["t_unit"] == "turns"
    assert len(changes) == 1, changes
    after = s.toml(_applied(text, changes[0]))
    assert after["entry"]["kind"] == "call" and "conversation" not in after
    assert (after["sweep"]["t_unit"], after["sweep"]["horizon"]) == ("calls", 20), after["sweep"]
    assert _sweep_lines(changes[0]) == []


def test_f9_the_replicates_a_person_raised_are_kept_when_sweep_follows_the_kind(tmp_path: Path) -> None:
    text, changes = _moved(tmp_path, CALL, CONVERSATION, edit=lambda text: _set(text, "sweep", "replicates", "30"))
    after = s.toml(_applied(text, changes[0]))
    assert after["sweep"]["replicates"] == 30 and after["sweep"]["t_unit"] == "turns", after["sweep"]


@pytest.mark.parametrize(("first", "then", "key", "value"), [
    (CALL, CONVERSATION, "horizon", "3"),
    (CONVERSATION, CALL, "horizon", "12"),
    (CONVERSATION, CALL, "t_unit", '"calls"'),
], ids=["a call's horizon set to 3", "a conversation's horizon set to 12", "a conversation counted in calls"])
def test_f9_a_sweep_a_person_wrote_is_left_and_named_in_one_line(tmp_path: Path, first: str, then: str, key: str, value: str) -> None:
    def by_hand(text: str) -> str:
        text = _set(text, "sweep", key, value)
        return _set(text, "conversation", "horizon", value) if (first, key) == (CONVERSATION, "horizon") else text

    text, changes = _moved(tmp_path, first, then, edit=by_hand)
    assert len(changes) == 1, changes
    after = s.toml(_applied(text, changes[0]))
    assert after["sweep"] == s.toml(text)["sweep"], "a [sweep] a person wrote was changed"
    assert after["entry"]["kind"] == ("conversation" if then == CONVERSATION else "call")
    said = _sweep_lines(changes[0])
    assert len(said) == 1 and "\n" not in said[0], said
    assert "left as it is" in said[0], said[0]


def test_f9_a_file_that_holds_a_limit_of_one_call_is_left_as_it_is(tmp_path: Path) -> None:
    """Earlier versions wrote `horizon = 1` for a call entry. Nobody is asked to change it."""
    repo = desk.desk(tmp_path / desk.SYSTEM, params=CALL)
    text = _set(s.accepted_text(s.propose(repo.folder)), "sweep", "horizon", "1")
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    assert s.pending(repo.folder, None) == []


def test_f9_a_limit_of_one_call_is_still_poissons_own_when_the_entry_changes_kind(tmp_path: Path) -> None:
    text, changes = _moved(tmp_path, CALL, CONVERSATION, edit=lambda text: _set(text, "sweep", "horizon", "1"))
    after = s.toml(_applied(text, changes[0]))
    assert after["sweep"]["t_unit"] == "turns" and after["sweep"]["horizon"] == after["conversation"]["horizon"], after["sweep"]
    assert _sweep_lines(changes[0]) == []


def test_f9_an_entry_that_kept_its_kind_says_nothing_of_sweep(tmp_path: Path) -> None:
    for kind in (CALL, CONVERSATION):
        text, changes = _moved(tmp_path / kind, kind, kind)
        assert changes == [], changes
