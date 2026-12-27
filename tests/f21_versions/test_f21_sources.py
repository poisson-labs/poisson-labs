"""What a repository holds, however it came to hold it: a file or a folder where a submodule was, names
no two readers may take differently, links, a module that was moved, a git that fails, and what a run
is measured with. Each is read alike from the folder, from a commit and from the commit's copy."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f21_engine as engine
import f21_repos as repos
import f21_rules as rules
import pytest
from f21_engine import identity, said
from f21_repos import CASES, CODE, NOBODYS, PROMPT, git, put
from f21_watched import WHOLE, Watched, ran, unnamed

from poisson_labs import scenario_files
from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _digest as digests
from poisson_labs.runs import _git
from poisson_labs.runs import _identity as identities
from poisson_labs.runs import _sources as sources
from poisson_labs.server import _lab as labs
from poisson_labs.server import _measured as measured
from poisson_labs.server import _runs as runs
from poisson_labs.server import _versions as versions

Desks = Callable[..., Any]
#: One letter with an accent, and the letter with the accent after it.
ONE, TWO = "caf\u00e9", unicodedata.normalize("NFD", "caf\u00e9")


def agrees(desk: Any, code: Any = CODE, prompts: Any = (PROMPT,)) -> dict[str, Any]:
    """The folder's version, held to the rules and to the files the test names."""
    held = identity(desk.folder)
    assert held == rules.expected(desk.top, desk.doc, code, prompts)
    return held


def three(desk: Any, out: Path) -> list[Any]:
    """The folder, its commit and the commit's copy, each read as an agent: the document or the word."""
    sha, copy = desk.commit(), out / "copy"
    assert arms.export(desk.folder, sha, copy), "no copy could be made of the commit"
    checkout, known = identities.Checkout.of(desk.folder), measured.checkout_of(desk.folder)
    sources = (None, identities.Commit(sha), identities.Export(sha, copy))
    return [held.document or held.reason for held in (identities.read(checkout, source=source, **known) for source in sources)]


def link(top: Path, name: str, to: str) -> None:
    file = top / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.unlink(missing_ok=True)
    file.symlink_to(to)


