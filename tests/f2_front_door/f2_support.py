"""What F2's tests share: the command tree and the reserved names as fixtures, the command's fixed
texts, a boxed-in project, the three ways the command is started, made-up installed packages, and
readers of `doctor`'s screen and of JSON output.

Nothing here imports `poisson_labs` at import time, so the tests collect before the package
exists. `conftest.py` imports it at the start of every test, so a missing package fails each test.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import pty
import re
import select
import shutil
import site
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.append(str(HERE.parent))                     # the tests' shared port picker
from lab_ports import TEST_PORT_VARIABLE, lab_port  # noqa: E402

SITE = str(HERE / "f2_site")
CALL = str(HERE / "f2_call.py")
FAKE_F7 = str(HERE / "f2_fake_downstream.py")
RESERVED_TABLE = HERE / "f2_reserved.md"

# --- the command tree (F2.1) ----------------------------------------------------------------------

Command = tuple[str, ...]

#: Every command with exactly its flags. `()` is `poisson` typed alone.
TREE: dict[Command, frozenset[str]] = {
    (): frozenset({"--help", "-h", "--version"}),
    ("version",): frozenset({"--json"}),
    ("doctor",): frozenset({"--json", "--dir"}),
    ("up",): frozenset({"--port", "--foreground"}),      # the local server
    ("down",): frozenset(),
    ("init",): frozenset({"--dir"}),                     # setup
    ("setup",): frozenset({"--dir"}),
    ("approve",): frozenset({"--cap"}),                # a plan held back for its cap names it
    ("github", "setup"): frozenset(),                    # the GitHub check
    ("github", "run"): frozenset(),
    ("open",): frozenset(),
    ("demo",): frozenset({"--work", "--no-open"}),       # the keyless demo, by its own first word
    ("look",): frozenset({"--demo", "--work", "--no-open"}),   # a read through a copy; `--demo` is `poisson demo`
    ("pin", "verify"): frozenset({"--path"}),            # a pinned test, run on both codes
    ("mcp",): frozenset({"--dir", "--setup"}),
    ("mcp", "install"): frozenset({"--for", "--here", "--repo", "--accept", "--repair", "--skill", "--dir"}),
}
COMMANDS: tuple[Command, ...] = tuple(c for c in TREE if c)
#: The first words, as the line for a word outside the tree lists them.
FIRST_WORDS = ("approve", "demo", "doctor", "down", "github", "init", "look", "mcp", "open", "pin", "setup", "up", "version")
#: `--help` and `-h` work after any command.
HELP_FLAGS = frozenset({"--help", "-h"})
FOR_WORDS = ("claude-code", "codex", "cursor", "generic")

#: The commands these tests can run with made-up installed packages. `mcp` and `mcp install`
#: are F6's and are run as the lab is built, with the real MCP SDK, F6 and F7.
OWN: tuple[Command, ...] = ((), ("version",), ("doctor",))
F6S: tuple[Command, ...] = (("mcp",), ("mcp", "install"))

# --- the reserved names, for a later release (F2.3, F2.5) -----------------------------------------

RESERVED_COMMANDS = ("login", "logout")
#: A reserved flag and the command it will belong to; `None` is every command.
RESERVED_FLAGS: dict[str, Command | None] = {
    "--address": ("mcp",),
    "--yes": None,
}
#: F2.3's own list, as the invariant writes it.
F2_3_NAMES = ("login", "logout")
#: F2.4's four words.
UNBUILT_WORDS = ("chat", "login", "dashboard", "Poisson Cloud")

_RESERVED_WORD = re.compile(
    r"(?<![A-Za-z0-9_-])(" + "|".join(RESERVED_COMMANDS) + r")(?![A-Za-z0-9_-])", re.IGNORECASE
)
_RESERVED_FLAG = re.compile(r"(?<![A-Za-z0-9_-])(--(?:address|yes))(?![A-Za-z0-9_-])")


def unbuilt(text: str) -> list[str]:
    """Every name of something unbuilt in a text (F2.4): a reserved command as a whole word
    that is not part of a flag (`--setup FILE` belongs to `poisson mcp` and stays), a reserved
    flag, or one of the four words."""
    found = [m.group(1).lower() for m in _RESERVED_WORD.finditer(text)]
    found += [m.group(1) for m in _RESERVED_FLAG.finditer(text)]
    found += [word for word in UNBUILT_WORDS if word.lower() in text.lower()]
    return found


def reserved_in_spec() -> tuple[set[str], dict[str, Command | None]]:
    """The reserved commands and flags read from the table in `f2_reserved.md`."""
    commands: set[str] = set()
    flags: dict[str, Command | None] = {}
    rows = [r for r in RESERVED_TABLE.read_text(encoding="utf-8").splitlines() if r.startswith("| `")]
    for row in rows:
        first_cell = row.split("|")[1]
        for name in re.findall(r"`([^`]+)`", first_cell):
            words = name.split()
            if words[0] != "poisson":
                assert words[0].startswith("--"), f"a reserved name is no command: {name}"
                flags[words[0]] = None
                continue
            at: Command = ()
            for word in words[1:]:
                if word.startswith("--"):
                    flags[word] = at
                elif (*at, word) in TREE:
                    at = (*at, word)
                elif word.islower():
                    commands.add(word)
                    break
    return commands, flags


# --- the fixed texts ------------------------------------------------------------------------------

BARS = "▁▃▆██▆▄▂▁▁▁▁"
ALONE_COMMANDS = (
    "  poisson mcp install --for claude-code    add the lab's tools to your coding agent",
    "  poisson doctor                           what is installed, and whether this folder is ready",
    "  poisson version                          the versions",
    "  poisson --help",
)
VERSION_KEYS = ("schema", "poisson_labs", "poisson_graph", "mcp", "python")
VERSION_SCHEMA = "poisson.cli.version/1"

NO_SUCH = "poisson: no such command. the commands are: approve, demo, doctor, down, github, init, look, mcp, open, pin, setup, up, version"


def no_command(word: str) -> str:
    return f'poisson: no command "{word}" in this version. the commands are: approve, doctor, down, github, init, look, mcp, open, pin, setup, up, version'


#: Words outside the tree that that line shows: 1 to 32 lowercase letters, digits or hyphens.
MADE_UP = ("chat", "frobnicate", "x", "a-b-c", "0", "run2", "serve", "a" * 32)
#: Words it does not show (F2.4).
NOT_SHOWN = {
    "capitals": "UP",
    "one capital": "Login",
    "33 letters": "a" * 33,
    "a space": "two words",
    "an underscore": "under_score",
    "a dot": "dot.ted",
    "a slash": "sl/ash",
    "a path": "../../etc/passwd",
    "a quote": 'qu"ote',
    "an accent": "naïve",
    "a tab": "tab\there",
    "a line break": "line\nbreak",
    "a colour code": "\x1b[31mred",
    "a variable": "$HOME",
    "nothing": "",
}

# --- doctor's screen ------------------------------------------------------------------------------

LABELS = (
    "poisson labs",
    "python",
    "poisson-graph",
    "mcp sdk",
    "git",
    "this folder",
    "poisson.toml",
    "this checkout",
    "accepted",
    "recorded runs",
    "coding agents",
)
READY = 'ready  ask your coding agent: "what\'s downstream of the file I just changed?"'
NOT_READY = "not ready"
NOT_FOUND_HERE = "not found here"
NOT_TOML = "found, could not be read as TOML"
NO_REPO_NAME = "no repo name yet · poisson mcp install --here NAME"
NOT_ACCEPTED = "not yet · poisson mcp install"
UNCHANGED = "unchanged since"
NO_RUNS = "none yet"
FOLDER_MISSING = "(folder missing)"
GIT_OLD = (
    "questions about files and parts by name work; uncommitted changes and pull requests need "
    "git 2.24 or later"
)
GIT_NO_PARTIAL = "a partial clone is not read on this git"
GIT_NOT_FOUND = "not found"

DOCTOR_SCHEMA = "poisson.cli.doctor/1"
#: `doctor --json`'s fields, in order.
DOCTOR_KEYS = (
    "schema",
    "ready",
    "poisson_labs",
    "python",
    "poisson_graph",
    "downstream",
    "mcp",
    "git",
    "server",
    "folder",
    "poisson_toml",
    "system",
    "here",
    "repos",
    "accepted_at",
    "changed_since",
    "recorded_runs",
    "coding_agents",
    "other_poisson_first",
)
TOML_STATES = ("found", "not_found", "unreadable")

#: A coding agent's word, its file under the project's top, and the entry install writes.
CLIENTS: dict[str, tuple[str, list[str]]] = {
    "claude-code": (".mcp.json", ["mcp"]),
    "cursor": (".cursor/mcp.json", ["mcp", "--dir", "${workspaceFolder}"]),
    "codex": (".codex/config.toml", ["mcp"]),
}

SETUP = """\
[system]
name = "cs-agents"
id = "cs-agents"

