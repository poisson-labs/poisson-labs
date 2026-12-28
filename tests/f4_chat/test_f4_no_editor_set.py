"""In the chat's setup review, `e` with neither `$VISUAL` nor `$EDITOR` set opens `vi`: on
poisson.toml for a change, and on a block in the first walk. Where there is no editor to open, the
review says so and goes on."""

from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from f4_support import Box
from test_f4_run_screen import change_document, reviewed, stands  # noqa: F401


def program(folder: Path, name: str, does: str) -> Path:
    file = folder / name
    file.write_text(f"#!/bin/sh\n{does}\n", encoding="utf-8")
    file.chmod(0o755)
    return file


def test_a_change_opens_vi_on_the_file(box: Box, stands: Any) -> None:  # noqa: F811
    stand = stands()
    stand.changes = [change_document(1)]
    opened = box.harness / "opened.txt"
    program(box.bin, "vi", f"echo \"$@\" >> '{opened}'")
    text = reviewed(box, stand, "e", "enter", EDITOR=None, VISUAL=None)
    assert opened.read_text().strip().endswith("poisson.toml"), text
    assert "no editor" not in text and stand.writes() == []


def a_review(folder: Path) -> tuple[Any, list[str]]:
    from poisson_labs.chat._review import Review

    said: list[str] = []
    session = SimpleNamespace(out=SimpleNamespace(outside=nullcontext), folder=str(folder),
                              emit=lambda items: said.extend(one.text for one in items))
    return Review(session), said


@pytest.mark.parametrize("named", [{}, {"EDITOR": "ed-of-mine"}, {"EDITOR": "no-such-editor", "VISUAL": "ed-of-mine -w"}],
                         ids=["neither", "EDITOR", "VISUAL before EDITOR"])
def test_a_block_opens_in_the_persons_editor_or_vi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: dict[str, str]) -> None:
    program(tmp_path, "ed-of-mine" if named else "vi", 'for file; do :; done; echo "# edited" >> "$file"')
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    for one in ("EDITOR", "VISUAL"):
        monkeypatch.delenv(one, raising=False)
    for one, value in named.items():
        monkeypatch.setenv(one, value)
    review, said = a_review(tmp_path)
    assert review._edit_block("a = 1\n") == "a = 1\n# edited\n" and said == []


@pytest.mark.parametrize("named", [None, "no-such-editor", ""], ids=["no vi", "an editor that is not there", "an empty name"])
def test_with_nothing_to_open_it_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: str | None) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.delenv("VISUAL", raising=False)
    monkeypatch.delenv("EDITOR", raising=False) if named is None else monkeypatch.setenv("EDITOR", named)
    review, said = a_review(tmp_path)
    assert review._edit_block("a = 1\n") is None
    review._edit_file()
    assert said == ["no editor: set $EDITOR to edit a block here.",
                    "no editor: set $EDITOR, or edit poisson.toml yourself. this change stays pending."]