def within(seconds: float, work: Callable[[], Any], *, let_go: Callable[[], None]) -> Any:
    """What `work` gives, or the test's failure when it is still at it; `let_go` then sets it free."""
    got: list[Any] = []
    thread = threading.Thread(target=lambda: got.append(work()), daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        let_go()
        thread.join(seconds)
        pytest.fail("the reading waited on something that is no regular file")
    return got[0]


# --- where a submodule was ------------------------------------------------------------------------


def _submodule(desk: Any, name: str) -> None:
    """The repository records a submodule at `name`, and nothing of it is on the disk."""
    git(desk.top, "update-index", "--add", "--cacheinfo", f"160000,{desk.head()},{name}")


@pytest.mark.parametrize("kind", ["a file", "a link"])
def test_what_is_at_a_submodules_path_is_read_as_it_is(desks: Desks, tmp_path: Path, kind: str) -> None:
    """git still calls the path a submodule. What the agent opens there is a file, and an edit to it is
    another version."""
    desk = desks()
    desk.names("config")
    _submodule(desk, "config")
    if kind == "a file":
        put(desk.top, "config", "calm\n")
    else:
        link(desk.top, "config", NOBODYS)
    before = agrees(desk, (*CODE, "config"))
    assert ran(desk, tmp_path / "one", "open('config').read()") == ((rules.digest(before), None, None) if kind == "a file" else unnamed(NOBODYS))
    if kind == "a file":
        put(desk.top, "config", "angry\n")
    else:
        link(desk.top, "config", "notes")
    assert rules.moved(before, agrees(desk, (*CODE, "config"))) == {"code"}


def test_an_ordinary_folder_at_a_submodules_path_is_listed(desks: Desks) -> None:
    """git says nothing of a folder with files that stands where a submodule was. Its files are listed
    by the rule for any other: not the ignored ones, and a repository in it by its own list."""
    desk = desks()
    desk.names("lib")
    _submodule(desk, "lib")
    for path in ("lib/config", "lib/more/part.py", "lib/ignored/no.txt"):
        put(desk.top, path, "calm\n")
    repos.f22_repository(desk.top / "lib/other", {"mine.py": "MINE = 1\n"})
    code = (*CODE, "lib/config", "lib/more/part.py", "lib/other/mine.py")
    before = agrees(desk, code)
    put(desk.top, "lib/config", "angry\n")
    after = agrees(desk, code)
    put(desk.top, "lib/other/mine.py", "MINE = 2\n")
    assert rules.moved(before, after) == rules.moved(after, agrees(desk, code)) == {"code"}


@pytest.mark.parametrize("there", ["nothing", "an empty folder"])
def test_a_submodule_that_was_not_fetched_costs_nothing(desks: Desks, there: str) -> None:
    desk = desks()
    desk.names("lib")
    _submodule(desk, "lib")
    if there == "an empty folder":
        (desk.top / "lib").mkdir()
    agrees(desk)


@pytest.mark.parametrize("recorded", ["a submodule", "a file"])
def test_a_folder_that_only_looks_like_a_repository_is_not_known(desks: Desks, recorded: str) -> None:
    """A folder `.git` with nothing in it is no repository, and git asked in it answers for the one
    around it."""
    if recorded == "a submodule":
        desk = desks()
        _submodule(desk, "lib")
    else:
        desk = desks(files={"lib": "a file\n"})
        (desk.top / "lib").unlink()
    put(desk.top, "lib/config", "calm\n")
    (desk.top / "lib/.git").mkdir()
    assert said(desk.folder) == "files_not_read"


def test_such_a_folder_below_one_with_a_colon_in_its_name(tmp_path: Path) -> None:
    """git reads a colon as the end of a folder's name in the list of folders it may not go above."""
    top = tmp_path / "a:b"
    repos.f22_repository(top, {"poisson.toml": "", "lib/config": "calm\n"})
    git(top, "rm", "-q", "-r", "--cached", "lib")
    git(top, "update-index", "--add", "--cacheinfo", f"160000,{repos.head(top)},lib")
    (top / "lib/.git").mkdir()
    with pytest.raises(sources.Unread):
        sources.files_in(top)


def test_a_repository_where_a_file_was_is_listed(desks: Desks) -> None:
    """git says nothing of a repository that stands where one of its files was."""
    desk = desks(files={"desk/part": "a file\n"})
    (desk.top / "desk/part").unlink()
    repos.f22_repository(desk.top / "desk/part", {"mine.py": "MINE = 1\n"})
    before = agrees(desk, (*CODE, "desk/part/mine.py"))
    put(desk.top, "desk/part/mine.py", "MINE = 2\n")
    assert rules.moved(before, agrees(desk, (*CODE, "desk/part/mine.py"))) == {"code"}


# --- names ----------------------------------------------------------------------------------------


def test_a_backslash_is_a_letter_of_a_name(desks: Desks, tmp_path: Path) -> None:
    """`cases\\a` is a file of the top folder and none of the folder `cases`: no scenario's pattern for
    that folder takes it out of the agent's code."""
    desk = desks()
    desk.doc["scenarios"][0]["files"] = ["cases/"]
    desk.agent["paths"] = []
    desk.write()
    put(desk.top, "cases\\a", "one\n")
    rest = (".gitignore", JUDGE_FILE, NOBODYS)
    before = agrees(desk, (*CODE, *rest, "cases\\a"))
    put(desk.top, "cases\\a", "two\n")
    assert rules.moved(before, agrees(desk, (*CODE, *rest, "cases\\a"))) == {"code"}
    assert scenario_files.inside("cases\\a") == "cases\\a"
    assert scenario_files.inside("apps\\x/a", "apps\\x") == "a" and scenario_files.inside("apps/x/a", "apps\\x") is None


JUDGE_FILE = repos.JUDGE


@pytest.mark.parametrize("folder", ["desk", "cases"])
def test_a_name_that_is_no_text_is_never_its_neighbours(desks: Desks, folder: str) -> None:
    """A name with a byte that is no letter is kept as it is, by the version and by a scenario's digest
    alike. Written as near to it as text can be, it would be the name of the file beside it. A disk
    that takes no such name is a Mac's: there the commit alone holds the file."""
    desk = desks()
    desk.doc["scenarios"][0]["files"] = ["cases/"]
    desk.write()
    raw, near = folder.encode() + b"/\xff.txt", f"{folder}/\ufffd.txt"
    file = os.path.join(os.fsencode(desk.top), raw)
    put(desk.top, near, "the neighbour\n")

    def lay(text: bytes) -> tuple[Any, list[str]]:
        """The commit that gives the file these bytes, as it is read, and the scenario's digest of the
        commit and, where the disk has the file, of the folder."""
        git(desk.top, "add", "-A")
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=desk.top, input=text, capture_output=True, check=True).stdout.strip()
        subprocess.run([b"git", b"update-index", b"-z", b"--index-info"], cwd=desk.top, input=b"100644 " + blob + b"\t" + raw + b"\0", check=True)
        git(desk.top, "commit", "-q", "-m", "a name")
        held = identities.read(identities.Checkout.of(desk.folder), source=identities.Commit(desk.head()), **measured.checkout_of(desk.folder))
        made = [digests.of_commit(desk.doc, desk.folder, desk.head())["one"]]
        try:
            with open(file, "wb") as out:
                out.write(text)
        except OSError:
            assert sys.platform == "darwin"
        else:
            made.append(digests.of_folder(desk.doc, desk.folder)["one"])
        return held, made

    (before, one), (after, two) = lay(b"one\n"), lay(b"two\n")
    odd = raw.decode("utf-8", "surrogateescape")
    assert before.document is not None and after.document is not None
    assert before.as_listed(odd) == [odd] and before.as_listed(near) == [near]
    assert rules.moved(before.document, after.document) == ({"code"} if folder == "desk" else set())
    assert len(set(one)) == len(set(two)) == 1 and (one == two) == (folder == "desk")


