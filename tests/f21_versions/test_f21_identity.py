"""What an agent version is made of: the identity document of a folder, held against the rules
written out by hand in `f21_rules.py` (AV.1 to AV.6, AV.9, AV.74, AV.75, AV.83 to AV.85, AV.89 to
AV.91, AV.115, AV.120, AV.121).

No server runs here. The engine is asked as the server asks it.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f21_engine as engine
import f21_repos as repos
import f21_rules as rules
import pytest
from f21_engine import identity
from f21_repos import CODE, PROMPT, Desk, put

from poisson_labs import scenario_files
from poisson_labs.harness import setup as loader
from poisson_labs.runs import _git
from poisson_labs.server import _versions as versions

Desks = Callable[..., Desk]


def agrees(desk: Desk, code: Any = CODE, prompts: Any = (PROMPT,)) -> dict[str, Any]:
    """The folder's document is the one the rules give for exactly these files."""
    held = identity(desk.folder)
    assert held == rules.expected(desk.top, desk.doc, code, prompts)
    return held


# ---------------------------------------------------------------- a file's content


KINDS: dict[str, Callable[[Path], None]] = {
    "plain": lambda at: at.write_bytes(b"one\ntwo\n"),
    "empty": lambda at: at.write_bytes(b""),
    "lines ended by two characters": lambda at: at.write_bytes(b"one\r\ntwo\r\n"),
    "a carriage return alone": lambda at: at.write_bytes(b"one\rtwo\r"),
    "a zero byte beside such lines": lambda at: at.write_bytes(b"one\r\n\x00two\r\n"),
    "not text": lambda at: at.write_bytes(bytes(range(256))),
    "runnable": lambda at: (at.write_bytes(b"#!/bin/sh\r\n"), at.chmod(0o755)),  # type: ignore[func-returns-value]
    "a link to a file": lambda at: at.symlink_to("words.py"),
    "a link to a folder": lambda at: at.symlink_to("../notes"),
    "a link to nothing": lambda at: at.symlink_to("no such file"),
}


@pytest.mark.parametrize("kind", KINDS)
def test_av_1_a_files_content(desks: Desks, kind: str) -> None:
    """AV.1: a file's content is the digest of its kind and its bytes, with one way to end a line."""
    desk = desks()
    before = agrees(desk)
    KINDS[kind](desk.top / "desk" / "held")
    for state in ("untracked", "tracked"):
        after = agrees(desk, (*CODE, "desk/held"))
        assert rules.moved(before, after) == {"code"}, state
        desk.commit()


def test_av_1_line_endings_make_no_second_version(desks: Desks) -> None:
    """AV.1: a file saved with the other way to end a line is the same file. One that holds a zero
    byte is not text, and is another."""
    desk = desks(files={"desk/table.bin": "a\x00\n"})
    before = identity(desk.folder)
    (desk.top / "desk/words.py").write_bytes(repos.FILES["desk/words.py"].replace("\n", "\r\n").encode())
    assert identity(desk.folder) == before
    (desk.top / "desk/table.bin").write_bytes(b"a\x00\r\n")
    assert rules.moved(before, identity(desk.folder)) == {"code"}


def test_av_1_a_kind_is_part_of_the_content(desks: Desks) -> None:
    """AV.1: a link and a file that holds the link's text differ, and so do a plain file and a
    runnable one with the same bytes."""
    desk = desks()
    held, made = desk.top / "desk" / "held", []
    held.symlink_to("words.py")
    made.append(identity(desk.folder)["code"])
    held.unlink()
    held.write_text("words.py")
    made.append(identity(desk.folder)["code"])
    held.chmod(0o755)
    made.append(identity(desk.folder)["code"])
    assert len(set(made)) == 3


def test_av_1_a_filter_of_the_checkouts_decides_nothing(desks: Desks, tmp_path: Path) -> None:
    """AV.1 and AV.89: two files a filter would make one are two contents, and the filter's program
    is not started to find out. Nor is one that watches the folder for git."""
    desk = desks(files={".gitattributes": "*.py filter=lower\n"})
    ran = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\necho ran >> '{ran}'\ntr A-Z a-z\n")
    program.chmod(0o755)
    repos.git(desk.top, "config", "filter.lower.clean", str(program))
    repos.git(desk.top, "config", "filter.lower.smudge", str(program))
    repos.git(desk.top, "config", "core.fsmonitor", str(program))
    put(desk.top, "desk/words.py", 'HELLO = "hello"\n')
    one = agrees(desk)
    put(desk.top, "desk/words.py", 'HELLO = "HELLO"\n')
    two = agrees(desk)
    assert one["code"] != two["code"]
    assert not ran.exists(), "a program the checkout names was started"


# ---------------------------------------------------------------- which files are the code


OWN = {".poisson/notes.json": "{}\n", "prove-runs/run/rows.jsonl": "{}\n",
       "desk/__pycache__/words.cpython-311.pyc": "saved\n", "break-runs/hunt.json": "{}\n", "hunts/hunt.json": "{}\n"}


