"""The value a system's `.env` gives a key variable, read as the tools that write such files
mean it."""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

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


@pytest.mark.parametrize(("written", "meant"), [
    (f'"{KEY}" # the dev key', KEY),
    (f"'{KEY}'   ", KEY),
    (f'"{KEY} # kept"', KEY + " # kept"),
    (f"{KEY}#kept", KEY + "#kept"),
    (f"{KEY}\t# the dev key", KEY),
    (f'"{KEY}"x', f'"{KEY}"x'),
])
def test_a_comment_starts_at_a_hash_after_white_space_outside_quotes(tmp_path: Path, written: str, meant: str) -> None:
    """A `#` inside a quoted value, or one with no white space before it, is part of the value."""
    got = value_of(tmp_path, f"OPENAI_API_KEY={written}\n")
    assert got == meant, f"{written.replace(KEY, '<the key>')} was read as {said(got)}"


def test_a_last_line_that_gives_no_value_leaves_the_variable_unset(tmp_path: Path) -> None:
    """The last line for a variable is the one read, also when it gives nothing: the key is then
    not found in the file, as in a shell that sourced it."""
    assert value_of(tmp_path, f"OPENAI_API_KEY={KEY}\nOPENAI_API_KEY=\n") is None
    assert value_of(tmp_path, f"OPENAI_API_KEY={KEY}\nOPENAI_API_KEY=''\n") is None


def test_the_line_a_key_is_read_from_is_the_last_that_gives_it(tmp_path: Path) -> None:
    setup = importlib.import_module("poisson_labs.server._setup")
    (tmp_path / ".env").write_text(f"# keys\nOPENAI_API_KEY=sk-srolder00000000000000\n\nexport OPENAI_API_KEY={KEY}\n", encoding="utf-8")
    assert setup.env_file_line(tmp_path, "OPENAI_API_KEY") == 4
    assert setup.env_file_line(tmp_path, "ANTHROPIC_API_KEY") is None


def test_a_plan_says_the_file_and_line_a_key_is_read_from_and_never_its_value(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A key the plan finds in the system's `.env` and nowhere else: the plan names the
    variable, the file and the line, and nothing the plan holds carries the value."""
    import json

    import f11_system as system
    import pp_support as pp

    world = worlds(system_options={"scenarios": pp.scenarios(pp.A)})
    value = world.keys[system.KEY_ENV]
    monkeypatch.delenv(system.KEY_ENV)
    (world.folder / ".env").write_text(f"# this system's keys\n{system.KEY_ENV}={value} # the dev key\n", encoding="utf-8")
    plan = world.planned(kind="smoke")
    found = [key for key in plan["keys"] if key["name"] == system.KEY_ENV]
    assert found and found[0]["where"] == "env_file", plan["keys"]
    assert f"{system.KEY_ENV} is read from .env, line 2." in plan["says"], plan["says"]
    assert value not in json.dumps(plan, default=str)
