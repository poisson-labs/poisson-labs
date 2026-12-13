"""A provisional value is not what the file is behind on.

`[conversation] horizon`, `simuser_model` and `customer_version` are written by a proposal with
"Poisson's provisional value: not read from this repo": no evidence in the repo bears on them.
A setup file that holds another value for one of them, written by hand or by a coding agent and
never accepted through the lab, differs from nothing the repo's evidence proposes. The drift
check must not count it as a change of how the system is called, nor say "the entry is … and
poisson.toml says otherwise" of a file that names that very entry.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

import f9_desk as desk
import f9_support as s


def by_hand(tmp_path: Path, key: str, value: str) -> tuple[Path, str]:
    """The desk's repo with the proposal's own file, one `[conversation]` key set to another
    value, and no basis: the file was never accepted through the lab."""
    repo = desk.desk(tmp_path / desk.SYSTEM, params="two")
    text = s.accepted_text(s.propose(repo.folder))
    start = text.index("[conversation]\n")
    end = text.index("\n[", start)
    line = re.compile(rf"^{key} = [^#\n]*", re.M)
    table = text[start:end]
    assert len(line.findall(table)) == 1, f"{key} is not written once in the proposal's [conversation]"
    text = text[:start] + line.sub(f"{key} = {value} ", table) + text[end:]
    (repo.folder / "poisson.toml").write_text(text, encoding="utf-8")
    return repo.folder, text


def keys(folder: Path) -> list[str]:
    return [change["key"] for change in s.pending(folder, None)]


def test_the_proposals_own_file_has_nothing_pending(tmp_path: Path) -> None:
    repo = desk.desk(tmp_path / desk.SYSTEM, params="two")
    (repo.folder / "poisson.toml").write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    assert keys(repo.folder) == []


@pytest.mark.parametrize(("key", "value"), [("simuser_model", '"claude-sonnet-5-5"'), ("horizon", "5"), ("customer_version", "1")])
def test_a_provisional_conversation_value_of_the_files_own_is_not_a_change(tmp_path: Path, key: str, value: str) -> None:
    folder, _ = by_hand(tmp_path, key, value)
    assert "system.entry" not in keys(folder), s.pending(folder, None)[0]["evidence"]


def test_a_turn_target_the_repo_does_not_have_is_still_a_change_and_leaves_the_files_own_values(tmp_path: Path) -> None:
    """What is read from the repo is still compared: a file that names another turn target is
    behind, and the change sets the target and nothing the file chose for itself."""
    folder, text = by_hand(tmp_path, "simuser_model", '"claude-sonnet-5-5"')
    assert text.count(f'turn_target = "{desk.ENTRY}"') == 1
    (folder / "poisson.toml").write_text(text.replace(f'turn_target = "{desk.ENTRY}"', 'turn_target = "desk_turn:other"'), encoding="utf-8")
    found: list[dict[str, Any]] = [change for change in s.pending(folder, None) if change["key"] == "system.entry"]
    assert len(found) == 1
    new = found[0]["hunk"]["new"]
    assert f'turn_target = "{desk.ENTRY}"' in new and 'simuser_model = "claude-sonnet-5-5"' in new, new
