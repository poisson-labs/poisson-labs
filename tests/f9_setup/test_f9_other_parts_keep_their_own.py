"""`poisson setup` on a setup file a person wrote part by part.

An agent is often one repo and several parts: a person gives each its own instructions and tools in
`poisson.toml`, so an edit of one part's prompt reaches that part's tools and no others. The read of
the repo sees one agent that uses all of it. It proposes nothing another part of the file already
has: no path another part declares, not even under a folder that holds it, and no tool another part
serves. Accepting every change that is offered then leaves each of those answers as it was.

A model the code reads from an environment variable is only what runs when nobody chose, so a file
that names another is not behind.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_first_run import RECORD, lay
from test_f9_model_default import READS

from poisson_labs import downstream

AGENTS = '''"""The desk and its two helpers. Made up."""
import os
from pathlib import Path

from agents import Agent, function_tool

MODEL = @MODEL@
SAID = Path(__file__).parent / "prompts"


@function_tool
def look_up(order: str) -> str:
    return order


@function_tool
def refund(order: str) -> str:
    return order


refunds = Agent(name="refunds", model=MODEL, instructions=(SAID / "refunds.md").read_text(), tools=[refund])
triage = Agent(name="triage", model=MODEL, instructions=(SAID / "triage.md").read_text(), tools=[look_up], handoffs=[refunds])
'''
TURN = '''"""The desk's turn. Made up."""
from agents import Runner

from desk.agents import triage


def reply(history, message):
    result = Runner.run_sync(triage, history + [{"role": "user", "content": message}])
    return result.final_output
'''
FILES = {"turn.py": TURN, "desk/__init__.py": "", "desk/agents.py": AGENTS.replace("@MODEL@", READS["getenv"].replace("@NAME@", "gpt-5.2")),
         "desk/prompts/refunds.md": "Be kind.\n", "desk/prompts/triage.md": "Ask first.\n", "scenarios/desk.jsonl": RECORD}
OWN = ["turn.py", "desk/__init__.py", "desk/agents.py"]
PARTS = '''
[depends.triage]
kind = "service"
repo = "desk"
version_from = "git"
paths = ["desk/prompts/triage.md"]
tools = ["look_up"]
cited = ["desk:desk/agents.py:24"]

