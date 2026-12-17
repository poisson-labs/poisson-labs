"""A `.env` line whose value is nothing but a comment gives the variable no value.

Each case is read as python-dotenv 1.2.4 reads it: the white space after the `=` is no part of
the value, and a `#` that follows it starts a comment, so nothing is left; a `#` straight after
the `=` is the value's first character.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

KEY = "sk-srmadeup0000000000000000"
NAME = "OPENAI_API_KEY"


def entry_of(tmp_path: Path, text: str) -> tuple[str, int] | None:
    (tmp_path / ".env").write_text(text, encoding="utf-8")
    return importlib.import_module("poisson_labs.server._setup").env_file_entry(tmp_path, NAME)


def said(found: tuple[str, int] | None) -> str:
    """What was read, with the made-up key's own text put out of the message."""
    return repr(found).replace(KEY, "<the key>")


@pytest.mark.parametrize("line", [
    f"{NAME}= # set yours here",
    f"{NAME}= #c",
    f"{NAME}=\t# c",
    f"{NAME} = # c",
    f"{NAME}= #",
    f"export {NAME}= # c",
])
def test_a_value_that_is_only_a_comment_is_no_value(tmp_path: Path, line: str) -> None:
    found = entry_of(tmp_path, line + "\n")
    assert found is None, f"{line!r} was read as {said(found)}: the comment would be sent as the key"


def test_a_last_line_that_is_only_a_comment_leaves_the_variable_unset(tmp_path: Path) -> None:
    """The last line for a variable is the one read: a key switched off by a later line with a
    comment for its value is not found in the file, and the comment is never the key."""
    found = entry_of(tmp_path, f"{NAME}={KEY}\n{NAME}= # disabled\n")
    assert found is None, f"read as {said(found)}"
    setup = importlib.import_module("poisson_labs.server._setup")
    assert setup.env_file_line(tmp_path, NAME) is None and not setup.in_env_file(tmp_path, NAME)


@pytest.mark.parametrize(("line", "meant"), [
    (f"{NAME}=#c", "#c"),
    (f"{NAME}=# c", "# c"),
    (f"{NAME}=#", "#"),
    (f"{NAME}= {KEY} # c", KEY),
    (f"{NAME}={KEY} #", KEY),
    (f"{NAME}= '{KEY}' # c", KEY),
])
def test_a_hash_straight_after_the_equals_sign_is_the_value(tmp_path: Path, line: str, meant: str) -> None:
    """What holds already: only a `#` that follows white space starts a comment."""
    found = entry_of(tmp_path, line + "\n")
    assert found == (meant, 1), f"{line.replace(KEY, '<the key>')!r} was read as {said(found)}"