@pytest.mark.parametrize("named", [None, "hunts", "."], ids=["no break.toml", "break.toml names a folder", "break.toml names none"])
def test_av_2_what_our_own_tools_write_is_left_out(desks: Desks, named: str | None) -> None:
    """AV.2: with every file of the repository the agent's, the code is each file git lists but
    the setup file, the prompt files, a scenario's own files and what our own tools write."""
    desk = desks(files=OWN)
    desk.agent["paths"] = []
    desk.write()
    code = [*CODE, repos.JUDGE, repos.NOBODYS, ".gitignore"]
    if named is not None:
        put(desk.top, "break.toml", '[output]\nfolder = "hunts"\n' if named == "hunts" else 'schema = "made-up"\n')
        code.append("break.toml")
    # Break's output folder is the one its file names, `break-runs` when it names none. With no
    # such file here, no hunt writes here, and both folders are the person's.
    code += {None: ["break-runs/hunt.json", "hunts/hunt.json"], "hunts": ["break-runs/hunt.json"], ".": ["hunts/hunt.json"]}[named]
    for path in OWN:
        repos.git(desk.top, "add", "-f", path)
    put(desk.top, "ignored/secret.txt", "git does not list this\n")
    put(desk.top, "desk/new.py", "NEW = 1\n")
    agrees(desk, [*code, "desk/new.py"])


