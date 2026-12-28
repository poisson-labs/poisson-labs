"""How each file a version speaks of is found: by the names its folder has, by the links git lists, and in
the order Python looks. What cannot be followed leaves the run with no version, and never another
file's. The folder, a commit, the commit's copy and the setup's check find the same."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f21_repos as repos
import f21_rules as rules
import pytest
from f21_engine import identity, said
from f21_repos import CASES, CODE, NOBODYS, PROMPT, git, put
from f21_watched import Watched, ran, unnamed
from test_f21_sources import ONE, TWO, agrees, link, three

from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _digest as digests
from poisson_labs.runs import _git
from poisson_labs.runs import _identity as identities
from poisson_labs.runs import _sources as sources
from poisson_labs.server import _measured as measured
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _versions as versions

Desks = Callable[..., Any]
BOT = "def answer(message):\n    return 'ok'\n"


def scenario(desk: Any, *patterns: str) -> None:
    desk.doc["scenarios"][0]["files"] = list(patterns)
    desk.write()


def read(desk: Any, source: Any = None, **how: Any) -> Any:
    return identities.read(identities.Checkout.of(desk.folder), source=source, **measured.checkout_of(desk.folder), **how)


def blob(desk: Any, path: str, held: str, mode: str = "100644") -> None:
    """Record a file git's way: a disk that takes two names for one cannot hold both."""
    made = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=desk.top, input=held.encode(), capture_output=True, check=True).stdout.decode().strip()
    git(desk.top, "update-index", "--add", "--cacheinfo", f"{mode},{made},{path}")


# --- links ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["now", "now/words.txt"], ids=["a link to a folder", "a link in it"])
def test_a_link_an_agent_reads_by_itself(desks: Desks, tmp_path: Path, way: str) -> None:
    """An agent may read where a link leads (`os.readlink`), or choose a file by one that leads to no
    file of the agent's. No open tells of it, so the link's text is in the version."""
    desk = desks(files={"notes/a/words.txt": "a\n", "notes/b/words.txt": "b\n"})
    link(desk.top, "now", "notes/a")
    code = "print(os.readlink('now'))" if way == "now" else "print(os.path.realpath('now/words.txt'))"
    first = ran(desk, tmp_path / "one", code)
    link(desk.top, "now", "notes/b")
    second = ran(desk, tmp_path / "two", code)
    assert first[0] and second[0] and first[0] != second[0]


def test_a_scenarios_own_link_is_in_the_version(desks: Desks, tmp_path: Path) -> None:
    desk = desks(files={"shared/a.txt": "a case\n", "shared/b.txt": "a case\n"})
    scenario(desk, "cases/link.txt")
    link(desk.top, "cases/link.txt", "../shared/a.txt")
    before = agrees(desk, (*CODE, "cases/link.txt"))
    link(desk.top, "cases/link.txt", "../shared/b.txt")
    assert rules.moved(before, agrees(desk, (*CODE, "cases/link.txt"))) == {"code"}
    assert [held == identity(desk.folder) for held in three(desk, tmp_path)] == [True] * 3


def test_a_link_with_nothing_there_is_one_agent(desks: Desks) -> None:
    """Whether git still lists what a link led to says nothing of the agent."""
    desk = desks(files={"lib/gone.txt": "old\n"})
    link(desk.top, "current", "lib/gone.txt")
    desk.commit()
    (desk.top / "lib/gone.txt").unlink()
    before = identity(desk.folder)
    git(desk.top, "add", "-u")
    assert identity(desk.folder) == before == rules.expected(desk.top, desk.doc, (*CODE, "current"), (PROMPT,))


