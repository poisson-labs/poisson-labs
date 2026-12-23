"""What F4's tests share: the chat's fixed text, a boxed-in machine, the three ways the chat is
run (lines into a pipe, lines typed at a terminal with the output piped, and a whole
pseudo-terminal), the stand-ins' scripts and records, and readers of what the chat printed and
of the files it kept.

Nothing here imports `poisson_labs` at import time, so the tests collect before the chat
exists. `conftest.py` imports it at the start of every test, so a test fails plainly where the
chat is missing.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pty
import re
import select
import shutil
import signal
import site
import stat
import struct
import subprocess
import sys
import termios
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from f4_screen import Cell, Screen

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.append(str(HERE.parent))                     # the tests' shared port picker
from lab_ports import TEST_PORT_VARIABLE, lab_port  # noqa: E402

SITE = str(HERE / "f4_site")
CALL = str(HERE / "f4_call.py")
WORDS = str(HERE / "f4_words.py")
MODEL = str(HERE / "f4_model.py")
F7_HOOK = str(HERE / "f4_downstream.py")

MARK = "F4MARK"

# --- the commands ---------------------------------------------------------------------------------

#: The chat's first six commands, in the menu's order, each with its one line in the menu.
ONE_LINES: dict[str, str] = {
    "/downstream": "what a change can reach",
    "/model": "which model words the answers, and switching",
    "/learn": "the first level of teaching",
    "/doctor": "what is installed, and whether this folder is ready",
    "/help": "the commands and the keys",
    "/exit": "leave the chat",
}
LISTED: tuple[str, ...] = tuple(ONE_LINES)
#: The chat's other commands. None is listed, named or answered while only the first six are.
LATER: dict[str, int | str] = {
    "/runs": 3,
    "/map": 3,
    "/open": 3,
    "/cloud": 3,
    "/verdict": 4,
    "/where": 4,
    "/stats": 4,
    "/plan": 6,
    "/setup": 6,
    "/keys": 6,
    "/login": 7,
    "/history": "when C3 is live",
}
#: The first six commands a model may name. `/learn` in its bare form only.
MAY_NAME: tuple[str, ...] = ("/downstream", "/learn", "/doctor", "/help")
#: The keys `/help` names.
KEYS: tuple[str, ...] = ("Enter", "Esc", "Ctrl-C", "Ctrl-D", "Up", "Down", "Ctrl-R")

NO_SUCH = "no such command. type / for the commands."
CTRL_C_AGAIN = "press Ctrl-C again to leave"
KEY_NOT_KEPT = "[a line holding a key was not kept]"
LEARNED = "learned 1 of 1 · /learn shows the track"
#: The first run's three steps, each header with its count.
SETUP_HEADER = "setup 1 of 3 · the model"
KEYS_HEADER = "setup 2 of 3 · keys"
REPO_HEADER = "setup 3 of 3 · the repo"
SETUP_HEADERS = (SETUP_HEADER, KEYS_HEADER, REPO_HEADER)
#: The dim line a first run prints when it started the lab's local server.
SERVER_STARTED = re.compile(r"started the local server at localhost:\d+")
#: What the same line goes on to say: the server outlives the chat, and what stops it.
SERVER_STAYS = "it keeps running after the chat closes; poisson down stops it."


def no_command(word: str) -> str:
    """The line for a command that is not listed. `word` is given with its slash."""
    return f'no command "{word}" in this version. type / for the commands.'


#: The later commands the lab's local server answers. In the folder of a system whose server is
#: not running they are commands of this version all the same, and the chat says what to start.
SERVED = ("/cloud", "/verdict", "/where", "/stats", "/plan", "/setup", "/keys", "/fixcheck", "/pin", "/pins")


def not_running(word: str) -> str:
    """The line for a command the local server answers, while none is running."""
    return f"{word} needs the lab's local server, which is not running. run poisson up, then type it again."


def with_no_server(word: str) -> str:
    """The line for a later command, in the folder of a system whose server is not running."""
    return not_running(word) if word in SERVED else no_command(word)


# --- the closest command without a model ----------------------------------------------------------

CLOSEST: tuple[tuple[tuple[str, ...], str], ...] = (
    (("downstream", "reach", "reaches", "affect", "affects", "touch", "touches", "depend", "depends", "impact"), "/downstream"),
    (("worse", "better", "verdict", "regress", "regressed", "change", "changed", "broke", "improve", "improved"), "/verdict"),
    (("die", "dies", "died", "fail", "fails", "failing", "end", "ended", "where", "step"), "/where"),
    (("run", "runs", "running", "baseline", "simulate", "compare", "plan", "cost"), "/plan"),
    (("setup", "set", "config", "toml", "behind"), "/setup"),
    (("map", "part", "parts", "graph"), "/map"),
    (("model", "ollama", "qwen", "api", "key"), "/model"),
    (("learn", "teach", "how", "what"), "/learn"),
)


def closest(words: Iterable[str], listed: Sequence[str] = LISTED) -> str:
    """The command the closest-command table gives a line holding these whole lowercase words,
    when only `listed` are listed: the first row that matches and whose command is listed, else
    `/help`."""
    held = set(words)
    for row, command in CLOSEST:
        if held & set(row) and command in listed:
            return command
    return "/help"


# --- the banner -----------------------------------------------------------------------------------

BARS = "▁▃▆██▆▄▂▁▁▁▁"
COBALT = (42, 77, 208)
#: The fish's ten pixel rows.
FISH = (
    ".......##.......",
    "......####......",
    "...##########...",
    "..############..",
    ".##ww######ww##.",
    ".##wp######pw##.",
    ".######ss######.",
    "#.####smms####.#",
    "##.####ss####.##",
    "....ssssssss....",
)
#: The same with the eyes closed: whites and pupils to body.
FISH_BLINKED = tuple(row.replace("w", "#").replace("p", "#") for row in FISH)
FISH_COLOURS: dict[str, tuple[int, int, int] | None] = {
    "#": (42, 77, 208),
    "s": (91, 130, 246),
    "w": (245, 244, 240),
    "p": (18, 18, 18),
    "m": (245, 244, 240),
    ".": None,
}
TOOLS = ("prove", "trace", "tasks", "break", "graph")
_LEVELS = (0, 95, 135, 175, 215, 255)


def cube(rgb: tuple[int, int, int]) -> int:
    """The 256-colour palette's colour cube entry nearest a colour, by the smallest sum of
    squared differences."""
    best = min(
        ((r, g, b) for r in range(6) for g in range(6) for b in range(6)),
        key=lambda at: sum((_LEVELS[i] - want) ** 2 for i, want in zip(at, rgb, strict=True)),
    )
    return 16 + 36 * best[0] + 6 * best[1] + best[2]


def shown_as(rgb: tuple[int, int, int] | None, colours: str) -> tuple[object, ...] | None:
    """How the screen records a colour on a terminal that takes `truecolor` or `256` colours."""
    if rgb is None:
        return None
    return ("rgb", *rgb) if colours == "truecolor" else ("cube", cube(rgb))


def pixels(cell: Cell) -> tuple[object, object]:
    """The top and the bottom pixel a half block draws."""
    fg, bg = (cell.look.bg, cell.look.fg) if cell.look.reverse else (cell.look.fg, cell.look.bg)
    if cell.ch == "▀":
        return fg, bg
    if cell.ch == "▄":
        return bg, fg
    if cell.ch == "█":
        return fg, fg
    if cell.ch in (" ", ""):
        return bg, bg
    return ("not a half block", cell.ch), ("not a half block", cell.ch)


def fish_at(rows: Sequence[Sequence[Cell]], left: int, colours: str) -> str | None:
    """Which fish the five rows starting at column `left` draw, cell for cell and colour for
    colour: `open`, `blinked`, or `None` when they are neither."""
    seen = []
    for row in rows[:5]:
        cells = list(row[left : left + 16])
        cells += [Cell()] * (16 - len(cells))
        seen.append([pixels(cell) for cell in cells])
    for name, drawing in (("open", FISH), ("blinked", FISH_BLINKED)):
        want = [
            [(shown_as(FISH_COLOURS[drawing[2 * r][c]], colours), shown_as(FISH_COLOURS[drawing[2 * r + 1][c]], colours)) for c in range(16)]
            for r in range(5)
        ]
        if seen == want:
            return name
    return None


def fish_left(rows: Sequence[Sequence[Cell]]) -> int | None:
    """The column the fish starts at: the leftmost cell drawn in its fourth row, whose first
    pixel is body."""
    if len(rows) < 5:
        return None
    for at, cell in enumerate(rows[3]):
        if not cell.blank:
            return at
    return None


# --- reading what was printed --------------------------------------------------------------------

_SLASH = re.compile(r"(?<![\w./~-])(/[a-z][a-z-]*[a-z])(?![\w/-]|\.\w)")
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]")
#: What the chat's later commands bring, as a person would read it (F4.6, F4.16).
NOT_YET = (
    "Poisson Cloud",
    "dashboard",
    "local server",
    "localhost:7878",
    "coming soon",
    "sign in",
    "signed in",
)
#: The front door's reserved commands. `approve`, `init` and `setup` are built, so not among them.
_RESERVED = re.compile(r"\bpoisson (up|down|login|logout|github|open)\b")


def slash_words(text: str) -> list[str]:
    """Every slash command a text names."""
    return _SLASH.findall(text)


#: `poisson doctor`'s row for the local server, which `/doctor` prints line for line (F4.30).
_DOCTORS_SERVER_ROW = re.compile(r"\s*local server\s{2,}\S")


def unlisted(text: str) -> list[str]:
    """Everything in a text that the chat with its first six commands may not name (F4.16): a
    slash command that is not listed, a command of the front door that is still reserved, a
    thing of the chat's later commands.

    Doctor's one row for the local server is passed over, since `/doctor` is held to `poisson
    doctor`'s lines (F4.30) and doctor has that row. Every other line is read."""
    text = "\n".join(line for line in text.splitlines() if not _DOCTORS_SERVER_ROW.match(line))
    found = [word for word in slash_words(text) if word not in LISTED]
    found += [m.group(0) for m in _RESERVED.finditer(text)]
    found += [phrase for phrase in NOT_YET if phrase.lower() in text.lower()]
    return found


def controls(text: str) -> list[str]:
    """Every control character in a text but the line break."""
    return _CONTROL.findall(text)


def in_order(text: str, marks: Sequence[str]) -> None:
    """Each mark is in the text, each after the one before it."""
    at = 0
    for mark in marks:
        found = text.find(mark, at)
        assert found >= 0, f"{mark!r} is not printed, or not after the facts before it:\n{text}"
        at = found + len(mark)


def one_line(text: str, holds: str) -> str:
    """The one line of a text that holds this."""
    lines = [line for line in text.splitlines() if holds in line]
    assert len(lines) == 1, f"{len(lines)} lines hold {holds!r}:\n{text}"
    return lines[0]


def squeeze(text: str) -> str:
    """A text with each run of spaces and line breaks made one space: what it says, whatever
    width it was wrapped at."""
    return " ".join(text.split())


def row_values(lines: Sequence[str], label: str) -> list[str]:
    """A data row's values, as F5 lays them out: the label on the first printed row only, one
    value to a row, the rest under the first value."""
    start = next((i for i, line in enumerate(lines) if re.match(rf"\s*{re.escape(label)}\s{{2,}}\S", line)), None)
    assert start is not None, f"no row labelled {label!r} in:\n" + "\n".join(lines)
    first = lines[start]
    column = re.match(rf"\s*{re.escape(label)}\s+", first).end()  # type: ignore[union-attr]
    values = [first[column:].rstrip()]
    for line in lines[start + 1 :]:
        if len(line) - len(line.lstrip()) == column and line.strip():
            values.append(line.strip())
        else:
            break
    return values


def after_home(text: str) -> str:
    """What a session printed after the home prompt's two lines (F4.31): its answers."""
    lines = text.splitlines()
    at = next((i for i, line in enumerate(lines) if line.startswith("this folder  ")), None)
    assert at is not None and len(lines) > at + 1, "the home prompt's lines were not printed:\n" + text
    return "\n".join(lines[at + 2 :])


def said(text: str) -> list[str]:
    """The lines of a text that say something."""
    return [line.strip() for line in text.splitlines() if line.strip()]


def lab_version() -> str:
    import poisson_labs

    return poisson_labs.__version__


# --- made-up results of F7, for `Box.f7` ----------------------------------------------------------

HEADLINE = "This file reaches 1 agent, 2 tools and 3 of 8 scenarios: 1 reached, 1 not seen in recorded runs, 1 not known."
SENTENCES = (
    "1 scenario reaches a changed part in recorded runs.",
    "1 scenario has recorded runs, and none of them reached a changed part.",
    "For 1 scenario too few runs have been recorded to say (fewer than 30).",
    "poisson.toml has not been accepted on this machine.",
)
RAN = (
    "poisson-graph downstream --file prompts/refunds.md --setup poisson.toml "
    "--environment local --as-of 1970-01-01T00:00:00Z --no-layer --min-runs 30"
)
NO_SETUP = "There is no poisson.toml in this project, so there is no map to answer from."
HERE_COMMAND = "poisson mcp install --here NAME"


def answered(**over: Any) -> dict[str, Any]:
    """An entry for `Box.f7`: an answer of F7's, with made-up sentences and names."""
    told: dict[str, Any] = {
        "whole": True,
        "headline": HEADLINE,
        "lines": [{"sentence": sentence} for sentence in SENTENCES],
        "lists": {
            "changed": {"items": [{"node": "refunds-prompt", "status": "connected"}]},
            "reaches": {"items": [{"node": "cs-agents", "kind": "agent"}, {"node": "lookup_flight", "kind": "tool"}]},
            "scenarios": {
                "items": [
                    {"scenario": "refund_request", "outcome": "reached", "reason": "observed", "runs": 24, "reaching": 9},
                    {"scenario": "seat_change", "outcome": "not_seen", "reason": "observed", "runs": 31, "reaching": 0},
                    {"scenario": "lost_bag", "outcome": "unknown", "reason": "too_few_runs", "runs": None, "reaching": None},
                ]
            },
        },
        "ran": RAN,
    }
    told.update(over)
    return {"answered": told}


def refused(**over: Any) -> dict[str, Any]:
    """An entry for `Box.f7`: a refusal of F7's."""
    told: dict[str, Any] = {
        "error": "refused",
        "reason": "repo_unknown",
        "sentence": (
            "Poisson does not know which repo this checkout is, so it will not answer from the "
            "working tree or a pull request. It does not guess from a folder's name."
        ),
        "next": HERE_COMMAND,
        "library": "RepoError: repo_unknown",
        "ran": "poisson-graph downstream --working-tree --setup poisson.toml --environment local",
    }
    told.update(over)
    return {"refused": told}


# --- the environment the command is run in --------------------------------------------------------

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
    script: Path


def make_env(top: Path) -> LabEnv:
    made = subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(top)], capture_output=True, timeout=300)
    assert made.returncode == 0, made.stderr.decode("utf-8", "replace")
    top = top.resolve()
    python = top / "bin" / "python"
    script = top / "bin" / "poisson"
    script.write_text(SCRIPT.format(python=python), encoding="utf-8")
    script.chmod(0o755)
    return LabEnv(top, python, script)


def _outer_sites() -> str:
    folders = list(site.getsitepackages())
    if site.ENABLE_USER_SITE:
        folders.append(site.getusersitepackages())
    return os.pathsep.join(folders)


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

GIT = "2.48.1"
FIRST_RUN_SCHEMA = "poisson.chat.first_run/1"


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


@dataclass
class Box:
    """One temporary folder holding everything the chat can see: a home folder with a project in
    it, a PATH folder, a temporary folder, a state folder, a folder outside the home folder, and
    the harness's own files, which are not the lab's and are left out of every comparison."""

    root: Path
    env: LabEnv
    home: Path = field(init=False)
    project: Path = field(init=False)
    bin: Path = field(init=False)
    tmp: Path = field(init=False)
    outside: Path = field(init=False)
    harness: Path = field(init=False)
    xdg: Path = field(init=False)
    _model: bool = field(init=False, default=False)
    _f7: bool = field(init=False, default=True)
    _tools: Path | None = field(init=False, default=None)
    #: The port a server started in this box listens on, never 7878 (`lab_ports`).
    lab_port: int = field(init=False, default=0)

    def __post_init__(self) -> None:
        self.root = self.root.resolve()
        self.lab_port = lab_port()
        for name in ("home", "bin", "tmp", "outside", "harness", "xdg"):
            folder = self.root / name
            folder.mkdir()
            setattr(self, name, folder)
        self.project = self.home / "work" / "cs-agents"
        (self.project / ".git").mkdir(parents=True)
        self.git(GIT)
        self.tools()
        # The two provider packages, importable and empty, so a chat that loads one is seen to.
        for name in ("anthropic", "openai"):
            (self.harness / "extras" / name).mkdir(parents=True)
            (self.harness / "extras" / name / "__init__.py").write_text("", encoding="utf-8")

    # the harness's files

    @property
    def audit_file(self) -> Path:
        return self.harness / "audit.jsonl"

    @property
    def modules_file(self) -> Path:
        return self.harness / "modules.txt"

    @property
    def model_log(self) -> Path:
        return self.harness / "model.jsonl"

    @property
    def f7_log(self) -> Path:
        return self.harness / "f7.jsonl"

    @property
    def dwn1_log(self) -> Path:
        return self.harness / "dwn1.jsonl"

    # the project

    def setup(self, text: str = SETUP, *, at: Path | None = None) -> Path:
        file = (self.project if at is None else at) / "poisson.toml"
        file.write_text(text, encoding="utf-8")
        return file

    def file(self, name: str, text: str = "made up\n", *, at: Path | None = None) -> Path:
        path = (self.project if at is None else at) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def git(self, version: str | None) -> None:
        """Put a `git` on PATH that prints one version line and notes each time it is run."""
        program = self.bin / "git"
        if version is None:
            program.unlink(missing_ok=True)
            return
        program.write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{self.harness / 'git.log'}'\nprintf '%s\\n' 'git version {version}'\n",
            encoding="utf-8",
        )
        program.chmod(0o755)

    def git_runs(self) -> list[str]:
        log = self.harness / "git.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    # what is installed

    def tools(self, **versions: str) -> None:
        """Make up which of Prove, Trace, Tasks, Break and Graph are installed, each at a version:
        `box.tools(prove="0.5.0", trace="0.1.0")`. With none named, none is installed."""
        folder = self.harness / "tools"
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        for tool, version in versions.items():
            assert tool in TOOLS, tool
            info = folder / f"poisson_{tool}-{version}.dist-info"
            info.mkdir()
            (info / "METADATA").write_text(
                f"Metadata-Version: 2.1\nName: poisson-{tool}\nVersion: {version}\n", encoding="utf-8"
            )
            (info / "top_level.txt").write_text(f"poisson_{tool}\n", encoding="utf-8")
            (info / "RECORD").write_text(f"poisson_{tool}/__init__.py,,\n", encoding="utf-8")
            (folder / f"poisson_{tool}").mkdir()
            (folder / f"poisson_{tool}" / "__init__.py").write_text("", encoding="utf-8")
        self._tools = folder

    # the stand-ins

    def model(
        self,
        *,
        route: Sequence[Mapping[str, Any]] = (),
        word: Sequence[Mapping[str, Any]] = (),
        name: str = "stand-in-4b",
        where: str = "on this machine",
    ) -> None:
        """Put a model in use: the stand-in, answering from these scripts (`f4_model.py`)."""
        script = {"name": name, "where": where, "route": list(route), "word": list(word)}
        (self.harness / "model-script.json").write_text(json.dumps(script), encoding="utf-8")
        self._model = True

    def no_model(self) -> None:
        self._model = False

    def model_asked(self, what: str | None = None) -> list[dict[str, Any]]:
        """What was asked of the stand-in for F8 in the last run: `choose`, `route`, `word`,
        `pull`, `command`, `first_run_step`, `doctor_lines`, `home_line`."""
        if not self.model_log.exists():
            return []
        lines = [json.loads(line) for line in self.model_log.read_text(encoding="utf-8").splitlines()]
        return [line for line in lines if what is None or line["what"] == what]

    def f7(self, *entries: Any) -> None:
        """What F7's `answer` gives in the next run, call by call (`f4_downstream.py`)."""
        (self.harness / "f7-script.json").write_text(json.dumps(list(entries)), encoding="utf-8")

    def f7_asked(self) -> list[dict[str, Any]]:
        """Each call of F7's `answer` in the last run, with its arguments."""
        if not self.f7_log.exists():
            return []
        return [json.loads(line) for line in self.f7_log.read_text(encoding="utf-8").splitlines()]

    def dwn1_asked(self) -> list[dict[str, Any]]:
        """Each call of poisson-graph's downstream function (DWN1) in the last run."""
        if not self.dwn1_log.exists():
            return []
        return [json.loads(line) for line in self.dwn1_log.read_text(encoding="utf-8").splitlines()]

    # the chat's own files

    @property
    def state(self) -> Path:
        return self.xdg / "poisson-labs"

    def seen(self, state: Path | None = None) -> None:
        """Make this a later launch: the chat has opened on this machine before."""
        folder = self.state if state is None else state
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        file = folder / "first-run"
        file.write_text(
            json.dumps({"schema": FIRST_RUN_SCHEMA, "at": "2026-11-20T10:00:00Z", "version": "0.1.0a1"}) + "\n",
            encoding="utf-8",
        )
        file.chmod(0o600)

    @staticmethod
    def folder_id(folder: Path | str) -> str:
        return hashlib.sha256(os.fspath(folder).encode("utf-8")).hexdigest()[:16]

    def chat_folder(self, folder: Path | None = None, state: Path | None = None) -> Path:
        return (self.state if state is None else state) / "chat" / self.folder_id(self.project if folder is None else folder)

    def transcripts(self, folder: Path | None = None) -> list[Path]:
        held = self.chat_folder(folder)
        return sorted(held.glob("*.jsonl")) if held.is_dir() else []

    def turns(self, folder: Path | None = None) -> list[dict[str, Any]]:
        """Every turn of every transcript kept for a folder, oldest file first."""
        out = []
        for file in self.transcripts(folder):
            out += [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
        return out

    def recall(self, folder: Path | None = None) -> list[str]:
        file = self.chat_folder(folder) / "recall.txt"
        return file.read_text(encoding="utf-8").splitlines() if file.exists() else []

    def written(self, top: Path | None = None) -> str:
        """Every byte of every file under the state folder, as one text."""
        out = []
        for at, _, files in os.walk(self.xdg if top is None else top):
            for name in files:
                out.append((Path(at) / name).read_bytes().decode("utf-8", "replace"))
        return "\n".join(out)

    # reading what happened

    def modules(self) -> list[str]:
        assert self.modules_file.exists(), "the harness did not record the loaded modules"
        return self.modules_file.read_text(encoding="utf-8").splitlines()

    def audit(self, kind: str | None = None) -> list[dict[str, Any]]:
        """What the last run did, as `sitecustomize.py` recorded it, with paths made absolute.
        Events on the harness's own files and on the null device are left out."""
        out = []
        if not self.audit_file.exists():
            return out
        for line in self.audit_file.read_text(encoding="utf-8").splitlines():
            event = json.loads(line)
            paths = [os.path.normpath(os.path.join(event["cwd"], arg)) for arg in event["args"] if isinstance(arg, str)]
            event["paths"] = paths
            if any(self.inside(self.harness, p) or p in (os.devnull, "/dev/tty") for p in paths):
                continue
            if event["kind"] in ("write", "read") and not paths:
                continue
            if kind is None or event["kind"] == kind:
                out.append(event)
        return out

    def programs(self) -> list[list[str]]:
        """Each program the last run started, as its argument list."""
        started: list[list[str]] = []
        for event in self.audit("program"):
            if event["event"] in ("subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn"):
                given = event["args"][1] if len(event["args"]) > 1 else None
                argv = [str(a) for a in given] if isinstance(given, list) else [str(given)]
                if event["event"] != "subprocess.Popen" and started and started[-1][1:] == argv[1:]:
                    continue
                started.append(argv)
            else:
                started.append([event["event"], *(str(a) for a in event["args"])])
        return started

    def calls_out(self) -> list[dict[str, Any]]:
        """Each network call the last run attempted, with the address or name it was for."""
        return self.audit("network")

    def writes(self) -> list[str]:
        """Every path the last run opened for writing, renamed, removed or made."""
        out = []
        for event in self.audit():
            if event["kind"] in ("write", "file"):
                out += event["paths"]
        return out

    @staticmethod
    def inside(folder: Path, path: str | Path) -> bool:
        real = os.path.realpath(path)
        top = os.path.realpath(folder)
        return real == top or real.startswith(top + os.sep)

    def picture(self, *tops: Path) -> dict[str, tuple[str, str]]:
        """Every file, folder and link under these folders (by default the home folder, the
        PATH folder, the temporary folder and the folder outside), with a digest of each file's
        bytes and each one's permission bits."""
        seen: dict[str, tuple[str, str]] = {}
        for top in tops or (self.home, self.bin, self.tmp, self.outside):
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
                        seen[key] = ("file " + mode, hashlib.sha256(path.read_bytes()).hexdigest())
        return seen

    # running the chat

    def environ(self, extra: Mapping[str, str | None] | None = None) -> dict[str, str]:
        env = {
            "HOME": str(self.home),
            "PATH": str(self.bin),
            "TMPDIR": str(self.tmp),
            "TERM": "xterm-256color",
            "LANG": "en_US.UTF-8",
            "XDG_STATE_HOME": str(self.xdg),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTHONPATH": SITE,
            "F4_HARNESS": "1",
            "F4_SITES": _outer_sites(),
            "F4_AUDIT": str(self.audit_file),
            "F4_MODULES": str(self.modules_file),
            "F4_WORDS": WORDS,
            "F4_MODEL": MODEL,
            "F4_MODEL_LOG": str(self.model_log),
            "F4_F7_LOG": str(self.f7_log),
            "F4_DWN1_LOG": str(self.dwn1_log),
            TEST_PORT_VARIABLE: str(self.lab_port),
        }
        if "PYTHONPATH" in os.environ:  # how a checkout that is not installed is found
            env["PYTHONPATH"] = SITE + os.pathsep + os.environ["PYTHONPATH"]
        env["PYTHONPATH"] += os.pathsep + str(self.harness / "extras")
        if self._model:
            env["F4_MODEL_SCRIPT"] = str(self.harness / "model-script.json")
        if self._f7:
            env["F4_F7"] = F7_HOOK
            if (self.harness / "f7-script.json").exists():
                env["F4_F7_SCRIPT"] = str(self.harness / "f7-script.json")
        if self._tools is not None:
            env["F4_TOOLS"] = str(self._tools)
        for name, value in (extra or {}).items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def stop_server(self) -> None:
        """Stop the local server a first run in this box started, if one is running: the chat
        never stops it, so the box does, and nothing of a test is left listening."""
        if not (self.home / ".poisson" / "lab" / "service.address").exists():
            return
        subprocess.run([str(self.env.python), "-m", "poisson_labs", "down"], env=self.environ({"F4_AUDIT": None, "F4_MODULES": None}),  # noqa: S603
                       cwd=self.home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)

    def command(self, form: str, args: Sequence[str]) -> list[str]:
        python = str(self.env.python)
        if form == "call":
            return [python, CALL, *args]
        if form == "module":
            return [python, "-m", "poisson_labs", *args]
        assert form == "script", form
        return [python, str(self.env.script), *args]

    def _fresh(self) -> None:
        for file in (self.audit_file, self.modules_file, self.model_log, self.f7_log, self.dwn1_log):
            file.unlink(missing_ok=True)
        self.audit_file.write_text("", encoding="utf-8")

    def script(
        self,
        *lines: str,
        args: Sequence[str] = (),
        form: str = "call",
        cwd: Path | None = None,
        env: Mapping[str, str | None] | None = None,
        text: str | None = None,
        timeout: float = 120,
        on_a_terminal: bool = False,
    ) -> Ran:
        """Script mode: standard input is a pipe holding these lines and then its end,
        and standard output and standard error are pipes. With `on_a_terminal`, standard output
        is a terminal instead, and what comes back is every byte written to it."""
        self._fresh()
        typed = text if text is not None else "".join(line + "\n" for line in lines)
        if on_a_terminal:
            return self._script_on_a_terminal(self.command(form, args), typed, cwd, env, timeout)
        done = subprocess.run(
            self.command(form, args),
            cwd=str(self.project if cwd is None else cwd),
            env=self.environ(env),
            input=typed.encode("utf-8"),
            capture_output=True,
            timeout=timeout,
        )
        return Ran(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))

    def _script_on_a_terminal(
        self, command: list[str], typed: str, cwd: Path | None, env: Mapping[str, str | None] | None, timeout: float
    ) -> Ran:
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        err_file = self.harness / "stderr.txt"
        read = b""
        try:
            with err_file.open("wb") as err:
                child = subprocess.Popen(
                    command,
                    cwd=str(self.project if cwd is None else cwd),
                    env=self.environ(env),
                    stdin=subprocess.PIPE,
                    stdout=slave,
                    stderr=err,
                )
                assert child.stdin is not None
                child.stdin.write(typed.encode("utf-8"))
                child.stdin.close()
                deadline = time.monotonic() + timeout
                quiet = 0
                while quiet < 3 and time.monotonic() < deadline:
                    ready, _, _ = select.select([master], [], [], 0.1)
                    if ready:
                        read += os.read(master, 65536)
                        quiet = 0
                    elif child.poll() is not None:
                        quiet += 1
                if child.poll() is None:
                    child.kill()
                code = child.wait(timeout=30)
        finally:
            os.close(slave)
            os.close(master)
        return Ran(code, read.decode("utf-8", "replace").replace("\r\n", "\n"), err_file.read_text(encoding="utf-8"))

    def plain(
        self,
        *lines: str,
        args: Sequence[str] = (),
        form: str = "call",
        cwd: Path | None = None,
        env: Mapping[str, str | None] | None = None,
        leave: bytes = b"\x04",
        timeout: float = 60,
    ) -> Ran:
        """Plain lines: standard input is a terminal, and standard output and standard
        error are pipes. Each line is typed when the chat has gone quiet, and then `leave` is
        (Ctrl-D by default)."""
        self._fresh()
        master, slave = pty.openpty()
        out_file, err_file = self.harness / "stdout.txt", self.harness / "stderr.txt"
        try:
            with out_file.open("wb") as out, err_file.open("wb") as err:
                child = subprocess.Popen(
                    self.command(form, args),
                    cwd=str(self.project if cwd is None else cwd),
                    env=self.environ(env),
                    stdin=slave,
                    stdout=out,
                    stderr=err,
                    start_new_session=True,
                    preexec_fn=_take_terminal,
                )
                os.close(slave)
                slave = -1
                deadline = time.monotonic() + timeout

                def quiet() -> None:
                    size, since = -1, time.monotonic()
                    while time.monotonic() < deadline and child.poll() is None:
                        _drain(master)
                        now = out_file.stat().st_size + err_file.stat().st_size
                        if now != size:
                            size, since = now, time.monotonic()
                        elif time.monotonic() - since > 0.4:
                            return
                        time.sleep(0.05)

                for line in lines:
                    quiet()
                    if child.poll() is None:
                        os.write(master, line.encode("utf-8") + b"\n")
                quiet()
                if child.poll() is None and leave:
                    os.write(master, leave)
                while child.poll() is None and time.monotonic() < deadline:
                    _drain(master)
                    time.sleep(0.02)
                if child.poll() is None:
                    child.kill()
                    child.wait()
                    raise AssertionError("the chat did not leave:\n" + out_file.read_text(encoding="utf-8"))
                code = child.returncode
        finally:
            if slave >= 0:
                os.close(slave)
            os.close(master)
        return Ran(code, out_file.read_text(encoding="utf-8"), err_file.read_text(encoding="utf-8"))

    def terminal(
        self,
        *,
        args: Sequence[str] = (),
        form: str = "script",
        cwd: Path | None = None,
        env: Mapping[str, str | None] | None = None,
        cols: int = 80,
        rows: int = 24,
    ) -> Terminal:
        """The chat on a terminal: standard input, standard output and standard error
        are one pseudo-terminal of this size."""
        self._fresh()
        return Terminal(
            self.command(form, args), str(self.project if cwd is None else cwd), self.environ(env), cols, rows
        )


def _take_terminal() -> None:
    """In the child: make its standard input its controlling terminal, as a shell's is."""
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)


def _drain(master: int) -> bytes:
    read = b""
    while True:
        ready, _, _ = select.select([master], [], [], 0)
        if not ready:
            return read
        try:
            more = os.read(master, 65536)
        except OSError:
            return read
        if not more:
            return read
        read += more


# --- a whole terminal ----------------------------------------------------------------------------

KEY = {
    "enter": b"\r",
    "esc": b"\x1b",
    "ctrl-c": b"\x03",
    "ctrl-d": b"\x04",
    "ctrl-r": b"\x12",
    "up": b"\x1b[A",
    "down": b"\x1b[B",
    "right": b"\x1b[C",
    "tab": b"\t",
    "backspace": b"\x7f",
}
PROMPTS = ("›", ">")


class Terminal:
    """The chat running on a pseudo-terminal, with a `Screen` reading what it draws."""

    def __init__(self, command: list[str], cwd: str, env: dict[str, str], cols: int, rows: int) -> None:
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.screen = Screen(cols, rows, reply=lambda data: os.write(self.master, data))
        self.cols, self.rows = cols, rows
        self.raw = b""
        #: Each piece read, with when it was read.
        self.timeline: list[tuple[float, bytes]] = []
        #: Called after each piece is read, with the screen.
        self.watchers: list[Callable[[float, Screen], None]] = []
        self.code: int | None = None
        try:
            self.child = subprocess.Popen(
                command,
                cwd=cwd,
                env=env,
                stdin=slave,
                stdout=slave,
                stderr=slave,
                start_new_session=True,
                preexec_fn=_take_terminal,
            )
        finally:
            os.close(slave)
        self.started = time.monotonic()

    def __enter__(self) -> Terminal:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # reading

    def _read(self, wait: float) -> bool:
        try:
            ready, _, _ = select.select([self.master], [], [], wait)
        except (OSError, ValueError):
            return False
        if not ready:
            return False
        try:
            data = os.read(self.master, 65536)
        except OSError:
            return False
        if not data:
            return False
        now = time.monotonic()
        self.raw += data
        self.timeline.append((now, data))
        self.screen.feed(data)
        for watcher in self.watchers:
            watcher(now, self.screen)
        return True

    def wait_for(self, what: str | Callable[[Screen], bool], timeout: float = 20) -> None:
        """Read until the text is on the screen or in its scrollback, or the test holds."""
        test = (lambda screen: what in "\n".join(screen.logical())) if isinstance(what, str) else what
        deadline = time.monotonic() + timeout
        while not test(self.screen):
            left = deadline - time.monotonic()
            if left <= 0 or (not self._read(min(left, 0.1)) and self.child.poll() is not None and not self._read(0.2)):
                if test(self.screen):
                    return
                raise AssertionError(f"the terminal never showed {what!r}. It shows:\n{self.screen.text()}")

    def quiet(self, idle: float = 0.4, timeout: float = 20) -> None:
        """Read until nothing has been written for a while."""
        deadline = time.monotonic() + timeout
        since = time.monotonic()
        while time.monotonic() < deadline:
            if self._read(0.05):
                since = time.monotonic()
            elif time.monotonic() - since >= idle:
                return

    def prompt_row(self) -> int | None:
        """The window row the prompt is on, or `None`: the lowest row that starts with the
        prompt's mark. A line typed earlier may be echoed above it with the same mark."""
        found = None
        for at, line in enumerate(self.screen.window()):
            if line.lstrip().startswith(PROMPTS):
                found = at
        return found

    def home(self, timeout: float = 20) -> None:
        """Read until the prompt is drawn and the chat has gone quiet."""
        self.wait_for(lambda screen: self.prompt_row() is not None, timeout)
        self.quiet()

    def typed(self) -> str:
        """What is on the prompt's row after the prompt."""
        at = self.prompt_row()
        assert at is not None, "no prompt is drawn:\n" + self.screen.window_text()
        return self.screen.window()[at].lstrip()[1:].strip()

    # typing

    def send(self, data: bytes) -> None:
        os.write(self.master, data)

    def key(self, name: str) -> None:
        self.send(KEY[name])

    def type(self, text: str) -> None:
        for ch in text:
            self.send(ch.encode("utf-8"))
            self._read(0.01)

    def submit(self, line: str) -> None:
        """Type a line and press Enter, then read until the chat has gone quiet."""
        self.type(line)
        self.quiet(idle=0.2)
        self.key("enter")
        self.quiet()

    # leaving

    def left(self, timeout: float = 20) -> int:
        """Read until the chat has left, and give its exit code."""
        deadline = time.monotonic() + timeout
        while self.child.poll() is None and time.monotonic() < deadline:
            self._read(0.05)
        assert self.child.poll() is not None, "the chat did not leave. It shows:\n" + self.screen.text()
        while self._read(0.2):
            pass
        self.code = self.child.returncode
        return self.code

    def leave(self) -> int:
        self.type("/exit")
        self.key("enter")
        return self.left()

    def kill(self) -> None:
        if self.child.poll() is None:
            try:
                os.killpg(self.child.pid, signal.SIGKILL)
            except OSError:
                self.child.kill()
            self.child.wait()

    def close(self) -> None:
        self.kill()
        try:
            os.close(self.master)
        except OSError:
            pass

    # what was drawn

    def text(self) -> str:
        return "\n".join(self.screen.logical())

    def sgr(self) -> list[str]:
        """Every colour and style sequence the chat wrote, as its parameters."""
        return [m.group(1).decode("ascii") for m in re.finditer(rb"\x1b\[([0-9;:]*)m", self.raw)]


def mode_of(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)
