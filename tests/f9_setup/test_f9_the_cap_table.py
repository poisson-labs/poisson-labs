"""The cap a person types goes under the file's one `[cap]` table, however its header is written.

A header may have a comment after it, spaces around it or in it, or be the file's last characters;
the file may end its lines as Windows does. The amount is that table's `usd` line, in place of one
that is there, and no second table is written: a file with two loads for no run.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

import f9_support as s
from test_f9_init_existing import _init, _own_file


def cli() -> Any:
    return s.lab("poisson_labs.setup_cli")


def windows(text: str) -> str:
    return text.replace("\n", "\r\n")


@pytest.mark.parametrize("ends", [str, windows], ids=["line feeds", "Windows line ends"])
@pytest.mark.parametrize(("table", "after"), [
    ("[cap]\n", "[cap]\nusd = 2.50\n"), ("[cap]   # what one run may cost\n", "[cap]   # what one run may cost\nusd = 2.50\n"),
    ("  [cap]\n", "  [cap]\nusd = 2.50\n"), ("[ cap ]\n# none yet\n", "[ cap ]\nusd = 2.50\n# none yet\n"), ("[cap]", "[cap]\nusd = 2.50\n"),
    ("[cap]\nusd = 1.0  # a try\n", "[cap]\nusd = 2.50  # a try\n"), ("", "\n[cap]\nusd = 2.50\n")],
    ids=["bare", "with a comment", "set in", "with spaces in it", "the file's last characters", "one with an amount", "none"])
def test_the_cap_typed_goes_under_the_one_cap_table(ends: Any, table: str, after: str) -> None:
    rest = '[system]\nname = "desk"\n' + ("\n" if table else "")
    text = cli().with_cap(ends(rest + table), "2.50")
    assert text == ends(rest + after) and tomllib.loads(text)["cap"] == {"usd": 2.5}


@pytest.mark.parametrize("table", ["[cap] # monthly cap\n", " [cap]\n"], ids=["a comment", "a space before it"])
def test_the_cap_typed_is_accepted_in_a_file_whose_cap_table_is_not_bare(served, tmp_path: Path, table: str) -> None:
    lab = served()
    repo, text = _own_file(tmp_path)
    assert text.count("[cap]\n") == 1
    (repo.folder / "poisson.toml").write_text(text.replace("[cap]\n", table), encoding="utf-8")
    term = _init(lab, repo)
    for one in "aaaa":
        term.key(one)
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.end()
    assert repo.read("poisson.toml") == s.unmarked(text).replace("[cap]\n", f"{table}usd = 2.00\n")