@pytest.mark.parametrize("composed", ["true", "false"])
def test_an_accent_written_two_ways_is_one_name(desks: Desks, tmp_path: Path, composed: str) -> None:
    """A disk, git and a person may each write an accent as one letter or as two. The version is the
    same, whichever git is set to, and the file is counted once."""
    desk = desks()
    git(desk.top, "config", "core.precomposeunicode", composed)
    put(desk.top, f"desk/{TWO}.py", "MINE = 1\n")
    git(desk.top, "-c", "core.precomposeunicode=false", "add", "-A")
    git(desk.top, "-c", "core.precomposeunicode=false", "commit", "-q", "-m", "an accent")
    expected = rules.expected(desk.top, desk.doc, CODE, (PROMPT,))
    pairs = [[path, rules.content(desk.top / path)] for path in CODE] + [[f"desk/{ONE}.py", rules.content(desk.top / f"desk/{TWO}.py")]]
    assert identity(desk.folder) == {**expected, "code": rules.digest(sorted(pairs))}
    assert ran(desk, tmp_path, f"open('desk/{TWO}.py').read()")[1] is None


def test_a_system_in_a_folder_with_an_accent(desks: Desks, tmp_path: Path) -> None:
    """The scenarios' own files are found below it, however the disk and git each write its name."""
    desk = desks(place=f"apps/{TWO}")
    git(desk.top, "-c", "core.precomposeunicode=false", "add", "-A")
    git(desk.top, "-c", "core.precomposeunicode=false", "commit", "-q", "--allow-empty", "-m", "an accent")
    made = []
    for text in ("one\n", "two\n"):
        put(desk.folder, CASES["one"], text)
        made.append(Watched(desk, tmp_path / text.strip()).version.reading.scenarios["one"])
        assert made[-1] == runs.digests(desk.folder)["one"]
    assert made[0] != made[1]


def test_a_prompt_named_with_the_accent_the_other_way(desks: Desks) -> None:
    """The setup writes the accent one way and the disk the other. It is the one file, and the agent's
    code does not hold it a second time."""
    desk = desks()
    desk.names("prompts")
    desk.agent["versions"]["prompt"]["files"] = [f"prompts/{ONE}.md"]
    desk.write()
    put(desk.top, f"prompts/{TWO}.md", "Greet the person.\n")
    held = identity(desk.folder)
    assert held["prompt_files"] == [{"path": f"prompts/{ONE}.md", "content": rules.content(desk.top / f"prompts/{TWO}.md")}]
    assert held["code"] == rules.code_of(desk.top, (*CODE, PROMPT))


def test_two_files_whose_names_differ_in_the_accent_alone(desks: Desks) -> None:
    """A commit may hold both, and then each is itself."""
    desk = desks()
    blobs = []
    for text in ("MINE = 1\n", "MINE = 2\n", "MINE = 3\n"):
        put(desk.top, "blob", text)
        blobs.append(git(desk.top, "hash-object", "-w", "blob").strip())
    (desk.top / "blob").unlink()
    held = []
    for one, two in ((blobs[0], blobs[1]), (blobs[0], blobs[2]), (blobs[2], blobs[1])):
        for name, blob in ((ONE, one), (TWO, two)):
            git(desk.top, "-c", "core.precomposeunicode=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},desk/{name}.py")
        git(desk.top, "commit", "-q", "-m", "both")
        read = identities.read(identities.Checkout.of(desk.folder), source=identities.Commit(desk.head()), **measured.checkout_of(desk.folder))
        assert read.document is not None, read.reason
        held.append(read.document)
    assert rules.moved(held[0], held[1]) == rules.moved(held[0], held[2]) == {"code"}


