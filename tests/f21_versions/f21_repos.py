"""The made-up repository these tests version: a help desk's agent, and its `poisson.toml`.

The agent calls no model. It is driven by its scenario's `input`, steps separated by `;`:

    say TEXT              the reply
    read PATH             open a file and read it
    osread PATH           the same by `os.open`
    load MODULE           import a module
    elsewhere MODULE      import it in another Python, which leaves its saved bytecode behind
    db PATH               open a database by its path, and ask it something
    dburi PATH            the same by a `file:` address
    memory                a database in memory
    log PATH              open a file only to add a line to it
    make PATH             write a file, and read it back
    point LINK PATH       point a link somewhere else
    ls PATH               list a folder
    exists PATH           ask whether a file is there
    create PATH           ask for a new file where one is, which is refused
    child PATH            read a file in a forked child, and wait for it
    threads PATH          two threads open one file at once
    full PATH             read a file while nothing can be written to the disk
    wait NAME             wait for a file of the test's notes, and take it away
    hang                  never come back

A path is counted from the repository's top, or is absolute. What the agent saw goes to the file
`F21_SEEN` names, outside the repository, one JSON line each. Every name here is made up.
"""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from f22_repos import commit, git, head, put, sha256
from f22_repos import repository as f22_repository

SYSTEM, SYSTEM_ID = "support-desk", "support-desk-1a2b"
REPO = "help-desk"
MODEL, OTHER_MODEL = "gpt-4.1-mini", "gpt-4.1"
MODEL_ENV = "DESK_MODEL"
KEY_ENV = "CS_AGENTS_MODEL_KEY"                    # the contract fixture's own key variable
PROMPT = "prompts/greeting.md"
NOBODYS = "notes/readme.txt"
JUDGE = "judges/tone.py"
CASES = {"one": "cases/one.jsonl", "two": "cases/two.jsonl"}
#: What the version of the plain desk covers as code.
CODE = ("desk/__init__.py", "desk/app.py", "desk/words.py")

APP = '''"""A made-up help desk's agent. It calls no model."""

import importlib
import json
import os
import resource
import sqlite3
import subprocess
import sys
import threading
import time

from . import words

TOP = os.environ.get("F21_TOP") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_AT_IMPORT = os.environ.get("DESK_MODEL")


def note(**what):
    path = os.environ.get("F21_SEEN")
    if path:
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps(what) + "\\n")


def at(path):
    return os.path.join(TOP, path)


def read(path):
    with open(at(path), "rb") as file:
        return file.read()


def by_number(path):
    held = os.open(at(path), os.O_RDONLY)
    try:
        return os.read(held, 1 << 20)
    finally:
        os.close(held)


def asked(*where, **how):
    base = sqlite3.connect(*where, **how)
    try:
        return base.execute("select 1").fetchone()
    finally:
        base.close()


def in_a_child(path):
    child = os.fork()
    if child == 0:
        try:
            read(path)
        finally:
            os._exit(0)
    os.waitpid(child, 0)


def at_once(path):
    """Two threads open one file while each line written to a file takes a while. A thread that
    has the bytes before a line of the file's name is written says so."""
    real, lines, got = os.write, [], []

    def slowly(held, data):
        time.sleep(0.3)
        out = real(held, data)
        lines.append(bytes(data))
        return out

    def one(first):
        if not first:
            time.sleep(0.1)
        with open(at(path), "rb") as file:
            written = [line for line in lines if os.path.basename(path).encode() in line]
            got.append({"bytes": len(file.read()), "written": len(written)})

    os.write = slowly
    try:
        both = [threading.Thread(target=one, args=(first,)) for first in (True, False)]
        for thread in both:
            thread.start()
        for thread in both:
            thread.join()
    finally:
        os.write = real
    note(what="threads", got=got)


def step(word, rest):
    if word == "read":
        note(what="read", path=rest, bytes=len(read(rest)))
    elif word == "osread":
        note(what="read", path=rest, bytes=len(by_number(rest)))
    elif word == "load":
        note(what="loaded", module=rest, said=getattr(importlib.import_module(rest), "SAID", None))
    elif word == "elsewhere":
        subprocess.run([sys.executable, "-c", "import " + rest], cwd=TOP, check=True)
    elif word == "db":
        asked(at(rest))
    elif word == "dburi":
        asked("file:" + at(rest) + "?mode=ro", uri=True)
    elif word == "memory":
        asked(":memory:")
        asked("file:desk?mode=memory", uri=True)
    elif word == "log":
        with open(at(rest), "a", encoding="utf-8") as out:
            out.write("a line\\n")
    elif word == "make":
        os.makedirs(os.path.dirname(at(rest)), exist_ok=True)
        with open(at(rest), "w", encoding="utf-8") as out:
            out.write("made\\n")
        read(rest)
    elif word == "point":
        link, _, target = rest.partition(" ")
        os.unlink(link)
        os.symlink(at(target), link)
    elif word == "ls":
        os.listdir(at(rest))
    elif word == "exists":
        note(what="exists", path=rest, there=os.path.exists(at(rest)))
    elif word == "create":
        try:
            open(at(rest), "x+").close()
        except FileExistsError:
            note(what="refused", path=rest)
    elif word == "full":
        before = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, before[1]))
        try:
            got = len(read(rest))
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, before)
        note(what="read", path=rest, bytes=got)
    elif word == "child":
        in_a_child(rest)
    elif word == "threads":
        at_once(rest)
    elif word == "wait":
        note(what="waiting", file=os.path.abspath(__file__))
        until = time.monotonic() + 60
        while not os.path.exists(os.path.join(os.environ["F21_NOTES"], rest)) and time.monotonic() < until:
            time.sleep(0.02)
        os.unlink(os.path.join(os.environ["F21_NOTES"], rest))
    elif word == "hang":
        time.sleep(600)


def answer(message):
    """The entry."""
    note(what="ran", file=os.path.abspath(__file__), words=words.HELLO, model_at_import=MODEL_AT_IMPORT, model=os.environ.get("DESK_MODEL"),
         bytecode=sys.pycache_prefix)
    said = "ok"
    for one in str(message).split(";"):
        word, _, rest = one.strip().partition(" ")
        if word == "say":
            said = rest
        else:
            step(word, rest)
    return said


def today():
    return "2026-11-25"
'''