[depends.cs-agents]
kind = "agent"
repo = "cs-agents"
version_from = "git"
deploys = "branch"
tools = ["lookup_flight"]
calls = ["agent-model", "booking-service"]
cited = ["cs-agents:agent/tools.py:1"]

[depends.agent-model]
kind = "model"
names = ["gpt-4.1-mini"]
version_from = "measurement"
cited = ["cs-agents:agent/agents.py:1"]

[depends.booking-service]
kind = "service"
repo = "booking-service"
tools = ["book_seat"]
version_from = "git"
deploys = "branch"
cited = ["booking-service:app/routes.py:2"]

[[scenarios]]
id = "refund_request"
"""

ACCEPTED_AT = "2026-11-20T15:04:09Z"
ACCEPTED_ON_SCREEN = "2026-11-20 15:04 UTC"

#: The made-up installed versions of a default box. Odd numbers, so a version read from this
#: machine's own packages would show.
UPSTREAM = "0.7.4"
MCP = "2.6.1"
GIT = "2.48.1"

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def plain(text: str) -> str:
    """A text with its terminal colour codes taken out."""
    return _ANSI.sub("", text)


def lab_version() -> str:
    import poisson_labs

    return poisson_labs.__version__


def python_version() -> str:
    return platform.python_version()


def alone(version: str | None = None) -> list[str]:
    """The screen of `poisson` typed alone, without the bars."""
    return [f"poisson labs  {lab_version() if version is None else version}", "", *ALONE_COMMANDS]


def one_document(text: str) -> tuple[Any, list[str]]:
    """The one JSON document a text is (`--json`), with its keys in the order written."""
    start = len(text) - len(text.lstrip())
    pairs: list[list[tuple[str, Any]]] = []

    def keep(found: list[tuple[str, Any]]) -> dict[str, Any]:
        pairs.append(found)
        return dict(found)

    try:
        value, end = json.JSONDecoder(object_pairs_hook=keep).raw_decode(text, start)
    except json.JSONDecodeError as error:
        raise AssertionError(f"standard output is not a JSON document: {text!r}") from error
    assert text[end:].strip() == "", f"there is text after the JSON document: {text[end:]!r}"
    assert start == 0, "there is text before the JSON document"
    assert isinstance(value, dict), "the JSON document is not an object"
    return value, [key for key, _ in pairs[-1]]


def value(screen: str, label: str) -> str:
    """What `doctor`'s screen says on the line with this label (`label  value`)."""
    held = [line for line in plain(screen).splitlines() if re.match(re.escape(label) + r"\s{2,}\S", line)]
    assert len(held) == 1, f"doctor's screen has {len(held)} lines labelled {label!r}:\n{screen}"
    return held[0][len(label) :].strip()