def test_one_file_listed_in_two_letter_cases_is_counted_once(desks: Desks) -> None:
    """A git told that letter case matters, on a disk where it does not, lists a renamed file twice."""
    desk = desks(files={"desk/Extra.py": "MINE = 1\n"})
    if not (desk.top / "desk/extra.py").exists():
        pytest.skip("this disk tells the two names apart")
    os.rename(desk.top / "desk/Extra.py", desk.top / "desk/extra.py")
    before = identity(desk.folder)
    git(desk.top, "config", "core.ignorecase", "false")
    assert identity(desk.folder) == before


# --- links ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("what", ["the entry", "the turn function", "a judge"])
def test_a_module_behind_a_link_is_found(desks: Desks, tmp_path: Path, what: str) -> None:
    """Python imports a module through a linked folder or a linked file, and so does the version."""
    desk = desks(files={"real/tools/bot.py": "def answer(message):\n    return 'ok'\n\n\ndef ok(sample):\n    return True\n"})
    link(desk.top, "src", "real")
    link(desk.top, "bot_here.py", "real/tools/bot.py")
    code = {*CODE, "src", "real/tools/bot.py"}
    if what == "the entry":
        desk.doc["entry"].update(target="tools.bot:answer", pythonpath=["src"])
    elif what == "the turn function":
        desk.doc["entry"]["kind"] = "turn"
        desk.doc["conversation"] = {"turn_target": "bot_here:answer"}
        code = {*CODE, "bot_here.py", "real/tools/bot.py"}
    else:
        desk.doc["rule"] = [{"outcome": "resolved", "when": "custom", "target": "bot_here:ok"}]
        code = {*CODE}
    desk.write()
    if what == "the entry":
        code.add("bot_here.py")                     # it leads to the entry's own file
    if what == "the turn function":
        code.discard("src")
        code.add("src")                             # and so does the folder's link
    agrees(desk, code)
    first, second, third = three(desk, tmp_path)
    assert first == second == third
    if what == "a judge":
        opened = ran(desk, tmp_path / "run", "open('bot_here.py').read()")
        assert opened[1] is None, opened
        before = Watched(desk, tmp_path / "before").version.reading.rules
        put(desk.top, "real/tools/bot.py", "def ok(sample):\n    return False\n")
        assert Watched(desk, tmp_path / "after").version.reading.rules != before


def test_linked_settings_are_read_alike_everywhere(desks: Desks, tmp_path: Path) -> None:
    """`break.toml` and `poisson.toml` may be links. A commit holds a link's text, and what it says is
    in the file the link leads to."""
    desk = desks(files={"settings/break.toml": '[output]\nfolder = "hunts"\n', "hunts/one.json": "{}\n"})
    desk.agent["paths"] = []
    desk.write()
    link(desk.top, "break.toml", "settings/break.toml")
    (desk.top / "poisson.toml").rename(desk.top / "settings/poisson.toml")
    link(desk.top, "poisson.toml", "settings/poisson.toml")
    first, second, third = three(desk, tmp_path)
    assert isinstance(first, dict) and first == second == third
    put(desk.top, "hunts/two.json", "{}\n")
    assert identity(desk.folder) == first, "what a hunt wrote is another agent"
    version = Watched(desk, tmp_path / "run").version
    desk.commit()
    assert Watched(desk, tmp_path / "again", commit=desk.head()).version.at_commit
    assert version.reading.accounted("settings/poisson.toml") and not version.reading.covers("settings/poisson.toml")


@pytest.mark.parametrize("to", ["desk/words.py", "./desk/../desk/words.py", "desk", ".", "second", "/", PROMPT],
                         ids=["a file", "a longer way", "a folder", "a folder above", "a chain", "by its whole path", "a prompt"])
def test_a_link_that_leads_to_the_agents_files_is_the_agents(desks: Desks, tmp_path: Path, to: str) -> None:
    """A link an agent follows by itself is opened by nobody, so nothing tells which file it chose.
    Pointed elsewhere, it is another version, though no part names it."""
    desk = desks()
    if to == "second":
        link(desk.top, "second", "desk/app.py")
    link(desk.top, "current", str(desk.top.resolve() / "desk/words.py") if to == "/" else to)
    code = (*CODE, "current", "second") if to == "second" else (*CODE, "current")
    before = agrees(desk, code)
    assert ran(desk, tmp_path, "open(os.path.realpath('desk/words.py')).read()") == (rules.digest(before), None, None)
    link(desk.top, "current", "desk/app.py")
    assert rules.moved(before, agrees(desk, code)) == {"code"}
    link(desk.top, "current", NOBODYS)
    assert rules.moved(before, agrees(desk, code[:-2] + ("second",) if to == "second" else CODE)) == {"code"}