@pytest.mark.parametrize("to", ["a file git ignores", "a file outside", "a folder that is not there"])
def test_the_entry_is_the_first_match_or_none(desks: Desks, tmp_path: Path, to: str) -> None:
    """Python takes the first module of the name. Where the way to it cannot be followed the next one is
    another agent's file."""
    desk = desks(files={"src/keep.txt": "", "bot.py": BOT})
    desk.doc["entry"].update(target="bot:answer", pythonpath=["src"])
    desk.write()
    put(desk.top, "ignored/bot.py", BOT)
    put(tmp_path, "outside/bot.py", BOT)
    link(desk.top, "src/bot.py", {"a file git ignores": "../ignored/bot.py", "a file outside": str(tmp_path / "outside/bot.py"),
                                  "a folder that is not there": "../nowhere/bot.py"}[to])
    if to == "a folder that is not there":
        agrees(desk, (*CODE, "src/bot.py", "bot.py"))
    else:
        assert said(desk.folder) == "repo_unknown"


def test_a_way_through_a_folder_that_is_not_there(desks: Desks, tmp_path: Path) -> None:
    """`gone/../words.txt` leads nowhere when `gone` is not there, whatever the words of the path say."""
    desk = desks(files={"shared/words.txt": "a case\n"})
    scenario(desk, "cases/link.txt")
    link(desk.top, "cases/link.txt", "../gone/../shared/words.txt")
    without = read(desk, scenarios=["one"])
    assert not without.accounted("shared/words.txt")
    assert ran(desk, tmp_path, "open('shared/words.txt').read()") == unnamed("shared/words.txt")


def test_a_link_in_a_circle_is_a_file_that_is_not_there(desks: Desks, tmp_path: Path) -> None:
    desk = desks()
    scenario(desk, CASES["one"], "cases/round.txt")
    before = digests.of_folder(desk.doc, desk.folder)
    link(desk.top, "cases/round.txt", "round.txt")
    assert digests.of_folder(desk.doc, desk.folder) == before == digests.of_commit(desk.doc, desk.folder, desk.commit())
    (desk.top / CASES["two"]).unlink()
    assert not {"cases/round.txt", CASES["two"]} & set(setups.folder_files(desk.folder) or ())


def test_a_copy_reads_the_setup_it_was_given(desks: Desks, tmp_path: Path) -> None:
    """The setup beside a commit's copy is a plain file. What the commit's link led to is then a file as
    any other, and an agent that reads it has read a file somebody named."""
    desk, held = desks(), []
    desk.names("conf.toml")
    text = (desk.top / "poisson.toml").read_text(encoding="utf-8")
    for tone in ("calm", "angry"):
        put(desk.top, "conf.toml", text + f"# {tone}\n")
        link(desk.top, "poisson.toml", "conf.toml")
        sha, copy = desk.commit(), tmp_path / tone
        (desk.top / "poisson.toml").unlink()
        put(desk.top, "poisson.toml", text)
        assert arms.export(desk.folder, sha, copy) and arms.place_setup(copy, desk.top / "poisson.toml")
        reading = read(desk, identities.Export(sha, copy))
        assert reading.covers("conf.toml")
        held.append(reading.document)
    assert rules.moved(*held) == {"code"}


# --- names ----------------------------------------------------------------------------------------


def test_a_link_named_with_the_accent_the_other_way(desks: Desks, tmp_path: Path) -> None:
    """A link's text may write the accent one way and its folder the other. On a disk that tells them
    apart it leads nowhere; on one that does not, to the file."""
    desk = desks(files={"desk/" + ONE + ".txt": "one\n"})
    git(desk.top, "config", "core.precomposeunicode", "false")
    desk.names(TWO)
    link(desk.top, TWO, "desk/words.py")
    before = identity(desk.folder)
    link(desk.top, TWO, "desk/app.py")
    assert rules.moved(before, identity(desk.folder)) == {"code"}


def test_two_names_of_one_file_are_two_files(desks: Desks) -> None:
    """Two hard links are one file until one of them is written anew, also where another disk would take
    the one name for the other."""
    desk = desks(files={"desk/first.txt": "old\n"})
    other = "desk/second.txt" if (desk.top / "desk/First.txt").exists() else "desk/First.txt"
    os.link(desk.top / "desk/first.txt", desk.top / other)
    reading = read(desk)
    assert reading.covers("desk/first.txt") and reading.covers(other)
    put(desk.top, "new.txt", "new\n").replace(desk.top / other)
    assert reading.changed(desk.top / "poisson.toml") == [other]


