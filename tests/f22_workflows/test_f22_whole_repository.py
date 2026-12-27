"""What reads a run's record, a repository's paths or an export, past the three checks' own cases:
one place writes a run, a system in a folder is served as one at the top is, and the rules that
refuse an export are read as git reads them.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

import f22_repos as repos
from f22_world import ONE, said

PLACES = pytest.mark.parametrize("place", ["", repos.SUPPORT], ids=["at_the_top", "in_a_folder"])


def same_code_lines(world: Any) -> list[str]:
    from poisson_labs.server import _runs as runs

    return [line for line in world.planned(kind="compare", scenarios=ONE).get("says") or [] if line == runs.SAME_CODE]


# ---------------------------------------------------------------- one place writes a run


def test_every_kept_run_is_written_by_the_one_function_that_says_what_it_measured() -> None:
    """Each place that puts a run in a job's record makes it with `_measured.kept`, which takes
    what was read as the run started. A new kind of job that writes its own is found here."""
    import poisson_labs

    source = Path(poisson_labs.__file__).parent
    writes, bare = 0, []
    for file in sorted(source.rglob("*.py")):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Assign):
                continue
            into = [one for one in node.targets if isinstance(one, ast.Subscript) and isinstance(one.slice, ast.Constant) and one.slice.value == "runs"
                    and isinstance(one.value, ast.Name) and one.value.id == "held"]
            if not into or not isinstance(node.value, ast.List):
                continue
            writes += 1
            made = [one for one in node.value.elts if not isinstance(one, ast.Starred)]
            if not all(isinstance(one, ast.Call) and ast.unparse(one.func) == "measured.kept" for one in made):
                bare.append(f"{file.relative_to(source)}:{node.lineno}")
    assert writes == 3, f"{writes} places write a job's runs: a sweep, a fix check and an experiment are three"
    assert bare == [], bare


# ---------------------------------------------------------------- the setup file, where git does not hold it


def test_a_setup_file_git_ignores_is_still_part_of_what_a_run_stands_for(worlds: Any) -> None:
    """The setup file is one git ignores, so an edit of it moves neither the commit nor the tree.
    The baseline ran under another file, and is not the same code."""
    world = worlds()
    repos.git(world.top, "rm", "-q", "--cached", "poisson.toml")
    repos.put(world.top, ".gitignore", "poisson.toml\n")
    repos.commit(world.top, "the setup file is kept out")
    world.edit("agent/app.py", "# a change nobody committed")
    before = world.full_run()
    assert len(same_code_lines(world)) == 1
    world.edit("poisson.toml", "# another setup")
    world.accept()
    assert same_code_lines(world) == []
    assert said(world.full_run(), "tree") == said(before, "tree")


# ---------------------------------------------------------------- the tree


def test_a_folder_the_repository_around_it_ignores_is_no_part_of_it(worlds: Any) -> None:
    """The repository's commit and tree say nothing of a folder it ignores whole: a run there has
    neither, where a commit and a clean tree would say the code is the commit's."""
    world = worlds(place=repos.SUPPORT)
    repos.git(world.top, "rm", "-rq", "--cached", repos.SUPPORT)
    repos.put(world.top, ".gitignore", f"/{repos.SUPPORT}/\n")
    repos.commit(world.top, "the system is kept out")
    record = world.full_run()
    assert record["commit"] is None and said(record, "tree") is None


def test_a_file_nobody_added_in_a_submodule_moves_the_digest(worlds: Any) -> None:
    """The code of a submodule is code a run reads. The digest is the clean value again once the
    file is gone."""
    from poisson_labs.server import _tools as tools

    world = worlds()
    library = world.person / "library"
    repos.repository(library, {"lib.py": "ONE = 1\n"})
    repos.git(world.top, "submodule", "add", "-q", str(library), "vendor/library")
    repos.commit(world.top, "a library")
    assert tools.tree_digest(world.folder) == tools.CLEAN
    extra = repos.put(world.top, "vendor/library/extra.py", "TWO = 2\n")
    one = tools.tree_digest(world.folder)
    extra.write_text("TWO = 3\n", encoding="utf-8")
    two = tools.tree_digest(world.folder)
    assert len({tools.CLEAN, one, two}) == 3
    extra.unlink()
    assert tools.tree_digest(world.folder) == tools.CLEAN