def test_a_link_that_has_nothing_to_do_with_the_agent(desks: Desks, tmp_path: Path) -> None:
    """Links to files nobody named, out of the repository, to nothing, and in a circle change no
    version and cost none, and neither do the ones of a scenario or of our own tools."""
    desk = desks(files={"AGENTS.md": "Made up.\n", "cases/shared.txt": "a case\n"})
    desk.doc["scenarios"][0]["files"] = ["cases/link.txt"]
    desk.write()
    before = agrees(desk)
    for name, to in {"CLAUDE.md": "AGENTS.md", "bin/python": "/usr/bin/env", "notes/gone": "nowhere", "notes/round": "round", "notes/up": "../../..",
                     "cases/link.txt": "../desk/words.py", "prove-runs/latest": "../desk", "docs/notes": "../notes"}.items():
        link(desk.top, name, to)
    assert agrees(desk) == before
    assert ran(desk, tmp_path) == (rules.digest(before), None, None)


def test_an_entry_behind_a_link_git_ignores(desks: Desks) -> None:
    """Nothing would tell of such a link being led elsewhere: the entry is in no file that is known."""
    desk = desks(files={"real/bot.py": "def answer(message):\n    return 'ok'\n"})
    link(desk.top, "ignored/now", "../real")
    desk.doc["entry"].update(target="bot:answer", pythonpath=["ignored/now"])
    desk.write()
    assert said(desk.folder) == "repo_unknown"


def test_an_entry_by_a_way_that_goes_up_again(desks: Desks) -> None:
    """The folder above a linked folder is the one above where the link leads, as the system has it."""
    desk = desks(files={"real/lib/one.txt": "", "real/bot.py": "def answer(message):\n    return 'ok'\n", "bot.py": "raise SystemExit\n"})
    link(desk.top, "src", "real/lib")
    desk.doc["entry"].update(target="bot:answer", pythonpath=["src/.."])
    desk.write()
    agrees(desk, (*CODE, "src", "real/bot.py"))


def test_a_prompt_behind_a_linked_folder(desks: Desks, tmp_path: Path) -> None:
    """The version holds what is in the file, so an agent may open it, by the link or by its own name."""
    desk = desks(files={"texts/new.md": "Greet the person.\n"})
    link(desk.top, "current", "texts")
    desk.agent["versions"]["prompt"]["files"] = ["current/new.md"]
    desk.write()
    held = identity(desk.folder)
    assert held["prompt_files"] == [{"path": "current/new.md", "content": rules.content(desk.top / "texts/new.md")}]
    assert held["code"] == rules.code_of(desk.top, (*CODE, "current"))
    assert ran(desk, tmp_path / "run", "open('current/new.md').read()") == (rules.digest(held), None, None)
    assert three(desk, tmp_path) == [held] * 3
    put(desk.top, "texts/new.md", "Say nothing.\n")
    assert rules.moved(held, identity(desk.folder)) == {"prompt_files"}


def test_a_link_to_a_folder_of_the_agents_links(desks: Desks) -> None:
    """What such a link leads to holds a link of the agent's, and so is the agent's as well."""
    desk = desks()
    link(desk.top, "chosen/words.py", "../desk/words.py")
    link(desk.top, "now", "chosen")
    before = agrees(desk, (*CODE, "chosen/words.py", "now"))
    link(desk.top, "now", "notes")
    assert rules.moved(before, agrees(desk, (*CODE, "chosen/words.py"))) == {"code"}


def test_what_our_tools_write_behind_a_link_is_no_code(desks: Desks) -> None:
    desk = desks()
    desk.agent["paths"] = []
    desk.write()
    (desk.top / ".poisson").rename(desk.top / "state")
    link(desk.top, ".poisson", "state")
    put(desk.top, "state/lab/kept.json", "{}\n")
    assert "state/lab/kept.json" in git(desk.top, "ls-files", "--others", "--exclude-standard")
    before = identity(desk.folder)
    put(desk.top, "state/lab/kept.json", '{"more": 1}\n')
    assert identity(desk.folder) == before


