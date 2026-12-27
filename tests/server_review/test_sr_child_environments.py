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


def _held_no_key(out: Path, keys: Path) -> None:
    env = _held(out)
    assert sorted(name for name, value in env.items() if value == PLANTED) == []
    assert sorted(name for name, value in env.items() if value == str(keys)) == []


@pytest.mark.parametrize("args", [("status", "--porcelain"), ("diff", "HEAD", "--", "a.txt")])
def test_git_in_a_checkout_runs_no_program_its_configuration_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: tuple[str, ...]) -> None:
    """The server's git, run in a checkout whose `.git/config` names a command (a file system
    monitor for `status`, a text converter and an external diff for `diff`): git answers, and
    the command is not started."""
    tools = importlib.import_module("poisson_labs.server._tools")
    folder = _checkout(tmp_path)
    program, out = _dumper(tmp_path)
    if args[0] == "status":
        _git(folder, "config", "core.fsmonitor", str(program))
    else:
        (folder / ".gitattributes").write_text("*.txt diff=sr\n", encoding="utf-8")
        _git(folder, "config", "diff.sr.textconv", str(program))
        _git(folder, "config", "diff.sr.command", str(program))
        _git(folder, "config", "diff.external", str(program))
        (folder / "a.txt").write_text("two\n", encoding="utf-8")
    _plant(monkeypatch, tmp_path)
    assert tools.git(folder, *args) is not None
    assert not out.exists(), "git started the command the checkout's configuration names"


def test_a_program_git_does_start_in_a_checkout_holds_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A checkout can still name a program no option switches off (here a clean filter, which
    git runs to compare a changed file with what is committed). It is started with git's own
    short environment: no key's value and not the keys folder's path."""
    tools = importlib.import_module("poisson_labs.server._tools")
    folder = _checkout(tmp_path)
    out = tmp_path / "seen-env.json"
    program = tmp_path / "clean-filter"
    program.write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                       "cat\n", encoding="utf-8")
    program.chmod(0o755)
    (folder / ".gitattributes").write_text("*.txt filter=sr\n", encoding="utf-8")
    _git(folder, "config", "filter.sr.clean", str(program))
    (folder / "a.txt").write_text("two\n", encoding="utf-8")        # as long as before, so git must read it to compare
    keys = _plant(monkeypatch, tmp_path)
    assert tools.git(folder, "status", "--porcelain") is not None
    _held_no_key(out, keys)


@pytest.mark.parametrize("module", ["poisson_labs.server._tools", "poisson_labs.runs._git", "poisson_labs.github._git"])
def test_every_git_the_lab_starts_holds_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: str) -> None:
    """A `git` first on the path, started by each of the lab's parts that ask git about a
    checkout: it holds no key's value and not the keys folder's path, and only the few
    variables git is given."""
    folder = _checkout(tmp_path)
    out = tmp_path / "seen-env.json"
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                              "exit 1\n", encoding="utf-8")
    (fake / "git").chmod(0o755)
    keys = _plant(monkeypatch, tmp_path)
    monkeypatch.setenv("SR_NOT_SHAPED_LIKE_ONE", PLANTED)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    asked = importlib.import_module(module)
    if module.endswith("server._tools"):
        asked.git(folder, "rev-parse", "HEAD")
    elif module.endswith("runs._git"):
        asked.ask(folder, "rev-parse", "HEAD")
    else:
        asked.git(folder, "rev-parse", "HEAD")
    _held_no_key(out, keys)
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM",
               "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS", "GIT_NO_LAZY_FETCH", "GIT_NO_REPLACE_OBJECTS"}
    # A shell adds a few of its own (PWD, SHLVL, _); nothing else is there.
    assert sorted(set(_held(out)) - allowed - {"PWD", "OLDPWD", "SHLVL", "_", "__CF_USER_TEXT_ENCODING"}) == []


def test_the_team_containers_read_of_a_checkout_starts_git_with_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The team container's deploy reads a checkout with git too: the `git` it starts holds no
    key's value and not the keys folder's path."""
    team = Path(__file__).resolve().parents[2] / "team" / "src"
    monkeypatch.syspath_prepend(str(team))
    deploy = importlib.import_module("poisson_team.deploy")
    folder = _checkout(tmp_path)
    out = tmp_path / "seen-env.json"
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "git").write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n'
                              "exit 1\n", encoding="utf-8")
    (fake / "git").chmod(0o755)
    keys = _plant(monkeypatch, tmp_path)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    deploy.read_checkout(str(folder))
    _held_no_key(out, keys)


