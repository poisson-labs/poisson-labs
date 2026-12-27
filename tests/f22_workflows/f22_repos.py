"""The stand-in repositories, and the git that makes them.

Each is made in a test's own scratch folder. The git that makes and changes them reads no
configuration of the machine or of the person running the tests, and reaches no network: only a
repository on this disk can be fetched from. `lay_shop` writes the repository the stand-in system
lives in: at its top, or in a folder of it beside another system whose own `poisson.toml` is at
the top.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import f11_system as system

#: The system's folder in a repository that holds more than it.
SUPPORT = "agents/support"
SYSTEM = "support-desk"
#: The other system, whose `poisson.toml` is at the top of the same repository.
NEIGHBOUR = "front-desk"
NEIGHBOUR_MODEL = "gpt-4.1-nano"
#: What the agent answers for each conversation, by its id. No two begin alike.
CONVERSATIONS = {"order-status": "ask Where is order 7?; tool lookup_order",
                 "refund-simple": "ask I want a refund for order 7; tool issue_refund",
                 "address-change": "tool lookup_order; raise ValueError"}
TONES = ("calm", "angry")
#: A second axis of two values; each conversation reads its value from the environment.
TONE = {"tone": {"type": "categorical", "values": list(TONES), "apply": {"env": "TONE"}}}
CASES = "data/cases.jsonl"
#: A file of the repository the agent reads, outside a system's own folder.
HOUSE_RULES = "shared/house-rules.txt"
#: A folder of the person's, with the name of Prove's store, that is no store.
NOT_A_STORE = "tools/prove-runs/readme.txt"
#: Paths git prints quoted unless it is asked not to.
ODD_NAMES = ("docs/a page.txt", "docs/caf\u00e9.txt")

#: Added to the stand-in agent: what it reads of the repository, and a place to be held at.
_READS = '''

_answer = answer
_TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_asked = {{}}


def _read(*parts):
    try:
        with open(os.path.join(_TOP, *parts), encoding="utf-8") as file:
            return file.read()
    except OSError:
        return None


def _held(message, tone):
    """Wait where a test holds the run: once a conversation has been asked `after` times in the
    cell of `tone`, for as long as the test's file is there."""
    where = os.environ.get("F22_HOLD", "")
    key = (message, tone)
    _asked[key] = _asked.get(key, 0) + 1
    try:
        with open(where, encoding="utf-8") as file:
            hold = json.load(file)
    except (OSError, ValueError):
        return
    if hold["message"] == message and hold["tone"] == tone and _asked[key] > hold["after"]:
        note(what="held")
        while os.path.exists(where):
            time.sleep(0.02)


def answer(message):
    """The entry of a call, with what this copy of the agent reads written down first."""
    tone = os.environ.get("TONE")
    _held(message, tone)
    note(what="read", file=os.path.abspath(__file__), cases=_read({cases!r}), rules=_read({rules!r}), tone=tone)
    return _answer(message)
'''


def env(home: Path) -> dict[str, str]:
    """The whole environment of a git a test runs."""
    return {"PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_ATTR_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "file",
            "GIT_AUTHOR_NAME": "Shop", "GIT_AUTHOR_EMAIL": "shop@example.invalid", "GIT_AUTHOR_DATE": "2026-11-20T10:00:00Z",
            "GIT_COMMITTER_NAME": "Shop", "GIT_COMMITTER_EMAIL": "shop@example.invalid", "GIT_COMMITTER_DATE": "2026-11-20T10:00:00Z"}


def git(top: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=top, env=env(top.parent), capture_output=True)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr.decode('utf-8', 'replace').strip()}"
    return done.stdout.decode("utf-8")


def put(top: Path, path: str, text: str) -> Path:
    file = top / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


def add_line(top: Path, path: str, line: str) -> None:
    with open(top / path, "a", encoding="utf-8") as file:
        file.write(line + "\n")


def commit(top: Path, message: str = "a change") -> str:
    git(top, "add", "-A")
    git(top, "commit", "-q", "--allow-empty", "-m", message)
    return head(top)


def head(top: Path) -> str:
    return git(top, "rev-parse", "HEAD").strip()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def held_at(top: Path, sha: str) -> dict[str, str]:
    """Every path a commit holds, with the digest of its bytes, read from git's own objects: no
    attribute is applied to them."""
    held = {}
    for entry in git(top, "ls-tree", "-r", "-z", sha).split("\0"):
        if entry:
            what, _, path = entry.partition("\t")
            blob = subprocess.run(["git", "cat-file", "blob", what.split()[2]], cwd=top, env=env(top.parent), capture_output=True, check=True)
            held[path] = sha256(blob.stdout)
    return held


def repository(top: Path, files: Mapping[str, str]) -> str:
    """A new repository of these files, in one commit."""
    top.mkdir(parents=True)
    git(top, "init", "-q", "-b", "main")
    for path, text in files.items():
        put(top, path, text)
    return commit(top, "the first files")


def _lay(folder: Path, name: str, **options: Any) -> None:
    """One stand-in system of the runs tests, under a name of its own: its agent's table in the
    setup file is named as the system is."""
    file = system.lay(folder, commit=False, name=name, system_id=f"{name}-1a2b", **options)
    file.write_text(file.read_text(encoding="utf-8").replace(f"[depends.{system.NAME}]", f"[depends.{name}]"), encoding="utf-8")


def lay_shop(top: Path, place: str, *, provider: str, orders: str, conversations: Sequence[str], axes: Mapping[str, Any] | None,
             pin: Mapping[str, Any] | None, others: Sequence[str]) -> Path:
    """Write the repository, uncommitted, and give back the system's folder. Nothing in it is
    ignored by git but what a test adds: not the system's store, and not the lab's own folder."""
    top.mkdir(parents=True)
    git(top, "init", "-q", "-b", "main")
    folder = top / place if place else top
    rows = [{"id": name, "input": CONVERSATIONS[name]} for name in conversations]
    declared = "".join(system._table(f"[depends.{name}]", {
        "kind": "service", "repo": name, "paths": ["rules.py"], "tools": [f"ask_{name.replace('-', '_')}"],
        "version_from": "git", "deploys": "branch",
        "cited": [f"{name}:rules.py:1"]}) for name in others)
    _lay(folder, SYSTEM, provider=provider, orders=orders, scenarios=rows, axes=axes, pin=pin, extra=declared)
    rules = os.path.relpath(HOUSE_RULES, place) if place else HOUSE_RULES
    with open(folder / "agent" / "app.py", "a", encoding="utf-8") as app:
        app.write(_READS.format(cases=CASES, rules=rules))
    put(folder, CASES, json.dumps({"order": 7, "state": "sent"}) + "\n")
    put(top, HOUSE_RULES, "Refunds within 30 days. Made up.\n")
    put(top, NOT_A_STORE, "How to read a kept run. Made up.\n")
    put(top, "version.txt", "$Format:%H$\n")
    for name in ODD_NAMES:
        put(top, name, f"{name}\n")
    if place:
        # Another system of the same repository: its file loads, its agent answers, and both
        # are other files than the system's own.
        _lay(top, NEIGHBOUR, provider=provider, orders=orders, scenarios=rows, model=NEIGHBOUR_MODEL, replicates=1,
             app={"prompt": "You are the front desk of a made-up shop."})
    return folder