def test_a_name_in_another_letter_case_is_found_alike(desks: Desks, tmp_path: Path) -> None:
    """The setup says `Src` and the folder is `src`. A disk that takes the one for the other runs the
    agent, so the commit and its copy are that agent too."""
    desk = desks(files={"src/bot.py": BOT})
    if not (desk.top / "Src").exists():
        pytest.skip("this disk tells the two names apart")
    desk.doc["entry"].update(target="bot:answer", pythonpath=["Src"])
    desk.agent["paths"] = ["Desk"]
    desk.agent["versions"]["prompt"]["files"] = ["Prompts/greeting.md"]
    desk.write()
    first, second, third = three(desk, tmp_path)
    assert isinstance(first, dict) and first == second == third
    assert first["prompt_files"] == [{"path": "Prompts/greeting.md", "content": rules.content(desk.top / PROMPT)}]
    assert first["code"] == rules.code_of(desk.top, (*CODE, "src/bot.py"))


def test_a_pattern_finds_a_renamed_file_by_either_name(desks: Desks, tmp_path: Path) -> None:
    """A git told that letter case matters lists a renamed file by both names, and a disk that takes them
    for one has one file. A pattern or a path may name it either way."""
    desk = desks(files={"cases/test.txt": "a case\n"})
    if not (desk.top / "cases/Test.txt").exists():
        pytest.skip("this disk tells the two names apart")
    git(desk.top, "config", "core.ignorecase", "false")
    os.rename(desk.top / "cases/test.txt", desk.top / "cases/Test.txt")
    for name in ("cases/Test.txt", "cases/test.txt"):
        scenario(desk, CASES["one"], name)
        before = digests.of_folder(desk.doc, desk.folder)["one"]
        put(desk.top, "cases/Test.txt", f"another case for {name}\n")
        assert digests.of_folder(desk.doc, desk.folder)["one"] != before, name
    desk.names("cases/Test.txt")
    assert ran(desk, tmp_path, "open('cases/Test.txt').read()")[1] is None


def test_two_folders_whose_names_differ_in_the_accent_alone(desks: Desks) -> None:
    """In a commit they are two, and a scenario of the system in the one has no file of the other's."""
    desk = desks(place=ONE)
    git(desk.top, "config", "core.precomposeunicode", "false")
    desk.agent["paths"] = []
    scenario(desk, "cases/*")
    desk.commit()
    held = []
    for text in ("one\n", "two\n"):
        blob(desk, f"{TWO}/cases/three.jsonl", text)
        git(desk.top, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "two folders")
        held.append(read(desk, identities.Commit(desk.head())).document)
    assert rules.moved(*held) == {"code"}


def test_a_link_to_a_name_in_another_letter_case(desks: Desks, tmp_path: Path) -> None:
    """The file a scenario's link leads to is known by the name its folder has for it."""
    desk = desks(files={"docs/case.txt": "a case\n"})
    if not (desk.top / "Docs/case.txt").exists():
        pytest.skip("this disk tells the two names apart")
    scenario(desk, "cases/link.txt")
    link(desk.top, "cases/link.txt", "../Docs/case.txt")
    assert ran(desk, tmp_path / "run", "open('cases/link.txt').read()")[1] is None
    first, second, third = three(desk, tmp_path)
    assert isinstance(first, dict) and first == second == third


@pytest.mark.parametrize(("name", "pattern"), [(TWO, ONE), (ONE, TWO)], ids=["the file has two letters", "the pattern has"])
@pytest.mark.parametrize("composed", ["true", "false"])
def test_an_accent_in_a_scenarios_pattern(desks: Desks, composed: str, name: str, pattern: str) -> None:
    """The scenario's file is the scenario's, and never the agent's, however git writes the name."""
    desk = desks()
    git(desk.top, "config", "core.precomposeunicode", composed)
    put(desk.top, f"cases/{name}.txt", "a case\n")
    desk.names("cases")
    scenario(desk, f"cases/{pattern}.txt")
    before, one = identity(desk.folder), digests.of_folder(desk.doc, desk.folder)["one"]
    put(desk.top, f"cases/{name}.txt", "another case\n")
    assert identity(desk.folder) == before and digests.of_folder(desk.doc, desk.folder)["one"] != one


