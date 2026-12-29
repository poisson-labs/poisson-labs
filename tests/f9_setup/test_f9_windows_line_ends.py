"""A setup file with Windows line ends is read, edited and written as any other.

A file made in an editor on Windows ends each line with a carriage return and a line feed. Its
`# confirm` marks are seen and taken out, the rules of a customer to refuse are written in it, an accepted change is placed in it, and every line that nobody changed
has the bytes it had. A block put back from the editor changes the lines the person changed and no
other, also where the block stands in several places of the file or in none.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_init_existing import _init, _own_file, _sent_text
from test_f9_must_be_refused import ENDINGS, conversation, gym, records, refused
from test_f9_the_cap_table import cli, windows


def one_kind(text: str) -> bool:
    """Every line ends as Windows ends one."""
    return "\r\n" in text and "\n" not in text.replace("\r\n", "") and "\r" not in text.replace("\r\n", "")


MARKED = '[[scenarios]]  # confirm\nid = "a"\ninput = "Hello."\n\n[outcomes]\t# confirm \nsuccess = "resolved"   # confirm this\n\n[cap]\n'


def test_the_confirm_marks_are_seen_and_taken_out() -> None:
    from poisson_labs.server._setup import Setup

    text = windows(MARKED)
    assert Setup(text.encode()).has_confirm and not Setup(cli().unmarked(text).encode()).has_confirm
    assert cli().unmarked(text) == windows(cli().unmarked(MARKED))
    assert cli().unmarked(MARKED) == '[[scenarios]]\nid = "a"\ninput = "Hello."\n\n[outcomes]\nsuccess = "resolved"   # confirm this\n\n[cap]\n'


def test_a_file_is_accepted_with_its_marks_out_and_its_line_ends_kept(served, tmp_path: Path) -> None:
    lab = served()
    repo, text = _own_file(tmp_path)
    (repo.folder / "poisson.toml").write_bytes(windows(text).encode())
    mark = lab.mark()
    term = _init(lab, repo)
    for one in "aaaa":
        term.key(one)
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.end()
    sent = _sent_text(lab, mark)
    assert sent == windows(s.accepted_text({"text": text})) and "# confirm" not in sent
    assert (repo.folder / "poisson.toml").read_bytes().decode() == sent


def test_an_edit_of_a_block_in_two_places_is_what_the_walk_writes(served, tmp_path: Path) -> None:
    """The person puts a rule above the scenarios, so the outcomes stand on both sides of them,
    and then edits the outcomes."""
    lab, repo = served(), repos.chat(tmp_path / repos.SYSTEM)
    program, rule = tmp_path / "editor.py", '[[rule]]\noutcome = "resolved"\nwhen = "result_contains"\nvalue = "on its way"\n\n'
    program.write_text(f"import pathlib, sys\nfile = pathlib.Path(sys.argv[1])\ntext = file.read_text()\n"
                       f"file.write_text(text.replace('on its way', 'on its road') if '[outcomes]' in text else {rule!r} + text)\n", encoding="utf-8")
    text = s.propose(repo.folder)["text"]
    mark = lab.mark()
    term = s.Term(["init", "--dir", str(repo.folder)], env=lab.environ({"EDITOR": f"{sys.executable} {program}"}), cwd=repo.folder)
    term.read(quiet=1.5, limit=60)
    term.key("a")
    term.key("e")
    term.read(quiet=1.5, limit=20)
    term.key("a")
    term.key("e")
    term.wait_for("on its road", 20)
    term.key("a")
    term.key("a")
    term.wait_for(s.CAP_PROMPT, 20)
    term.line("2.00")
    term.wait_for(s.WROTE, 20)
    term.end()
    first = text.index("[[scenarios]]")
    assert _sent_text(lab, mark) == s.accepted_text({"text": text[:first] + rule.replace("way", "road") + text[first:]})


def test_an_accepted_change_is_written_with_the_files_line_ends(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = windows(s.accepted_text(s.propose(repo.folder)))
    lab.accept(lab.register(repo.folder)["name"], text).must_be(200)
    repo.write("scenarios/desk.jsonl", records("refund-double", "freeze", "refund-unused", "free-month"))
    (item,) = lab.changes("gym-desk")["items"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept", {"must_be_refused": ["free-month"]}).must_be(200)
    after = (repo.folder / "poisson.toml").read_bytes().decode()
    assert one_kind(after) and tomllib.loads(after)["rule"] == [*refused("free-month"), *ENDINGS]
    left = after.split("\r\n")
    assert [one for one in text.split("\r\n") if one not in left and not one.startswith("values = ")] == []


def test_the_rules_of_a_customer_to_refuse_are_written_with_the_files_line_ends() -> None:
    begun = s.lab("poisson_labs.setup._must_refuse").begun
    assert begun(windows(conversation("freeze")), ["freeze"]) == windows(begun(conversation("freeze"), ["freeze"]))


# ---------------------------------------------------------------- a block put back from the editor

APART = ('schema = "poisson.setup/2"\n\n[system]\nname = "desk"\n\n[outcomes]\nsuccess = "resolved"\n\n[[scenarios]]\nid = "a"\n\n'
         '[[rule]]\noutcome = "resolved"\nvalue = "a"\n\n[axes.scenario]\nvalues = ["a"]\n\n[cap]\nusd = 2.0\n\n[sweep]\nhorizon = 8\n')


@pytest.mark.parametrize("ends", [str, windows], ids=["line feeds", "Windows line ends"])
@pytest.mark.parametrize(("block", "was", "now"), [
    ("scenarios", 'id = "a"', 'id = "b"   # another'), ("outcomes", 'value = "a"', 'value = "a"\npath = "x"'),
    ("system", "horizon = 8\n", ""), ("system", 'name = "desk"\n\n', 'name = "desk"\n\n[capture]\ncontent = true\n\n'), ("cap", "usd = 2.0", "usd = 3.0")],
    ids=["a line changed", "a line more", "a line less", "a table more", "the last of its block"])
def test_an_edit_changes_the_lines_it_changed_and_no_other(ends: Any, block: str, was: str, now: str) -> None:
    """Three of the four blocks stand in two places of this file."""
    text = ends(APART)
    held = "\n".join(cli().split_blocks(text)[block]) + "\n"
    assert held.count(was) == 1
    assert cli().put_back(text, block, held.replace(was, now)) == ends(APART.replace(was, now))
    assert cli().put_back(text, block, held) == text and cli().put_back(text, block, windows(held)) == text


def test_an_edit_that_no_line_can_take_moves_the_block_together() -> None:
    """The header of the block's second place is written anew, over the end of its first."""
    held = "\n".join(cli().split_blocks(APART)["outcomes"]) + "\n"
    new = held.replace('success = "resolved"\n\n[[rule]]\noutcome', 'success = "answered"\n\n[[rule]]   # ours\noutcome')
    after = cli().put_back(APART, "outcomes", new)
    assert [one for one in cli().split_blocks(after)["outcomes"] if one] == [one for one in new.splitlines() if one]
    was, now = tomllib.loads(APART), tomllib.loads(after)
    assert now == {**was, "outcomes": {"success": "answered"}}


@pytest.mark.parametrize("ends", [str, windows], ids=["line feeds", "Windows line ends"])
def test_a_block_the_file_does_not_have_is_added_at_its_end(ends: Any) -> None:
    text = ends('[system]\nname = "desk"\n')
    assert cli().put_back(text, "cap", "\n[cap]\nusd = 2.0\n") == ends('[system]\nname = "desk"\n\n[cap]\nusd = 2.0\n')
    assert cli().put_back(text, "cap", "\n") == text