def test_a_folder_where_a_file_was_and_a_link_pointed_elsewhere_are_each_read(worlds: Any) -> None:
    from poisson_labs.server import _tools as tools

    world = worlds()
    (world.top / "current").symlink_to("shared")
    repos.commit(world.top, "a link")
    (world.top / "current").unlink()
    (world.top / "current").symlink_to("docs")
    moved = tools.tree_digest(world.folder)
    (world.top / "current").unlink()
    (world.top / "current").symlink_to("data")
    assert len({tools.CLEAN, moved, tools.tree_digest(world.folder)}) == 3
    (world.top / "version.txt").unlink()
    (world.top / "version.txt").mkdir()
    repos.put(world.top, "version.txt/one.txt", "one\n")
    assert tools.tree_digest(world.folder) not in (None, tools.CLEAN, moved)


# ---------------------------------------------------------------- a system in a folder, served


@PLACES
def test_the_core_digest_of_a_commit_is_the_folders_own(worlds: Any, place: str) -> None:
    """The core files are named from the repository's top. A run of the commit the folder stands on
    has the core digest of a run of the folder."""
    world = worlds(place=place)
    file = world.folder / "poisson.toml"
    if place:
        text = file.read_text(encoding="utf-8")
        assert '"agent/app.py"' in text
        file.write_text(text.replace('"agent/app.py"', f'"{place}/agent/app.py"'), encoding="utf-8")
        world.accept()
    sha = repos.commit(world.top, "the paths of the repository")
    clean = world.full_run()
    job, _ = world.on_commit("experiment a", sha)
    assert job["status"] == "done", world.log(job["name"])
    of_commit, of_folder = world.job_file(job["name"])["runs"]
    whole = world.job_file(clean["name"])["runs"][0]["core_sha256"]
    assert of_commit["core_sha256"] == whole == of_folder["core_sha256"]
    world.edit(world.path("agent/app.py"), "# a change of the core")
    job, _ = world.on_commit("experiment a", sha)
    of_commit, of_folder = world.job_file(job["name"])["runs"]
    assert of_commit["core_sha256"] == whole != of_folder["core_sha256"]


@PLACES
def test_a_comparison_shows_the_edit_wherever_in_the_repository_it_is(worlds: Any, place: str) -> None:
    world = worlds(place=place)
    world.full_run()
    app = world.path("agent/app.py")
    world.edit(app, "# a change in the system")
    world.edit(repos.HOUSE_RULES, "A change outside it.")
    _, job = world.run(kind="compare", arm={"kind": "working_tree"}, scenarios=ONE)
    shown = {one["path"]: one["text"] for one in world.api.get(f"/comparisons/{job['name']}/diff").must_be(200).json["files"]}
    assert set(shown) == {app, repos.HOUSE_RULES}
    assert "+# a change in the system" in (shown[app] or "") and "+A change outside it." in (shown[repos.HOUSE_RULES] or "")


@PLACES
def test_the_map_reads_a_parts_files_from_the_repositorys_top(worlds: Any, place: str) -> None:
    """A part's declared paths are from the repository's top, wherever the system's folder is. The
    stand-in library's orders part declares `agent/tools.py`: that file marks it, and the file of
    the same name in the system's folder does not."""
    world = worlds(place=place)
    tools = world.top / "agent" / "tools.py"
    held = tools.read_bytes()
    world.full_run()

    def changed() -> set[str]:
        nodes = world.api.get(f"/systems/{world.sys}/map").must_be(200).json["nodes"]
        assert nodes["service:orders-api"]["changed_since_baseline"] is not None, "the map could not read the repository"
        return {name for name, node in nodes.items() if node["changed_since_baseline"]}

    assert changed() == set()
    if place:
        world.edit(world.path("agent/tools.py"), "# another file, in the system's folder")
        assert changed() == set()
    world.edit("agent/tools.py", "# a change of the orders part")
    assert changed() == {"service:orders-api"}
    repos.commit(world.top, "the orders part")
    assert changed() == {"service:orders-api"}
    tools.write_bytes(held)
    assert changed() == set(), "a file put back as the baseline had it is read as changed"


# ---------------------------------------------------------------- an export


