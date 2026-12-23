"""What the keyless demo's tests share. Nothing here imports `poisson_labs` when the file is
loaded: the lab is fetched when a test first needs it, so that without the lab's modules every
test fails inside its own call.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
import pty
import re
import select
import signal
import subprocess
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
STANDINS = HERE / "standins"
PROVE = STANDINS / "prove_cli.py"
F11_SITE = HERE.parent / "f11_runs" / "standins" / "site"

LAB = "poisson_labs"
DEMO = "poisson_labs.demo"
LOOK = "poisson_labs.look"

# ---- the demo's fixed words
REPLAYS = "It replays recorded replies: no key is used and no model is called."
EDITED = ("The demo's recorded replies cover its own two versions. To measure your edit, set a key for the system's model and run it "
          "live, or undo the edit.")
MADE_EDIT = "The demo has now made one edit for you to measure: {label}, in {file}."
EDITED_BY_THE_DEMO = "edited by the demo"
RUN_IT = "Run it? [y/N]"
REMOVED = "Removed the look's temporary folder."
#: Printed only where the demo's own command must still ask before a run (the plan is not its free
#: replay) and nobody is at a terminal. On the free replay it asks nothing and prints no such line.
NEEDS_A_TERMINAL = "The demo's runs start only when a person types y at a terminal. Run poisson demo in your own terminal."
RECORD_SCHEMA = "poisson.lab.demo/1"
REPLAY_SCHEMA = "poisson.lab.replay/1"

#: Key-shaped markers. Made up here; no test reads a key file. Each must never be found where a
#: key may not be.
MARKERS = {
    "OPENAI_API_KEY": "sk-" + "proj-KDPLANTEDOPENAIMARKER7c1f4b7a2d99",
    "ANTHROPIC_API_KEY": "sk-" + "ant-api03-KDPLANTEDANTHROPICMARKER51c7e0",
    "AIRLINE_SECRET_TOKEN": "sk-" + "KDPLANTEDOTHERMARKERq1w2e3r4t5y6",
}
DOTENV_MARKER = "sk-" + "proj-KDPLANTEDDOTENVMARKER0a9b8c7d6e5f"
KEY_FILE_MARKER = "sk-" + "ant-api03-KDPLANTEDKEYFILEMARKER4d3c2b1a"
ALL_MARKERS = (*MARKERS.values(), DOTENV_MARKER, KEY_FILE_MARKER)


def lab(name: str = LAB) -> Any:
    return importlib.import_module(name)


def lab_src() -> str:
    """Where this process found the lab's package: what a child is given on its import path."""
    return str(Path(lab().__file__).resolve().parents[1])


def clean_env(**more: str) -> dict[str, str]:
    """An environment with no key, no proxy and no lab variable of the tester's own."""
    drop = ("KEY", "TOKEN", "SECRET", "PROXY", "POISSON_", "OPENAI_", "ANTHROPIC_", "PYTHONPATH", "UV_", "GIT_")
    env = {k: v for k, v in os.environ.items() if not any(d in k.upper() for d in drop)}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "*", **more})
    return env


# ---------------------------------------------------------------- git, with none of the tester's settings

GIT_ENV = {"GIT_AUTHOR_NAME": "KD Tests", "GIT_AUTHOR_EMAIL": "kd@example.test", "GIT_COMMITTER_NAME": "KD Tests",
           "GIT_COMMITTER_EMAIL": "kd@example.test", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}


def git(folder: Path, *args: str, check: bool = True, env: Mapping[str, str] | None = None) -> str:
    out = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                         env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **GIT_ENV, **(env or {})})
    if check and out.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {out.stderr.strip()}")
    return out.stdout


# ---------------------------------------------------------------- files, before and after

def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree(root: Path, *, skip: Sequence[str] = ()) -> dict[str, str]:
    """Every file under `root` with the digest of its bytes; a link by where it points."""
    out: dict[str, str] = {}
    for path in sorted(Path(root).rglob("*")):
        rel = path.relative_to(root).as_posix()
        if any(rel == s or rel.startswith(s.rstrip("/") + "/") for s in skip):
            continue
        if path.is_symlink():
            out[rel] = "link:" + os.readlink(path)
        elif path.is_file():
            out[rel] = sha256(path)
    return out