# --- a folder that was moved, and one that is a repository -----------------------------------------


def test_nothing_is_below_a_link(desks: Desks, tmp_path: Path) -> None:
    """A folder was moved and a link left in its place. git still lists the old files until the move is
    staged, and that says nothing of the agent."""
    desk = desks(files={"lib/tool.py": "TOOL = 1\n"})
    desk.names("lib")
    desk.commit()
    (desk.top / "lib").rename(desk.top / "new")
    link(desk.top, "lib", "new")
    before = agrees(desk, (*CODE, "lib", "new/tool.py"))
    assert ran(desk, tmp_path, "open('lib/tool.py').read()")[1] is None
    desk.names(".")
    whole = identity(desk.folder)
    git(desk.top, "add", "-A")
    assert identity(desk.folder) == whole
    desk.agent["paths"].remove(".")
    desk.write()
    assert identity(desk.folder) == before


def test_a_repository_below_a_folder_git_lists_files_of(desks: Desks, tmp_path: Path) -> None:
    """Somebody made a repository of a folder whose files the one around it still tracks. What the inner
    one holds is by its own list, also a file it tracks that its rules would ignore."""
    desk = desks(files={"desk/kit/old.py": "OLD = 1\n"})
    desk.commit()
    git(desk.top / "desk/kit", "init", "-q")
    put(desk.top, "desk/kit/new.py", "NEW = 1\n")
    put(desk.top, "desk/kit/.gitignore", "new.py\n")
    git(desk.top / "desk/kit", "add", "-f", "new.py")
    code = (*CODE, "desk/kit/old.py", "desk/kit/new.py", "desk/kit/.gitignore")
    before = agrees(desk, code)
    put(desk.top, "desk/kit/new.py", "NEW = 2\n")
    assert rules.moved(before, agrees(desk, code)) == {"code"}
    assert ran(desk, tmp_path, "open('desk/kit/new.py').read()")[1] is None


# --- paths, as they are written -------------------------------------------------------------------


@pytest.mark.parametrize("written", ["./lib", "lib//", "/lib", "lib/."])
def test_a_path_is_read_however_it_is_written(desks: Desks, written: str) -> None:
    """The downstream layer reads each of these as `lib`, for `paths` and for `files`."""
    desk = desks(files={"lib/tool.py": "TOOL = 1\n", "lib/greet.md": "Greet.\n"})
    desk.agent["paths"] = ["desk", written]
    desk.agent["versions"]["prompt"]["files"] = [f"{written}/greet.md"]
    desk.write()
    held = identity(desk.folder)
    assert held["code"] == rules.code_of(desk.top, (*CODE, "lib/tool.py"))
    assert held["prompt_files"] == [{"path": f"{written}/greet.md", "content": rules.content(desk.top / "lib/greet.md")}]


@pytest.mark.parametrize("kind", ["a file", "a folder"])
@pytest.mark.parametrize("key", ["paths", "files"])
def test_what_a_named_link_leads_to_is_named_with_it(desks: Desks, tmp_path: Path, key: str, kind: str) -> None:
    """A person names `current`. What the agent reads is what is there, and both are the version's."""
    desk = desks(files={"texts/v1/greet.md": "Greet.\n"})
    end = "texts/v1/greet.md" if kind == "a file" else "texts/v1"
    link(desk.top, "current", end)
    if key == "paths":
        desk.names("current")
    else:
        desk.agent["versions"]["prompt"]["files"] = ["current"]
        desk.write()
    before = identity(desk.folder)
    opened = "current" if kind == "a file" else "current/greet.md"
    assert ran(desk, tmp_path, f"open({opened!r}).read()") == (rules.digest(before), None, None)
    assert [held == before for held in three(desk, tmp_path)] == [True] * 3
    put(desk.top, "texts/v1/greet.md", "Say nothing.\n")
    assert rules.moved(before, identity(desk.folder)) == ({"prompt_files"} if (key, kind) == ("files", "a file") else {"code"})