def last_line(screen: str) -> str:
    lines = [line for line in plain(screen).splitlines() if line.strip()]
    assert lines, "nothing was printed"
    return lines[-1]


def ends_ready(screen: str) -> bool:
    last = last_line(screen)
    assert last == READY or last.startswith(NOT_READY), f"the last line is neither: {last!r}"
    return last == READY


# --- the three ways the command is started --------------------------------------------------------

FORMS = ("call", "script", "module")

#: What pip writes for the console script `poisson = poisson_labs.cli:main` (F1.3).
SCRIPT = """\
#!{python}
# -*- coding: utf-8 -*-
import re
import sys
from poisson_labs.cli import main
if __name__ == '__main__':
    sys.argv[0] = re.sub(r'(-script\\.pyw|\\.exe)?$', '', sys.argv[0])
    sys.exit(main())
"""


@dataclass(frozen=True)
class LabEnv:
    """A Python environment of the tests' own, in a temporary folder: its Python, and the
    `poisson` script in its script folder, as an install would leave them."""

    top: Path
    python: Path
    scripts: Path
    script: Path


def make_env(top: Path) -> LabEnv:
    made = subprocess.run(
        [sys.executable, "-m", "venv", "--without-pip", str(top)], capture_output=True, timeout=300
    )
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    top = top.resolve()
    scripts = top / "bin"
    python = scripts / "python"
    script = scripts / "poisson"
    script.write_text(SCRIPT.format(python=python), encoding="utf-8")
    script.chmod(0o755)
    return LabEnv(top, python, scripts, script)


def _outer_sites() -> str:
    """Where the tests' own Python finds its installed packages."""
    folders = list(site.getsitepackages())
    if site.ENABLE_USER_SITE:
        folders.append(site.getusersitepackages())
    return os.pathsep.join(folders)


@dataclass
class Ran:
    code: int
    out: str
    err: str

    @property
    def said(self) -> str:
        return self.out + self.err

    @property
    def lines(self) -> list[str]:
        return self.out.splitlines()


_DEFAULT: Any = object()


