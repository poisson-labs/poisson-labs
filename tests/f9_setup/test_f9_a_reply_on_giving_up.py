"""An agent whose one fixed reply is what it says on giving up.

A tool loop that ends in `return "I could not finish that."` and an `except` that returns
"Sorry, something went wrong." each hold one fixed text, and every other reply is the model's.
Taken as success, that text would count the agent's failures as successes. One fixed reply that is
no word known to mean success is proposed as a failure, and what success is stays the person's to
say: the file holds no `success` and no `default` until they write them, and the lab does not
propose over what they wrote.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

HEAD = '"""The desk\'s agent. Made up."""\nfrom openai import OpenAI\n\nclient = OpenAI()\n\n\n'
CREATE = 'client.chat.completions.create(model="gpt-4.1", messages=messages)'
LOOP = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    for _ in range(5):
        reply = {CREATE}.choices[0].message
        if not reply.tool_calls:
            return reply.content
        messages.append(reply)
    return "I could not finish that."
'''
EXCEPT = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    try:
        return {CREATE}.choices[0].message.content
    except Exception:
        return "Sorry, something went wrong."
'''
MODEL_ONLY = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    return {CREATE}.choices[0].message.content
'''
RAISES = HEAD + f'''def answer(message):
    messages = [{{"role": "user", "content": message}}]
    reply = {CREATE}
    if not reply.choices:
        raise LookupError("no reply")
    return reply.choices[0].message.content
