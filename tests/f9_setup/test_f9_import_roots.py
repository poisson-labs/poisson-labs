"""Which folders of a repo its imports start from: only those the entry's own files need.

`[entry] pythonpath` names the folders a run puts before the installed libraries. One taken from an
import of a file the entry never reaches can hold a file named like a library (`openai.py`, say, in
a folder of adapters), and a run would then load that file in the library's place. So a folder is
such a place only by the imports of the files the entry reaches.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_first_run import RECORD, lay

SCENARIOS = {"scenarios/desk.jsonl": RECORD}
#: An agent in a folder of its own that imports a file beside it.
PROXY = '''"""The desk's agent. Made up."""
from openai import OpenAI

from config import MODEL

client = OpenAI()


def answer(message):
    client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": message + MODEL}])
    return {"status": "resolved"}
'''
#: A library whose adapters are named like the libraries they are for, and scripts that try each.
LENS = {
    "lens/__init__.py": "", "lens/instrument/__init__.py": "",
    "lens/instrument/openai.py": "def watch(client):\n    return client\n",
    "lens/instrument/litellm.py": "import litellm\n\n\ndef watch():\n    return litellm\n",
    "lens/adapters/crewai.py": "import crewai\n",
    "examples/try_all.py": "import crewai\nimport litellm\n",
    "walk/config.py": 'MODEL = "x"\n',
}


def read(repo: repos.Repo) -> tuple[dict[str, Any], dict[str, Any]]:
    proposal = s.propose(repo.folder)
    return proposal, s.toml(s.accepted_text(proposal))


def paths(file: dict[str, Any]) -> list[str]:
    [part] = [one for one in file["depends"].values() if one["kind"] == "agent"]
    return part["paths"]


def shown(proposal: dict[str, Any]) -> list[Any]:
    return [one["value"] for one in s.block(proposal, "system")["findings"] if one["what"] == "pythonpath"]


def test_a_folder_of_adapters_named_like_libraries_is_not_a_place_imports_start_from(tmp_path: Path) -> None:
    repo = lay(tmp_path / "desk", {**LENS, **SCENARIOS, "walk/proxy.py": PROXY})
    proposal, file = read(repo)
    assert file["entry"] == {"kind": "call", "pythonpath": ["walk"], "target": "proxy:answer", "result_kind": "dict"}
    assert paths(file) == ["walk"] and shown(proposal) == [["walk"]]


def test_a_file_is_never_what_its_own_import_names(tmp_path: Path) -> None:
    """The entry reaches the adapter, whose `import litellm` is the library's."""
    top = PROXY.replace("from config import MODEL", "from lens.instrument import litellm\n\nMODEL = litellm.__name__")
    _, file = read(lay(tmp_path / "desk", {**LENS, **SCENARIOS, "proxy.py": top, "examples/try_all.py": ""}))
    assert "pythonpath" not in file["entry"] and file["entry"]["target"] == "proxy:answer"
    assert paths(file) == ["lens/__init__.py", "lens/instrument/__init__.py", "lens/instrument/litellm.py", "proxy.py"]


def test_a_tests_folder_named_like_a_library_is_not_taken_for_it(tmp_path: Path) -> None:
    files = {"src/desk/__init__.py": "", "src/desk/app.py": PROXY.replace("from config import MODEL", "import mcp\n\nfrom desk.text import MODEL"),
             "src/desk/text.py": 'MODEL = "x"\n', "tests/mcp/__init__.py": "", "tests/mcp/test_a.py": "import mcp\n"}
    proposal, file = read(lay(tmp_path / "desk", {**files, **SCENARIOS}))
    assert file["entry"]["pythonpath"] == ["src"] and shown(proposal) == [["src"]]
    assert not [one for one in paths(file) if one.startswith("tests")]


def test_a_folder_a_file_the_entry_reaches_needs_is_one(tmp_path: Path) -> None:
    """The entry imports a file beside it, which imports one of another folder."""
    files = {"walk/proxy.py": PROXY, "walk/config.py": "from shared_text import MODEL\n", "shared/shared_text.py": 'MODEL = "x"\n'}
    _, file = read(lay(tmp_path / "desk", {**files, **SCENARIOS}))
    assert file["entry"]["pythonpath"] == ["shared", "walk"] and paths(file) == ["shared/shared_text.py", "walk"]


def test_an_import_two_folders_hold_is_read_from_the_one_the_entry_needs(tmp_path: Path) -> None:
    """`text` is in two folders, and another import of the entry's makes one of them the place."""
    files = {"walk/proxy.py": PROXY.replace("import MODEL", "import MODEL\nfrom text import MORE"), "walk/config.py": 'MODEL = "x"\n',
             "walk/text.py": "from more import MORE\n", "other/text.py": "MORE = 1\n", "walk/more.py": "MORE = 2\n"}
    _, file = read(lay(tmp_path / "desk", {**files, **SCENARIOS}))
    assert file["entry"]["pythonpath"] == ["walk"] and paths(file) == ["walk"]


SCRIPT = PROXY.replace("from config import MODEL", 'MODEL = "x"')


def test_an_entry_that_needs_no_folder_is_named_from_the_top(tmp_path: Path) -> None:
    """Another file beside it imports from their folder; the entry's file imports nothing there."""
    files = {"walk/app.py": SCRIPT, "walk/config.py": 'MODEL = "x"\n', "walk/other.py": "import config\n"}
    _, file = read(lay(tmp_path / "desk", {**files, **SCENARIOS}))
    assert file["entry"]["target"] == "walk.app:answer" and "pythonpath" not in file["entry"]


@pytest.mark.parametrize("second", [False, True], ids=["one entry", "one of two entries"])
def test_a_setup_file_that_names_its_entry_from_a_folder_is_left(tmp_path: Path, second: bool) -> None:
    """The file was written when that other import made the folder one: it still loads, so no change
    is offered for a name that is only another way to say the same function."""
    files = {"walk/app.py": SCRIPT, "walk/config.py": 'MODEL = "x"\n', "walk/other.py": "import config\n"}
    files.update({"walk/more.py": SCRIPT} if second else {})
    repo = lay(tmp_path / "desk", {**files, **SCENARIOS})
    text = s.accepted_text(s.lab().propose(repo.folder, entry="walk.app:answer"))
    assert text.count('target = "walk.app:answer"') == 1
    repo.write("poisson.toml", text.replace('target = "walk.app:answer"', 'pythonpath = ["walk"]\ntarget = "app:answer"'))
    assert s.pending(repo.folder, None) == []


def test_a_setup_file_that_holds_such_a_folder_is_offered_the_change(tmp_path: Path) -> None:
    repo = lay(tmp_path / "desk", {**LENS, **SCENARIOS, "walk/proxy.py": PROXY})
    text = s.accepted_text(s.propose(repo.folder))
    repo.write("poisson.toml", text.replace('pythonpath = ["walk"]', 'pythonpath = ["lens/instrument", "walk"]'))
    [change] = s.pending(repo.folder, None)
    assert change["key"] == "system.entry"
    after = s.toml(repo.read("poisson.toml").replace(change["hunk"]["old"], change["hunk"]["new"], 1))
    assert after["entry"]["pythonpath"] == ["walk"] and after["entry"]["target"] == "proxy:answer"


def test_the_name_a_person_chooses_by_is_the_one_they_were_shown(tmp_path: Path) -> None:
    """Two entries in two folders, each a place its own imports start from. Each name `init` lists
    makes a file for that entry, with its own folder and not the other's."""
    files = {f"{one}/{name}.py": text.replace("config", f"config_{one}") for one in ("back", "walk")
             for name, text in ((f"proxy_{one}", PROXY), (f"config_{one}", 'MODEL = "x"\n'))}
    repo = lay(tmp_path / "desk", {**files, **SCENARIOS})
    listed = [one["value"] for one in s.block(s.propose(repo.folder), "system")["findings"] if one["what"] == "entry"]
    assert listed == ["proxy_back:answer", "proxy_walk:answer"]
    for one, name in zip(("back", "walk"), listed):
        file = s.toml(s.accepted_text(s.lab().propose(repo.folder, entry=name)))
        assert (file["entry"]["target"], file["entry"]["pythonpath"]) == (name, [one])