[depends.refunds]
kind = "service"
repo = "desk"
version_from = "git"
paths = ["desk/prompts/refunds.md"]
tools = ["refund"]
cited = ["desk:desk/agents.py:23"]
'''


def listed(names: list[str]) -> str:
    return "[" + ", ".join(f'"{one}"' for one in names) + "]"


def by_hand(folder: Path, *, paths: list[str] | None = None, tools: list[str] | None = None, parts: str = PARTS, model: str = "gpt-4.1-mini",
            files: dict[str, str] | None = None) -> repos.Repo:
    """The repo with a file a person wrote: the proposal's own but for the agent's paths and tools,
    the other parts, and a model of their choice."""
    repo = lay(folder, {**FILES, **(files or {})})
    text = s.accepted_text(s.propose(repo.folder))
    head, _, rest = text.partition("[depends.desk]\n")
    own, _, rest = rest.partition("\n[depends.openai]\n")
    cited = next(one for one in own.splitlines() if one.startswith("cited = "))
    own = "\n".join(['kind = "agent"', 'repo = "desk"', 'version_from = "git"', f"paths = {listed(OWN if paths is None else paths)}", 'calls = ["openai"]',
                     *([f"tools = {listed(tools)}"] if tools else []), cited]) + "\n"
    assert head.count('requested = "gpt-5.2"') == 1
    head = head.replace('requested = "gpt-5.2"', f'requested = "{model}"')
    repo.write("poisson.toml", f"{head}[depends.desk]\n{own}{parts}\n[depends.openai]\n{rest}")
    s.toml(repo.read("poisson.toml"))
    return repo


def offered(repo: repos.Repo) -> dict[str, dict[str, Any]]:
    return {one["key"]: one for one in s.pending(repo.folder, None)}


def after(repo: repos.Repo, change: dict[str, Any]) -> dict[str, Any]:
    text = repo.read("poisson.toml")
    assert change["hunk"] is not None and text.count(change["hunk"]["old"]) == 1, change
    return s.toml(text.replace(change["hunk"]["old"], change["hunk"]["new"], 1))["depends"]["desk"]


def reached(repo: repos.Repo, path: str) -> tuple[list[str], list[str]]:
    """What an edit of one file changes and the tools it reaches, by the file as it stands."""
    question = downstream.Question(ask="files", node=None, change_kind=None, files=(path,), since=None, base=None, head=None, repo=None)
    answer = downstream.answer(project=str(repo.folder), setup=None, question=question, now=dt.datetime.now(dt.UTC))
    assert isinstance(answer, downstream.Answered), answer
    return [one["node"] for one in answer.lists.changed.items], sorted(one["node"] for one in answer.lists.reaches.items if one["kind"] == "tool")


def test_a_file_that_names_every_part_is_not_behind(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk")
    assert offered(repo) == {}


def test_accepting_every_change_leaves_what_an_edit_of_one_parts_prompt_reaches(tmp_path: Path) -> None:
    """The person's file names one of the agent's files and leaves out two, and a tool nobody serves
    is new. Each change offered is accepted. One part's prompt still reaches that part's tool alone."""
    new = AGENTS.replace("@MODEL@", '"gpt-4.1-mini"').replace("tools=[look_up]", "tools=[look_up, track]") \
        .replace("\n\nrefunds = Agent(", "\n\n@function_tool\ndef track(order: str) -> str:\n    return order\n\n\nrefunds = Agent(")
    repo = by_hand(tmp_path / "desk", paths=["turn.py"])
    prompt = "desk/prompts/refunds.md"
    before = reached(repo, prompt)
    assert before == (["service:refunds"], ["tool:refund"])
    repo.write("desk/agents.py", new)
    keys = []
    for _ in range(9):
        changes = [one for one in s.pending(repo.folder, None) if one["hunk"] is not None]
        if not changes:
            break
        keys += [] if changes[0]["citation_only"] else [changes[0]["key"]]
        text = repo.read("poisson.toml")
        repo.write("poisson.toml", text.replace(changes[0]["hunk"]["old"], changes[0]["hunk"]["new"], 1))
    assert keys == ["agent.paths", "depends.desk"], keys
    agent = s.toml(repo.read("poisson.toml"))["depends"]["desk"]
    assert agent["paths"] == OWN and agent["tools"] == ["track"] and list(agent["cites"]) == ["track"]
    assert reached(repo, prompt) == before


# ---- paths

def test_a_file_nobody_names_is_offered_by_itself_and_not_its_folder(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk", paths=["turn.py", "desk/__init__.py"])
    change = offered(repo)["agent.paths"]
    assert after(repo, change)["paths"] == ["turn.py", "desk/__init__.py", "desk/agents.py"]
    said = change["evidence"][0]["value"]
    assert "desk/agents.py" in said and "prompts" not in said
    assert [one["value"] for one in change["evidence"] if one["what"] == "paths"] == [["desk/__init__.py", "desk/agents.py", "turn.py"]]


@pytest.mark.parametrize("folder, paths", [("desk/", ["turn.py"]), ("./desk", ["turn.py"]), (".", ["desk/agents.py"])])
def test_a_folder_another_part_declares_holds_every_file_under_it(tmp_path: Path, folder: str, paths: list[str]) -> None:
    parts = PARTS.replace('paths = ["desk/prompts/triage.md"]', f'paths = ["{folder}"]')
    repo = by_hand(tmp_path / "desk", paths=paths, parts=parts)
    assert offered(repo) == {}


def test_a_folder_no_other_part_has_a_file_in_is_still_offered_whole(tmp_path: Path) -> None:
    """The kit is used by the agent and named by nobody."""
    kit = {"kit/__init__.py": "", **{f"kit/m{one}.py": "X = 1\n" for one in range(4)}}
    turn = TURN.replace("from desk.agents import triage\n", "from desk.agents import triage\nfrom kit import m0, m1, m2, m3\n")
    repo = by_hand(tmp_path / "desk", files={**kit, "turn.py": turn})
    assert after(repo, offered(repo)["agent.paths"])["paths"] == [*OWN, "kit"]


def test_a_subfolder_the_agent_uses_most_of_is_named_whole_where_its_parent_is_not(tmp_path: Path) -> None:
    kit = {"desk/kit/__init__.py": "", **{f"desk/kit/m{one}.py": "X = 1\n" for one in range(4)}}
    turn = TURN.replace("from desk.agents import triage\n", "from desk.agents import triage\nfrom desk.kit import m0, m1, m2, m3\n")
    repo = by_hand(tmp_path / "desk", files={**kit, "turn.py": turn})
    assert after(repo, offered(repo)["agent.paths"])["paths"] == [*OWN, "desk/kit"]


def test_a_path_of_another_repos_part_is_not_this_repos(tmp_path: Path) -> None:
    parts = PARTS + '\n[depends.site]\nkind = "service"\nrepo = "the-site"\nversion_from = "git"\npaths = ["desk"]\ncited = ["desk:turn.py:1"]\n'
    repo = by_hand(tmp_path / "desk", paths=["turn.py"], parts=parts)
    assert after(repo, offered(repo)["agent.paths"])["paths"] == OWN


def test_in_a_folder_of_a_larger_checkout_the_paths_are_counted_from_its_top(tmp_path: Path) -> None:
    top = tmp_path / "shop"
    lay(top, {f"app/{rel}": text for rel, text in FILES.items()})
    repo = repos.Repo(top / "app", "agents")
    text = s.accepted_text(s.propose(repo.folder))
    [line] = [one for one in text.splitlines() if one.startswith("paths = ")]
    assert line == 'paths = ["app/desk", "app/turn.py"]'
    repo.write("poisson.toml", text.replace(line, 'paths = ["app/turn.py"]') +
               PARTS.replace('repo = "desk"', 'repo = "app"').replace('"desk/prompts', '"app/desk/prompts').replace("desk:desk", "app:app/desk"))
    change = offered(repo)["agent.paths"]
    new = s.toml(repo.read("poisson.toml").replace(change["hunk"]["old"], change["hunk"]["new"], 1))
    assert new["depends"]["app"]["paths"] == ["app/turn.py", "app/desk/__init__.py", "app/desk/agents.py"]


# ---- tools

def test_a_tool_the_agents_own_table_has_beside_another_part_is_left(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk", tools=["refund"])
    held = offered(repo)
    assert "depends.desk" not in held or held["depends.desk"]["citation_only"]


def test_a_change_shows_no_tool_another_part_serves(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk", parts=PARTS.replace('tools = ["look_up"]\n', ""))
    change = offered(repo)["depends.desk"]
    assert after(repo, change)["tools"] == ["look_up"]
    assert [one["value"] for one in change["evidence"] if one["what"] == "tool"] == ["look_up"] and "look_up" in change["evidence"][0]["value"]


def test_a_file_whose_other_parts_are_not_tables_is_read(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk", paths=["turn.py"])
    text = repo.read("poisson.toml")
    repo.write("poisson.toml", text.replace(PARTS, '\n[depends.triage]\nkind = "service"\npaths = "desk"\ntools = 3\n'))
    assert {"agent.paths", "depends.desk"} <= set(offered(repo))


# ---- the model

@pytest.mark.parametrize("read", sorted(READS))
@pytest.mark.parametrize("variable", ["DESK_MODEL", "OPENAI_DEFAULT_MODEL"])
def test_a_file_that_names_another_model_than_a_variables_default_is_not_behind(tmp_path: Path, variable: str, read: str) -> None:
    code = AGENTS.replace("@MODEL@", READS[read].replace("@NAME@", "gpt-5.2").replace("DESK_MODEL", variable))
    assert "system.model" not in offered(by_hand(tmp_path / "desk", files={"desk/agents.py": code}))


def test_a_file_that_names_no_model_is_offered_the_default(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk")
    repo.write("poisson.toml", repo.read("poisson.toml").replace('requested = "gpt-4.1-mini"\n', ""))
    assert 'requested = "gpt-5.2"' in offered(repo)["system.model"]["hunk"]["new"]


def test_a_model_the_code_writes_as_text_is_still_offered(tmp_path: Path) -> None:
    repo = by_hand(tmp_path / "desk")
    repo.write("desk/agents.py", AGENTS.replace("@MODEL@", '"gpt-5.2"'))
    assert 'requested = "gpt-5.2"' in offered(repo)["system.model"]["hunk"]["new"]


def test_a_default_in_a_chat_call_does_not_make_a_file_behind(tmp_path: Path) -> None:
    text = '''import os

from openai import OpenAI

client = OpenAI()


def answer(message):
    client.chat.completions.create(model=os.getenv("DESK_MODEL", "gpt-4.1"), messages=[{"role": "user", "content": message}])
    return {"status": "resolved"}
'''
    repo = lay(tmp_path / "desk", {"desk.py": text, "scenarios/desk.jsonl": RECORD})
    written = s.accepted_text(s.propose(repo.folder))
    repo.write("poisson.toml", written.replace('requested = "gpt-4.1"', 'requested = "gpt-4.1-mini"'))
    assert offered(repo) == {}
