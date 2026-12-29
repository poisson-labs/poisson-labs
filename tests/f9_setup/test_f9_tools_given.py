"""The tools an agent is given, however the code writes the list.

A chat call takes its tools as JSON, each with its name in it; an Agents SDK agent takes functions.
Either may stand in the call, in a list at the top of the file or of another file of the repo, or
in a list put together from others. Each tool is read by its name, with its line. Where the code
plainly gives tools that are put together as it runs, the read says so among what it did not find,
with the line they are given at: a map with no tools is then never mistaken for an agent with none.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_model_default import lay

CHAT = '''from openai import OpenAI
@IMPORT@

client = OpenAI()
@TOP@


def answer(message):
@BODY@
    client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}],
                                   tools=@TOOLS@)
    return {"status": "resolved"}
'''
SDK = '''from agents import Agent, Runner, WebSearchTool, function_tool
@IMPORT@

@TOP@

desk = Agent(name="desk", model="gpt-4.1",
             tools=@TOOLS@)


def answer(message):
    Runner.run_sync(desk, message)
    return {"status": "resolved"}
'''
FUNCTIONS = '''@function_tool
def look_up(order: str) -> str:
    return order


@function_tool
def refund(order: str) -> str:
    return order
'''


def schema(name: str, form: str = "chat") -> str:
    """One tool as JSON, its name on a line of its own."""
    if form == "chat":
        return '{\n    "type": "function",\n    "function": {\n        "name": "%s",\n        "parameters": {"type": "object"},\n    },\n}' % name
    if form == "responses":
        return '{\n    "type": "function",\n    "name": "%s",\n    "parameters": {"type": "object"},\n}' % name
    return '{\n    "name": "%s",\n    "input_schema": {"type": "object"},\n}' % name


def app(template: str, tools: str, top: str = "", imported: str = "", body: str = "") -> str:
    return template.replace("@IMPORT@", imported).replace("@TOP@", top).replace("@TOOLS@", tools).replace("@BODY@\n", body)


def build(folder: Path, text: str, more: dict[str, str] | None = None) -> repos.Repo:
    for rel, held in (more or {}).items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text(held, encoding="utf-8")
    return lay(folder, text)


def read(repo: repos.Repo) -> tuple[dict[str, str], list[str], dict[str, Any]]:
    """The tools found with the line of each, what is said of tools not found, and the proposal."""
    proposal = s.propose(repo.folder)
    first = s.block(proposal, "system")
    found = {one["value"]: one["cited"] for one in first["findings"] if one["what"] == "tool"}
    assert all(len(cited) == 1 for cited in found.values())
    [part] = [one for one in s.toml(s.accepted_text(proposal))["depends"].values() if one["kind"] == "agent"]
    assert part.get("tools", []) == sorted(found), part
    return {name: cited[0] for name, cited in found.items()}, [one["looked_for"] for one in first["not_found"] if one["what"] == "tools"], proposal


def named(text: str, *names: str, at: str = "desk.py") -> dict[str, str]:
    return {name: f'{at}:{repos.line_of(text, chr(34) + "name" + chr(34) + f": {chr(34)}{name}")}' for name in names}


BOTH = f"[{schema('look_up')}, {schema('refund')}]"
TOP = f"TOOLS = {BOTH}"
#: How JSON tools are given: what `tools=` is, what stands above the entry, and in its body.
WRITTEN = {
    "in the call": (BOTH, "", ""),
    "in a list at the top": ("TOOLS", TOP, ""),
    "in a copy of the list": ("list(TOOLS)", TOP, ""),
    "each under its own name": ("[LOOK_UP, REFUND]", f"LOOK_UP = {schema('look_up')}\nREFUND = {schema('refund')}", ""),
    "in a list beside another": ("[*TOOLS, REFUND]", f"TOOLS = [{schema('look_up')}]\nREFUND = {schema('refund')}", ""),
    "in two lists put together": ("TOOLS + MORE", f"TOOLS = [{schema('look_up')}]\nMORE = ({schema('refund')},)", ""),
    "in a list with a type": ("TOOLS", f"TOOLS: list[dict] = {BOTH}", ""),
    "in a list of the function's own": ("tools", TOP, "    tools = TOOLS\n"),
    "only when there are any": ("TOOLS if TOOLS else None", TOP, ""),
    "the function apart": ('[{"type": "function", "function": LOOK_UP}, {"type": "function", "function": REFUND}]',
                           f"LOOK_UP = {schema('look_up', 'messages')}\nREFUND = {schema('refund', 'messages')}", ""),
}


@pytest.mark.parametrize("how", WRITTEN)
def test_json_tools_are_read_by_their_names(tmp_path: Path, how: str) -> None:
    given, top, body = WRITTEN[how]
    text = app(CHAT, given, top, body=body)
    tools, missing, _ = read(build(tmp_path / "desk", text))
    assert tools == named(text, "look_up", "refund") and missing == []


@pytest.mark.parametrize("form, old, new", [
    ("responses", 'client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message}],',
     'client.responses.create(model="gpt-4.1", input=message,'),
    ("messages", None, None)])
def test_json_tools_of_the_other_calls_are_read_by_their_names(tmp_path: Path, form: str, old: str | None, new: str | None) -> None:
    text = app(CHAT, "TOOLS", f"TOOLS = [{schema('look_up', form)}, {schema('refund', form)}]")
    if old is None:
        text = text.replace("from openai import OpenAI", "from anthropic import Anthropic").replace("OpenAI()", "Anthropic()") \
            .replace("client.chat.completions.create(", "client.messages.create(max_tokens=9, ")
    else:
        assert old in text
        text = text.replace(old, new or "")
    tools, missing, _ = read(build(tmp_path / "desk", text))
    assert tools == named(text, "look_up", "refund") and missing == []


@pytest.mark.parametrize("imported, given", [("from kit.tools import TOOLS", "TOOLS"), ("from kit.tools import TOOLS as KIT", "[*KIT]"),
                                             ("from kit import tools", "tools.TOOLS"), ("from kit import TOOLS", "TOOLS")])
def test_json_tools_of_another_file_are_read_there(tmp_path: Path, imported: str, given: str) -> None:
    held = f"TOOLS = {BOTH}\n"
    repo = build(tmp_path / "desk", app(CHAT, given, imported=imported), {"kit/__init__.py": "from kit.tools import TOOLS\n", "kit/tools.py": held})
    tools, missing, _ = read(repo)
    assert tools == named(held, "look_up", "refund", at="kit/tools.py") and missing == []


@pytest.mark.parametrize("given", ["TOOLS", "list(TOOLS)", "[*TOOLS]", "[look_up, refund]"])
@pytest.mark.parametrize("apart", [False, True], ids=["in the agent's file", "in another file"])
def test_an_agents_functions_are_read_through_the_list_that_holds_them(tmp_path: Path, given: str, apart: bool) -> None:
    held = f"{FUNCTIONS}\n\nTOOLS = [look_up, refund]"
    if apart:
        text = app(SDK, given, imported="from kit import TOOLS, look_up, refund")
        held = f"from agents import function_tool\n\n\n{held}\n"
        repo, at = build(tmp_path / "desk", text, {"kit.py": held}), "kit.py"
    else:
        held = app(SDK, given, held)
        repo, at = build(tmp_path / "desk", held), "desk.py"
    tools, missing, _ = read(repo)
    assert tools == {name: f"{at}:{repos.line_of(held, f'def {name}')}" for name in ("look_up", "refund")} and missing == []


ONE = schema("look_up")
#: Tools plainly given that no read of the code can name all of: the template, what `tools=` is,
#: what stands above, the body, and the tools that are read all the same.
UNREAD: dict[str, tuple[str, str, str, str, tuple[str, ...]]] = {
    "what a call gives": (CHAT, "all_tools()", "", "", ()),
    "a list made in a loop": (CHAT, "[as_json(one) for one in TOOLS]", "TOOLS = [print]", "", ()),
    "a list added to": (CHAT, "TOOLS", f"TOOLS = [{ONE}]\nTOOLS.append(more())", "", ("look_up",)),
    "a list each tool adds itself to": (CHAT, "TOOLS", "TOOLS = []\n\n\ndef tool(one):\n    TOOLS.append(as_json(one))\n    return one", "", ()),
    "a list added to in the function": (CHAT, "tools", "", f"    tools = [{ONE}]\n    tools += more()\n", ("look_up",)),
    "one tool that a call makes": (CHAT, f"[{ONE}, as_json(print)]", "", "", ("look_up",)),
    "a name put together": (CHAT, '[{"type": "function", "function": {"name": "look_" + "up"}}]', "", "", ()),
    "a tool with no name": (CHAT, '[{"type": "web_search"}]', "", "", ()),
    "a name no provider takes": (CHAT, '[{"name": "look \\"up\\""}]', "", "", ()),
    "a list bound twice": (CHAT, "TOOLS", f"TOOLS = [{ONE}]\nTOOLS = more()", "", ()),
    "a list of a library's": (CHAT, "TOOLS", "from library import TOOLS", "", ()),
    "an agent's hosted tool": (SDK, "[look_up, WebSearchTool()]", FUNCTIONS, "", ("look_up", "refund")),
    "an agent's list a call gives": (SDK, "all_tools()", "", "", ()),
}


@pytest.mark.parametrize("how", UNREAD)
def test_tools_plainly_given_that_cannot_be_read_are_said_not_found(tmp_path: Path, how: str) -> None:
    template, given, top, body, still = UNREAD[how]
    text = app(template, given, top, body=body)
    tools, missing, proposal = read(build(tmp_path / "desk", text))
    assert sorted(tools) == sorted(still)
    line = f"desk.py:{repos.line_of(text, ' tools=')}"
    assert missing == [f"the names of all the tools given at {line}, each a function's name or text in the tool's JSON"], missing
    [said] = [one for one in s.block(proposal, "system")["not_found"] if one["what"] == "tools"]
    assert s.ROUTE in said["route"]


@pytest.mark.parametrize("template, given, imported", [
    (CHAT, "None", ""), (CHAT, "[]", ""), (CHAT, "NOT_GIVEN", "from openai import NOT_GIVEN"), (CHAT, "openai.NOT_GIVEN", "import openai"),
    (CHAT, "omit", "from openai import omit"), (SDK, "[]", "")])
def test_an_agent_given_no_tools_is_not_said_to_have_any(tmp_path: Path, template: str, given: str, imported: str) -> None:
    tools, missing, _ = read(build(tmp_path / "desk", app(template, given, imported=imported)))
    assert tools == {} and missing == []


def test_a_call_that_names_no_tools_is_not_said_to_have_any(tmp_path: Path) -> None:
    text = app(CHAT, "@").replace(",\n                                   tools=@", "")
    assert "tools" not in text
    tools, missing, _ = read(build(tmp_path / "desk", text))
    assert tools == {} and missing == []


def test_an_entry_that_a_json_tool_is_named_like_is_still_the_entry(tmp_path: Path) -> None:
    """A tool named in JSON is a name alone, and names no function of the repo."""
    _, _, proposal = read(build(tmp_path / "desk", app(CHAT, f"[{schema('answer')}]")))
    assert s.toml(s.accepted_text(proposal))["entry"]["target"] == "desk:answer"


def test_the_file_with_json_tools_loads_for_a_run(served, tmp_path: Path) -> None:
    lab = served()
    repo = build(tmp_path / "desk", app(CHAT, "TOOLS", TOP))
    name = lab.register(repo.folder)["name"]
    lab.accept(name, s.accepted_text(s.propose(repo.folder))).must_be(200)


def test_init_says_which_tools_it_could_not_read(served, tmp_path: Path) -> None:
    lab = served()
    text = app(CHAT, "all_tools()")
    repo = build(tmp_path / "desk", text)
    said = s.poisson("init", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder).stdout
    assert f"not found  tools: looked for the names of all the tools given at desk.py:{repos.line_of(text, ' tools=')}," in said, said[-2500:]


# ---- the changes offered on a file whose tools a person wrote


def held(repo: repos.Repo, tools: list[str], cites: dict[str, str] | None = None) -> None:
    """The proposal's own file with these tools for the agent, each with the line a person gave it."""
    text = s.accepted_text(s.propose(repo.folder))
    lines = [one for one in text.splitlines() if not one.startswith("tools = ")]
    at = next(i for i, one in enumerate(lines) if one.startswith("cited = "))
    lines.insert(at, "tools = [" + ", ".join(f'"{one}"' for one in tools) + "]")
    more = [part for name, line in (cites or {}).items() for part in ("", f"[depends.desk.cites.{name}]", f'dependent = ["desk:{line}"]')]
    end = next(i for i, one in enumerate(lines) if one.startswith("[depends.openai]")) - 1
    lines[end:end] = more
    repo.write("poisson.toml", "\n".join(lines) + "\n")
    s.toml(repo.read("poisson.toml"))