def test_a_side_that_cannot_be_made_is_found_before_the_other_side_runs(worlds: Any) -> None:
    """Side b is on a commit from before the system was in the repository: nothing is in the way
    of its export, and there is no place in it to run. Side a is not paid for."""
    world = worlds(place=repos.SUPPORT)
    repos.git(world.top, "checkout", "-q", "--orphan", "before")
    repos.git(world.top, "rm", "-rq", "--cached", repos.SUPPORT)
    repos.git(world.top, "commit", "-q", "-m", "before the system")
    early = repos.head(world.top)
    repos.git(world.top, "symbolic-ref", "HEAD", "refs/heads/main")
    repos.git(world.top, "reset", "-q")
    world.full_run()
    starts = len(world.starts())
    job, _ = world.on_commit("experiment b", early)
    assert job["status"] == "failed" and len(world.starts()) == starts, world.log(job["name"])


@pytest.mark.parametrize("rules, word", [
    ("# data export-ignore\n", None),
    ("data -export-ignore\n", None),
    ("data !export-subst\n", None),
    ("export-ignore text\n", None),
    ('"a folder export-ignore" text\n', None),
    ("data export-ignore\n", "export-ignore"),
    ("   data\ttext   export-ignore\n", "export-ignore"),
    ('"a folder" export-ignore\n', "export-ignore"),
    ("[attr]private export-ignore\ndata private\n", "export-ignore"),
    ("version.txt text export-subst eol=lf\r\n", "export-subst"),
])
def test_an_attributes_file_is_read_as_git_reads_it(tmp_path: Path, rules: str, word: str | None) -> None:
    from poisson_labs.runs import _arms as arms

    sha = repos.repository(tmp_path / "shop", {"data/one.txt": "one\n", "a folder/two.txt": "two\n", "version.txt": "$Format:%H$\n",
                                               ".gitattributes": rules})
    assert arms.in_the_way(tmp_path / "shop", sha) == word
    assert arms.export(tmp_path / "shop", sha, tmp_path / "export") is (word is None)


def test_the_edit_of_a_repository_that_leaves_files_out_of_an_archive_is_still_shown(worlds: Any) -> None:
    """A comparison of the folder as it stands makes no export of a commit, and its edit is read
    file by file: a rule about another file is not in its way. The text of a file an export would
    leave out is not kept as if it were empty: the file is named and its text is not known."""
    world = worlds()
    repos.put(world.top, ".gitattributes", "docs export-ignore\n")
    repos.commit(world.top, "a rule")
    world.full_run()
    world.edit("agent/app.py", "# a change in the system")
    _, job = world.run(kind="compare", arm={"kind": "working_tree"}, scenarios=ONE)
    shown = {one["path"]: one["text"] for one in world.api.get(f"/comparisons/{job['name']}/diff").must_be(200).json["files"]}
    assert "+# a change in the system" in (shown["agent/app.py"] or "")


# ---------------------------------------------------------------- a pinned test's look at a commit that cannot be copied


@pytest.mark.parametrize("word, line", [("export-ignore", "data/** export-ignore\n"), ("export-subst", "*.txt export-subst\n")])
def test_a_pinned_tests_check_says_why_the_code_before_was_not_run(worlds: Any, monkeypatch: pytest.MonkeyPatch, word: str, line: str) -> None:
    """The pinned test ran here and the commit before could not be copied. The answer names the
    commit and says why, and is not the one for a pinned test with no code before."""
    from poisson_labs.server import _pinjob as pinjob
    from poisson_labs.server import _pins as pins

    world = worlds()
    repos.put(world.top, ".gitattributes", line)
    sha = repos.commit(world.top, "a rule about what an archive holds")
    monkeypatch.setattr(pinjob, "check_in", lambda *_, **__: {"holds": True, "message": None, "ran": True})
    work = world.notes / "work"
    work.mkdir()
    answer = pinjob.pin_check(pin={"before": {"commit": sha}}, copy=world.notes, folder=world.folder, work=work)
    before = answer["before"]
    assert before is not None, "said as if there were no code before"
    assert before["commit"] == sha and before["holds"] is None and word in before["message"], before
    assert "Nothing was run" not in before["message"], "the pinned test was run here"
    assert pins.lead_of(answer["here"], before) == pins.BEFORE_NOT_RUN
    assert not any(work.iterdir()), "something was left where the export is made"
