"""`poisson setup` follows the entry a person chose among several that fit.

`poisson init` asks which function is the entry when several fit, and writes the file for that one.
Every later read of the folder takes the function the file names, so a tool added to it, its file
renamed or a reply it no longer gives is offered as a change. Before this the later reads found
several, took none, and offered nothing.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_first_run import RECORD, lay, two_fit

CHOSEN = "turn:reply_briefly"
TOOL = '''@function_tool
def look_up(order: str) -> str:
    return order


'''
CALLS = '''from openai import OpenAI

client = OpenAI()


def answer(message):
    client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}])
    return {"status": "resolved"}


def grade(text):
    client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": text}])
    return {"status": "done"}
'''


def written(repo: repos.Repo, entry: str) -> str:
    text = s.accepted_text(s.lab().propose(repo.folder, entry=entry))
    repo.write("poisson.toml", text)
    return text


def after(repo: repos.Repo, change: dict[str, Any]) -> dict[str, Any]:
    text = repo.read("poisson.toml")
    assert change["hunk"] is not None and text.count(change["hunk"]["old"]) == 1, change
    return s.toml(text.replace(change["hunk"]["old"], change["hunk"]["new"], 1))


def test_the_file_just_written_holds_what_the_repo_says(tmp_path: Path) -> None:
    repo = two_fit(tmp_path / "desk")
    written(repo, CHOSEN)
    assert s.pending(repo.folder, None) == []
    assert {"system.entry", "outcomes", "agent.paths", "depends.desk", "scenarios", "system.model"} <= set(s.lab().digests(repo.folder))


def test_a_tool_given_to_the_chosen_entrys_agent_is_offered(tmp_path: Path) -> None:
    repo = two_fit(tmp_path / "desk")
    written(repo, CHOSEN)
    turn = repo.read("turn.py").replace("import Agent, Runner\n", "import Agent, Runner, function_tool\n") \
        .replace("agent = Agent(", TOOL + "agent = Agent(tools=[look_up], ")
    repo.write("turn.py", turn)
    [change] = [one for one in s.pending(repo.folder, None) if not one["citation_only"]]
    assert change["key"] == "depends.desk" and "look_up" in change["evidence"][0]["value"]
    assert after(repo, change)["depends"]["desk"]["tools"] == ["look_up"]


def test_an_entry_typed_by_hand_is_followed_the_same_way(tmp_path: Path) -> None:
    """A call entry, one of two that fit: a reply it no longer gives is a change, and one that the
    other function gives is none."""
    repo = lay(tmp_path / "desk", {"app.py": CALLS, "scenarios/desk.jsonl": RECORD})
    written(repo, "app:answer")
    repo.write("app.py", CALLS.replace('"done"', '"graded"'))
    assert s.pending(repo.folder, None) == []
    repo.write("app.py", CALLS.replace('return {"status": "resolved"}', 'return {"status": "solved"}'))
    [change] = s.pending(repo.folder, None)
    assert change["key"] == "outcomes" and after(repo, change)["outcomes"]["success"] == "solved"


@pytest.mark.parametrize("named", ["turn:gone", "other:reply", "turn", ""])
def test_a_name_that_is_none_of_those_that_fit_chooses_nothing(tmp_path: Path, named: str) -> None:
    repo = two_fit(tmp_path / "desk")
    text = written(repo, CHOSEN)
    repo.write("poisson.toml", text.replace(f'turn_target = "{CHOSEN}"', f'turn_target = "{named}"'))
    entries = [one["value"] for one in s.block(s.propose(repo.folder), "system")["findings"] if one["what"] == "entry"]
    assert entries == ["turn:reply", CHOSEN]
    assert not [one for one in s.pending(repo.folder, None) if one["key"] == "system.entry"]


def test_a_file_that_does_not_parse_or_names_no_entry_chooses_nothing(tmp_path: Path) -> None:
    repo = two_fit(tmp_path / "desk")
    for text in ("[conversation\n", '[conversation]\nturn_target = 3\n', "entry = 3\n", 'conversation = "turn:reply"\n'):
        repo.write("poisson.toml", text)
        assert len([one for one in s.block(s.propose(repo.folder), "system")["findings"] if one["what"] == "entry"]) == 2, text


def test_the_function_a_person_names_now_is_taken_before_the_files(tmp_path: Path) -> None:
    repo = two_fit(tmp_path / "desk")
    written(repo, CHOSEN)
    file = s.toml(s.accepted_text(s.lab().propose(repo.folder, entry="turn:reply")))
    assert file["conversation"]["turn_target"] == "turn:reply"


def test_an_entry_of_a_package_under_src_is_followed_by_either_of_its_names(tmp_path: Path) -> None:
    """`[entry] pythonpath` holds `src`, and a hand-written file may count the name from the top."""
    repo = lay(tmp_path / "desk", {"src/desk/__init__.py": "", "src/desk/app.py": CALLS, "scenarios/desk.jsonl": RECORD})
    text = written(repo, "desk.app:answer")
    assert s.pending(repo.folder, None) == []
    repo.write("poisson.toml", text.replace('"desk.app:answer"', '"src.desk.app:answer"'))
    assert "depends.desk" in s.lab().digests(repo.folder)


def test_a_change_is_offered_through_the_lab_after_init_wrote_the_file(served: Any, tmp_path: Path) -> None:
    lab, repo = served(), two_fit(tmp_path / "desk")
    name = lab.register(repo.folder)["name"]
    lab.accept(name, s.accepted_text(s.lab().propose(repo.folder, entry=CHOSEN))).must_be(200)
    assert lab.changes(name)["items"] == []
    repo.write("turn.py", repo.read("turn.py").replace("import Agent, Runner\n", "import Agent, Runner, function_tool\n")
               .replace("agent = Agent(", TOOL + "agent = Agent(tools=[look_up], "))
    [item] = lab.changes(name)["items"]
    assert 'tools = ["look_up"]' in item["hunk"]
    lab.api.post(f"/systems/{name}/setup/changes/{item['id']}/accept").must_be(200)
    assert lab.changes(name)["items"] == []