def of_the_tools(repo: repos.Repo) -> list[dict[str, Any]]:
    return [one for one in s.pending(repo.folder, None) if one["key"] == "depends.desk"]


@pytest.mark.parametrize("given, top", [("all_tools()", ""), ("[LOOK_UP, more()]", f"LOOK_UP = {ONE}")], ids=["none read", "one read"])
def test_setup_takes_out_no_tool_a_person_named_while_the_code_gives_some_it_cannot_read(tmp_path: Path, given: str, top: str) -> None:
    text = app(CHAT, given, top)
    repo = build(tmp_path / "desk", text)
    held(repo, ["look_up", "refund"], {"refund": "desk.py:3"})
    assert of_the_tools(repo) == []


def test_setup_offers_a_tool_that_came_beside_those_a_person_named(tmp_path: Path) -> None:
    repo = build(tmp_path / "desk", app(CHAT, "[LOOK_UP, more()]", f"LOOK_UP = {ONE}"))
    held(repo, ["look_up", "refund"], {"refund": "desk.py:3"})
    repo.write("desk.py", app(CHAT, "[LOOK_UP, CANCEL, more()]", f"LOOK_UP = {ONE}\nCANCEL = {schema('cancel')}"))
    [change] = of_the_tools(repo)
    after = s.toml(repo.read("poisson.toml").replace(change["hunk"]["old"], change["hunk"]["new"], 1))["depends"]["desk"]
    assert after["tools"] == ["look_up", "refund", "cancel"] and after["cites"]["refund"] == {"dependent": ["desk:desk.py:3"]}
    assert "cancel" in change["evidence"][0]["value"]


def test_setup_still_takes_out_a_tool_that_is_gone_when_every_tool_is_read(tmp_path: Path) -> None:
    repo = build(tmp_path / "desk", app(CHAT, "[LOOK_UP]", f"LOOK_UP = {ONE}"))
    held(repo, ["look_up", "refund"])
    [change] = of_the_tools(repo)
    after = s.toml(repo.read("poisson.toml").replace(change["hunk"]["old"], change["hunk"]["new"], 1))["depends"]["desk"]
    assert after["tools"] == ["look_up"]