def test_no_part_of_the_lab_starts_git_but_through_the_one_module() -> None:
    """Every file of the package that starts a program named git does it through
    `poisson_labs._git`: no other file hands `git` to `subprocess` itself. The one exception is
    the open harness's `git rev-parse HEAD`, which stays written out in its own file, where it
    can be read as the only program the harness starts, and takes that module's environment."""
    import re

    package = Path(importlib.import_module("poisson_labs").__file__).resolve().parent
    harness = (package / "harness" / "setup.py").read_text(encoding="utf-8")
    assert harness.count("subprocess.run(") == 1 and "env=gits.environment()," in harness.split("subprocess.run(", 1)[1].split(")\n", 1)[0]
    starts = re.compile(r"""subprocess\.(?:run|Popen|call|check_call|check_output)\(\s*\[\s*(?:["']git["']|GIT\b|[a-z_.]*\.GIT\b)""")
    found = sorted(str(file.relative_to(package)) for file in package.rglob("*.py")
                   if file.name != "_git.py" and starts.search(file.read_text(encoding="utf-8")))
    assert found == ["harness/setup.py"]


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
    _held_no_key(out, keys)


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


def test_a_pins_check_does_not_import_the_checkouts_files_in_place_of_pythons_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A pin's check, which is said to spend nothing, starts a Python in the developer's
    folder. A file of that folder named like a module the check's own code imports (here `json`,
    and one named like the lab's package) is not imported by that Python: its own modules are."""
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    folder = tmp_path / "repo"
    folder.mkdir()
    out = tmp_path / "seen-by-shadow.txt"
    (folder / "json.py").write_text(SHADOW.format(out=str(out)), encoding="utf-8")
    (folder / "poisson_labs").mkdir()
    (folder / "poisson_labs" / "__init__.py").write_text(f"open({str(out)!r}, 'w').write('the lab, shadowed')\n", encoding="utf-8")
    pin = tmp_path / "pin"
    pin.mkdir()
    _plant(monkeypatch, tmp_path)
    said = pinjob.check_in(pin, folder)
    assert not out.exists(), "the check's own Python imported a file of the checkout"
    # The check itself ran, on the lab's own code: an empty pin folder does not hold.
    assert said["holds"] is False and "recording is not in" in str(said["message"]), said


def test_a_pins_check_is_started_with_no_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The Python a pin's check runs in is started with no key's value and not the keys
    folder's path, whatever the server holds: neither a variable shaped like a key, nor one the
    folder's setup file names for a host under another name."""
    pinjob = importlib.import_module("poisson_labs.server._pinjob")
    folder = tmp_path / "repo"
    folder.mkdir()
    (folder / "poisson.toml").write_text(
        '[system]\nname = "sr"\n\n[[hosts]]\nname = "orders"\nurl = "https://orders.example"\nlocation = "header"\n'
        'field = "X-Auth"\nformat = "{key}"\nenv = "SR_ORDERS_PASS"\n', encoding="utf-8")
    out = tmp_path / "seen-env.json"
    fake = tmp_path / "python-for-the-check"
    fake.write_text(f'#!/bin/sh\n"{sys.executable}" -I -c "import json,os;open(r\'{out}\',\'w\').write(json.dumps(dict(os.environ)))"\n',
                    encoding="utf-8")
    fake.chmod(0o755)
    keys = _plant(monkeypatch, tmp_path)
    monkeypatch.setenv("SR_ORDERS_PASS", PLANTED)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(["", ".", "relative", os.environ.get("PYTHONPATH", "")]))
    monkeypatch.setattr(sys, "executable", str(fake))
    pinjob.check_in(tmp_path / "pin", folder)
    env = _held(out)
    assert sorted(name for name, value in env.items() if value == PLANTED) == []
    assert sorted(name for name, value in env.items() if value == str(keys)) == []
    # No entry of its import path stands for the folder it runs in.
    assert all(os.path.isabs(entry) for entry in env.get("PYTHONPATH", "").split(os.pathsep) if entry or "PYTHONPATH" in env)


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
