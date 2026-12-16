"""The value a system's `.env` gives a key variable, read as the tools that write such files
mean it."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

KEY = "sk-srmadeup0000000000000000"


def value_of(tmp_path: Path, text: str, name: str = "OPENAI_API_KEY") -> str | None:
    (tmp_path / ".env").write_text(text, encoding="utf-8")
    return importlib.import_module("poisson_labs.server._setup").env_file_value(tmp_path, name)


def said(value: str | None) -> str:
    """What was read, with the made-up key's own text put out of the message."""
    return repr(value).replace(KEY, "<the key>")


def test_a_comment_after_the_value_is_no_part_of_the_key(tmp_path: Path) -> None:
    got = value_of(tmp_path, f"OPENAI_API_KEY={KEY} # the dev key\n")
    assert got == KEY, f"the key read is {said(got)}"


def test_the_last_of_two_lines_for_one_variable_is_the_value(tmp_path: Path) -> None:
    got = value_of(tmp_path, f"OPENAI_API_KEY=sk-srolder00000000000000\nOPENAI_API_KEY={KEY}\n")
    assert got == KEY, "the first line's value was read, where a shell and dotenv take the last"


@pytest.mark.parametrize(("written", "meant"), [(f"'{KEY}\"'", KEY + '"'), (f'"{KEY}\'s"', KEY + "'s"), (f"{KEY}'", KEY + "'")])
def test_only_one_matching_pair_of_quotes_is_taken_off(tmp_path: Path, written: str, meant: str) -> None:
    got = value_of(tmp_path, f"OPENAI_API_KEY={written}\n")
    assert got == meant, f"{written.replace(KEY, '<the key>')} was read as {said(got)}"


def test_a_plain_and_a_quoted_value_are_read_whole(tmp_path: Path) -> None:
    """What holds today: the common forms."""
    assert value_of(tmp_path, f"export OPENAI_API_KEY=\"{KEY}\"\n") == KEY
    assert value_of(tmp_path, f"# OPENAI_API_KEY=nothing\nOPENAI_API_KEY={KEY}\n") == KEY