def test_a_file_of_a_scenario_that_was_not_simulated(desks: Desks, tmp_path: Path) -> None:
    """Nothing says what it held, so an agent that opens it could be two agents. Named by a part it is
    the agent's own."""
    desk, code = desks(), f"open({CASES['two']!r}).read()"
    assert ran(desk, tmp_path / "one", code) == unnamed(CASES["two"])
    assert Watched(desk, tmp_path / "both", scenarios=("one", "two")).version.reading.accounted(CASES["two"])
    desk.agent["paths"].append(CASES["two"])
    desk.write()
    before = ran(desk, tmp_path / "named", code)
    assert before[1] is None
    put(desk.top, CASES["two"], '{"order": 99}\n')
    assert ran(desk, tmp_path / "edited", code)[0] not in (None, before[0])


def test_a_scenarios_file_behind_a_link_costs_no_version(desks: Desks, tmp_path: Path) -> None:
    """A scenario's digest is of what its link leads to, so an agent may read it."""
    desk = desks(files={"shared/case.txt": "a case\n"})
    desk.doc["scenarios"][0]["files"] = ["cases/link.txt"]
    desk.write()
    link(desk.top, "cases/link.txt", "../shared/case.txt")
    before = Watched(desk, tmp_path / "first").version.reading.scenarios["one"]
    assert ran(desk, tmp_path / "second", "open('cases/link.txt').read()")[1] is None
    put(desk.top, "shared/case.txt", "another case\n")
    assert before != Watched(desk, tmp_path / "third").version.reading.scenarios["one"]


# --- a module that was moved ----------------------------------------------------------------------


@pytest.mark.parametrize("how", ["git mv", "moved", "deleted"])
def test_the_entry_is_looked_for_among_the_files_that_are_there(desks: Desks, tmp_path: Path, how: str) -> None:
    """A file git still lists and the disk no longer has is not the one Python imports. The watch
    knows its name all the same."""
    desk = desks(files={"src/bot.py": "def answer(message):\n    return 'ok'\n", **({"bot.py": "def answer(message):\n    return 'no'\n"} if how == "deleted" else {})})
    desk.doc["entry"].update(target="bot:answer", pythonpath=["src"])
    desk.write()
    agrees(desk, (*CODE, "src/bot.py"))
    if how == "git mv":
        git(desk.top, "mv", "src/bot.py", "bot.py")
    elif how == "moved":
        (desk.top / "src/bot.py").rename(desk.top / "bot.py")
    else:
        (desk.top / "src/bot.py").unlink()
    agrees(desk, (*CODE, "bot.py"))
    reading = Watched(desk, tmp_path).version.reading
    assert reading.covers("bot.py")
    assert reading.as_listed("src/bot.py") == ([] if how == "git mv" else ["src/bot.py"])


# --- what is no regular file ----------------------------------------------------------------------


@pytest.mark.parametrize("path", ["break.toml", "desk/words.py", CASES["one"], "poisson.toml"])
def test_only_a_regular_file_is_opened(desks: Desks, tmp_path: Path, path: str) -> None:
    """A named pipe where a file was would keep whoever opens it waiting, for good. The run goes on
    with no version, or for a scenario's own file with no digest of that scenario."""
    desk = desks(files={"break.toml": ""})
    file = desk.top / path
    file.unlink()
    os.mkfifo(file)

    def let_go() -> None:
        for _ in range(20):
            try:
                os.close(os.open(file, os.O_WRONLY | os.O_NONBLOCK))
            except OSError:
                return

    version = within(20, lambda: Watched(desk, tmp_path).version, let_go=let_go)
    if path == CASES["one"]:
        assert version.reading.document is not None and version.reading.scenarios == {"one": None}
    else:
        assert version.reading.reason == ("setup_unreadable" if path == "poisson.toml" else "files_not_read")


# --- a git that fails -----------------------------------------------------------------------------


@pytest.mark.parametrize("question", ["--show-toplevel", "--show-prefix", "poisson.toml", "."])
@pytest.mark.parametrize("place", ["", "apps/desk"], ids=["at the top", "in a folder"])
def test_a_git_that_fails_is_no_answer(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, question: str, place: str) -> None:
    """A git that did not say where the folder is has not said that it is the top, or that it is no
    checkout: the run has no version, for the reason that holds."""
    desk = desks(place=place)
    real = _git._asked
    asked = []

    def fails(folder: Path, args: tuple[str, ...], *more: Any, **how: Any) -> bytes | None:
        if question in args:
            asked.append(args)
            return None
        if question == "." and "poisson.toml" in args:
            return b""                               # the setup file is not listed, so the folder is asked for
        return real(folder, args, *more, **how)

    monkeypatch.setattr(_git, "_asked", fails)
    answer = said(desk.folder)
    assert (answer == "files_not_read") if asked else isinstance(answer, dict)
    assert Watched(desk, tmp_path).version.reading.reason == ("files_not_read" if asked else None)


