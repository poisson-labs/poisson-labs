"""A system in a folder of a larger repo: every path the setup's `[depends]` tables hold is
written from the top of the git checkout, where the change library and the lab read it from,
and a setup that names them from the system's own folder is told so.

At the top of each repo here is another program of the same names, `agent/app.py`: a path
written from the wrong place would reach that one.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

PLACE = "services"
AGENT = f"{PLACE}/{repos.SYSTEM}"


def larger(tmp_path: Path, build: Any = repos.chat) -> repos.Repo:
    """The shop's agent in `services/<system>` of a repo whose top holds another program."""
    top = tmp_path / "shop"
    repo = build(top / PLACE / repos.SYSTEM, checkout=False)
    (top / "agent").mkdir()
    for name in ("__init__.py", "app.py", "tools.py"):
        (top / "agent" / name).write_text('"""Another program."""\n', encoding="utf-8")
    repos.git(top, "init", "-q", "-b", "main")
    repo.commit("the shop's repo")
    return repo


def from_the_folder(text: str) -> str:
    """The same setup with every path of `[depends]` named from the system's own folder."""
    return text.replace(f'"{AGENT}/', '"').replace(f":{AGENT}/", ":")


def depends(text: str) -> dict[str, Any]:
    return s.toml(s.unmarked(text))["depends"]


def cited(tables: dict[str, Any]) -> list[str]:
    """Every citation of the tables, `cites` included, without the repo's name before it."""
    out: list[str] = []
    for table in tables.values():
        out += table.get("cited") or []
        out += [one for held in (table.get("cites") or {}).values() for ones in held.values() for one in ones]
    return [one.split(":", 1)[1] for one in out]


@pytest.mark.parametrize("build", [repos.chat, repos.anthropic], ids=["tools", "a_model"])
def test_every_path_of_the_depends_tables_is_written_from_the_checkouts_top(tmp_path: Path, build: Any) -> None:
    repo = larger(tmp_path, build)
    top = repo.folder.parents[1]
    tables = depends(s.propose(repo.folder)["text"])
    assert tables[repos.SYSTEM]["paths"] == [f"{AGENT}/agent"]
    places = cited(tables)
    assert places
    for one in places:
        path, _, line = one.rpartition(":")
        assert path.startswith(AGENT + "/"), one
        assert int(line) <= len((top / path).read_text(encoding="utf-8").splitlines()), one


def test_the_core_files_of_a_new_setup_are_the_agents_own(tmp_path: Path) -> None:
    """Read back as a run reads them: the agent's files, and none of the program at the top."""
    from poisson_labs.runs import _core as core

    repo = larger(tmp_path)
    held = core.core_files(repo.folder, s.accepted_text(s.propose(repo.folder)))
    assert held == [f"{AGENT}/agent/{name}" for name in ("__init__.py", "app.py", "tools.py")]


def test_what_is_read_from_the_folder_is_still_named_from_it(tmp_path: Path) -> None:
    """The findings a person checks from where they stand, and each scenario's own files, which
    the harness reads from the setup's folder, are named from that folder."""
    repo = larger(tmp_path)
    proposal = s.propose(repo.folder)
    alone = s.propose(repos.chat(tmp_path / "alone" / repos.SYSTEM).folder)
    assert s.findings(proposal) == s.findings(alone)
    assert s.toml(s.unmarked(proposal["text"]))["scenarios"] == s.toml(s.unmarked(alone["text"]))["scenarios"]


@pytest.mark.parametrize("checkout", [True, False], ids=["the_checkouts_top", "no_checkout"])
def test_a_folder_that_is_the_top_or_in_no_checkout_is_written_as_it_is(tmp_path: Path, checkout: bool) -> None:
    repo = repos.chat(tmp_path / repos.SYSTEM, checkout=checkout)
    tables = depends(s.propose(repo.folder)["text"])
    assert tables[repos.SYSTEM]["paths"] == ["agent"]
    assert all(one.startswith("agent/") for one in cited(tables))


# ---------------------------------------------------------------- a setup written the other way

def test_a_setup_that_names_the_agents_paths_from_its_own_folder_is_told_so(served: Any, tmp_path: Path) -> None:
    """`poisson setup` shows the change and why, although the repo has not moved since the setup
    was accepted; accepted, the paths are the checkout's and nothing more is asked."""
    lab = served()
    repo = larger(tmp_path)
    name = lab.register(repo.folder)["name"]
    written = s.accepted_text(s.propose(repo.folder))
    lab.accept(name, from_the_folder(written)).must_be(200)
    done = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    said = " ".join(done.stdout.split())
    assert done.returncode == 0, done.stderr
    assert re.search(r"1 of 1\b", said), done.stdout
    assert f"counted from the top of the git checkout, and agent is counted from this folder: the agent's code is in {AGENT}/agent." in said, done.stdout
    [change] = lab.changes(name)["items"]
    assert change["alters"] == "graph"
    text = (repo.folder / "poisson.toml").read_text(encoding="utf-8")
    assert all(one.startswith(AGENT + "/") for one in cited(depends(text))), "the citations were not moved to the checkout's top"
    lab.api.post(f"/systems/{name}/setup/changes/{change['id']}/accept", {"setup_sha256": s.digest(text.encode("utf-8"))}).must_be(200)
    text = (repo.folder / "poisson.toml").read_text(encoding="utf-8")
    assert depends(text) == depends(written)
    assert lab.changes(name)["items"] == []


def test_a_person_who_leaves_those_paths_is_not_asked_again(served: Any, tmp_path: Path) -> None:
    lab = served()
    repo = larger(tmp_path)
    name = lab.register(repo.folder)["name"]
    lab.accept(name, from_the_folder(s.accepted_text(s.propose(repo.folder)))).must_be(200)
    [change] = lab.changes(name)["items"]
    lab.api.post(f"/systems/{name}/setup/changes/{change['id']}/skip", {}).must_be(200)
    assert lab.changes(name)["items"] == []


@pytest.mark.parametrize("paths", [[f"{AGENT}/agent"], [AGENT], [PLACE], ["agent", AGENT]],
                         ids=["the_agents", "its_folder", "the_folder_above", "another_beside_it"])
def test_paths_that_reach_the_agent_from_the_top_are_a_persons_own(served: Any, tmp_path: Path, paths: list[str]) -> None:
    """A person's own paths that hold the agent's code, whatever else they hold, are left."""
    lab = served()
    repo = larger(tmp_path)
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder)).replace(f'paths = ["{AGENT}/agent"]', "paths = [" + ", ".join(f'"{p}"' for p in paths) + "]")
    lab.accept(name, text).must_be(200)
    assert lab.changes(name)["items"] == []


def test_a_repo_with_one_folder_named_twice_is_not_told(served: Any, tmp_path: Path) -> None:
    """`agent` named from the top of a repo whose system is itself in `agent/` holds the
    agent's code, though the code is in a folder of that name there too."""
    top = tmp_path / "shop"
    repo = repos.chat(top / "agent", checkout=False)
    repos.git(top, "init", "-q", "-b", "main")
    repo.commit("one folder named twice")
    lab = served()
    name = lab.register(repo.folder)["name"]
    text = s.accepted_text(s.propose(repo.folder))
    assert 'paths = ["agent/agent"]' in text
    lab.accept(name, text.replace('paths = ["agent/agent"]', 'paths = ["agent"]')).must_be(200)
    assert lab.changes(name)["items"] == []
    shutil.rmtree(top)
