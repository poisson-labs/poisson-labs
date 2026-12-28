"""`e` with neither `$VISUAL` nor `$EDITOR` set opens `vi`, as git does.

Most people have never set either. `e` is how a person says in `poisson init` what a good answer is,
so a shell with no editor set must still open one. A machine with no `vi`, and an editor that is not
there, are answered in words and the walk goes on: nothing the person has read so far is lost.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import f9_support as s
import pytest
from test_f9_accept_change import KEYS, _accepted, _one_more_scenario
from test_f9_which_reply_is_success import TWO_ANSWERS, desk, loads

SAID = 'success = "approved"\\nfailure = ["denied"]\\ndefault = "denied"'
NO_EDITOR = "no editor: set $EDITOR to edit a block here, or edit poisson.toml after it is written."


def vi(folder: Path) -> Path:
    """A folder that holds a `vi` which writes which of the two replies is the success."""
    folder.mkdir()
    program = folder / "vi"
    program.write_text(f"#!{sys.executable}\nimport sys\np = sys.argv[1]\nt = open(p, encoding='utf-8').read()\n"
                       f"open(p, 'w', encoding='utf-8').write(t.replace('failure = [\"approved\", \"denied\"]', '{SAID}', 1))\n", encoding="utf-8")
    program.chmod(0o755)
    return folder


def test_init_opens_vi(served, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", TWO_ANSWERS).folder
    env = lab.environ()
    term = s.Term(["init", "--dir", str(folder)], env={**env, "PATH": f"{vi(tmp_path / 'programs')}:{env['PATH']}"}, cwd=folder)
    term.read(quiet=1.5, limit=60)
    for key in "aaeaa":                                 # blocks 1 and 2, the editor at 3, then 3 and 4
        term.key(key)
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.wait_for("wrote poisson.toml")
    term.process.terminate()
    term.end()
    assert "no editor" not in s.plain(term.out)
    assert loads(folder).success == "approved"


def test_setup_opens_vi_on_the_file(served, tmp_path: Path) -> None:
    lab = served()
    repo = _accepted(lab, tmp_path)
    _one_more_scenario(lab, repo)
    programs = tmp_path / "programs"
    programs.mkdir()
    (programs / "vi").write_text(f"#!/bin/sh\necho \"$@\" > '{tmp_path / 'opened'}'\n", encoding="utf-8")
    (programs / "vi").chmod(0o755)
    env = lab.environ()
    term = s.Term(["setup", "--dir", str(repo.folder)], env={**env, "PATH": f"{programs}:{env['PATH']}"}, cwd=repo.folder)
    term.wait_for(KEYS)
    term.key("e")
    term.end()
    assert (tmp_path / "opened").read_text().strip() == str(repo.folder / "poisson.toml"), s.plain(term.out)


@pytest.mark.parametrize("named", [None, "no-such-editor"], ids=["no vi either", "an editor that is not there"])
def test_with_nothing_to_open_the_walk_says_so_and_goes_on(served, tmp_path: Path, named: str | None) -> None:
    lab, folder = served(), desk(tmp_path / "desk", TWO_ANSWERS).folder
    programs = tmp_path / "programs"
    programs.mkdir()
    (programs / "git").symlink_to(shutil.which("git"))
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ({"PATH": str(programs), **({} if named is None else {"EDITOR": named})}), cwd=folder)
    term.read(quiet=1.5, limit=60)
    for key in "aae":
        term.key(key)
    assert NO_EDITOR in s.plain(term.out)
    assert "Traceback" not in term.out and term.process.poll() is None
    assert "4 of 4" in s.plain(term.key("s"))           # the walk still answers a key
    term.process.terminate()
    term.end()