FILES: Mapping[str, str] = {
    "desk/__init__.py": "",
    "desk/app.py": APP,
    "desk/words.py": 'HELLO = "hello"\nTONE = "calm"\n',
    PROMPT: "Greet the person. Made up.\n",
    CASES["one"]: '{"order": 1}\n',
    CASES["two"]: '{"order": 2}\n',
    JUDGE: 'def ok(sample):\n    """A made-up judge: every conversation is as it should be."""\n    return sample is not None\n',
    NOBODYS: "Nobody named this file.\n",
    ".gitignore": "ignored/\n",
}


def document(*, provider: str = "http://127.0.0.1:9", steps: Mapping[str, str] | None = None, place: str = "") -> dict[str, Any]:
    """The setup file, as it parses. `steps` gives each scenario's input by its id. `place` is the
    system's folder in the repository: a part's paths are counted from the repository's top."""
    inside = f"{place}/" if place else ""
    steps = {"one": "say ok", "two": "say ok"} if steps is None else steps
    return {
        "schema": "poisson.setup/2",
        "system": {"name": SYSTEM, "id": SYSTEM_ID},
        "cap": {"usd": 5.0},
        "entry": {"kind": "call", "target": "desk.app:answer"},
        "model": {"client": "openai", "requested": MODEL, "model_env": MODEL_ENV},
        "capture": {"instrument": ["openai"]},
        "hosts": [{"name": "openai", "url": provider + "/openai", "location": "header", "field": "Authorization",
                   "format": "Bearer {key}", "env": KEY_ENV}],
        "scenarios": [{"id": name, "input": text, **({"files": [CASES[name]]} if name in CASES else {})} for name, text in steps.items()],
        "outcomes": {"success": "resolved", "failure": ["unresolved"], "default": "unresolved"},
        "rule": [{"outcome": "resolved", "when": "result_contains", "value": "ok"}],
        "axes": {"scenario": {"type": "categorical", "values": list(steps)}},
        "sweep": {"target_id": SYSTEM, "t_unit": "calls", "horizon": 4, "replicates": 1},
        "depends": {SYSTEM: {"kind": "agent", "repo": REPO, "paths": [f"{inside}desk"], "version_from": "git", "deploys": "branch",
                             "cited": [f"{REPO}:{inside}desk/app.py:1"],
                              "versions": {"prompt": {"from": "setup", "files": [f"{inside}{PROMPT}"], "read": "hash"}}}},
    }