def snapshot(root: Path, *, times: bool = True) -> dict[str, tuple]:
    """Every entry under `root`, itself included: its kind, mode, size, the digest of its bytes
    and, with `times`, when it was last written and last changed (access times are left out,
    since reading sets them)."""
    out: dict[str, tuple] = {}
    root = Path(root)
    for path in [root, *sorted(root.rglob("*"))]:
        st = path.lstat()
        rel = "." if path == root else path.relative_to(root).as_posix()
        kind = "link" if path.is_symlink() else "dir" if path.is_dir() else "file"
        body = os.readlink(path) if kind == "link" else (sha256(path) if kind == "file" else "")
        out[rel] = (kind, st.st_mode, st.st_size if kind == "file" else 0, body, *((st.st_mtime_ns, st.st_ctime_ns) if times else ()))
    return out


def snapshot_under(root: Path, *, skip: Sequence[str] = ()) -> dict[str, tuple]:
    """`snapshot` of everything under `root` but the entries of its own named in `skip`, each
    with what it holds; `root` itself is left out, since making an entry in it moves its time."""
    out: dict[str, tuple] = {}
    for entry in sorted(Path(root).iterdir()):
        if entry.name in skip:
            continue
        for rel, held in snapshot(entry).items():
            out[entry.name if rel == "." else f"{entry.name}/{rel}"] = held
    return out


def moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def holding(roots: Sequence[Path], markers: Sequence[str]) -> list[str]:
    """Every file under `roots` that holds one of `markers`, tapes decompressed and decoded."""
    import f11_format as fmt

    found = []
    for root in roots:
        for path in sorted(Path(root).rglob("*")) if Path(root).is_dir() else []:
            if not path.is_file() or path.is_symlink():
                continue
            try:
                data = fmt.tape_bytes(path) if path.name.endswith(".jsonl.gz") else path.read_bytes()
            except OSError:
                continue
            found += [f"{path}: {m[:14]}…" for m in markers if m.encode() in data]
    return found


# ---------------------------------------------------------------- processes and ports of this user

def listening() -> set[int]:
    """The loopback ports something of this machine listens on, as `lsof` gives them."""
    out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-a", "-u", str(os.getuid())], capture_output=True, text=True).stdout
    ports = set()
    for line in out.splitlines()[1:]:
        found = re.search(r":(\d+) \(LISTEN\)", line)
        if found:
            ports.add(int(found.group(1)))
    return ports


def processes_under(marker: str) -> list[str]:
    """Command lines of this user's processes that name `marker` (a path only one test uses)."""
    out = subprocess.run(["ps", "-axo", "pid=,command=", "-U", str(os.getuid())], capture_output=True, text=True).stdout
    mine = str(os.getpid())
    return [line.strip() for line in out.splitlines() if marker in line and line.split()[0] != mine and " ps -axo" not in line]


def until(what: Any, seconds: float = 30.0, every: float = 0.05) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        got = what()
        if got:
            return got
        assert time.monotonic() < deadline, f"waited {seconds} seconds for nothing"
        time.sleep(every)


# ---------------------------------------------------------------- a command at a pseudo-terminal

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]|\r")


class Terminal:
    """A command run at a pseudo-terminal in plain lines (input a terminal, `NO_COLOR` set,
    `TERM=dumb`): what it printed, and lines typed at it as a person types them."""

    def __init__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str]) -> None:
        self.master, slave = pty.openpty()
        self.child = subprocess.Popen(list(argv), cwd=str(cwd), env={**env, "NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "200", "LINES": "50"},
                                      stdin=slave, stdout=slave, stderr=slave, start_new_session=True, close_fds=True)
        os.close(slave)
        self.raw = b""

    @property
    def text(self) -> str:
        return ANSI.sub("", self.raw.decode("utf-8", "replace"))

    @property
    def flat(self) -> str:
        return re.sub(r"\s+", " ", self.text)

    def _read(self, seconds: float) -> bool:
        ready, _, _ = select.select([self.master], [], [], seconds)
        if not ready:
            return False
        try:
            data = os.read(self.master, 65536)
        except OSError:
            return False
        self.raw += data
        return bool(data)

    def until(self, what: str | re.Pattern[str], seconds: float = 60.0, after: int = 0) -> bool:
        """Read until `what` is in what was printed past `after` characters, or the time is up."""
        deadline = time.monotonic() + seconds

        def there() -> bool:
            text = self.flat[after:]
            return bool(what.search(text)) if isinstance(what, re.Pattern) else what in text

        while not there():
            left = deadline - time.monotonic()
            if left <= 0 or (self.child.poll() is not None and not self._read(0.2)):
                return there()
            self._read(min(left, 0.2))
        return True

    def type(self, line: str, enter: bool = True) -> int:
        at = len(self.flat)
        os.write(self.master, (line + ("\n" if enter else "")).encode())
        return at

    def interrupt(self) -> None:
        """Ctrl-C, as the terminal sends it: to the command's own process group."""
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.child.pid, signal.SIGINT)

    def signal(self, number: int) -> None:
        with contextlib.suppress(ProcessLookupError):
            self.child.send_signal(number)

    def end(self, seconds: float = 60.0) -> int | None:
        deadline = time.monotonic() + seconds
        while self.child.poll() is None and time.monotonic() < deadline:
            self._read(0.2)
        while self._read(0.2):
            pass
        code = self.child.poll()
        if code is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.child.pid, signal.SIGKILL)
            self.child.wait(10)
        with contextlib.suppress(OSError):
            os.close(self.master)
        return code