def test_av_2_the_environments_store_is_left_out(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """AV.2: the system's Prove store is the one the environment names, when it names one."""
    desk = desks(files={"desk/kept/run/rows.jsonl": "{}\n", "desk/other/rows.jsonl": "{}\n"})
    monkeypatch.setenv("POISSON_PROVE_STORE", str(desk.top / "desk" / "kept"))
    agrees(desk, (*CODE, "desk/other/rows.jsonl"))


def test_av_2_whose_files(desks: Desks) -> None:
    """AV.2: a part's file is one of its paths or lies in a folder it names, whichever part of
    this repository it is. A part of another repository has none here, and a path is no
    beginning of a name."""
    desk = desks(files={"desktop.py": "", "tools/search.py": "", "billing/pay.py": "", "one.py": ""})
    code = CODE
    agrees(desk, code)
    desk.doc["depends"]["search"] = {"kind": "service", "repo": repos.REPO, "paths": ["tools/", "one.py"], "version_from": "git"}
    desk.doc["depends"]["billing"] = {"kind": "service", "repo": "billing", "paths": ["billing"], "version_from": "git"}
    desk.write()
    code = (*CODE, "tools/search.py", "one.py")
    before = agrees(desk, code)
    for path in ("desktop.py", "billing/pay.py", repos.NOBODYS):
        put(desk.top, path, "# another line\n")
        assert identity(desk.folder) == before, f"an edit to {path}, which no part names, moved the version"
    put(desk.top, "tools/search.py", "# another line\n")
    assert rules.moved(before, agrees(desk, code)) == {"code"}


def test_av_2_naming_files_moves_the_version(desks: Desks) -> None:
    """AV.2: a change of the paths moves `setup`, and `code` when it changes the set of files."""
    desk = desks()
    before = agrees(desk)
    desk.agent["paths"] = ["desk/"]
    desk.write()
    assert rules.moved(before, agrees(desk)) == {"setup"}
    desk.names("notes")
    assert rules.moved(before, agrees(desk, (*CODE, repos.NOBODYS))) == {"setup", "code"}


def test_av_2_a_repository_inside_is_read_as_the_rest(desks: Desks, tmp_path: Path) -> None:
    """AV.1, AV.2 and AV.121: a submodule's files, and those of a repository git was not told
    about, are read by the same rule, under their own paths."""
    library = tmp_path / "library"
    repos.f22_repository(library, {"mark.py": "MARK = 1\n", "tail.py": "TAIL = 1\n"})
    desk = desks()
    repos.git(desk.top, "submodule", "add", "-q", str(library), "desk/vendored")
    desk.commit()
    shutil.copytree(library, desk.top / "desk" / "copied")
    inner = [f"desk/{folder}/{name}" for folder in ("vendored", "copied") for name in ("mark.py", "tail.py")]
    before = agrees(desk, (*CODE, *inner))
    for path in inner:
        put(desk.top, path, "MARK = 2\n")
        after = agrees(desk, (*CODE, *inner))
        assert rules.moved(before, after) == {"code"}, path
        before = after


# ---------------------------------------------------------------- prompt files


def test_av_3_prompt_files(desks: Desks) -> None:
    """AV.3: the files the parts declare by name, sorted, each in this input alone, one the
    folder lacks with no content. An edit to one leaves the code as it was."""
    second, gone = "desk/closing.md", "prompts/gone.md"
    desk = desks(files={second: "Goodbye. Made up.\n"})
    desk.agent["versions"]["prompt"]["files"] = [gone, PROMPT, second]
    desk.agent["paths"] = ["desk", "prompts"]
    desk.write()
    before = agrees(desk, CODE, (PROMPT, second, gone))
    assert [row["path"] for row in before["prompt_files"]] == sorted([PROMPT, second, gone])
    assert {row["path"]: row["content"] for row in before["prompt_files"]}[gone] is None
    for path in (PROMPT, second, gone):
        put(desk.top, path, "Another greeting. Made up.\n")
        after = agrees(desk, CODE, (PROMPT, second, gone))
        assert rules.moved(before, after) == {"prompt_files"}, path
        before = after


# ---------------------------------------------------------------- the setup's tables


#: Every key the setup loader takes, by its table, and where it belongs: `setup` is the agent's,
#: `rules` and `scenario` are what a run was measured with, `none` is neither, and `input` is an
#: input of its own. A key added to the loader needs a place here in the same change.
COLUMNS: dict[str, dict[str, str]] = {
    "": {"schema": "none"},
    "system": {"id": "input", "name": "none", "version": "none", "parent": "none"},
    "cap": {"usd": "none"},
    "entry": dict.fromkeys(("kind", "target", "async", "input_kind", "result_kind", "pythonpath"), "setup"),
    "conversation": {"turn_target": "setup", "horizon": "rules", "simuser_model": "rules", "customer_version": "rules"},
    "model": {"client": "setup", "model_env": "setup", "requested": "input", "price": "none"},
    "capture": dict.fromkeys(("instrument", "packages", "content", "max_observation_bytes"), "none"),
    "hosts": dict.fromkeys(("name", "url", "location", "field", "format", "env"), "setup"),
    "scenarios": dict.fromkeys(("id", "input", "expected", "context", "forbidden_tools", "persona", "goal", "facts", "steps", "probe", "files"),
                               "scenario"),
    "outcomes": dict.fromkeys(("success", "failure", "default"), "rules"),
    "rule": dict.fromkeys(("outcome", "when", "scenarios", "value", "path", "target", "adapter", "metric", "model", "cut", "below", "params",
                           "which"), "rules"),
    "pin": dict.fromkeys(("date", "date_symbols", "date_format"), "rules"),
    "axes": {"scenario": "none", "another": "rules"},
    "sweep": {"t_unit": "rules", "horizon": "rules", "target_id": "none", "replicates": "none"},
    #: Tables the loader takes whole and does not read.
    "env": {"*": "setup"}, "agent": {"env": "setup"}, "cloud": {"*": "none"}, "depends": {"*": "setup", "cited": "none", "cites": "none"},
    "audit": {"*": "none"}, "check": {"fail_on": "none"},
}


def test_av_4_every_key_has_one_place(desks: Desks, monkeypatch: pytest.MonkeyPatch) -> None:
    """AV.4: each key the setup loader takes has one place in the table above, and the table holds
    no key the loader does not take. The keys are the loader's own, taken as it checks a file."""
    taken: dict[str, set[str]] = {}
    real = loader._Table.only

    def only(self: Any, required: Any, optional: Any = ()) -> None:
        name = self.name.partition(".")[0]
        if name != "axes":
            taken.setdefault(name, set()).update(required, optional)
        real(self, required, optional)

    monkeypatch.setattr(loader._Table, "only", only)
    desk = desks()
    call, talk = copy.deepcopy(desk.doc), copy.deepcopy(desk.doc)
    call["pin"] = {"date": "2026-11-25"}
    talk["entry"] = {"kind": "conversation"}
    talk["conversation"] = {"turn_target": "desk.app:answer", "horizon": 2, "simuser_model": repos.MODEL}
    for row in talk["scenarios"]:
        row.update(persona="a person", goal="an answer")
    for doc in (call, talk):
        loader.load_document(doc, desk.folder / "poisson.toml", repo=desk.folder)
    for required, optional in loader.RULE_KEYS.values():
        taken["rule"].update(required, optional)
    taken["system"] = set(loader.SYSTEM_KEYS)
    assert taken, "the loader was never asked"
    for table, keys in taken.items():
        assert keys == set(COLUMNS[table]), f"[{table}]: {sorted(keys ^ set(COLUMNS[table]))} has no one place"
    assert set(COLUMNS) - {""} | {"schema", "scenarios"} == set(loader.TOP_KEYS), sorted(set(COLUMNS) ^ set(loader.TOP_KEYS))
    identity(desk.folder)                             # and the folder those tables are of has a version


def _talks(doc: dict[str, Any]) -> None:
    doc["conversation"] = {"turn_target": "desk.app:answer", "horizon": 2, "simuser_model": repos.MODEL}


Edit = Callable[[dict[str, Any]], Any]
#: Edits of the measuring side, of labels and of the lab's own settings: none is another agent.
SAME: dict[str, Edit] = {
    "a scenario's input": lambda d: d["scenarios"][0].update(input="say no"),
    "a scenario's files": lambda d: d["scenarios"][0].update(files=["cases/*.jsonl"]),
    "a new scenario": lambda d: (d["scenarios"].append({"id": "three", "input": "say ok"}), d["axes"]["scenario"]["values"].append("three")),
    "[outcomes]": lambda d: d["outcomes"].update(default="resolved"),
    "a [[rule]]": lambda d: d["rule"][0].update(value="yes"),
    "[axes.scenario]": lambda d: d["axes"]["scenario"].update(values=["one"]),
    "another axis": lambda d: d["axes"].update(tone={"type": "categorical", "values": ["calm"], "apply": {"env": "TONE"}}),
    "[sweep] target_id": lambda d: d["sweep"].update(target_id="another"),
    "[sweep] horizon": lambda d: d["sweep"].update(horizon=5),
    "[sweep] replicates": lambda d: d["sweep"].update(replicates=7),
    "[sweep] t_unit": lambda d: d["sweep"].update(t_unit="turns"),
    "[cap]": lambda d: d["cap"].update(usd=1.0),
    "[check] fail_on": lambda d: d.update(check={"fail_on": ["any"]}),
    "[cloud]": lambda d: d.update(cloud={"send": True, "tool_names": "clear"}),
    "[capture]": lambda d: d["capture"].update(content=False),
    "[pin] date": lambda d: d.update(pin={"date": "2026-11-25"}),
    "[pin] date_symbols": lambda d: d.update(pin={"date": "2026-11-25", "date_symbols": ["desk.app:today"]}),
    "[model.price]": lambda d: d["model"].update(price={"input": 1.0, "output": 2.0}),
    "[conversation] horizon": lambda d: d["conversation"].update(horizon=3),
    "[conversation] simuser_model": lambda d: d["conversation"].update(simuser_model=repos.OTHER_MODEL),
    "[conversation] customer_version": lambda d: d["conversation"].update(customer_version=2),
    "[system] name": lambda d: d["system"].update(name="Another Desk"),
    "[system] version and parent": lambda d: d["system"].update(version="v3", parent="v2"),
    "a `cited` key": lambda d: d["depends"][repos.SYSTEM].update(cited=[f"{repos.REPO}:desk/app.py:40"]),
    "a `cites` table": lambda d: d["depends"][repos.SYSTEM].update(cites={"look_up": [f"{repos.REPO}:desk/app.py:44"]}),
}
#: Edits of the agent's own tables: each is another agent, by its setup alone.
OTHER: dict[str, Edit] = {
    "[entry] target": lambda d: d["entry"].update(target="desk.app:today"),
    "[entry] result_kind": lambda d: d["entry"].update(result_kind="dict"),
    "[entry] pythonpath": lambda d: d["entry"].update(pythonpath=["notes"]),
    "[conversation] turn_target": lambda d: d["conversation"].update(turn_target="desk.app:today"),
    "[model] client": lambda d: d["model"].update(client="anthropic"),
    "[model] model_env": lambda d: d["model"].update(model_env="ANOTHER_MODEL"),
    "a [[hosts]] row's address": lambda d: d["hosts"][0].update(url="http://127.0.0.1:10/openai"),
    "a new [[hosts]] row": lambda d: d["hosts"].append({**d["hosts"][0], "name": "orders"}),
    "[env]": lambda d: d.update(env={"DESK_TONE": "calm"}),
    "[agent] env": lambda d: d.update(agent={"env": ["DESK_TONE"]}),
    "a part's calls": lambda d: d["depends"][repos.SYSTEM].update(calls=["billing"]),
    "a part's version": lambda d: d["depends"][repos.SYSTEM].update(deploys="release"),
    "a new part": lambda d: d["depends"].update(billing={"kind": "service", "repo": repos.REPO, "paths": ["billing"], "version_from": "git"}),
}


@pytest.mark.parametrize("what", SAME)
def test_av_4_what_is_not_the_agents(desks: Desks, what: str) -> None:
    """AV.4: an edit to what the agent is measured with, to a label or to the lab's own settings
    leaves the version as it was."""
    desk = desks()
    _talks(desk.doc)
    desk.write()
    before = agrees(desk)
    SAME[what](desk.doc)
    desk.write()
    assert agrees(desk) == before


@pytest.mark.parametrize("what", OTHER)
def test_av_4_what_is_the_agents(desks: Desks, what: str) -> None:
    """AV.4: an edit to one of the agent's own tables moves `setup`, and no other input."""
    desk = desks()
    _talks(desk.doc)
    desk.write()
    before = agrees(desk)
    OTHER[what](desk.doc)
    desk.write()
    assert rules.moved(before, agrees(desk)) == {"setup"}


def test_av_4_how_the_file_is_written(desks: Desks) -> None:
    """AV.4: a comment, blank lines, the order of the tables and of their keys change nothing."""
    desk = desks()
    before = agrees(desk)
    turned = {key: dict(reversed(list(held.items()))) if isinstance(held, dict) else held for key, held in reversed(list(desk.doc.items()))}
    schema = turned.pop("schema")
    put(desk.top, "poisson.toml", "# A comment.\n\n\n" + repos.text({"schema": schema, **turned}).replace("\n[", "\n\n# Another.\n["))
    assert identity(desk.folder) == before


def test_av_5_the_model_asked_for(desks: Desks) -> None:
    """AV.5: the model is the name the setup asks for, an input of its own."""
    desk = desks()
    before = agrees(desk)
    assert before["models"] == {"agent": repos.MODEL}
    desk.doc["model"]["requested"] = repos.OTHER_MODEL
    desk.write()
    after = agrees(desk)
    assert (rules.moved(before, after), after["models"]) == ({"models"}, {"agent": repos.OTHER_MODEL})


# ---------------------------------------------------------------- the digest


#: A small system written out whole, and its version, worked out by hand from the rules and kept
#: as text. Once a run is kept, a version of these files is this one for good.
SMALL = {
    "poisson.toml": '''schema = "poisson.setup/2"

[system]
name = "Café desk"
id = "cafe-desk-9f3c"

[cap]
usd = 1.0

[entry]
kind = "call"
target = "main:answer"

[model]
client = "openai"
requested = "gpt-4.1-mini"

[[hosts]]
name = "openai"
url = "https://api.openai.com/v1"
location = "header"
field = "Authorization"
format = "Bearer {key}"
env = "OPENAI_API_KEY"

[env]
GREETING = "café"

[depends.cafe-desk]
kind = "agent"
repo = "cafe"
paths = ["main.py", "données"]
version_from = "git"
deploys = "branch"
cited = ["cafe:main.py:1"]

[depends.cafe-desk.versions.prompt]
from = "setup"
files = ["prompt.md", "gone.md"]
read = "hash"
''',
    "main.py": "def answer(message):\n    return 'café'\n",
    "données/prix.csv": "thé,3\ncafé,2\n",
    "prompt.md": "Dites bonjour.\n",
    "readme.txt": "Nobody named this.\n",
}
SMALL_CONTENTS = {"code": "f63bedf85789926d2248b4797f04ae3534ce0713a122e8669c0639b919794b8c",
                  "setup": "01a95bfc5b49be40ef6d80aedbcc87ed5972fdc832c8d93e744d2d831b107760",
                  "digest": "3db0f46a65e0f71956db8dadb33ada12cadc22925a3deb052cf2831539f5dfc6",
                  "id": "agv_1xp3t6msf0ywcndpwdnpsknpgj"}


@pytest.mark.parametrize("object_format", ["sha1", "sha256"])
def test_av_6_the_same_files_are_one_version_everywhere(tmp_path: Path, object_format: str) -> None:
    """AV.6: the version of these files is one digest and one id, whatever folder they are in,
    whichever way git names its objects, and whoever asks."""
    top = tmp_path / f"a folder of {object_format}" / "cafe"
    top.mkdir(parents=True)
    repos.git(top, "init", "-q", "-b", f"branch-{object_format}", f"--object-format={object_format}")
    for path, text in SMALL.items():
        put(top, path, text)
    repos.commit(top, "the café")
    held = identity(top)
    assert set(held) == rules.KEYS
    assert (held["code"], held["setup"]) == (SMALL_CONTENTS["code"], SMALL_CONTENTS["setup"])
    assert rules.digest(held) == versions.digest_of(held) == SMALL_CONTENTS["digest"]
    assert versions.id_of(SMALL_CONTENTS["digest"]) == rules.id_of(SMALL_CONTENTS["digest"]) == SMALL_CONTENTS["id"]


def test_av_6_what_is_never_in_it(desks: Desks, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """AV.6: no commit, branch, time, install, machine, path of the disk, scenario, rule or label."""
    desk = desks()
    desk.doc["system"].update(version="label-v7", parent="label-v6")
    desk.write()
    sha = desk.commit()
    before = identity(desk.folder)
    text = rules.canonical(before).decode("utf-8")
    for never in (sha, sha[:8], "main", str(desk.top), desk.top.name, str(tmp_path), "label-v7", "label-v6", "say ok", "resolved", "cases/"):
        assert never not in text, f"{never} is in the identity"
    monkeypatch.setenv("HOME", str(tmp_path / "another home"))
    repos.git(desk.top, "checkout", "-q", "-b", "another-branch")
    desk.commit("another commit of the same files")
    assert identity(desk.folder) == before
    moved = tmp_path / "moved" / "elsewhere"
    shutil.copytree(desk.top, moved, symlinks=True)
    assert identity(moved) == before


# ---------------------------------------------------------------- no version, and which repository


def test_av_9_a_folder_with_no_version(desks: Desks, tmp_path: Path) -> None:
    """AV.9: each folder that has no version has one reason, a word and nothing beside it."""
    desk = desks()
    identity(desk.folder)
    bare = tmp_path / "bare"
    shutil.copytree(desk.folder, bare, ignore=shutil.ignore_patterns(".git"))
    assert engine.said(bare) == "not_a_checkout"
    whole = (desk.folder / "poisson.toml").read_text(encoding="utf-8")
    for text in ("not = = toml", whole.replace(f'id = "{repos.SYSTEM_ID}"\n', ""), None):
        if text is None:
            (desk.folder / "poisson.toml").unlink()
        else:
            put(desk.folder, "poisson.toml", text)
        assert engine.said(desk.folder) == "setup_unreadable"


def test_av_74_a_folder_nobody_named(desks: Desks) -> None:
    """AV.74: with `here` null, as `poisson init` leaves it, and one repository in the setup, the
    version is the one the folder has with that name recorded."""
    named, unnamed = desks(), desks(here=None)
    file = unnamed.folder / ".poisson/lab/registration.json"
    before = file.read_bytes()
    assert json.loads(before)["here"] is None
    assert identity(unnamed.folder) == agrees(named)
    assert file.read_bytes() == before


def _two_repositories(desk: Desk) -> None:
    desk.doc["depends"]["billing"] = {"kind": "service", "repo": "billing", "paths": ["billing"], "version_from": "git"}


def _entry_elsewhere(desk: Desk) -> None:
    desk.doc["entry"]["target"] = "another_package.app:answer"


def _a_path_that_is_not_there(desk: Desk) -> None:
    desk.agent["paths"] = ["desk", "gone/away.py"]


@pytest.mark.parametrize(("change", "reason"), [(_two_repositories, "repo_unknown"), (_entry_elsewhere, "repo_unknown"),
                                                (_a_path_that_is_not_there, None)],
                         ids=["two repositories", "the entry is in no file here", "a path that is not here"])
def test_av_75_when_the_setup_does_not_say(desks: Desks, change: Callable[[Desk], None], reason: str | None) -> None:
    """AV.75: with `here` null, a setup of two repositories, or whose entry is in no file of this
    checkout, does not say which repository it is. A path that is not here takes nothing away. The
    lab's own record of the checkout is never written."""
    desk = desks(here=None)
    identity(desk.folder)                             # as it stands, it has one
    file = desk.folder / ".poisson/lab/registration.json"
    before = file.read_bytes()
    change(desk)
    desk.write()
    if reason is None:
        agrees(desk)
    else:
        assert engine.said(desk.folder) == reason
    assert file.read_bytes() == before


def test_av_75_a_name_a_person_gave_is_used(desks: Desks) -> None:
    """AV.75: with two repositories in the setup, the name a person recorded says which files are
    this checkout's."""
    desk = desks(files={"billing/pay.py": "", "tools/search.py": ""})
    _two_repositories(desk)
    desk.write()
    agrees(desk)
    desk.register("billing")
    held = identity(desk.folder)
    assert held["prompt_files"] == []
    assert held["code"] == rules.code_of(desk.top, ["billing/pay.py", "desk/app.py"]), "the entry's own file is always the agent's"


# ---------------------------------------------------------------- a scenario's own files, the turn file, a judge


@pytest.mark.parametrize("paths", [["desk", "cases"], []], ids=["the folder is named", "the agent names no paths"])
def test_av_83_a_scenarios_own_files_are_not_the_agents(desks: Desks, paths: list[str]) -> None:
    """AV.83: a scenario's own file is no code of the agent's, also when the agent has every file."""
    desk = desks()
    desk.agent["paths"] = paths
    desk.write()
    code = (*CODE, *([] if paths else [repos.JUDGE, repos.NOBODYS, ".gitignore"]))
    before = agrees(desk, code)
    put(desk.top, repos.CASES["one"], '{"order": 99}\n')
    assert identity(desk.folder) == before


def test_av_83_a_scenario_never_takes_the_agents_code_away(desks: Desks) -> None:
    """AV.2 and AV.83: a file a part names by its own path, the entry's own, and a prompt file stay
    where they are when a scenario's patterns match them too."""
    desk = desks(files={"desk/table.csv": "a,b\n"})
    desk.doc["scenarios"][0]["files"] = ["desk/*", "prompts/*"]
    desk.agent["paths"] = ["desk", "desk/table.csv"]
    desk.write()
    assert scenario_files.is_scenario_file(scenario_files.patterns(desk.doc), "desk/words.py")
    before = agrees(desk, ("desk/app.py", "desk/table.csv"))
    put(desk.top, "desk/table.csv", "a,c\n")
    assert rules.moved(before, identity(desk.folder)) == {"code"}


def _turn_file(desk: Desk) -> str:
    put(desk.folder, "turns.py", "def turn(history, message):\n    return 'ok'\n")
    desk.doc["entry"] = {"kind": "conversation"}
    desk.doc["conversation"] = {"turn_target": "turns:turn", "horizon": 2, "simuser_model": repos.MODEL}
    return "turns.py"


def _entry_file(desk: Desk) -> str:
    return "desk/app.py"


def _date_symbol(desk: Desk) -> str:
    put(desk.folder, "clock/today.py", "def today():\n    return '2026-11-25'\n")
    desk.doc["pin"] = {"date": "2026-11-25", "date_symbols": ["clock.today:today"]}
    return "clock/today.py"


def _axis_symbol(desk: Desk) -> str:
    put(desk.folder, "options/__init__.py", "TONE = 'calm'\n")
    desk.doc["axes"]["tone"] = {"type": "categorical", "values": ["calm"], "apply": {"symbol": "options:TONE"}}
    return "options/__init__.py"


@pytest.mark.parametrize("names", [_turn_file, _entry_file, _date_symbol, _axis_symbol],
                         ids=["the turn file", "the entry", "a date symbol", "an axis's symbol"])
@pytest.mark.parametrize("place", ["", "apps/desk"], ids=["at the top", "in a folder"])
def test_av_84_a_module_the_setup_names_is_the_agents(desks: Desks, names: Callable[[Desk], str], place: str) -> None:
    """AV.84: the file of a module the setup names as the agent's is in the code, though no path
    names it, and an edit to it is another agent."""
    desk = desks(place=place)
    desk.agent["paths"] = [desk.path("desk/words.py")]
    file = desk.path(names(desk))
    desk.write()
    entry = [] if names is _turn_file else [desk.path("desk/app.py")]
    code = sorted({desk.path("desk/words.py"), file, *entry})
    before = agrees(desk, code, (desk.path(PROMPT),))
    put(desk.top, file, (desk.top / file).read_text(encoding="utf-8") + "# another line\n")
    assert rules.moved(before, agrees(desk, code, (desk.path(PROMPT),))) == {"code"}


@pytest.mark.parametrize(("pythonpath", "entry"), [([], "main.py"), (["src"], "src/main.py"), (["lib", "src"], "lib/main/__init__.py")])
def test_av_84_the_entrys_file_is_the_first_match(desks: Desks, pythonpath: list[str], entry: str) -> None:
    """AV.84 and AV.119: the file of a module is the first match in the setup's own folders, in
    their order, and then in the system's folder."""
    desk = desks(files={"main.py": "WHERE = 1\n", "src/main.py": "WHERE = 2\n", "lib/main/__init__.py": "WHERE = 3\n"})
    desk.doc["entry"].update(target="main:answer", **({"pythonpath": pythonpath} if pythonpath else {}))
    desk.write()
    agrees(desk, (*CODE, entry))


def test_av_85_a_judge_is_the_agents_only_when_a_part_names_it(desks: Desks) -> None:
    """AV.85: an edit to a custom judge's file moves the version when the file is on a part's path,
    and not when it is not."""
    desk = desks()
    desk.doc["rule"].append({"outcome": "resolved", "when": "custom", "target": "judges.tone:ok"})
    desk.write()
    before = agrees(desk)
    put(desk.top, repos.JUDGE, repos.FILES[repos.JUDGE] + "# another line\n")
    assert identity(desk.folder) == before
    desk.names("judges")
    named = agrees(desk, (*CODE, repos.JUDGE))
    put(desk.top, repos.JUDGE, repos.FILES[repos.JUDGE] + "# a third line\n")
    assert rules.moved(named, agrees(desk, (*CODE, repos.JUDGE))) == {"code"}


# ---------------------------------------------------------------- how the files are read


def test_av_89_only_git_is_started_and_nothing_is_written(desks: Desks) -> None:
    """AV.89: working a version out leaves every file as it was, git's own among them, and starts
    git to list and to read, and no other program."""
    desk = desks(files={"desk/table.csv": "a,b\n"})
    put(desk.top, "desk/words.py", "HELLO = 'edited'\n")
    os.utime(desk.top / "desk/app.py", (1, 1))        # git's list of what it saw is out of date
    before = repos.snapshot(desk.top)
    with engine.started() as ran:
        agrees(desk, (*CODE, "desk/table.csv"))
    assert set(engine.verbs(ran)) <= engine.READS, engine.verbs(ran)
    assert repos.snapshot(desk.top) == before


#: Each odd name, and the file a misreading of it would take.
ODD = {"a page.py": "a", "line\nbreak.py": "line", "-dash.py": "dash.py", '"quoted.py"': "quoted.py", "return.py\r": "return.py",
       "caf\u00e9.py": "cafe.py", "tab\tstop.py": "tab"}


@pytest.mark.parametrize("name", ODD, ids=["space", "line break", "dash", "quote", "carriage return", "accent", "tab"])
@pytest.mark.parametrize("tracked", [True, False], ids=["tracked", "untracked"])
def test_av_90_odd_names(desks: Desks, name: str, tracked: bool) -> None:
    """AV.90: a file with an odd name is read as itself, with the file a misreading would take
    beside it and different."""
    desk = desks()
    put(desk.top, f"desk/{name}", "MINE = 1\n")
    put(desk.top, f"desk/{ODD[name]}", "MINE = 2\n")
    if tracked:
        desk.commit()
    code = (*CODE, f"desk/{name}", f"desk/{ODD[name]}")
    before = agrees(desk, code)
    put(desk.top, f"desk/{name}", "MINE = 3\n")
    after = agrees(desk, code)
    assert rules.moved(before, after) == {"code"}


@pytest.mark.parametrize("fault", ["an error", "past the limit"])
def test_av_91_git_fails_while_the_files_are_read(desks: Desks, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    """AV.91: a git that ends in an error, or does not come back in time, gives a word and no
    version made of less."""
    desk = desks()
    identity(desk.folder)
    real, shim = shutil.which("git"), tmp_path / "bin" / "git"
    shim.parent.mkdir()
    fails = "exit 128" if fault == "an error" else "exec sleep 30"
    shim.write_text(f'#!/bin/sh\nfor a in "$@"; do if [ "$a" = ls-files ] || [ "$a" = ls-tree ]; then case " $* " in *poisson.toml*) ;; '
                    f'*) {fails};; esac; fi; done\nexec "{real}" "$@"\n')
    shim.chmod(0o755)
    subprocess.run([str(shim), "--version"], capture_output=True, check=True)   # a Mac looks a new program over the first time it runs
    monkeypatch.setenv("PATH", f"{shim.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(_git, "TIMEOUT", 3)
    assert engine.said(desk.folder) == "files_not_read"


@pytest.mark.skipif(os.geteuid() == 0, reason="the superuser may read every file")
def test_av_91_a_file_that_cannot_be_read(desks: Desks) -> None:
    """AV.91: a covered file that is there and cannot be read is said, never passed over."""
    desk = desks()
    identity(desk.folder)
    (desk.top / "desk/words.py").chmod(0)
    assert engine.said(desk.folder) == "files_not_read"


def test_av_82_a_listed_file_that_is_gone_is_left_out(desks: Desks) -> None:
    """AV.82: a file git lists that is not on the disk is no part of the folder's version: the run
    cannot read it either."""
    desk = desks()
    before = agrees(desk)
    (desk.top / "desk/words.py").unlink()
    assert rules.moved(before, agrees(desk, ("desk/__init__.py", "desk/app.py"))) == {"code"}


def test_av_115_a_system_in_a_folder_of_a_larger_repository(desks: Desks) -> None:
    """AV.115: the version covers the system's own entry and not a file of that name at the top,
    and every path is counted from the top."""
    desk = desks(place="apps/desk")
    put(desk.top, "desk/app.py", "WHERE = 'the top'\n")
    put(desk.top, "poisson.toml", "not = = toml")
    desk.agent["paths"] = ["shared"]
    desk.write()
    put(desk.top, "shared/rules.py", "RULE = 1\n")
    desk.commit()
    code, prompts = ("apps/desk/desk/app.py", "shared/rules.py"), (f"apps/desk/{PROMPT}",)
    before = agrees(desk, code, prompts)
    assert [row["path"] for row in before["prompt_files"]] == list(prompts)
    put(desk.top, "desk/app.py", "WHERE = 'still the top'\n")
    assert identity(desk.folder) == before
    put(desk.top, "apps/desk/desk/app.py", repos.APP + "# another line\n")
    assert rules.moved(before, agrees(desk, code, prompts)) == {"code"}


# ---------------------------------------------------------------- who may run a file


def test_av_120_the_disk_says_what_is_runnable(desks: Desks) -> None:
    """AV.120: on a disk that keeps the bit, making a file runnable is another agent though git was
    told not to look, and telling git alone is not."""
    desk = desks()
    repos.git(desk.top, "config", "core.fileMode", "false")
    before = agrees(desk)
    repos.git(desk.top, "update-index", "--chmod=+x", "desk/words.py")
    assert identity(desk.folder) == before, "a change git alone was told of moved the version"
    repos.git(desk.top, "update-index", "--chmod=-x", "desk/words.py")
    (desk.top / "desk/words.py").chmod(0o755)
    assert rules.moved(before, agrees(desk)) == {"code"}


@pytest.mark.parametrize("linked", [False, True], ids=["a checkout", "a linked worktree"])
def test_av_120_a_disk_that_keeps_no_bit(desks: Desks, tmp_path: Path, linked: bool) -> None:
    """AV.120: a disk that shows git's own file as runnable shows every file so. There a file is
    what git has recorded, and one git has no record of is plain."""
    desk = desks(files={"desk/run.sh": "#!/bin/sh\n"})
    repos.git(desk.top, "update-index", "--chmod=+x", "desk/run.sh")
    repos.git(desk.top, "commit", "-q", "-m", "a program")
    (desk.top / "desk/run.sh").chmod(0o755)
    top = desk.top
    if linked:
        top = tmp_path / "linked"
        repos.git(desk.top, "worktree", "add", "-q", str(top), "-b", "linked")
        shutil.copytree(desk.folder / ".poisson", top / ".poisson")
    put(top, "desk/new.py", "NEW = 1\n")
    code = [*CODE, "desk/run.sh", "desk/new.py"]
    wanted = rules.code_of(top, code)
    assert identity(top)["code"] == wanted
    for path in top.rglob("*"):
        if path.is_file() and ".git" not in path.relative_to(top).parts:
            path.chmod(0o755)
    assert identity(top)["code"] != wanted
    ((top / ".git") if linked else (top / ".git" / "HEAD")).chmod(0o755)
    assert identity(top)["code"] == wanted


def test_av_121_a_local_replacement_is_not_followed(desks: Desks) -> None:
    """AV.121: git reads a commit through a replacement kept on this machine alone unless it is
    told not to. Every git of the lab's is told not to."""
    desk = desks()
    before = rules.expected(desk.top, desk.doc, CODE, (PROMPT,))
    real = repos.git(desk.top, "rev-parse", "HEAD:desk/words.py").strip()
    other = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=desk.top, input=b"HELLO = 'replaced'\n", capture_output=True, check=True)
    repos.git(desk.top, "replace", real, other.stdout.decode().strip())
    assert "replaced" in repos.git(desk.top, "cat-file", "blob", real), "the replacement took no hold"
    assert "replaced" not in (_git.ask(desk.top, "cat-file", "blob", real) or "")
    assert identity(desk.folder) == before
