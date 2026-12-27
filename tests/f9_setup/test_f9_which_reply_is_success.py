"""An agent with several fixed replies, none of them a word for success.

"I could not finish that." and "Sorry, something went wrong." are two ways to fail; "approved" and
"denied" are two answers. The code does not say which reply means that the work was done, so
`init` proposes none, lists them all, and asks the person which one is.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

import f9_support as s
import pytest
from test_f9_a_reply_on_giving_up import HEAD, desk, loads, missing, outcomes, pending

CREATE = 'client.chat.completions.create(model="gpt-4.1", messages=messages)'
TWO_WAYS_TO_FAIL = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    try:
        for _ in range(5):
            reply = {CREATE}.choices[0].message
            if not reply.tool_calls:
                return reply.content
        return "I could not finish that."
    except Exception:
        return "Sorry, something went wrong."
'''
TWO_ANSWERS = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    reply = {CREATE}.choices[0].message
    if "yes" in reply.content:
        return {{"status": "approved"}}
    return {{"status": "denied"}}
'''
SEVERAL = {"two ways to fail": (TWO_WAYS_TO_FAIL, ["I could not finish that.", "Sorry, something went wrong."]),
           "two answers": (TWO_ANSWERS, ["approved", "denied"])}


@pytest.mark.parametrize("shape", SEVERAL)
def test_no_success_is_proposed_and_every_reply_is_listed(tmp_path: Path, shape: str) -> None:
    agent, replies = SEVERAL[shape]
    proposal = s.propose(desk(tmp_path / "desk", agent).folder)
    table, rules = outcomes(proposal)
    assert table == {"failure": replies}, "a success or a default is proposed"
    assert [one["outcome"] for one in rules] == replies
    assert [one["value"] for one in s.block(proposal, "outcomes")["findings"]] == replies
    assert missing(proposal) == ["success"]


def test_a_word_for_success_among_several_is_still_the_success(tmp_path: Path) -> None:
    proposal = s.propose(desk(tmp_path / "desk", TWO_ANSWERS.replace("denied", "resolved")).folder)
    assert outcomes(proposal)[0] == {"success": "resolved", "failure": ["approved"], "default": "approved"}
    assert missing(proposal) == []


@pytest.mark.parametrize("shape", SEVERAL)
def test_init_lists_the_replies_and_asks_which_one_is_the_success(served: Any, tmp_path: Path, shape: str) -> None:
    agent, replies = SEVERAL[shape]
    lab, folder = served(), desk(tmp_path / "desk", agent).folder
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ(), cwd=folder)
    term.read(quiet=1.5, limit=60)
    first = " ".join(s.plain(term.out).split())
    asked = first[first.index("no success"):first.index("a accept")]
    assert "which one" in asked and "press e at block 3" in asked
    for reply in replies:
        assert f'"{reply}"' in asked, asked
        assert f'success = "{reply}"' not in first, "one of them is offered as the success"
    term.key("A")
    assert term.end() == 1
    assert "nothing was written" in s.plain(term.out) and not (folder / "poisson.toml").exists()


def test_the_person_says_which_one_and_the_file_is_theirs(served: Any, tmp_path: Path) -> None:
    lab, folder = served(), desk(tmp_path / "desk", TWO_ANSWERS).folder
    program = tmp_path / "editor.py"
    program.write_text("import sys\np = sys.argv[1]\nt = open(p, encoding='utf-8').read()\n"
                       "said = 'success = \"approved\"\\nfailure = [\"denied\"]\\ndefault = \"denied\"'\n"
                       "open(p, 'w', encoding='utf-8').write(t.replace('failure = [\"approved\", \"denied\"]', said, 1))\n", encoding="utf-8")
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ({"EDITOR": f"{sys.executable} {program}"}), cwd=folder)
    term.read(quiet=1.5, limit=60)
    for key in "aaeaa":                                 # blocks 1 and 2, the editor at 3, then 3 and 4
        term.key(key)
    term.wait_for(s.CAP_PROMPT)
    term.line("2.00")
    term.read(quiet=1.0)
    assert (folder / "poisson.toml").exists(), s.plain(term.out)[-2500:]
    term.close_input()
    term.end()
    held = loads(folder)
    assert (held.success, held.default) == ("approved", "denied") and "approved" not in held.failure
    assert pending(folder) == []


def test_a_listing_read_through_a_pipe_asks_the_same(tmp_path: Path) -> None:
    folder = desk(tmp_path / "desk", TWO_ANSWERS).folder
    done = s.poisson("init", "--dir", str(folder), env={**os.environ, "POISSON_LAB_HOME": str(tmp_path / "home"), "HOME": str(tmp_path)},
                     cwd=folder, stdin="")
    said = " ".join(done.stdout.split())
    assert done.returncode == 0, done.stderr
    assert re.search(r'no success .*"approved", "denied".* which one', said), said[-1500:]
