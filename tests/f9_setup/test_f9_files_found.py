"""The agent's `paths` name the files its entry plainly brings in.

A run whose agent opens a file of its repo that `poisson.toml` does not name cannot say which agent
ran. So the proposal names the repo's own modules that the entry's imports reach, and each file the
code opens to read by a name written out in it, each with the line it was read at. A name put
together at run time is not guessed, and a file the code only writes, one git ignores, an
environment file and a file outside the checkout are never named.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import f9_repos as repos
import f9_support as s
import pytest

AGENT = '''"""The desk's agent. Made up."""
{head}
from openai import OpenAI

client = OpenAI()
{top}

def answer(message):
    {body}
    reply = client.chat.completions.create(model="gpt-4.1", messages=[{{"role": "user", "content": message}}])
    return reply.choices[0].message.content
'''
FROM_FILE = "from pathlib import Path\nHERE = Path(__file__).parent"
SCENARIO = '{"id": "late-parcel", "input": "Order 9 is two weeks late."}\n'


def agent(head: str = "", top: str = "", body: str = "pass") -> str:
    return AGENT.format(head=head, top=top, body=body)


def desk(folder: Path, files: dict[str, str], *, checkout: bool = True) -> repos.Repo:
    repo = repos.Repo(folder, "chat")
    folder.mkdir(parents=True, exist_ok=True)
    for rel, text in {"scenarios/desk.jsonl": SCENARIO, **files}.items():
        repo.write(rel, text)
    if checkout:
        repos.git(folder, "init", "-q", "-b", "main")
        repo.commit("the desk")
    return repo


def read(folder: Path) -> dict[str, Any]:
    return s.propose(folder)


def paths(folder: Path) -> list[str]:
    [part] = [one for one in s.toml(read(folder)["text"])["depends"].values() if one["kind"] == "agent"]
    return part["paths"]


def found(folder: Path) -> dict[str, list[str]]:
    """Each file or folder the proposal says it found, with its citations."""
    return {one["value"]: one["cited"] for one in s.findings(read(folder)) if one["what"] in ("file found", "folder found")}


def at(files: dict[str, str], rel: str, needle: str) -> str:
    return f"{rel}:{repos.line_of(files[rel], needle)}"


# ---------------------------------------------------------------- the modules the imports reach

def test_a_helper_beside_the_entry_is_named_with_the_line_that_imports_it(tmp_path: Path) -> None:
    files = {"main.py": agent("from helper import SAID"), "helper.py": 'SAID = "Be kind."\n', "other.py": "X = 1\n"}
    folder = desk(tmp_path / "desk", files).folder
    assert paths(folder) == ["helper.py", "main.py"]
    assert found(folder) == {"helper.py": [at(files, "main.py", "from helper")]}


def test_a_module_reached_through_another_is_named_where_that_one_imports_it(tmp_path: Path) -> None:
    files = {"main.py": agent("import helper"), "helper.py": "import wording\n", "wording.py": "SAID = 1\n"}
    folder = desk(tmp_path / "desk", files).folder
    assert paths(folder) == ["helper.py", "main.py", "wording.py"]
    assert found(folder)["wording.py"] == ["helper.py:1"]


def test_a_dotted_import_brings_the_module_and_each_package_above_it(tmp_path: Path) -> None:
    """Python opens a package's own `__init__.py` on the way to a module inside it."""
    files = {"main.py": agent("import shared.text.words"), "shared/__init__.py": "", "shared/text/__init__.py": "",
             "shared/text/words.py": "SAID = 1\n", "shared/plots.py": "X = 1\n"}
    folder = desk(tmp_path / "desk", files).folder
    assert paths(folder) == ["main.py", "shared/__init__.py", "shared/text/__init__.py", "shared/text/words.py"]


def test_an_import_inside_a_function_is_followed(tmp_path: Path) -> None:
    files = {"main.py": agent(body="from helper import SAID"), "helper.py": "SAID = 1\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["helper.py", "main.py"]


@pytest.mark.parametrize("head, top", [
    ("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import helper", ""),
    ("", 'if __name__ == "__main__":\n    import helper'),
], ids=["for a type checker", "when the file is run by hand"])
def test_an_import_no_conversation_makes_is_not_followed(tmp_path: Path, head: str, top: str) -> None:
    files = {"main.py": agent(head, top), "helper.py": "X = 1\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["main.py"]


def test_a_test_is_named_only_when_the_entry_imports_it(tmp_path: Path) -> None:
    files = {"main.py": agent("import helper"), "helper.py": "X = 1\n", "test_main.py": "import main\nimport only_tests\n",
             "only_tests.py": 'open("prompts/case.md").read()\n', "prompts/case.md": "x\n", "conftest.py": ""}
    assert paths(desk(tmp_path / "desk", files).folder) == ["helper.py", "main.py"]


def test_a_module_of_python_s_own_is_not_looked_for_in_the_repo(tmp_path: Path) -> None:
    files = {"main.py": agent("import calendar"), "tools/calendar.py": "X = 1\n", "calendar.py": "X = 1\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["main.py"]


def test_a_file_named_like_the_client_s_library_is_not_taken_for_it(tmp_path: Path) -> None:
    """`patches/` is a folder other files import from, and holds an `openai.py` of the repo's own."""
    files = {"main.py": agent("import helper"), "helper.py": "import groq_patch\n", "patches/openai.py": "X = 1\n", "patches/groq_patch.py": "X = 1\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["helper.py", "main.py", "patches/groq_patch.py"]


def test_a_test_named_like_an_installed_library_is_not_taken_for_it(tmp_path: Path) -> None:
    """The tests import one another from `tests/`, and one of their folders is called `mcp`."""
    files = {"main.py": agent("import mcp"), "tests/mcp/__init__.py": "", "tests/test_mcp.py": "import shared_case\n", "tests/shared_case.py": ""}
    assert paths(desk(tmp_path / "desk", files).folder) == ["main.py"]


def test_a_test_the_entry_imports_by_its_place_is_named(tmp_path: Path) -> None:
    files = {"main.py": agent("from tests.cases import CASE"), "tests/cases.py": "CASE = 1\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["main.py", "tests/cases.py"]


def test_what_the_entry_s_own_folder_holds_is_not_named_twice(tmp_path: Path) -> None:
    files = {"desk/__init__.py": "", "desk/agent.py": agent("from desk.text import SAID", 'P = open("desk/prompts/a.md").read()'),
             "desk/text.py": "SAID = 1\n", "desk/prompts/a.md": "x\n"}
    folder = desk(tmp_path / "d", files).folder
    assert paths(folder) == ["desk"] and found(folder) == {}


# ---------------------------------------------------------------- a file opened by a name written out

FORMS = {
    "open": ("", 'P = open("prompts/refunds.md").read()'),
    "open, to read as bytes": ("", 'P = open("prompts/refunds.md", "rb").read()'),
    "open, its mode by name": ("", 'P = open(file="prompts/refunds.md", mode="r", encoding="utf-8").read()'),
    "open, to read and write": ("", 'P = open("prompts/refunds.md", "r+").read()'),
    "with": ("import json", 'with open("prompts/refunds.md") as handle:\n    P = json.load(handle)'),
    "a path's text": ("from pathlib import Path", 'P = Path("prompts/refunds.md").read_text()'),
    "a path's bytes": ("import pathlib", 'P = pathlib.Path("prompts", "refunds.md").read_bytes()'),
    "a path opened": ("from pathlib import Path", 'P = Path("prompts/refunds.md").open(encoding="utf-8").read()'),
    "beside the file": (FROM_FILE, 'P = (HERE / "prompts/refunds.md").read_text()'),
    "beside the file, resolved": ("from pathlib import Path", 'P = (Path(__file__).resolve().parents[0] / "prompts" / "refunds.md").read_text()'),
    "joined": (FROM_FILE, 'P = HERE.joinpath("prompts", "refunds.md").read_text()'),
    "by os.path": ("import os", 'P = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "refunds.md")).read()'),
    "from a folder's name": (FROM_FILE, 'PROMPTS = HERE / "prompts"\nP = (PROMPTS / "refunds.md").read_text()'),
    "a text of written parts": (FROM_FILE, 'P = open(f"{HERE}/prompts/refunds.md").read()'),
    "pandas": ("import pandas as pd", 'P = pd.read_csv("prompts/refunds.md")'),
}


@pytest.mark.parametrize("form", FORMS)
def test_a_file_opened_by_a_name_written_out_is_named_with_its_line(tmp_path: Path, form: str) -> None:
    head, top = FORMS[form]
    files = {"main.py": agent(head, top), "prompts/refunds.md": "Be kind.\n", "prompts/unused.md": "x\n"}
    folder = desk(tmp_path / "desk", files).folder
    assert paths(folder) == ["main.py", "prompts/refunds.md"]
    [cited] = found(folder).values()
    assert at(files, "main.py", 'refunds.md"') in cited


def test_a_relative_name_is_counted_from_the_system_s_folder(tmp_path: Path) -> None:
    """A run starts the agent in the system's folder, whatever folder the code is in."""
    files = {"desk/__init__.py": "", "desk/agent.py": agent("", 'P = open("prompts/a.md").read()'), "prompts/a.md": "x\n", "desk/prompts/a.md": "x\n"}
    folder = desk(tmp_path / "d", files).folder
    assert paths(folder) == ["desk", "prompts/a.md"]


def test_a_name_bound_in_a_function_a_class_or_another_module_is_followed(tmp_path: Path) -> None:
    held = ('class Desk:\n    SAID = "prompts/b.md"\n\n    def __init__(self):\n        self.rules = HERE / "prompts/c.md"\n\n'
            '    def load(self):\n        name = "prompts/a.md"\n        return open(name).read(), open(self.SAID).read(), self.rules.read_text()\n')
    files = {"main.py": agent("from settings import MORE\nimport settings\n" + FROM_FILE, held + "\nX = open(MORE).read()\nY = settings.LAST.read_text()\n"),
             "settings.py": 'from pathlib import Path\nMORE = "prompts/d.md"\nLAST = Path(__file__).with_name("e.md")\n',
             **{f"prompts/{one}.md": "x\n" for one in "abcd"}, "e.md": "x\n", **{f"prompts/other{n}.md": "x\n" for n in range(9)}}
    assert paths(desk(tmp_path / "desk", files).folder) == ["e.md", "main.py", *[f"prompts/{one}.md" for one in "abcd"], "settings.py"]


def test_both_lines_are_cited_when_the_name_is_written_on_another(tmp_path: Path) -> None:
    files = {"main.py": agent("", 'SAID = "prompts/refunds.md"', "text = open(SAID).read()"), "prompts/refunds.md": "x\n"}
    assert found(desk(tmp_path / "desk", files).folder) == {
        "prompts/refunds.md": [at(files, "main.py", "SAID ="), at(files, "main.py", "open(SAID)")]}


@pytest.mark.parametrize("top, body", [
    ('def load(name):\n    return (HERE / f"prompts/{name}.md").read_text()\n\n\nP = load("refunds")', "pass"),
    ('def load(name):\n    return open("prompts/" + name).read()', "pass"),
    ('name = "prompts/refunds.md"\n\n\ndef load(name):\n    return open(name).read()', "pass"),
    ('def load(team):\n    return Path("prompts", team, "refunds.md").read_text()', "pass"),
    ('import os\nP = open(os.environ.get("SAID", "prompts/refunds.md")).read()', "pass"),
    ('P = "prompts/refunds.md"\nif client:\n    P = "prompts/other.md"\nQ = open(P).read()', "pass"),
    ('SAID = "prompts/refunds.md"', 'SAID = message\n    open(SAID)'),
    ('SAID = "prompts/refunds.md"', '[open(SAID) for SAID in message]'),
    ('P = "see prompts/refunds.md"', "pass"),
], ids=["a formatted name", "a joined name", "a parameter with a written name's name", "a folder between", "a variable of the environment", "a name bound twice", "a name a function binds", "a name a loop binds", "a name nobody opens"])
def test_a_name_put_together_at_run_time_is_not_guessed(tmp_path: Path, top: str, body: str) -> None:
    files = {"main.py": agent(FROM_FILE, top, body), "prompts/refunds.md": "x\n", "prompts/other.md": "x\n"}
    folder = desk(tmp_path / "desk", files).folder
    assert paths(folder) == ["main.py"] and found(folder) == {}


# ---------------------------------------------------------------- what is never named

@pytest.mark.parametrize("top", ['open("out.md", "w").write("x")', 'open("out.md", mode="a").write("x")', 'open("out.md", "w+").write("x")',
                                 'from pathlib import Path\nPath("out.md").write_text("x")', 'from pathlib import Path\nPath("out.md").open("w")',
                                 'MODE = input()\nopen("out.md", MODE)'],
                         ids=["w", "a", "w+", "write_text", "a path", "a mode not written out"])
def test_a_file_the_code_only_writes_is_never_named(tmp_path: Path, top: str) -> None:
    files = {"main.py": agent("", top + '\nopen("kept.md").read()'), "out.md": "x\n", "kept.md": "x\n"}
    assert paths(desk(tmp_path / "desk", files).folder) == ["kept.md", "main.py"]


def test_what_the_lab_never_reads_is_never_named(tmp_path: Path) -> None:
    """A file git ignores, an environment file git holds, the lab's own folders, a file that is
    not there, the setup file, and a scenario's own file, which is the measuring side."""
    names = ("secret.md", ".env", "prod.env", ".env.local", ".poisson/lab/x.md", "node_modules/x/x.md", "gone.md", "poisson.toml",
             "scenarios/desk.jsonl", "prompts", "kept.md")
    files = {"main.py": agent("", "\n".join(f'open("{one}").read()' for one in names)), ".gitignore": "secret.md\n", "secret.md": "x\n",
             ".env": "OPENAI_API_KEY=x\n", "prod.env": "A=x\n", ".env.local": "A=x\n", ".poisson/lab/x.md": "x\n", "node_modules/x/x.md": "x\n",
             "prompts/a.md": "x\n", "kept.md": "x\n", "poisson.toml": '[system]\nname = "desk"\n'}
    assert paths(desk(tmp_path / "desk", files).folder) == ["kept.md", "main.py"]


@pytest.mark.parametrize("checkout", [True, False], ids=["checkout", "no checkout"])
def test_a_file_outside_the_checkout_is_never_named(tmp_path: Path, checkout: bool) -> None:
    (tmp_path / "far.md").write_text("x\n", encoding="utf-8")
    files = {"main.py": agent(FROM_FILE, f'open("../far.md").read()\n(HERE.parent / "far.md").read_text()\nopen({str(tmp_path / "far.md")!r}).read()\n'
                                         'open("linked.md").read()\nopen("kept.md").read()'), "kept.md": "x\n"}
    repo = desk(tmp_path / "desk", files, checkout=checkout)
    os.symlink(tmp_path / "far.md", repo.folder / "linked.md")
    assert paths(repo.folder) == ["kept.md", "main.py"]


def test_a_link_inside_the_folder_is_named_with_the_file_it_leads_to(tmp_path: Path) -> None:
    repo = desk(tmp_path / "desk", {"main.py": agent("", 'open("said.md").read()'), "prompts/refunds.md": "x\n"})
    os.symlink("prompts/refunds.md", repo.folder / "said.md")
    assert paths(repo.folder) == ["main.py", "prompts/refunds.md", "said.md"]


def test_a_system_in_a_folder_names_a_file_of_the_checkout_beside_that_folder(tmp_path: Path) -> None:
    """The finding names it as the code does; the setup counts it from the checkout's top. A file
    there that git ignores is not named, nor one above the checkout, which takes no other with it."""
    top = tmp_path / "shop"
    (tmp_path / "far.md").write_text("x\n", encoding="utf-8")
    files = {"app/main.py": agent(FROM_FILE, 'open("../data/orders.json").read()\n(HERE.parent / "data/secret.json").read_text()\nopen("own.md")\n'
                                              'open("../../far.md")'),
             "app/own.md": "x\n", "app/scenarios/desk.jsonl": SCENARIO, "data/orders.json": "{}\n", "data/secret.json": "{}\n",
             ".gitignore": "data/secret.json\n"}
    desk(top, files)
    assert paths(top / "app") == ["app/main.py", "app/own.md", "data/orders.json"]
    assert set(found(top / "app")) == {"../data/orders.json", "own.md"}


# ---------------------------------------------------------------- the files, or their folder

def prompted(tmp_path: Path, used: int, beside: int, more: dict[str, str] | None = None) -> repos.Repo:
    files = {"main.py": agent("", "\n".join(f'open("prompts/p{n}.md").read()' for n in range(used)))}
    files.update({f"prompts/p{n}.md": "x\n" for n in range(used)}, **{f"prompts/z{n}.md": "x\n" for n in range(beside)}, **(more or {}))
    return desk(tmp_path / "desk", files)


def test_up_to_three_files_of_a_folder_are_named_one_by_one(tmp_path: Path) -> None:
    assert paths(prompted(tmp_path, 3, 0).folder) == ["main.py", *[f"prompts/p{n}.md" for n in range(3)]]


def test_a_folder_the_agent_uses_most_of_is_named_whole(tmp_path: Path) -> None:
    folder = prompted(tmp_path, 4, 3).folder
    assert paths(folder) == ["main.py", "prompts"]
    [(name, cited)] = found(folder).items()
    assert name == "prompts" and len(cited) == 4


def test_a_folder_is_cited_with_enough_lines_to_name_it_and_no_more(tmp_path: Path) -> None:
    files = {"main.py": agent("", "from many import " + ", ".join(f"m{n}" for n in range(9)) + "\nfrom many import m9\nimport many.sub.a, many.sub.b"),
             **{f"many/m{n}.py": "X = 1\n" for n in range(10)}, "many/__init__.py": "", "many/sub/a.py": "", "many/sub/b.py": ""}
    folder = desk(tmp_path / "desk", files).folder
    assert found(folder) == {"many": [at(files, "main.py", "import m0")]}


def test_a_folder_the_agent_uses_a_part_of_is_not_named_whole(tmp_path: Path) -> None:
    assert paths(prompted(tmp_path, 4, 4).folder) == ["main.py", *[f"prompts/p{n}.md" for n in range(4)]]


@pytest.mark.parametrize("beside", ["prompts/test_prompts.py", "prompts/tests/case.md", "prompts/conftest.py", "prompts/.env"])
def test_a_folder_that_holds_a_test_or_an_environment_file_is_not_named_whole(tmp_path: Path, beside: str) -> None:
    assert "prompts" not in paths(prompted(tmp_path, 5, 0, {beside: "x = 1\n"}).folder)


def test_a_folder_that_holds_a_scenario_is_not_named_whole(tmp_path: Path) -> None:
    names = [f"examples/p{n}.md" for n in range(4)]
    files = {"main.py": agent("", "\n".join(f'open("{one}").read()' for one in names)), **{one: "x\n" for one in names},
             "examples/case.jsonl": SCENARIO.replace("late-parcel", "lost-parcel")}
    assert paths(desk(tmp_path / "desk", files).folder) == [*names, "main.py"]


# ---------------------------------------------------------------- what a person reads

def test_the_words_say_found_and_never_all(tmp_path: Path) -> None:
    files = {"main.py": agent("import helper", 'open("prompts/a.md").read()'), "helper.py": "X = 1\n", "prompts/a.md": "x\n"}
    folder = desk(tmp_path / "desk", files).folder
    done = s.poisson("init", "--dir", str(folder), env={**os.environ, "POISSON_LAB_HOME": str(tmp_path / "home"), "HOME": str(tmp_path)},
                     cwd=folder, stdin="")
    assert done.returncode == 0, done.stderr
    assert f"{at(files, 'main.py', 'import helper')}  file found  helper.py" in done.stdout
    assert f"{at(files, 'main.py', 'prompts/a.md')}  file found  prompts/a.md" in done.stdout
    assert "all files" not in done.stdout and "every file" not in done.stdout
    assert not (folder / "poisson.toml").exists()


def test_a_file_newly_opened_is_one_change_with_its_line(tmp_path: Path) -> None:
    repo = desk(tmp_path / "desk", {"main.py": agent(), "prompts/a.md": "x\n"})
    text = s.with_cap(s.unmarked(read(repo.folder)["text"]))
    repo.write("poisson.toml", text)
    assert [one for one in s.pending(repo.folder, None) if one["key"] == "agent.paths"] == []
    files = {"main.py": agent("", 'open("prompts/a.md").read()')}
    repo.write("main.py", files["main.py"])
    [change] = [one for one in s.pending(repo.folder, None) if one["key"] == "agent.paths"]
    assert s.toml(text.replace(change["hunk"]["old"], change["hunk"]["new"], 1))["depends"]["desk"]["paths"] == ["main.py", "prompts/a.md"]
    assert change["alters"] == "graph" and at(files, "main.py", "prompts/a.md") in change["evidence"][0]["cited"]
    assert "prompts/a.md" in change["evidence"][0]["value"]