# --- the packages above a module ------------------------------------------------------------------


def test_a_turn_function_named_beside_an_entry_is_the_agents(desks: Desks) -> None:
    """The setup names both. The lab calls the entry, and an edit to the turn function's file is
    another agent all the same: the setup says it is the agent's."""
    desk = desks(files={"turns.py": "def turn(history, message):\n    return 'ok'\n"})
    desk.doc["conversation"] = {"turn_target": "turns:turn", "horizon": 2, "simuser_model": repos.MODEL}
    desk.write()
    before = agrees(desk, (*CODE, "turns.py"))
    put(desk.top, "turns.py", "def turn(history, message):\n    return 'no'\n")
    assert rules.moved(before, agrees(desk, (*CODE, "turns.py"))) == {"code"}


def test_a_turn_functions_file_that_moved_is_found_where_it_is(desks: Desks) -> None:
    """It is looked for beside the setup file first. git still lists it there, and the disk no longer
    has it: Python imports the one in the setup's own folder."""
    desk = desks(files={"turns.py": BOT})
    desk.doc["entry"] = {"kind": "conversation", "pythonpath": ["src"]}
    desk.doc["conversation"] = {"turn_target": "turns:answer", "horizon": 2, "simuser_model": repos.MODEL}
    desk.write()
    agrees(desk, (*CODE, "turns.py"))
    (desk.top / "src").mkdir()
    (desk.top / "turns.py").rename(desk.top / "src/turns.py")
    agrees(desk, (*CODE, "src/turns.py"))


@pytest.mark.parametrize("what", ["the entry", "the turn function", "a symbol"])
def test_the_packages_above_a_module_are_read_with_it(desks: Desks, tmp_path: Path, what: str) -> None:
    """Python runs each `__init__.py` on the way to a module. One with nothing in it, that no part names,
    is no code, and costs a run nothing."""
    desk = desks(files={"kit/__init__.py": "TONE = 'calm'\n", "kit/deep/__init__.py": "", "kit/deep/bot.py": BOT + "ON = 1\n"})
    if what == "a symbol":
        desk.doc["axes"]["tone"] = {"type": "categorical", "values": ["calm"], "apply": {"symbol": "kit.deep.bot:ON"}}
    else:
        desk.doc["entry"] = {"kind": "call", "target": "kit.deep.bot:answer"} if what == "the entry" else {"kind": "turn"}
        desk.doc["conversation"] = {"turn_target": "kit.deep.bot:answer"}
    desk.write()
    before = agrees(desk, (*CODE, "kit/__init__.py", "kit/deep/bot.py"))
    assert ran(desk, tmp_path / "one", "import kit.deep.bot") == (rules.digest(before), None, None)
    put(desk.top, "kit/deep/__init__.py", "TONE = 'angry'\n")
    after = agrees(desk, (*CODE, "kit/__init__.py", "kit/deep/__init__.py", "kit/deep/bot.py"))
    assert rules.moved(before, after) == {"code"}
    put(desk.top, "kit/__init__.py", "TONE = 'angry'\n")
    assert rules.moved(after, identity(desk.folder)) == {"code"}