'''
GIVING_UP = {"a tool loop": (LOOP, "I could not finish that."), "an except": (EXCEPT, "Sorry, something went wrong.")}
SCENARIO = '{"id": "late-parcel", "input": "Order 9 is two weeks late."}\n'
#: What a person writes at block 3: what success is, and that any reply no rule names is one.
SAID = 'success = "resolved"\ndefault = "resolved"\n'


def desk(folder: Path, agent: str) -> repos.Repo:
    repo = repos.Repo(folder, "chat")
    repo.write("agent.py", agent)
    repo.write("scenarios/desk.jsonl", SCENARIO)
    repos.git(folder, "init", "-q", "-b", "main")
    repo.commit("the desk")
    return repo


def outcomes(proposal: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    held = s.toml(proposal["text"])
    return held["outcomes"], held.get("rule") or []


def missing(proposal: dict[str, Any]) -> list[str]:
    return [one["what"] for one in s.block(proposal, "outcomes")["not_found"]]


def loads(folder: Path) -> Any:
    return s.lab("poisson_labs.harness.setup").load_setup(folder / "poisson.toml", repo=folder).outcomes


def pending(folder: Path) -> list[dict[str, Any]]:
    return [one for one in s.pending(folder, None) if one["key"] == "outcomes"]


# ---------------------------------------------------------------- what is proposed

@pytest.mark.parametrize("shape", sorted(GIVING_UP))
def test_the_one_fixed_reply_is_the_failure_and_no_success_is_proposed(tmp_path: Path, shape: str) -> None:
    agent, reply = GIVING_UP[shape]
    proposal = s.propose(desk(tmp_path / "desk", agent).folder)
    table, rules = outcomes(proposal)
    assert table == {"failure": [reply]}
    assert rules == [{"outcome": reply, "when": "result_regex", "value": f"^{re.escape(reply)}$"}]
    block = s.block(proposal, "outcomes")
    line = agent[:agent.index(f'return "{reply}"')].count("\n") + 1
    assert block["confirm"] and block["findings"] == [{"what": "outcome", "value": reply, "cited": [f"agent.py:{line}"]}]
    assert missing(proposal) == ["success"]


@pytest.mark.parametrize("agent, rules", [(MODEL_ONLY, []), (RAISES, [{"outcome": "app_error", "when": "exception", "value": "LookupError"}])],
                         ids=["only the model's text", "and an exception"])
def test_with_no_fixed_reply_no_success_is_proposed(tmp_path: Path, agent: str, rules: list) -> None:
    proposal = s.propose(desk(tmp_path / "desk", agent).folder)
    table, held = outcomes(proposal)
    assert not {"success", "default"} & set(table) and not table.get("failure") and held == rules
    assert missing(proposal)[-1] == "success"


def test_a_word_known_to_mean_success_is_still_proposed(tmp_path: Path) -> None:
    proposal = s.propose(desk(tmp_path / "desk", LOOP.replace("I could not finish that.", "done")).folder)
    assert outcomes(proposal)[0] == {"success": "done", "failure": [], "default": "app_error"} and missing(proposal) == []


# ---------------------------------------------------------------- what a person is told, and writes

@pytest.mark.parametrize("agent", [LOOP, MODEL_ONLY], ids=["a reply on giving up", "only the model's text"])
def test_init_says_that_success_is_the_persons_to_say_and_writes_nothing_without_it(served, tmp_path: Path, agent: str) -> None:
    lab = served()
    folder = desk(tmp_path / "desk", agent).folder
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ(), cwd=folder)
    term.read(quiet=1.5, limit=60)
    first = s.plain(term.out)
    assert "no success" in first and first.index("no success") < first.index("a accept"), first[-2500:]
    assert 'success = "resolved"' in first and "press e at block 3" in first
    term.key("A")
    assert term.end() == 1
    said = s.plain(term.out)[len(first):]
    assert "poisson.toml cannot be written" in said and "no success" in said and "nothing was written" in said, said[-2000:]
    assert s.CAP_PROMPT not in said and not (folder / "poisson.toml").exists()


def editor(tmp_path: Path, said: str) -> dict[str, str]:
    """The environment's EDITOR: a program that writes these lines above the block's failures."""
    program = tmp_path / "editor.py"
    program.write_text("import sys\np = sys.argv[1]\nt = open(p, encoding='utf-8').read()\n"
                       f"open(p, 'w', encoding='utf-8').write(t.replace('failure =', {said!r} + 'failure =', 1))\n", encoding="utf-8")
    return {"EDITOR": f"{sys.executable} {program}"}


def test_a_success_with_no_default_is_said_the_same_way_and_once(served, tmp_path: Path) -> None:
    """The person wrote what success is and not what a reply no rule names counts as."""
    lab = served()
    folder = desk(tmp_path / "desk", LOOP).folder
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ(editor(tmp_path, SAID.splitlines(True)[0])), cwd=folder)
    term.read(quiet=1.5, limit=60)
    for key in "aae":
        term.key(key)
    before = len(s.plain(term.out))
    term.key("A")
    assert term.end() == 1
    said = s.plain(term.out)[before:]
    assert "poisson.toml cannot be written" in said and "no success" in said and "default = " in said, said[-2000:]
    assert not re.search(r"^  (line \d+|the file) ", said, re.M), f"the same missing part is said twice: {said[-1500:]}"
    assert not (folder / "poisson.toml").exists()


@pytest.mark.parametrize("shape", sorted(GIVING_UP))
def test_the_person_says_what_success_is_and_the_file_is_theirs(served, tmp_path: Path, shape: str) -> None:
    """At block 3 `e` opens the editor. With success and default written, the file is accepted, a
    run's loader takes it, and the lab has no change to propose."""
    agent, reply = GIVING_UP[shape]
    lab = served()
    folder = desk(tmp_path / "desk", agent).folder
    term = s.Term(["init", "--dir", str(folder)], env=lab.environ(editor(tmp_path, SAID)), cwd=folder)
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
    assert held.success == "resolved" and held.default == "resolved" and reply in held.failure
    assert pending(folder) == []


# ---------------------------------------------------------------- the file against the repo, afterwards

def by_hand(folder: Path, outcomes_text: str) -> str:
    """The proposal's own file with its outcomes written by a person, never accepted through the lab."""
    proposal = s.propose(folder)
    text = s.with_cap(s.unmarked(proposal["text"]))
    at = text.index("[outcomes]\n") + len("[outcomes]\n")
    text = text[:at] + outcomes_text + text[text.index("\n[[rule]]", at):]
    (folder / "poisson.toml").write_text(text, encoding="utf-8")
    return text


@pytest.mark.parametrize("said", ['success = "resolved"\nfailure = ["{0}", "slow"]\ndefault = "slow"\n',
                                  'success = "{0}"\nfailure = []\ndefault = "app_error"\n'], ids=["a failure", "the success"])
def test_a_file_that_already_names_the_reply_is_not_behind(tmp_path: Path, said: str) -> None:
    """Whatever a person says the reply is, a file from before this among them, the repo shows
    nothing that says otherwise."""
    folder = desk(tmp_path / "desk", LOOP).folder
    by_hand(folder, said.format("I could not finish that."))
    loads(folder)
    assert pending(folder) == []


def test_a_reply_the_file_has_no_rule_for_is_still_a_change(tmp_path: Path) -> None:
    folder = desk(tmp_path / "desk", LOOP).folder
    by_hand(folder, 'success = "resolved"\nfailure = ["I could not finish that."]\ndefault = "resolved"\n')
    assert pending(folder) == []
    (folder / "agent.py").write_text(EXCEPT, encoding="utf-8")
    [change] = pending(folder)
    assert "the outcomes the entry can end with are not the ones poisson.toml holds." in " ".join(s.all_strings(change["evidence"]))
