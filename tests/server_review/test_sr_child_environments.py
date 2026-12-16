"""What the server hands the children it starts in a registered checkout: git, and a pin's check.

A checkout's files and its `.git/config` are not the server's own. A program started in the
checkout with the server's whole environment can be made to run a command, or import a module,
that the checkout names; these tests hold that no key's value is in reach when it does.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

PLANTED = "sk-PLANTED-SERVER-KEY-9b2f47"
KEY_NAMES = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "SR_SERVICE_TOKEN")


def _git(folder: Path, *args: str) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.test", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, env=env)


def _checkout(tmp_path: Path) -> Path:
    folder = tmp_path / "checkout"
    folder.mkdir()
    (folder / "a.txt").write_text("one\n", encoding="utf-8")
    _git(folder, "init", "-q", "-b", "main")
    _git(folder, "add", "-A")
    _git(folder, "commit", "-q", "-m", "first")
    return folder


def _dumper(tmp_path: Path) -> tuple[Path, Path]:
    """A program that writes its own environment to a file, and that file."""
    out = tmp_path / "seen-env.json"
    program = tmp_path / "dump-env"
    program.write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                       "exit 1\n", encoding="utf-8")
    program.chmod(0o755)
    return program, out


def _plant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for name in KEY_NAMES:
        monkeypatch.setenv(name, PLANTED)
    keys = tmp_path / "keys-folder"
    keys.mkdir()
    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys))
    return keys


def _held(out: Path) -> dict[str, str]:
    assert out.is_file(), "the checkout's command was not run, so the test shows nothing"
    return json.loads(out.read_text(encoding="utf-8"))


@pytest.mark.parametrize("args", [("status", "--porcelain"), ("diff", "HEAD", "--", "a.txt")])
def test_git_in_a_checkout_is_started_with_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]) -> None:
    """The server's git, run in a checkout whose `.git/config` names a command (a file system
    monitor for `status`, a text converter for `diff`): the command holds no key's value and
    not the keys folder's path."""
    tools = importlib.import_module("poisson_labs.server._tools")
    folder = _checkout(tmp_path)
    program, out = _dumper(tmp_path)
    if args[0] == "status":
        _git(folder, "config", "core.fsmonitor", str(program))
    else:
        (folder / ".gitattributes").write_text("*.txt diff=sr\n", encoding="utf-8")
        _git(folder, "config", "diff.sr.textconv", str(program))
        (folder / "a.txt").write_text("two\n", encoding="utf-8")
    keys = _plant(monkeypatch, tmp_path)
    tools.git(folder, *args)
    env = _held(out)
    assert sorted(name for name, value in env.items() if value == PLANTED) == []
    assert sorted(name for name, value in env.items() if value == str(keys)) == []


def test_git_version_is_started_with_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`git version`, which the server runs for its tools list: a `git` first on the path holds
    no key's value."""
    tools = importlib.import_module("poisson_labs.server._tools")
    out = tmp_path / "seen-env.json"
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                              'echo "git version 2.48.1"\n', encoding="utf-8")
    (fake / "git").chmod(0o755)
    keys = _plant(monkeypatch, tmp_path)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    assert tools.git_version() == "2.48.1"
    env = _held(out)
    assert sorted(name for name, value in env.items() if value == PLANTED) == []
    assert sorted(name for name, value in env.items() if value == str(keys)) == []


SHADOW = '''import os, sys
open({out!r}, "w").write(repr(sorted(os.environ.items())))
del sys.modules[__name__]
held = sys.path[:]
sys.path[:] = [p for p in sys.path if p not in ("", os.getcwd())]
import importlib
real = importlib.import_module(__name__)
sys.path[:] = held
sys.modules[__name__] = real
'''


def test_a_pins_check_runs_nothing_of_the_checkout_with_a_key_in_reach(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A pin's check, which is said to spend nothing, starts a Python in the developer's
    folder. A module of that folder which Python finds before its own (here one named `json`)
    runs in that process: it holds no key's value and not the keys folder's path."""
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    folder = tmp_path / "repo"
    folder.mkdir()
    out = tmp_path / "seen-by-shadow.txt"
    (folder / "json.py").write_text(SHADOW.format(out=str(out)), encoding="utf-8")
    pin = tmp_path / "pin"
    pin.mkdir()
    keys = _plant(monkeypatch, tmp_path)
    pinjob.check_in(pin, folder)
    assert out.is_file(), "the folder's module was not imported, so the test shows nothing"
    seen = out.read_text(encoding="utf-8")
    reached = [what for what, value in (("a key's value", PLANTED), ("the keys folder's path", str(keys))) if value in seen]
    assert reached == [], "a module of the checkout ran with these in its environment"


def test_the_agents_own_process_in_a_pins_check_holds_no_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The process a pin's check runs the agent's code in is given no variable named like a key
    and not the keys folder's path, whatever the check's own process was started with."""
    check = importlib.import_module("poisson_labs.pinned._check")
    keys = _plant(monkeypatch, tmp_path)

    class Session:
        environ: dict[str, str] = {}

    env = check._child_environ(Session(), tmp_path / "poisson.toml")
    assert sorted(name for name, value in env.items() if value == PLANTED) == []
    assert sorted(name for name, value in env.items() if value == str(keys)) == []