def test_which_of_two_packages_runs_is_pythons_order(desks: Desks) -> None:
    """A package with an `__init__.py` goes before a folder with none, though that one is found first."""
    desk = desks(files={"first/judges2/tone.py": "def ok(sample):\n    return 1\n", "second/judges2/__init__.py": "",
                        "second/judges2/tone.py": "def ok(sample):\n    return 2\n"})
    desk.doc["entry"]["pythonpath"] = ["first", "second"]
    desk.doc["rule"] = [{"outcome": "resolved", "when": "custom", "target": "judges2.tone:ok"}]
    desk.write()
    found = subprocess.run([sys.executable, "-c", "import sys; sys.path[:0] = ['first', 'second']; import judges2.tone; print(judges2.tone.ok(0))"],
                           cwd=desk.top, capture_output=True, text=True, check=True).stdout
    assert found == "2\n"
    before = read(desk, scenarios=["one"])
    put(desk.top, "first/judges2/tone.py", "def ok(sample):\n    return 3\n")
    assert read(desk, scenarios=["one"]).rules == before.rules
    put(desk.top, "second/judges2/tone.py", "def ok(sample):\n    return 3\n")
    after = read(desk, scenarios=["one"])
    assert after.rules != before.rules and after.accounted("second/judges2/__init__.py")
    put(desk.top, "second/judges2/__init__.py", "STRICT = True\n")
    assert read(desk, scenarios=["one"]).rules != after.rules


def test_a_package_goes_before_a_module_of_its_name(desks: Desks) -> None:
    """Both are in one folder. Python imports the package, so its file is the agent's and the module's is
    nobody's."""
    desk = desks(files={"kit.py": "def answer(message):\n    return 'the module'\n", "kit/__init__.py": "def answer(message):\n    return 'the package'\n"})
    found = subprocess.run([sys.executable, "-c", "import kit; print(kit.answer(''))"], cwd=desk.top, capture_output=True, text=True, check=True).stdout
    assert found == "the package\n"
    desk.doc["entry"].update(target="kit:answer")
    desk.write()
    agrees(desk, (*CODE, "kit/__init__.py"))


def test_a_judge_nothing_would_tell_of(desks: Desks) -> None:
    """The way to a judge goes through a link git ignores: the rules are not known, and the agent is."""
    desk = desks(files={"real/strict.py": "def ok(sample):\n    return True\n"})
    link(desk.top, "ignored/judges2", "../real")
    desk.doc["entry"]["pythonpath"] = ["ignored/judges2"]
    desk.doc["rule"] = [{"outcome": "resolved", "when": "custom", "target": "strict:ok"}]
    desk.write()
    reading = read(desk, scenarios=["one"])
    assert reading.document is not None and reading.rules is None


def test_the_rules_are_read_again_by_the_way_to_the_judge(desks: Desks, tmp_path: Path) -> None:
    """A run in the middle of which the way to a judge changed was measured with nobody knows what."""
    desk = desks(files={"judge.py": "def ok(sample):\n    return True\n", "first/keep.txt": ""})
    desk.doc["entry"]["pythonpath"] = ["first"]
    desk.doc["rule"] = [{"outcome": "resolved", "when": "custom", "target": "judge:ok"}]
    desk.write()
    run = Watched(desk, tmp_path)
    assert run.version.reading.measured_with()["rules"] == run.version.reading.rules is not None
    put(desk.top, "first/judge.py", "def ok(sample):\n    return False\n")
    assert run.version.reading.measured_with()["rules"] is None