# ---- the setup file's text


def _value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, Mapping):
        return "{ " + ", ".join(f"{_key(key)} = {_value(held)}" for key, held in value.items()) + " }"
    return "[" + ", ".join(_value(one) for one in value) + "]"


def _key(key: str) -> str:
    return key if key.replace("_", "a").replace("-", "a").isalnum() and key.isascii() else json.dumps(key)


def _tables(doc: Mapping[str, Any], under: str) -> str:
    out = "".join(f"{_key(key)} = {_value(held)}\n" for key, held in doc.items() if not _is_table(held))
    for key, held in doc.items():
        name = f"{under}{_key(key)}"
        if isinstance(held, Mapping):
            out += f"\n[{name}]\n" + _tables(held, name + ".")
        elif _is_table(held):
            out += "".join(f"\n[[{name}]]\n" + _tables(row, name + ".") for row in held)
    return out


def _is_table(held: Any) -> bool:
    return isinstance(held, Mapping) or (isinstance(held, list) and bool(held) and all(isinstance(one, Mapping) for one in held))


def text(doc: Mapping[str, Any]) -> str:
    return _tables(doc, "")


# ---- laying it


class Desk:
    """A repository on this disk, its setup, and the system's folder in it (`place`). With
    `proposed`, the files are the ones given and no others, and the setup is what that function
    makes of the folder once they are there."""

    def __init__(self, top: Path, *, place: str = "", doc: Mapping[str, Any] | None = None, files: Mapping[str, str] | None = None,
                 here: str | None = REPO, object_format: str = "sha1", proposed: Callable[[Path], dict[str, Any]] | None = None) -> None:
        self.top, self.place = top, place
        self.folder = top / place if place else top
        top.mkdir(parents=True, exist_ok=True)
        if not (top / ".git").exists():
            git(top, "init", "-q", "-b", "main", f"--object-format={object_format}")
        for path, held in (files or {}).items() if proposed else {**FILES, **(files or {})}.items():
            put(self.folder, path, held)
        self.doc: dict[str, Any] = proposed(self.folder) if proposed else copy.deepcopy(dict(document(place=place) if doc is None else doc))
        self.write()
        self.register(here)
        commit(top, "the desk")

    def path(self, name: str) -> str:
        """A path of the system's folder, from the repository's top."""
        return f"{self.place}/{name}" if self.place else name

    def write(self) -> Path:
        return put(self.folder, "poisson.toml", text(self.doc))

    def register(self, here: str | None) -> Path:
        """The lab's own record of a checkout, as `poisson init` leaves it (`here` null) or as
        the command that names the checkout does. Git ignores `.poisson/`, as init tells it to."""
        with open(self.top / ".git" / "info" / "exclude", "a", encoding="utf-8") as out:
            out.write(".poisson/\n")
        return put(self.folder, ".poisson/lab/registration.json", json.dumps({
            "schema": "poisson.lab.registration/1", "here": here, "repos": {}, "setup_sha256": sha256((self.folder / "poisson.toml").read_bytes()),
            "accepted_at": "2026-11-21T00:00:00Z"}, indent=2) + "\n")

    def commit(self, message: str = "a change") -> str:
        return commit(self.top, message)

    def head(self) -> str:
        return head(self.top)

    def names(self, *paths: str) -> None:
        """Put paths on the agent's part, as the person does when a line asks for it."""
        self.agent["paths"] = [*self.agent["paths"], *paths]
        self.write()

    @property
    def agent(self) -> dict[str, Any]:
        """The agent's part in the setup, a table named as the system is."""
        return next(part for part in self.doc["depends"].values() if part["kind"] == "agent")


def snapshot(top: Path) -> dict[str, tuple[int, bytes]]:
    """Every file under a folder, git's own included: its mode and its bytes."""
    held = {}
    for folder, folders, names in os.walk(top):
        for name in [*names, *[one for one in folders if os.path.islink(os.path.join(folder, one))]]:
            path = os.path.join(folder, name)
            mode = os.lstat(path).st_mode
            held[os.path.relpath(path, top)] = (mode, os.fsencode(os.readlink(path)) if os.path.islink(path) else Path(path).read_bytes())
    return held