USE_THE_DEMO = "1 Use the demo repo"
QUESTION = re.compile(r"\[y/N\] ?$")


def to_the_repo_choice(term: "Terminal", seconds: float = 90.0) -> bool:
    """A first run of the chat, taken to "setup 3 of 3 · the repo." (journey A steps 2 to 4): a
    `[y/N]` question on the way is answered `n`, and anything else that waits is answered with
    Enter. True once `1 Use the demo repo` is on the screen."""
    deadline = time.monotonic() + seconds
    answered = 0
    while time.monotonic() < deadline:
        if term.until(USE_THE_DEMO, 2.0):
            return True
        if term.child.poll() is not None:
            return USE_THE_DEMO in term.flat
        waiting = term.flat[answered:]
        if QUESTION.search(waiting.rstrip() + " ".strip()) or waiting.rstrip().endswith("[y/N]"):
            answered = term.type("n") + 1
        elif waiting.strip():
            answered = term.type("") + 1
    return USE_THE_DEMO in term.flat


# ---------------------------------------------------------------- the network made to raise, in a child

NETOFF = STANDINS / "netoff"


def netoff_env(env: Mapping[str, str], log: Path) -> dict[str, str]:
    """`env` for a child Python (and every Python it starts) in which a connection, a datagram
    or a name lookup for anything but loopback raises, and is written down in `log`."""
    path = [str(NETOFF), *[p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]]
    log.write_text("", encoding="utf-8")
    return {**env, "PYTHONPATH": os.pathsep.join(path), "KD_NETOFF_LOG": str(log)}


def left(log: Path) -> list[str]:
    """What a child under `netoff_env` tried beyond this machine."""
    return [line for line in log.read_text(encoding="utf-8").splitlines() if line.strip()] if log.is_file() else []


@contextlib.contextmanager
def network_raises() -> Iterator[list[str]]:
    """In this process: every connection or lookup for anything but loopback raises while the
    block runs, and is kept in the list given."""
    import f11_support

    with f11_support.watching() as watch:
        yield watch.left


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- reading Prove's documents and rows

def limit_panel(diff: dict) -> dict:
    """The event's figures the limit sentence is worded from: those of `resolved` where Prove's
    `diff/1` holds that event, else those of the first event it names. It is the event the
    verdict's own lines are about, so the limit read here is the one every surface prints."""
    by_event = diff["by_event"]
    return by_event["resolved"] if "resolved" in by_event else by_event[diff["events"][0]]


#: The attributes by which a tool call's span names its tool.
TOOL_NAMED_BY = ("tool.name", "gen_ai.tool.name")


def tool_calls(spans: list[dict]) -> list[dict]:
    """A conversation's tool calls: its spans of kind `tool`, in order, less every handoff
    between agents. A handoff is captured as a span of kind `tool` and calls no tool. It is told
    by what it carries: no attribute naming a tool, the name of the agent handing off (one of the
    conversation's `agent` spans) as its input, and the agent handed to as its output."""
    agents = {sp.get("name") for sp in spans if sp.get("kind") == "agent"}

    def handoff(span: dict) -> bool:
        attrs = span.get("attrs")
        if not isinstance(attrs, dict) or any(key in attrs for key in TOOL_NAMED_BY):
            return False
        handing, handed = attrs.get("input.value"), attrs.get("output.value")
        return isinstance(handing, str) and handing in agents and isinstance(handed, str) and bool(handed)

    return [sp for sp in spans if sp.get("kind") == "tool" and not handoff(sp)]
