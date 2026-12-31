"""What a person changes in the editor, in the chat's walk of a setup file, is what is written.

A file with Windows line ends keeps them on every line, and its `# confirm` marks are taken out as
from any other file.
"""

from __future__ import annotations

import tomllib
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest

import test_f4_first_rule as first
from test_f4_no_editor_set import program

TEXT = ('schema = "poisson.setup/2"\n\n[system]\nname = "desk"\n\n[entry]\nkind = "call"\n\n[[scenarios]]  # confirm\nid = "late"\n'
        'input = "Order 9 is late."\n\n[outcomes]  # confirm\nsuccess = "resolved"\n\n[cap]\n')


class Lab(first.Lab):
    """A server that holds a file no person accepted."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = text

    def get(self, path: str) -> first.Reply:
        return first.Reply(200, {"text": self.text, "accepted_at": None, "accepted_sha256": None})

    def folders(self) -> dict[str, Any]:
        return {}


def walked(text: str, folder: Path, keys: str, monkeypatch: pytest.MonkeyPatch) -> str:
    from poisson_labs.chat._review import Review

    program(folder, "ed", "sed -i.was 's/Order 9 is late./Order 9 is broken./' \"$1\"")
    monkeypatch.setenv("EDITOR", str(folder / "ed"))
    monkeypatch.delenv("VISUAL", raising=False)

    class Session:
        out: Any = first.Out(list(keys), ["2.00"])

        def emit(self, items: list[Any]) -> None:
            pass

    Session.out.outside = nullcontext
    Session.folder = str(folder)            # type: ignore[attr-defined]
    lab = Lab(text)
    Review(Session())._walk(lab, "desk")
    (wrote,) = lab.wrote
    return wrote


@pytest.mark.parametrize("ends", ["\n", "\r\n"], ids=["line feeds", "Windows line ends"])
def test_an_edit_is_written_and_every_other_line_is_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ends: str) -> None:
    after = TEXT.replace("late.", "broken.").replace("  # confirm", "") + "usd = 2.00\n"
    assert walked(TEXT.replace("\n", ends), tmp_path, "aeaaa", monkeypatch) == after.replace("\n", ends)
    assert tomllib.loads(after)["scenarios"][0]["input"] == "Order 9 is broken."
