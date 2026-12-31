"""The model's name where the code gives it as an environment variable's default.

`os.environ.get("DESK_MODEL", "gpt-4.1")` and `os.getenv("DESK_MODEL", "gpt-4.1")` are how an
agent lets a person choose its model and still names one. The default is the model the agent runs
on when nobody chose, so it is the one proposed, with the line it is written at. A model written
as plain text elsewhere in the entry is still the one proposed, as it was.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import f9_repos as repos
import f9_support as s

DEFAULT = "gpt-4.1-mini"
SCENARIO = '{"id": "late", "input": "Order 9 is two weeks late."}\n'

#: Each client: its file, with the lines above the entry at @TOP@ and the model's argument at @MODEL@.
APPS = {
    "openai": '''import os

from openai import OpenAI

@TOP@
client = OpenAI()


def answer(message):
    reply = client.chat.completions.create(
        model=@MODEL@,
        messages=[{"role": "user", "content": message}],
    )
    return {"status": "resolved", "text": reply.choices[0].message.content}
''',
    "anthropic": '''import os

from anthropic import Anthropic

@TOP@
client = Anthropic()


def answer(message):
    client.messages.create(
        model=@MODEL@,
        max_tokens=100, messages=[{"role": "user", "content": message}])
    return {"status": "resolved"}
''',
    "agents": '''import os

from agents import Agent, Runner

@TOP@
desk = Agent(
    name="desk",
    model=@MODEL@,
)


def answer(message):
    Runner.run_sync(desk, message)
    return {"status": "resolved"}
''',
}
#: Each way the code reads the variable, with the text the default is written as.
READS = {
    "environ.get": 'os.environ.get("DESK_MODEL", "@NAME@")',
    "getenv": 'os.getenv("DESK_MODEL", "@NAME@")',
    "or": 'os.environ.get("DESK_MODEL") or "@NAME@"',
    "default=": 'os.getenv("DESK_MODEL", default="@NAME@")',
}


def lay(folder: Path, text: str) -> repos.Repo:
    repo = repos.Repo(folder, "chat")
    repo.write("desk.py", text)
    repo.write("scenarios/desk.jsonl", SCENARIO)
    repos.git(folder, "init", "-q", "-b", "main")
    repo.commit("the desk")
    return repo


def app(kind: str, model: str, top: str = "") -> str:
    return APPS[kind].replace("@TOP@", top).replace("@MODEL@", model).replace("@NAME@", DEFAULT)


def model_of(repo: repos.Repo) -> tuple[str | None, list[str]]:
    """The model the proposed file asks for, and the lines its finding cites."""
    proposal = s.propose(repo.folder)
    first = s.block(proposal, "system")
    found = [one for one in first["findings"] if one["what"] == "model"]
    assert len(found) + len([one for one in first["not_found"] if one["what"] == "model"]) == 1, first
    asked = s.toml(s.accepted_text(proposal))["model"].get("requested")
    assert (found[0]["value"] if found else None) == asked
    return asked, found[0]["cited"] if found else []


@pytest.mark.parametrize("read", sorted(READS))
@pytest.mark.parametrize("kind", sorted(APPS))
def test_the_default_written_in_the_call_is_the_model(tmp_path: Path, kind: str, read: str) -> None:
    text = app(kind, READS[read])
    repo = lay(tmp_path / "desk", text)
    assert model_of(repo) == (DEFAULT, [f"desk.py:{repos.line_of(text, 'model=')}"])


@pytest.mark.parametrize("read", sorted(READS))
@pytest.mark.parametrize("kind", sorted(APPS))
def test_the_default_of_a_name_at_the_files_top_is_the_model(tmp_path: Path, kind: str, read: str) -> None:
    """Both lines are shown: where the call names it, and where the default is written."""
    text = app(kind, "MODEL", f"MODEL = {READS[read]}")
    repo = lay(tmp_path / "desk", text)
    asked, cited = model_of(repo)
    assert asked == DEFAULT
    assert cited == sorted([f"desk.py:{repos.line_of(text, 'MODEL = ')}", f"desk.py:{repos.line_of(text, 'model=')}"],
                           key=lambda one: int(one.split(":")[1]))


@pytest.mark.parametrize("how, top, model", [
    ("the default is a name bound to text", 'USUAL = "@NAME@"', 'os.getenv("DESK_MODEL", USUAL)'),
    ("the reader is imported by name", "from os import getenv", 'getenv("DESK_MODEL", "@NAME@")'),
    ("the environment is imported by name", "from os import environ", 'environ.get("DESK_MODEL", "@NAME@")'),
])
def test_other_ways_to_write_the_same_read(tmp_path: Path, how: str, top: str, model: str) -> None:
    repo = lay(tmp_path / "desk", app("openai", model, top))
    assert model_of(repo)[0] == DEFAULT, how


@pytest.mark.parametrize("model", [
    'os.environ["DESK_MODEL"]', 'os.getenv("DESK_MODEL")', 'os.getenv("DESK_MODEL", None)', 'os.getenv("DESK_MODEL", chosen())',
    'settings.get("DESK_MODEL", "@NAME@")', 'os.getenv("DESK_MODEL", f"gpt-{4}")', 'pick("DESK_MODEL", "@NAME@")'])
def test_a_read_with_no_text_for_its_default_names_no_model(tmp_path: Path, model: str) -> None:
    assert model_of(lay(tmp_path / "desk", app("openai", model))) == (None, [])


def test_a_model_written_as_text_is_asked_for_before_another_calls_default(tmp_path: Path) -> None:
    """The entry makes two calls. One names its model as text; what the other falls back to does not
    make the read unsure of it, and is not one of its lines."""
    text = app("openai", '"gpt-4.1"') + '''

def unused():
    return None
'''
    text = text.replace("    return {\"status\"", f"    client.chat.completions.create(model={READS['getenv'].replace('@NAME@', DEFAULT)}, "
                                                 "messages=[])\n    return {\"status\"")
    repo = lay(tmp_path / "desk", text)
    assert model_of(repo) == ("gpt-4.1", [f"desk.py:{repos.line_of(text, 'gpt-4.1')}"])


def test_two_different_defaults_name_no_model(tmp_path: Path) -> None:
    text = app("openai", READS["getenv"]).replace(
        "    return {\"status\"", "    client.chat.completions.create(model=os.getenv(\"OTHER\", \"gpt-4.1\"), messages=[])\n    return {\"status\"")
    assert model_of(lay(tmp_path / "desk", text)) == (None, [])


@pytest.mark.parametrize("kind", sorted(APPS))
def test_the_variable_the_model_is_read_from_is_not_listed_as_a_key(tmp_path: Path, kind: str) -> None:
    keys = s.propose(lay(tmp_path / "desk", app(kind, "MODEL", f"MODEL = {READS['getenv']}\nTOKEN = os.environ['DESK_TOKEN']")).folder)["keys"]
    assert "DESK_TOKEN" in keys and "DESK_MODEL" not in keys, keys


def test_the_written_file_loads_for_a_run(served, tmp_path: Path) -> None:
    lab = served()
    repo = lay(tmp_path / "desk", app("openai", "MODEL", f"MODEL = {READS['environ.get']}"))
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder))
    lab.accept(name, text).must_be(200)
    assert s.toml((repo.folder / "poisson.toml").read_text(encoding="utf-8"))["model"]["requested"] == DEFAULT