def test_a_commits_copy_is_run_from_the_systems_folder(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Also where git does not say which folder of the repository that is."""
    desk = desks(place="apps/desk")
    monkeypatch.setattr(_git, "place", lambda folder: None)
    assert arms.code_in(desk.folder, tmp_path / "copy") == tmp_path / "copy/apps/desk"


def test_a_folder_in_no_checkout_is_said_to_be_none(desks: Desks, tmp_path: Path) -> None:
    desk = desks()
    shutil.rmtree(desk.top / ".git")
    assert said(desk.folder) == "not_a_checkout"


# --- a copy of a commit ---------------------------------------------------------------------------


@pytest.mark.parametrize("to", ["./app.py", "../desk//app.py", "../desk/", "nowhere/../app.py", "x" * 150], ids=["dot", "two slashes", "a folder", "through nothing", "long"])
def test_a_copy_holds_each_links_text_as_the_commit_has_it(desks: Desks, tmp_path: Path, to: str) -> None:
    desk = desks()
    link(desk.top, "desk/current.py", to)
    first, second, third = three(desk, tmp_path)
    assert os.readlink(tmp_path / "copy/desk/current.py") == to
    assert first == second == third


def _offered(desk: Any, out: Path) -> tuple[Any, bool]:
    """Whether the lab offers to run a commit again once the folder has moved on, and whether a copy
    of it can be made."""
    sha = desk.commit()
    version = Watched(desk, out, commit=sha).version
    assert version.at_commit
    item = {"identity": version.reading.document, "runs": [{"entry": {"commit": {"sha": sha}, "agent_version": {"at_commit": True}}}]}
    put(desk.top, "desk/words.py", 'HELLO = "edited"\n')
    held = versions.runnable(versions.Seen(None, "desk", desk.folder), item)
    return (held["from"], held["reason"]), arms.export(desk.folder, sha, out / "copy")


@pytest.mark.parametrize(("name", "to"), [("asset", "../shared"), ("asset", "/usr/share"), ("notes/up", "../../out"), ("notes/fine", "../desk/words.py"),
                                          ("notes/round", "round"), ("notes/gone", "nowhere")])
def test_a_commit_is_offered_only_where_a_copy_can_be_made(desks: Desks, tmp_path: Path, name: str, to: str) -> None:
    """A copy of a commit whose link leads out of it would not be the commit, so none is made, and none
    is offered."""
    desk = desks()
    link(desk.top, name, to)
    offered, made = _offered(desk, tmp_path)
    assert made == (name in ("notes/fine", "notes/round", "notes/gone"))
    assert offered == (("commit", None) if made else (None, "commit_not_exported"))


def test_a_commit_whose_files_are_not_all_here_is_not_offered(desks: Desks, tmp_path: Path) -> None:
    """A partial clone may hold the agent's files of a commit and not the others."""
    desk = desks()
    sha = desk.commit()
    blob = git(desk.top, "rev-parse", f"{sha}:{NOBODYS}").strip()
    (desk.top / ".git/objects" / blob[:2] / blob[2:]).unlink()
    git(desk.top, "config", "remote.origin.promisor", "true")
    version = Watched(desk, tmp_path, commit=sha).version
    assert version.at_commit
    item = {"identity": version.reading.document, "runs": [{"entry": {"commit": {"sha": sha}, "agent_version": {"at_commit": True}}}]}
    put(desk.top, "desk/words.py", 'HELLO = "edited"\n')
    assert versions.runnable(versions.Seen(None, "desk", desk.folder), item)["reason"] == "commit_not_exported"
    assert not arms.export(desk.folder, sha, tmp_path / "copy")


def test_attributes_git_could_not_say_stand_in_the_way(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A git that did not say where the repository keeps its own attributes has not said that there are
    none."""
    desk = desks()
    real = _git._asked
    monkeypatch.setattr(_git, "_asked", lambda folder, args, *more, **how: None if "--git-path" in args else real(folder, args, *more, **how))
    assert not arms.export(desk.folder, desk.head(), tmp_path / "copy")


# --- what a run is measured with ------------------------------------------------------------------


def test_a_nested_repositorys_files_are_a_scenarios_too(desks: Desks, tmp_path: Path) -> None:
    """The files a scenario names are looked for among the ones the version looks among, and a plan's
    digest is the run's."""
    desk = desks()
    desk.doc["scenarios"][0]["files"] = ["cases/"]
    desk.write()
    repos.f22_repository(desk.top / "cases/shared", {"a.txt": "one\n"})
    made = []
    for text in ("one\n", "two\n"):
        put(desk.top, "cases/shared/a.txt", text)
        reading = Watched(desk, tmp_path / text.strip()).version.reading
        assert ran(desk, tmp_path / f"run-{text.strip()}", "open('cases/shared/a.txt').read()")[1] is None
        assert reading.scenarios["one"] == runs.digests(desk.folder)["one"]
        made.append(reading.scenarios["one"])
    assert made[0] != made[1]


def test_a_scenarios_digest_is_the_one_it_was(desks: Desks) -> None:
    """The digest of an ordinary scenario, worked out here by hand: kept conversations are found by it."""
    desk = desks(place="apps/desk", files={"cases/sub/b.txt": "b\n", "cases/a.txt": "a\n"})
    desk.doc["scenarios"][0]["files"] = ["cases/**", CASES["one"]]
    desk.write()
    listed = sorted(["cases/a.txt", "cases/sub/b.txt", CASES["one"], CASES["two"]])
    expected = rules.digest({"scenario": desk.doc["scenarios"][0], "conversation": None,
                             "files": [{"path": path, "sha256": rules.sha((desk.folder / path).read_bytes())} for path in listed]})
    assert digests.of_folder(desk.doc, desk.folder)["one"] == expected
    assert digests.of_commit(desk.doc, desk.folder, desk.commit())["one"] == expected


def test_only_the_scenarios_a_run_simulates_are_worked_out(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk = desks()
    desk.doc["scenarios"] += [{"id": f"more-{n}", "input": "say ok", "files": [f"cases/more-{n}.txt"]} for n in range(5)]
    desk.write()
    real, made = digests.digest, []
    monkeypatch.setattr(digests, "digest", lambda table, *rest: made.append(table["id"]) or real(table, *rest))
    version = Watched(desk, tmp_path).version
    (version.watch / "files").write_text('{"entry": "desk/app.py"}\n', encoding="ascii")
    held = version.at_end([WHOLE])["agent_version"]["measured_with"]["scenarios"]
    assert set(held) == {"one"} == set(made), made


def test_the_patterns_are_matched_as_one_by_one() -> None:
    """The files many patterns name are found without asking each pattern of each file, and are the
    same files."""
    draw = random.Random("patterns")
    names = sorted({"/".join(draw.choice(["a", "ab", "a[b", "b.txt", "c*", "\u00e9", "cases"]) for _ in range(draw.randint(1, 4))) for _ in range(300)})
    parts = ["a", "ab", "**", "*", "?", "[ab]*", "[!a]", "b.txt", "cases", "a[b", "\u00e9", "c*", "[", "!a"]
    for _ in range(400):
        patterns = ["/".join(draw.choice(parts) for _ in range(draw.randint(1, 3))) + draw.choice(["", "", "/"]) for _ in range(draw.randint(0, 3))]
        assert scenario_files.found(patterns, names) == [name for name in names if scenario_files.is_scenario_file(patterns, name)], patterns


def test_no_run_is_read_again_while_the_server_is_held(worlds: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every call that changes something waits for the server's lock. The files of a run that ended
    are read a second time before it is taken, in each of the jobs that write one."""
    made: list[Any] = []
    held: list[bool] = []
    begin, real = labs.Lab.__init__, identities.Reading.changed

    def begins(self: Any, *args: Any, **how: Any) -> None:
        made.append(self)
        begin(self, *args, **how)

    def changed(self: Any, *args: Any) -> Any:
        held.append(any(lab.lock._is_owned() for lab in made))
        return real(self, *args)

    monkeypatch.setattr(labs.Lab, "__init__", begins)
    world = worlds(steps={"one": "say no"})
    monkeypatch.setattr(identities.Reading, "changed", changed)
    first = world.full_run(["one"])
    old = world.desk.head()
    world.job_of("fix", failing_from=first["name"], base=old, max_mde="0.10")
    world.job_of("experiment", arms={"a": {"kind": "ref", "ref": old}, "b": {"kind": "working_tree"}}, scenarios=["one"], max_mde="0.10")
    assert held == [False] * 5