@dataclass
class Box:
    """One temporary folder holding everything the command can see: a home folder with a project
    in it, a PATH folder, a temporary folder, a folder outside the home folder, and the
    harness's own files, which are not the lab's and are left out of every comparison."""

    root: Path
    env: LabEnv
    home: Path = field(init=False)
    project: Path = field(init=False)
    bin: Path = field(init=False)
    tmp: Path = field(init=False)
    outside: Path = field(init=False)
    harness: Path = field(init=False)
    _world: Path | None = field(init=False, default=None)
    #: The port a server started in this box listens on, never 7878 (`lab_ports`).
    lab_port: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.root = self.root.resolve()
        self.lab_port = lab_port()
        for name in ("home", "bin", "tmp", "outside", "harness"):
            folder = self.root / name
            folder.mkdir()
            setattr(self, name, folder)
        self.project = self.home / "work" / "cs-agents"
        (self.project / ".git").mkdir(parents=True)
        self.world()
        self.git(GIT)

    # the harness's files

    @property
    def audit_file(self) -> Path:
        return self.harness / "audit.jsonl"

    @property
    def modules_file(self) -> Path:
        return self.harness / "modules.txt"

    @property
    def git_log(self) -> Path:
        return self.harness / "git.log"

    # what is installed

    def world(
        self, *, upstream: str | None = UPSTREAM, downstream: bool = True, mcp: str | None = MCP, **stage_5: Any
    ) -> None:
        """Make up what is installed: poisson-graph at a version (or not at all), with or
        without its downstream package, and the MCP SDK at a version (or not at all). And the
        four other tools, the demo, the lab's own metadata and its tested-with table, every one
        healthy unless `stage_5` says otherwise (`f2_one_install.fill`)."""
        folder = self.harness / "installed"
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()

        def package(dist: str, version: str, *modules: str) -> None:
            info = folder / f"{dist.replace('-', '_')}-{version}.dist-info"
            info.mkdir()
            (info / "METADATA").write_text(
                f"Metadata-Version: 2.1\nName: {dist}\nVersion: {version}\n", encoding="utf-8"
            )
            # A module is a folder, `poisson_graph/downstream` one under another; only the top
            # ones are top level.
            tops = [m for m in modules if "/" not in m]
            (info / "top_level.txt").write_text("".join(f"{m}\n" for m in tops), encoding="utf-8")
            (info / "RECORD").write_text("".join(f"{m}/__init__.py,,\n" for m in modules), encoding="utf-8")
            for module in modules:
                (folder / module).mkdir()
                (folder / module / "__init__.py").write_text("", encoding="utf-8")

        if upstream is not None:
            modules = ["poisson_graph"] + (["poisson_graph/downstream"] if downstream else [])
            package("poisson-graph", upstream, *modules)
        if mcp is not None:
            package("mcp", mcp, "mcp")
        self._world = folder
        import f2_one_install

        f2_one_install.fill(self, folder, upstream=upstream, **stage_5)

    def as_built(self) -> None:
        """Make nothing up: the command finds the packages this Python really has. For `mcp`
        and `mcp install`, which are F6's. Each tool this Python really has gets a stand-in
        script that answers with its real version."""
        self._world = None
        import f2_one_install

        f2_one_install.as_built(self)

    def git(self, version: str | None, *, line: str | None = None) -> None:
        """Put a `git` on PATH that prints one version line and notes each time it is run, or
        take it off PATH."""
        program = self.bin / "git"
        if version is None and line is None:
            program.unlink(missing_ok=True)
            return
        says = line if line is not None else f"git version {version}"
        program.write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{self.git_log}'\nprintf '%s\\n' '{says}'\n",
            encoding="utf-8",
        )
        program.chmod(0o755)

    def git_runs(self) -> list[str]:
        """The arguments of each run of the `git` on PATH, since the box was made."""
        if not self.git_log.exists():
            return []
        return self.git_log.read_text(encoding="utf-8").splitlines()

    # the project

    @property
    def setup_file(self) -> Path:
        return self.project / "poisson.toml"

    @property
    def record_file(self) -> Path:
        return self.project / ".poisson" / "lab" / "registration.json"

    @property
    def runs_file(self) -> Path:
        return self.project / ".poisson" / "upstream" / "layer.json"

    def setup(self, text: str = SETUP) -> Path:
        self.setup_file.write_text(text, encoding="utf-8")
        return self.setup_file

    def register(
        self,
        *,
        here: str | None = "cs-agents",
        repos: Mapping[str, str | Path] | None = None,
        accepted: str | None = "unchanged",
        at: str = ACCEPTED_AT,
    ) -> None:
        """Write the lab's record of this checkout as F7 keeps it. `accepted` is `unchanged`
        (the digest is the setup file's as it stands), `changed` (it is another file's), or
        `None` (never accepted)."""
        if accepted == "unchanged":
            sha: str | None = hashlib.sha256(self.setup_file.read_bytes()).hexdigest()
        elif accepted == "changed":
            sha = hashlib.sha256(self.setup_file.read_bytes() + b"\n# before an edit\n").hexdigest()
        else:
            sha = None
        folder = self.record_file.parent
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")
        doc = {
            "schema": "poisson.lab.registration/1",
            "here": here,
            "repos": {name: str(where) for name, where in (repos or {}).items()},
            "setup_sha256": sha,
            "accepted_at": None if sha is None else at,
            "written_by": "poisson-labs 0.1.0a1",
        }
        self.record_file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    def repo(self, name: str, *, under: Path | None = None, exists: bool = True) -> Path:
        """Another repo's folder on this machine, outside the home folder."""
        folder = (self.outside if under is None else under) / name
        if exists:
            folder.mkdir(parents=True, exist_ok=True)
        return folder

    def runs(self, text: str = '{"schema": "not opened"}\n') -> Path:
        folder = self.runs_file.parent
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".gitignore").write_text("*\n", encoding="utf-8")
        self.runs_file.write_text(text, encoding="utf-8")
        return self.runs_file

    def client(self, client: str, *, poisson: bool = True) -> Path:
        """Write a coding agent's project config holding another server, and the `poisson`
        server too unless told not to."""
        name, args = CLIENTS[client]
        file = self.project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        if client == "codex":
            text = '# kept by hand\n[mcp_servers.other]\ncommand = "other-server"\nargs = []\n'
            if poisson:
                text += '\n[mcp_servers.poisson]\ncommand = "poisson"\nargs = ["mcp"]\n'
        else:
            servers: dict[str, Any] = {"other": {"command": "other-server", "args": []}}
            if poisson:
                servers["poisson"] = {"command": "poisson", "args": args}
            text = json.dumps({"mcpServers": servers}, indent=2) + "\n"
        file.write_text(text, encoding="utf-8")
        return file

    # reading what happened

    def modules(self) -> list[str]:
        """The modules that were loaded when the last run ended."""
        assert self.modules_file.exists(), "the harness did not record the loaded modules"
        return self.modules_file.read_text(encoding="utf-8").splitlines()

    def audit(self, kind: str | None = None) -> list[dict[str, Any]]:
        """What the last run did, as `sitecustomize.py` recorded it, with paths made absolute.
        Events on the harness's own files and on the null device are left out."""
        out = []
        for line in self.audit_file.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            paths = [
                os.path.normpath(os.path.join(event["cwd"], arg))
                for arg in event["args"]
                if isinstance(arg, str)
            ]
            event["paths"] = paths
            if any(self.inside(self.harness, p) or p == os.devnull for p in paths):
                continue
            if event["kind"] in ("write", "read") and not paths:
                continue  # a descriptor that is already open, not a file
            if kind is None or event["kind"] == kind:
                out.append(event)
        return out

    def programs(self) -> list[list[str]]:
        """Each program the last run started, as its argument list. A shell command line is one
        string, which is how a test tells it from an argument list."""
        started = []
        for event in self.audit("program"):
            if event["event"] in ("subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn"):
                given = event["args"][1] if len(event["args"]) > 1 else None
                argv = [str(a) for a in given] if isinstance(given, list) else [str(given)]
                if event["event"] != "subprocess.Popen" and started and started[-1][1:] == argv[1:]:
                    continue  # how `subprocess` itself starts the program it was just asked for
                started.append(argv)
            else:
                started.append([event["event"], *(str(a) for a in event["args"])])
        return started

    @staticmethod
    def inside(folder: Path, path: str | Path) -> bool:
        real = os.path.realpath(path)
        top = os.path.realpath(folder)
        return real == top or real.startswith(top + os.sep)

    def picture(self) -> dict[str, tuple[str, str]]:
        """Every file, folder and link in the box but the harness's, with a digest of each
        file's bytes and each one's permission bits."""
        seen: dict[str, tuple[str, str]] = {}
        for top in (self.home, self.bin, self.tmp, self.outside):
            for at, dirs, files in os.walk(top):
                for name in (*dirs, *files):
                    path = Path(at) / name
                    key = str(path.relative_to(self.root))
                    mode = oct(path.lstat().st_mode)
                    if path.is_symlink():
                        seen[key] = ("link " + mode, os.readlink(path))
                    elif path.is_dir():
                        seen[key] = ("folder " + mode, "")
                    else:
                        try:
                            digest = hashlib.sha256(path.read_bytes()).hexdigest()
                        except PermissionError:
                            digest = "not readable"
                        seen[key] = ("file " + mode, digest)
        return seen

    # running the command

    def environ(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        env = {
            "HOME": str(self.home),
            "PATH": str(self.bin),
            "TMPDIR": str(self.tmp),
            "TERM": "xterm-256color",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTHONPATH": SITE,
            "F2_SITES": _outer_sites(),
            "F2_AUDIT": str(self.audit_file),
            "F2_MODULES": str(self.modules_file),
            TEST_PORT_VARIABLE: str(self.lab_port),
        }
        if "PYTHONPATH" in os.environ:  # how a checkout that is not installed is found
            env["PYTHONPATH"] = SITE + os.pathsep + os.environ["PYTHONPATH"]
        if self._world is not None:
            env["F2_WORLD"] = str(self._world)
            env["F2_F7"] = FAKE_F7
        env.update(extra or {})
        return env

    def stop_server(self) -> None:
        """Stop the local server a command in this box started, if one is running: nothing of a
        test is left listening."""
        if not (self.home / ".poisson" / "lab" / "service.address").exists():
            return
        env = {name: value for name, value in self.environ().items() if name not in ("F2_AUDIT", "F2_MODULES")}
        subprocess.run([str(self.env.python), "-m", "poisson_labs", "down"], env=env,  # noqa: S603
                       cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)

    def command(self, form: str, args: Sequence[str]) -> list[str]:
        python = str(self.env.python)
        if form == "call":
            return [python, CALL, *args]
        if form == "script":
            return [python, str(self.env.script), *args]
        assert form == "module", form
        return [python, "-m", "poisson_labs", *args]

    def run(
        self,
        *args: str,
        form: str = "call",
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        terminal: bool = False,
    ) -> Ran:
        """The lab's command, run to its end in a child process: `main(ARGS)`, the
        `poisson` script, or `python -m poisson_labs`. With `terminal`, standard output is a
        terminal."""
        for file in (self.audit_file, self.modules_file):
            file.unlink(missing_ok=True)
        self.audit_file.write_text("", encoding="utf-8")
        command = self.command(form, args)
        where = str(self.project if cwd is None else cwd)
        if terminal:
            return self._on_a_terminal(command, where, self.environ(env))
        done = subprocess.run(
            command,
            cwd=where,
            env=self.environ(env),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=120,
        )
        return Ran(done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8"))

    def _on_a_terminal(self, command: list[str], cwd: str, env: dict[str, str]) -> Ran:
        master, slave = pty.openpty()
        err_file = self.harness / "stderr.txt"
        read = b""
        try:
            with err_file.open("wb") as err:
                child = subprocess.Popen(
                    command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=slave, stderr=err
                )
                quiet = 0
                while quiet < 3:
                    ready, _, _ = select.select([master], [], [], 0.1)
                    if ready:
                        read += os.read(master, 65536)
                        quiet = 0
                    elif child.poll() is not None:
                        quiet += 1
                code = child.wait(timeout=120)
        finally:
            os.close(slave)
            os.close(master)
        out = read.decode("utf-8").replace("\r\n", "\n")
        return Ran(code, out, err_file.read_text(encoding="utf-8"))

    def doctor(self, *args: str, **how: Any) -> Ran:
        return self.run("doctor", *args, **how)

    def facts(self, *args: str, **how: Any) -> dict[str, Any]:
        """`doctor --json`'s document."""
        ran = self.run("doctor", "--json", *args, **how)
        doc, _ = one_document(ran.out)
        return doc


# --- the folders doctor is run in ------------------------------------------------------------------

BROKEN_SETUP = '[system]\nname = "F2MARK-in-a-broken-file\n[depends\n'


def _installed(box: Box) -> None:
    box.setup()
    box.register(
        repos={
            "booking-service": box.repo("booking-service"),
            "pricing-service": box.repo("pricing-service"),
        }
    )
    box.runs()
    for client in CLIENTS:
        box.client(client)


def _scene(*steps: Any) -> Any:
    def make(box: Box) -> None:
        for step in steps:
            step(box)

    return make


#: A folder `doctor` may be run in, by name, with whether it is ready when nothing has failed
#: (ready when a setup file was found and read as TOML; nothing else enters it).
SCENES: dict[str, tuple[Any, bool]] = {
    "an empty folder": (_scene(), False),
    "a setup file and nothing else": (_scene(lambda b: b.setup()), True),
    "a setup file that is not TOML": (_scene(lambda b: b.setup(BROKEN_SETUP)), False),
    "accepted, with no repo name": (_scene(lambda b: b.setup(), lambda b: b.register(here=None)), True),
    "accepted and changed since": (_scene(lambda b: b.setup(), lambda b: b.register(accepted="changed")), True),
    "a record and no accept": (_scene(lambda b: b.setup(), lambda b: b.register(accepted=None)), True),
    "a repo whose folder is gone": (
        _scene(
            lambda b: b.setup(),
            lambda b: b.register(repos={"booking-service": b.repo("booking-service", exists=False)}),
        ),
        True,
    ),
    "recorded runs and no record": (_scene(lambda b: b.setup(), lambda b: b.runs()), True),
    "one coding agent": (_scene(lambda b: b.setup(), lambda b: b.register(), lambda b: b.client("cursor")), True),
    "installed": (_installed, True),
    "installed, with no git": (_scene(_installed, lambda b: b.git(None)), True),
    "installed, with an old git": (_scene(_installed, lambda b: b.git("2.20.1")), True),
}

#: What is installed, by name, with whether `doctor` finds a failure (exit 1).
WORLDS: dict[str, tuple[dict[str, Any], bool]] = {
    "everything installed": ({}, False),
    "mcp sdk 2.0.0": ({"mcp": "2.0.0"}, False),
    "mcp sdk 2.3.0": ({"mcp": "2.3.0"}, False),
    "mcp sdk 2.99.1": ({"mcp": "2.99.1"}, False),
    "poisson-graph 0.1.0": ({"upstream": "0.1.0"}, False),
    "no poisson-graph": ({"upstream": None}, True),
    "poisson-graph without its downstream package": ({"downstream": False}, True),
    "no mcp sdk": ({"mcp": None}, True),
    "mcp sdk 1.27.0": ({"mcp": "1.27.0"}, True),
    "mcp sdk 3.0.0": ({"mcp": "3.0.0"}, True),
    "mcp sdk 0.9.2": ({"mcp": "0.9.2"}, True),
    "mcp sdk 20.1.0": ({"mcp": "20.1.0"}, True),
    "nothing installed": ({"upstream": None, "mcp": None}, True),
}


# --- the argument lists of these tests (F2.8) -----------------------------------------------------

HELPS: tuple[tuple[str, ...], ...] = tuple((*command, flag) for command in TREE for flag in ("--help", "-h"))

#: A command line that is wrong (exit 2), by what is wrong with it. Run with made-up packages.
WRONG_OWN: dict[str, tuple[str, ...]] = {
    "an unknown flag, typed alone": ("--bogus",),
    "an unknown short flag": ("-x",),
    "--json typed alone": ("--json",),
    "--dir typed alone": ("--dir", "."),
    "version with an unknown flag": ("version", "--bogus"),
    "version with a word after it": ("version", "extra"),
    "version with --dir": ("version", "--dir", "."),
    "--version with a word after it": ("--version", "extra"),
    "doctor with an unknown flag": ("doctor", "--bogus"),
    "doctor with a word after it": ("doctor", "extra"),
    "doctor --dir with no value": ("doctor", "--dir"),
    "doctor --json --dir with no value": ("doctor", "--json", "--dir"),
    "doctor with --setup": ("doctor", "--setup", "poisson.toml"),
    "doctor with --for": ("doctor", "--for", "claude-code"),
}
#: The same for F6's two commands, run as the lab is built.
WRONG_F6: dict[str, tuple[str, ...]] = {
    "mcp with an unknown flag": ("mcp", "--bogus"),
    "mcp --dir with no value": ("mcp", "--dir"),
    "mcp --setup with no value": ("mcp", "--setup"),
    "mcp with --json": ("mcp", "--json"),
    "mcp with --for": ("mcp", "--for", "claude-code"),
    "mcp install with an unknown flag": ("mcp", "install", "--for", "generic", "--bogus"),
    "mcp install --for with no value": ("mcp", "install", "--for"),
    "mcp install --for with a word outside the four": ("mcp", "install", "--for", "vim"),
    "mcp install --here with no value": ("mcp", "install", "--for", "generic", "--here"),
    "mcp install --repo with no value": ("mcp", "install", "--for", "generic", "--repo"),
    "mcp install with --json": ("mcp", "install", "--for", "generic", "--json"),
    "mcp install with --setup": ("mcp", "install", "--for", "generic", "--setup", "poisson.toml"),
    "mcp install with a word after it": ("mcp", "install", "extra", "--for", "generic"),
}

#: A shortened word or flag (F2.6), for words and flags alike.
PREFIX_OWN: tuple[tuple[str, ...], ...] = (
    ("doc",),
    ("ver",),
    ("d",),
    ("doct",),
    ("versio",),
    ("mc",),
    ("--ver",),
    ("--versio",),
    ("--hel",),
    ("--he",),
    ("version", "--js"),
    ("version", "--jso"),
    ("doctor", "--js"),
    ("doctor", "--di", "."),
)
PREFIX_F6: tuple[tuple[str, ...], ...] = (
    ("mcp", "inst"),
    ("mcp", "i"),
    ("mcp", "instal"),
    ("mcp", "--di", "."),
    ("mcp", "--set", "poisson.toml"),
    ("mcp", "install", "--fo", "generic"),
    ("mcp", "install", "--for", "generic", "--acc"),
    ("mcp", "install", "--for", "generic", "--he", "cs-agents"),
)
#: A word that is like a command and is not one.
ALIKE: tuple[tuple[str, ...], ...] = (
    ("Doctor",),
    ("VERSION",),
    ("docter",),
    ("doctors",),
    ("versions",),
    ("mcps",),
    ("mcp", "Install"),
    ("mcp", "installs"),
)

#: What follows a word outside the tree changes nothing (F2.3).
AFTER_A_WORD: tuple[tuple[str, ...], ...] = (
    ("logout", "--help"),
    ("login", "-h"),
    ("login", "--port", "8000"),
    ("chat", "hello", "there"),
    ("logout", "--yes"),
    ("login", "setup"),
    ("logout", "plan-1"),
    ("login", "result.json"),
    ("logout", "--json"),
    ("logout", "version"),
)

RESERVED_FLAG_LINES: dict[str, tuple[str, ...]] = {
    "--yes typed alone": ("--yes",),
    "version --yes": ("version", "--yes"),
    "version --json --yes": ("version", "--json", "--yes"),
    "doctor --yes": ("doctor", "--yes"),
    "doctor --json --yes": ("doctor", "--json", "--yes"),
}
RESERVED_FLAG_LINES_F6: dict[str, tuple[str, ...]] = {
    "mcp --yes": ("mcp", "--yes"),
    "mcp install --yes": ("mcp", "install", "--for", "claude-code", "--yes"),
    "mcp install --accept --yes": ("mcp", "install", "--accept", "--yes"),
    "mcp --address": ("mcp", "--address", "http://127.0.0.1:9"),
    "mcp --address with no value": ("mcp", "--address"),
}

#: Every argument list of these tests that runs to its end with nothing set up, with whether it
#: is F6's (run as the lab is built). F2.8 runs each as the script and as `python -m`.
EVERY_LINE: list[tuple[tuple[str, ...], bool]] = [
    *[((), False), (("version",), False), (("--version",), False), (("version", "--json"), False)],
    *[(("doctor",), False), (("doctor", "--json"), False), (("doctor", "--dir", "."), False)],
    *[(line, line[0] == "mcp") for line in HELPS],
    *[((word,), False) for word in (*RESERVED_COMMANDS, *MADE_UP, *NOT_SHOWN.values())],
    *[(line, False) for line in AFTER_A_WORD],
    *[(line, False) for line in (*WRONG_OWN.values(), *PREFIX_OWN, *RESERVED_FLAG_LINES.values())],
    *[(line, line[0] == "mcp") for line in ALIKE],
    *[(line, True) for line in (*WRONG_F6.values(), *PREFIX_F6, *RESERVED_FLAG_LINES_F6.values())],
]


def line_id(line: Sequence[str]) -> str:
    return "poisson " + " ".join(repr(a) if (not a or not a.isprintable() or " " in a) else a for a in line)

# --- the one install: the five tool words, and what `doctor` and `version` gain -------------------
#
# Each value above is the one the frozen tests read; the one install's part is added here, so
# nothing above this line moved.

#: Each hands every word after it to that tool's own script (F2.40, F2.45).
TOOL_WORDS = ("prove", "trace", "tasks", "break", "graph")
#: `results` is the lab's own: `poisson results preview NAME` and `poisson results format` print a
#: result record and its format (tests/f0_server/test_f0_results_command.py holds what they do).
RESULTS_WORD = "results"
FIRST_WORDS = tuple(sorted({*FIRST_WORDS, *TOOL_WORDS, RESULTS_WORD}))
NO_SUCH = f"poisson: no such command. the commands are: {', '.join(FIRST_WORDS)}"


def no_command(word: str) -> str:  # noqa: F811 - the one install's line, in place of the one above
    return f'poisson: no command "{word}" in this version. the commands are: {", ".join(FIRST_WORDS)}'
#: 22 fields: the 19 above, then these three.
DOCTOR_KEYS = (*DOCTOR_KEYS, "tools", "demo", "installer")
#: One key for each new requirement.
VERSION_KEYS = (*VERSION_KEYS, "poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break", "poisson_labs_demo")