def test_the_files_are_read_again_together(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """As a run ends every file of its agent is read again: by a few threads, never by some for each."""
    desk = desks(files={f"desk/more/module{n:03}.py": f"VALUE = {n}\n" for n in range(250)})
    reading, started = read(desk), []
    start = threading.Thread.start
    monkeypatch.setattr(threading.Thread, "start", lambda self: (started.append(self), start(self))[1])
    assert reading.changed(desk.folder / "poisson.toml") == []
    assert len(started) <= 10
    put(desk.top, "desk/more/module007.py", "VALUE = 0\n")
    assert reading.changed(desk.folder / "poisson.toml") == ["desk/more/module007.py"]


# --- the lists git makes --------------------------------------------------------------------------


@pytest.mark.parametrize("asked", ["--stage", "--show-toplevel"], ids=["the files", "the checkout"])
def test_a_list_git_could_not_make_is_not_walked(desks: Desks, monkeypatch: pytest.MonkeyPatch, asked: str) -> None:
    """The folder walked would hold files git ignores. The scenarios that name no file have a digest."""
    desk = desks()
    desk.doc["scenarios"][1].pop("files")
    real = _git._asked

    def failing(folder: Path, args: tuple[str, ...], *more: Any, **how: Any) -> bytes | None:
        return None if asked in args else real(folder, args, *more, **how)

    whole = digests.of_folder(desk.doc, desk.folder)
    monkeypatch.setattr(_git, "_asked", failing)
    assert set(whole) == {"one", "two"} and digests.of_folder(desk.doc, desk.folder) == {"two": whole["two"]}


def test_a_name_that_ends_as_a_line_does(desks: Desks, tmp_path: Path) -> None:
    """git ends its line with one line feed. What is before that is the folder's name."""
    other, here = desks(), tmp_path / "desk0\r"
    git(other.top, "clone", "-q", str(other.top), str(here))
    put(here, "desk/words.py", "HELLO = 'another'\n")
    assert _git.top(here) == here
    assert identities.Checkout.of(here).top == here


def test_a_scenarios_file_as_git_lays_it(desks: Desks) -> None:
    """A repository may have git end a file's lines another way in the folder than in its own store."""
    desk = desks(files={".gitattributes": "*.csv eol=crlf\n", "cases/table.csv": "a\r\nb\r\n"})
    scenario(desk, "cases/table.csv")
    sha = desk.commit()
    assert "\r" not in git(desk.top, "cat-file", "-p", "HEAD:cases/table.csv")
    assert digests.of_commit(desk.doc, desk.folder, sha) == digests.of_folder(desk.doc, desk.folder)


@pytest.mark.parametrize("held", ["a linked file", "by a linked folder", "a repository inside"])
def test_all_who_look_for_a_scenarios_file_find_the_same(desks: Desks, tmp_path: Path, held: str) -> None:
    """The folder, its commit, the commit's copy and the setup's check."""
    desk = desks(files={"shared/case.txt": "a case\n"})
    if held != "a repository inside":
        scenario(desk, "cases/case.txt")
        link(desk.top, "by", "shared")
        link(desk.top, "cases/case.txt", "../shared/case.txt" if held == "a linked file" else "../by/case.txt")
    else:
        repos.f22_repository(desk.top / "cases/more", {"case.txt": "a case\n"})
        scenario(desk, "cases/more/case.txt")
        git(desk.top, "-c", "advice.addEmbeddedRepo=false", "add", "cases/more")
    without = digests.digest(desk.doc["scenarios"][0], None, [])
    found = runs.digests(desk.folder)["one"]
    assert found != without
    sha = desk.commit()
    assert runs.digests(desk.folder, commit=sha)["one"] == found
    listed = setups.folder_files(desk.folder)
    assert listed is not None and desk.doc["scenarios"][0]["files"][0] in listed
    if held != "a repository inside":
        copy = tmp_path / "copy"
        assert arms.export(desk.folder, sha, copy)
        assert digests.of_folder(desk.doc, copy)["one"] == found


# --- a commit's copy ------------------------------------------------------------------------------

_LEAVES = "A link in that commit leads out of the repository, so the lab does not copy the commit."


def test_a_commit_not_copied_for_its_link_says_so(desks: Desks, tmp_path: Path) -> None:
    """Also in a clone that does not hold every file git's history names, where it said that before."""
    desk = desks()
    link(desk.top, "asset", "../shared")
    sha = desk.commit()
    git(desk.top, "config", "remote.origin.promisor", "true")
    assert arms.in_the_way(desk.folder, sha) == "link" and not arms.takes(desk.folder, sha)
    assert not arms.export(desk.folder, sha, tmp_path / "copy")
    assert arms.why_not(desk.folder, "otherwise", sha).startswith(_LEAVES)
    assert _LEAVES in arms.refusal("link")


def test_a_link_that_leaves_by_this_disks_names(desks: Desks, tmp_path: Path) -> None:
    """Where the disk takes `B` for the link `b`, the way through it is up and out."""
    desk = desks(files={"sub1/sub2/x.txt": ""})
    if not (desk.top / "DESK").exists():
        pytest.skip("this disk tells the two names apart")
    link(desk.top, "sub1/sub2/b", "../..")
    link(desk.top, "sub1/sub2/c", "B/../../outside.md")
    sha = desk.commit()
    assert not arms.takes(desk.folder, sha) and not arms.export(desk.folder, sha, tmp_path / "job/copy")


def test_a_copy_is_looked_at_once_made(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The job's folder may be on a disk that takes for one name what the repository's tells apart."""
    desk = desks()
    link(desk.top, "asset", "../shared")
    sha = desk.commit()
    monkeypatch.setattr(sources._Stored, "follow", lambda self, path: sources.End(path, sources.FILE, True))
    assert arms.takes(desk.folder, sha)
    assert not arms.export(desk.folder, sha, tmp_path / "copy") and not (tmp_path / "copy").exists()


# --- which repository, and which run --------------------------------------------------------------


@pytest.mark.parametrize(("here", "repos_", "expected"), [
    (None, {"help-desk": ".", "billing": "other"}, "help-desk"), ("help-desk", {"help-desk": "."}, "help-desk"), ("help-desk", {"billing": "other"}, "help-desk"),
    (None, {"billing": "other"}, None), (None, {}, None), ("help-desk", {"billing": "."}, ""), ("help-desk", {"help-desk": "other"}, ""),
    (None, {"billing": ".", "help-desk": "."}, "")])
def test_the_checkouts_name_is_told_one_way(desks: Desks, tmp_path: Path, here: str | None, repos_: dict[str, str], expected: str | None) -> None:
    """The version tells it as `poisson doctor` and the downstream question do: by the registration's
    `repos` too. Where that says two, it is not known."""
    from datetime import UTC, datetime

    from poisson_labs import mcp_install

    desk = desks()
    desk.doc["depends"]["pay"] = {"kind": "service", "repo": "billing", "paths": ["pay"], "version_from": "git", "deploys": "branch", "cited": ["billing:pay/app.py:1"], "tools": ["charge"]}
    desk.write()
    (tmp_path / "other").mkdir()
    file = desk.folder / ".poisson/lab/registration.json"
    record = json.loads(file.read_text(encoding="utf-8"))
    record.update(here=here, repos={name: str(desk.top if at == "." else tmp_path / at) for name, at in repos_.items()})
    file.write_text(json.dumps(record), encoding="utf-8")
    assert setups.checkout_repo(desk.folder) == expected
    assert isinstance(said(desk.folder), dict) if expected else said(desk.folder) == "repo_unknown"
    named = mcp_install.checkout_name(str(desk.folder / "poisson.toml"), str(desk.folder), datetime.now(UTC))
    assert (named[0] if named else None) == (expected or None)


def test_a_folder_its_repository_ignores_gets_no_bytecode(desks: Desks, tmp_path: Path) -> None:
    """Its commit says nothing of the code, so a run has no version. The folder is a checkout's all the
    same, and nothing is left in it."""
    desk = desks()
    outer = put(tmp_path, "outer/.gitignore", "work/\n").parent
    git(outer, "init", "-q")
    subprocess.run(["rm", "-rf", str(desk.top / ".git")], check=True)
    desk.top.rename(outer / "work")
    desk.top, desk.folder = outer / "work", outer / "work"
    run = Watched(desk, tmp_path)
    run.agent()
    assert run.ended() == (None, "not_a_checkout", None)
    assert not list(outer.rglob("*.pyc"))


def test_a_run_that_does_not_say_what_it_ran_is_not_known(desks: Desks) -> None:
    held = {"agent_version": {"measured_with": {"rules": "r", "scenarios": {"one": "a"}}}}
    said_ = {**held, "repeats": {"one": 1}}
    assert versions.measured_alike(said_, said_) == (True, None)
    for silent in (held, {**held, "repeats": None}, {**held, "repeats": {}}):
        assert versions.measured_alike(said_, silent) == versions.measured_alike(silent, said_) == (None, None)


def test_the_same_name_two_ways_is_one_letter() -> None:
    assert ONE != TWO and unicodedata.normalize("NFC", TWO) == ONE
    assert NOBODYS not in CODE
