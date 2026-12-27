"""`poisson setup` proposes the paths that changed and keeps each path a person added.

A run says that the agent used a file `poisson.toml` does not name, and the person adds it to the
agent's `paths`. When the agent's own file is renamed later, the change holds the new name and the
file they added: accepting it takes nothing out but a path that is no longer there.

Every repo here is made up, and nothing of one is run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f9_repos as repos
import f9_support as s
import pytest
from test_f9_files_found import agent, desk

#: Each shape: its files, the file the person adds, the agent's file, and what `init` names of it.
#: What the person adds is opened by a name put together at run time, which no read finds.
BUILT = 'NAME = "refunds"\nP = open(f"prompts/{NAME}" + chr(46) + "md").read()'
SHAPES = {
    "a file with prompts beside it": ({"main.py": agent("", BUILT), "prompts/refunds.md": "x\n"}, "prompts/refunds.md", "main.py", "main.py"),
    "a file with a helper beside it": ({"main.py": agent("import importlib", 'P = importlib.import_module("hel" + "per")'), "helper.py": "X = 1\n"},
                                       "helper.py", "main.py", "main.py"),
    "a package with prompts beside it": ({"desk/__init__.py": "", "desk/agent.py": agent("", BUILT), "prompts/refunds.md": "x\n"},
                                         "prompts/refunds.md", "desk", "desk"),
}


def written(repo: repos.Repo, paths: list[str]) -> str:
    """The proposal's own file, accepted as it stands, with these paths for the agent."""
    text = s.with_cap(s.unmarked(s.propose(repo.folder)["text"]))
    line = next(one for one in text.splitlines() if one.startswith("paths = "))
    text = text.replace(line, "paths = [" + ", ".join(f'"{one}"' for one in paths) + "]", 1)
    repo.write("poisson.toml", text)
    return text


def change(folder: Path) -> dict[str, Any] | None:
    held = [one for one in s.pending(folder, None) if one["key"] == "agent.paths"]
    assert len(held) < 2
    return held[0] if held else None


def after(folder: Path, held: dict[str, Any]) -> tuple[str, list[str]]:
    text = (folder / "poisson.toml").read_text(encoding="utf-8")
    assert held["hunk"] is not None and text.count(held["hunk"]["old"]) == 1, held["evidence"][0]
    text = text.replace(held["hunk"]["old"], held["hunk"]["new"], 1)
    [part] = [one for one in s.toml(text)["depends"].values() if one["kind"] == "agent"]
    return text, part["paths"]


@pytest.mark.parametrize("shape", SHAPES)
def test_a_file_named_by_hand_is_kept_when_the_agents_own_file_is_renamed(tmp_path: Path, shape: str) -> None:
    files, added, own, named = SHAPES[shape]
    repo = desk(tmp_path / "desk", files)
    written(repo, [named, added])
    assert change(repo.folder) is None, "a path the person added is proposed away"
    (repo.folder / own).rename(repo.folder / ("support.py" if own.endswith(".py") else "support"))
    held = change(repo.folder)
    assert held is not None
    new = "support.py" if own.endswith(".py") else "support"
    assert sorted(after(repo.folder, held)[1]) == sorted([new, added])
    said = held["evidence"][0]["value"]
    assert new in said and named in said and added not in said, said


def test_through_the_lab_the_added_file_is_still_there_after_the_change_is_accepted(served: Any, tmp_path: Path) -> None:
    files, added, _, named = SHAPES["a file with prompts beside it"]
    repo, lab = desk(tmp_path / "desk", files), served()
    name = lab.register(repo.folder)["name"]
    text = written(repo, [named, added]).replace("[outcomes]\n", '[outcomes]\nsuccess = "resolved"\nfailure = []\ndefault = "resolved"\n\n'
                                                         '[[rule]]\noutcome = "app_error"\nwhen = "exception"\nvalue = "Exception"\n')
    (repo.folder / "poisson.toml").unlink()
    lab.accept(name, text).must_be(200)
    assert lab.changes(name)["items"] == []
    repo.git("mv", "main.py", "support.py")
    items = [one for one in lab.changes(name)["items"] if "paths" in one["hunk"]]
    assert len(items) == 1
    lab.api.post(f"/systems/{name}/setup/changes/{items[0]['id']}/accept").must_be(200)
    [part] = [one for one in s.toml((repo.folder / "poisson.toml").read_text(encoding="utf-8"))["depends"].values() if one["kind"] == "agent"]
    assert sorted(part["paths"]) == [added, "support.py"]
    assert not [one for one in lab.changes(name)["items"] if "paths" in one["hunk"]]


def test_a_path_that_is_no_longer_there_is_taken_out(tmp_path: Path) -> None:
    repo = desk(tmp_path / "desk", {"main.py": agent(), "notes.md": "x\n", "data/a.md": "x\n"})
    written(repo, ["main.py", "notes.md", "data"])
    assert change(repo.folder) is None
    (repo.folder / "notes.md").unlink()
    (repo.folder / "data" / "a.md").unlink()
    (repo.folder / "data" / "__pycache__").mkdir()
    (repo.folder / "data" / "__pycache__" / "a.pyc").write_bytes(b"x")          # what Python leaves of a folder that moved
    held = change(repo.folder)
    assert held is not None and after(repo.folder, held)[1] == ["main.py"]
    assert "notes.md" in held["evidence"][0]["value"] and "main.py" not in held["evidence"][0]["value"]


def test_a_persons_wider_or_closer_path_that_holds_what_is_found_is_left(tmp_path: Path) -> None:
    """Every file found is under one of their paths, so nothing is missing and nothing is asked."""
    files = {"desk/__init__.py": "", "desk/agent.py": agent("", 'open("prompts/a.md").read()'), "prompts/a.md": "x\n", "prompts/b.md": "x\n"}
    repo = desk(tmp_path / "desk", files)
    written(repo, ["desk", "prompts"])
    assert change(repo.folder) is None
    written(repo, ["desk"])
    held = change(repo.folder)
    assert held is not None and after(repo.folder, held)[1] == ["desk", "prompts/a.md"]


def test_a_path_a_person_counted_from_the_systems_own_folder_is_kept_where_the_file_is(tmp_path: Path) -> None:
    """`[depends]` counts from the checkout's top. A path that is there only counted from the system's
    folder is written as the top counts it."""
    top = tmp_path / "shop"
    files, added, _, _ = SHAPES["a file with prompts beside it"]
    desk(top, {f"app/{rel}": text for rel, text in files.items()} | {"app/scenarios/desk.jsonl": '{"id": "a", "input": "b"}\n'})
    repo = repos.Repo(top / "app", "chat")
    written(repo, ["app/main.py", added])
    held = change(repo.folder)
    assert held is not None and after(repo.folder, held)[1] == ["app/main.py", f"app/{added}"]


def test_a_comment_in_the_list_is_kept_or_the_change_is_not_placed(tmp_path: Path) -> None:
    files, added, _, named = SHAPES["a file with prompts beside it"]
    repo = desk(tmp_path / "desk", files)
    text = written(repo, [named, added])
    listed = f'paths = [\n  "{named}",\n  "{added}",  # what we tell it on refunds\n]'
    repo.write("poisson.toml", text.replace(f'paths = ["{named}", "{added}"]', listed, 1))
    (repo.folder / "main.py").rename(repo.folder / "support.py")
    held = change(repo.folder)
    assert held is not None
    if held["hunk"] is None:
        assert held["evidence"][0]["value"] == s.NOT_PLACED and "support.py" in held["evidence"][1]["value"]
    else:
        whole, paths = after(repo.folder, held)
        assert "# what we tell it on refunds" in whole and sorted(paths) == sorted(["support.py", added])
