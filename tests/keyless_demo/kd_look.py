"""What the look's tests stand on (KD.32 to KD.49).

`Looker` runs the lab's own `poisson look` as a child process, as a person's shell would, on a
machine made up for the test: a home folder (`HOME`), a temporary folder (`TMPDIR`), and a `PATH`
whose first folder holds three shims, each written down as it is used:

- `poisson-prove`: this folder's stand-in Prove behind `standins/look/prove_cli.py`, which can
  hold a dry run while a test looks at the look's temporary folder, and keeps every document;
- `git`: the real git behind `standins/look/git_wrap.py`, which writes down every command line;
- `uvx`: `standins/look/uvx.py`, for running the prompt's own commands as the prompt writes them.

The child's import path starts with `standins/look/spy`, which writes down every HTTP request the
look sends its own local server and every read of standard input, and can make the network raise.

Nothing here imports `poisson_labs` when the file is loaded.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import kd_support as s

HERE = Path(__file__).resolve().parent
STANDINS = HERE / "standins" / "look"
SPY = STANDINS / "spy"

# ---- the look's fixed sentences
THROUGH_A_COPY = "Read through a copy of this folder. Nothing in the folder was written."
PROPOSED = "The map and the plan are read from a proposed poisson.toml that no one has accepted. It was written in the copy only."
NOT_A_CHECKOUT = "This folder is not a git checkout, so it has no last change to follow."
NO_COMMIT = "This repo has no commit yet, so it has no last change to follow."
ONE_COMMIT = "This repo has one commit and no edits since, so there is no earlier version to compare with."
EDITS = "Your last change: {n} files edited since the last commit."
LAST_COMMIT = "Your last change: the last commit, {n} files."
NOT_FOUND = "The read did not find how your agent is called, so there is no map to follow and no plan to price."
NO_COPY = "The look could not make its copy of this folder, so it read nothing."
PLAN_MADE = "A plan was made. Nothing has run and nothing has been spent."
NO_CAP = "No cap is set: setup asks you for one."
THEN_A_COMPARISON = "A comparison of a change then runs the same {n} conversations again, on the change."
NOTHING_RUNS = "Nothing runs from a look. To run it, install and set up: the plan is built again on the file you accept."
NOT_PRICED = "Not priced"
LIMIT = "It could catch a change of about {points} points."
NO_LIMIT = "The smallest change it could catch is not known before it runs."
PARTS = ("system map", "downstream of your last change", "dry-run plan")
#: The git commands the look may run on the person's repo, and no other.
SOURCE_VERBS = ("rev-parse", "config", "diff-index", "ls-files", "clone")
#: A git command that writes the repo it runs in.
WRITING_VERBS = ("status", "add", "commit", "checkout", "switch", "restore", "reset", "stash", "worktree", "gc", "repack", "prune",
                 "fetch", "pull", "merge", "rebase", "update-index", "read-tree", "write-tree", "commit-tree", "update-ref", "tag",
                 "branch", "remote", "submodule", "clean", "rm", "mv", "apply", "am", "cherry-pick", "revert", "notes", "pack-refs",
                 "fsmonitor--daemon", "maintenance", "init")
MONEY = re.compile(r"\$\s?[0-9][0-9,]*(?:\.[0-9]+)?")


@dataclass
class Done:
    code: int | None
    out: str
    err: str

    @property
    def text(self) -> str:
        return self.out + self.err

    @property
    def flat(self) -> str:
        return re.sub(r"\s+", " ", self.out)


def prompt_handoff() -> str:
    """The hand-off's text, as the lab's own wheel holds it and the prompt quotes it: what a look
    run through uvx, with nothing installed, ends with."""
    return (Path(s.lab().__file__).resolve().parent / "for_agents" / "HANDOFF.txt").read_text(encoding="utf-8")


def handoff() -> str:
    """The hand-off a look ends with in these tests. They run the lab from an environment it is
    installed in, and an installed lab does not tell the person to install it: the wheel's text
    without its install line, and with the sentence above it saying only to set up."""
    whole = prompt_handoff()
    for line in ("To measure your own agent, install Poisson Labs and set it up:\n", "    pip install poisson-labs\n"):
        assert whole.count(line) == 1, f"the hand-off holds {line!r} once"
    return whole.replace("To measure your own agent, install Poisson Labs and set it up:\n",
                         "To measure your own agent, set it up from its repo:\n").replace("    pip install poisson-labs\n", "")


def prompt_commands() -> list[str]:
    """The two commands of the prompt, as the prompt writes them (steps 1 and 2), each as one
    shell text with the prompt's own indent taken off."""
    text = (Path(s.lab().__file__).resolve().parent / "for_agents" / "PROMPT.md").read_text(encoding="utf-8")
    found, block = [], []
    for line in text.splitlines():
        if line.startswith("    ( T=") or (block and line.startswith("    ")):
            block.append(line[4:])
        elif block:
            found.append("\n".join(block))
            block = []
    if block:
        found.append("\n".join(block))
    assert len(found) == 2, f"the prompt holds two commands: {found}"
    return found


#: The stand-in browser: it writes down each address it is given and when, and opens nothing.
OPENER = '''#!{python}
import json, sys, time
with open({log!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps({{"at": time.time(), "argv": sys.argv[1:]}}) + "\\n")
sys.exit({code})
'''


class Looker:
    def __init__(self, tmp: Path, *, home: Path | None = None, demo: Any = None) -> None:
        self.tmp = Path(tmp)
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.demo = demo
        self.control = self.tmp / "control"
        self.bin = self.tmp / "bin"
        self.standin = self.tmp / "standin"
        self.temp = self.tmp / "temp"
        self.home = Path(home) if home is not None else self.tmp / "person-home"
        for folder in (self.control, self.bin, self.standin, self.temp, self.home):
            folder.mkdir(parents=True, exist_ok=True)
        (self.standin / "commands.jsonl").write_text("", encoding="utf-8")
        self.requests_file = self.control / "requests.jsonl"
        self.stdin_file = self.control / "stdin.jsonl"
        self.netoff_log = self.control / "netoff.log"
        self.real_git = shutil.which("git")
        assert self.real_git, "git is not on PATH"
        self._shim("poisson-prove", f'PYTHONPATH="{s.F11_SITE}${{PYTHONPATH:+:$PYTHONPATH}}" exec "{sys.executable}" "{STANDINS / "prove_cli.py"}" "$@"')
        self._shim("git", f'exec "{sys.executable}" -S "{STANDINS / "git_wrap.py"}" "{self.control}" "{self.real_git}" "$@"')
        self._shim("uvx", f'exec "{sys.executable}" "{STANDINS / "uvx.py"}" "$@"')
        self.children: list[subprocess.Popen] = []
        self.opened_log = self.control / "opened.jsonl"
        self.opener = self.tmp / "opener"
        self.opens(True)

    def opens(self, works: bool) -> None:
        """Whether the stand-in browser says it opened the address (exit 0) or failed to."""
        self.opener.write_text(OPENER.format(python=sys.executable, log=str(self.opened_log), code=0 if works else 1), encoding="utf-8")
        self.opener.chmod(0o755)

    def opened(self) -> list[dict]:
        """Each address the command gave a browser, with when. The one-time code a page is opened
        with is left out of what a test sees (and so of what a failure prints)."""
        return [{**one, "argv": [re.sub(r"(code=)[^&\s]+", r"\1…", a) for a in one.get("argv", [])]} for one in self._lines(self.opened_log)]

    def _shim(self, name: str, body: str) -> None:
        file = self.bin / name
        file.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        file.chmod(0o755)

    # ---- the person's environment
    def env(self, *, netoff: bool = False, **more: str) -> dict[str, str]:
        env = s.clean_env()
        path = [str(SPY), *([str(self.demo.site)] if self.demo is not None else []), str(s.F11_SITE), s.lab_src()]
        env.update({"PATH": str(self.bin) + os.pathsep + env.get("PATH", ""), "HOME": str(self.home), "TMPDIR": str(self.temp),
                    "POISSON_STANDIN_HOME": str(self.standin), "POISSON_STANDIN_BESIDE": str(self.bin), "KD_LOOK_CONTROL": str(self.control),
                    "KD_LOOK_REQUESTS": str(self.requests_file), "KD_LOOK_STDIN": str(self.stdin_file),
                    "PYTHONPATH": os.pathsep.join(path), "NO_COLOR": "1", "TERM": "dumb",
                    "BROWSER": f"{self.opener} %s"})       # no test opens a page in the browser of whoever runs it
        env["DISPLAY"] = ":77"                       # a display, as a desktop session has one: Linux opens no browser without
        if netoff:
            self.netoff_log.write_text("", encoding="utf-8")
            env["KD_NETOFF_LOG"] = str(self.netoff_log)
        env.update(more)
        return env

    def argv(self, *args: str) -> list[str]:
        return [sys.executable, "-m", "poisson_labs", "look", *args]

    # ---- running it
    def run(self, *args: str, cwd: Path, stdin: str | None = None, timeout: float = 180.0, env: Mapping[str, str] | None = None) -> Done:
        """The look run to its end. What it prints goes to files, never to pipes this test reads
        to their end: a process the look left behind would keep a pipe open, and the wait for it
        would hide that it was left."""
        child = self.start(*args, cwd=cwd, env=env, stdin=stdin)
        return self.finish(child, timeout)

    def start(self, *args: str, cwd: Path, env: Mapping[str, str] | None = None, shell: str | None = None,
              stdin: str | None = None) -> subprocess.Popen:
        """The look left running, in a process group of its own (as a shell job is), for a test
        that looks at it, interrupts it or ends it. `shell` runs a shell text in its place."""
        argv = ["/bin/sh", "-c", shell] if shell is not None else self.argv(*args)
        n = len(self.children)
        out, err = self.control / f"look-{n}.out", self.control / f"look-{n}.err"
        given = self.control / f"look-{n}.in"
        if stdin is not None:
            given.write_text(stdin, encoding="utf-8")
        with open(out, "wb") as o, open(err, "wb") as e, (open(given, "rb") if stdin is not None else open(os.devnull, "rb")) as i:
            if stdin is not None:
                # a pipe, as `echo y | poisson look` gives one: a file would read as no pipe at all
                feeder = subprocess.Popen(["cat", str(given)], stdout=subprocess.PIPE)
                child = subprocess.Popen(argv, cwd=str(cwd), env=dict(env or self.env()), stdout=o, stderr=e, stdin=feeder.stdout,
                                         start_new_session=True)
                feeder.stdout.close()
                feeder.wait(10)
            else:
                child = subprocess.Popen(argv, cwd=str(cwd), env=dict(env or self.env()), stdout=o, stderr=e, stdin=i, start_new_session=True)
        child.kd_out, child.kd_err = out, err          # type: ignore[attr-defined]
        self.children.append(child)
        return child

    @staticmethod
    def finish(child: subprocess.Popen, seconds: float = 120.0) -> Done:
        """Wait for the look itself to end (not for whatever it may have left), and give what it
        printed."""
        def printed() -> tuple[str, str]:
            return (child.kd_out.read_text(encoding="utf-8", errors="replace"),      # type: ignore[attr-defined]
                    child.kd_err.read_text(encoding="utf-8", errors="replace"))      # type: ignore[attr-defined]

        try:
            child.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)       # this test's own child, by its own id
            child.wait(10)
            out, err = printed()
            raise AssertionError(f"the look did not end in {seconds} seconds:\n{out[-2000:]}\n{err[-2000:]}") from None
        return Done(child.returncode, *printed())

    def terminal(self, *args: str, cwd: Path, env: Mapping[str, str] | None = None, shell: str | None = None) -> s.Terminal:
        argv = ["/bin/sh", "-c", shell] if shell is not None else self.argv(*args)
        return s.Terminal(argv, cwd, dict(env or self.env()))

    def close(self) -> None:
        self.release()
        self.release_git()
        for held in self.control.glob("hold-*"):            # a command a test held before a request goes on
            held.unlink(missing_ok=True)
        for child in self.children:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)       # this test's own child, by its own id
                except OSError:
                    pass
                child.wait(10)

    # ---- holding Prove, or git, while a test looks
    def hold(self) -> None:
        (self.control / "hold").write_text("", encoding="utf-8")

    def release(self) -> None:
        (self.control / "hold").unlink(missing_ok=True)

    def arrived(self, n: int = 1, seconds: float = 120.0, child: subprocess.Popen | None = None) -> None:
        """Wait until the n-th sweep reached Prove (and is held there)."""
        deadline = time.monotonic() + seconds
        while not (self.control / f"arrived-{n}").exists():
            assert time.monotonic() < deadline, f"Prove was not asked for sweep {n} in {seconds} seconds"
            assert child is None or child.poll() is None, f"the look ended before Prove was asked:\n{Looker.finish(child, 5).text[-2000:]}"
            time.sleep(0.05)

    def script(self, **how: Any) -> None:
        """Script the look's stand-in Prove's dry run (`standins/look/prove_cli.py`)."""
        (self.control / "look.json").write_text(json.dumps(how), encoding="utf-8")

    def script_git(self, **how: Any) -> None:
        (self.control / "git.json").write_text(json.dumps(how), encoding="utf-8")
        if how.get("hold"):
            (self.control / "hold-git").write_text("", encoding="utf-8")

    def release_git(self) -> None:
        (self.control / "hold-git").unlink(missing_ok=True)

    def git_arrived(self, seconds: float = 60.0) -> None:
        s.until(lambda: (self.control / "arrived-git").exists(), seconds)

    # ---- what was written down
    def _lines(self, file: Path) -> list[dict]:
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    def requests(self) -> list[dict]:
        return self._lines(self.requests_file)

    def stdin_reads(self) -> list[dict]:
        return self._lines(self.stdin_file)

    def git_log(self) -> list[dict]:
        return self._lines(self.control / "git.jsonl")

    def prove_log(self) -> list[dict]:
        return self._lines(self.control / "prove.jsonl")

    def sweeps(self, dry: bool | None = None) -> list[list[str]]:
        return [e["argv"] for e in self.prove_log() if "sweep" in e["argv"] and (dry is None or ("--dry-run" in e["argv"]) == dry)]

    def dry_documents(self) -> list[dict]:
        folder = self.control / "printed"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*-dry.json"))] if folder.is_dir() else []

    def printed(self, verb: str) -> list[dict]:
        """Each document the stand-in Prove printed for a verb, as printed (`../prove_cli.py`)."""
        folder = self.standin / "printed"
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob(f"*-{verb}.txt"))] if folder.is_dir() else []

    def pids(self) -> list[int]:
        """Every process the shims saw: each Prove and each git the look's side started."""
        return [int(e["pid"]) for e in self.prove_log() if "pid" in e]

    def uvx_log(self) -> list[dict]:
        return self._lines(self.control / "uvx.jsonl")


def drain_until(term: Any, what: Any, seconds: float = 120.0) -> None:
    """Wait for `what()` while reading what a command at a pseudo-terminal prints: a terminal
    nobody reads fills up, and the command then waits on its own output."""
    deadline = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < deadline, f"waited {seconds} seconds:\n{term.text[-1500:]}"
        term.until("\x00never\x00", 0.2)


ASKED = "the demo's own command asked `Run it? [y/N]` before a free replay of the demo"


def unasked(term: Any, what: Any, seconds: float = 180.0) -> None:
    """Wait for `what()` while reading what the command prints, and stop at once, as a failure,
    if it asks `Run it? [y/N]`: a command that waits for an answer nobody types would otherwise
    hold the test until its time is up."""
    deadline = time.monotonic() + seconds
    while not what():
        assert s.RUN_IT not in term.flat, f"{ASKED}:\n{term.text[-1500:]}"
        assert time.monotonic() < deadline, f"waited {seconds} seconds:\n{term.text[-1500:]}"
        term.until("\x00never\x00", 0.2)


def ended_unasked(term: Any, seconds: float = 180.0) -> int | None:
    """The command's exit code once it ends by itself, with nothing typed."""
    unasked(term, lambda: term.child.poll() is not None, seconds)
    return term.end(10)


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


# ---------------------------------------------------------------- what a look printed

def parts(out: str) -> dict[str, str]:
    """The look's three parts, each as the text under its heading, and `head` for what comes
    before the first."""
    found: dict[str, str] = {}
    lines = out.splitlines()
    at = {name: next((i for i, line in enumerate(lines) if line.strip() == name), None) for name in PARTS}
    order = sorted((i, name) for name, i in at.items() if i is not None)
    found["head"] = "\n".join(lines[: order[0][0]] if order else lines)
    for k, (i, name) in enumerate(order):
        end = order[k + 1][0] if k + 1 < len(order) else next((j for j in range(i, len(lines)) if lines[j].startswith("Removed the look")), len(lines))
        found[name] = "\n".join(lines[i + 1:end])
    return found


def citations(text: str) -> list[str]:
    """Every `path:line` in a text."""
    return re.findall(r"(?<![\w./-])([\w][\w./-]*\.[A-Za-z0-9]+:[0-9]+)(?![\w.])", text)


def git_on(source: Path, entries: Sequence[Mapping[str, Any]]) -> list[dict]:
    """The git commands that worked in the person's repo, or were given it as an argument."""
    real = os.path.realpath(source)

    def inside(path: str) -> bool:
        p = os.path.realpath(path)
        return p == real or p.startswith(real + os.sep)

    out = []
    for e in entries:
        where, argv, i = e["cwd"], e["argv"], 0
        while i < len(argv) - 1:
            if argv[i] == "-C":
                where = os.path.join(where, argv[i + 1])
            i += 1
        named = any(os.path.isabs(a) and inside(a) for a in argv) or any(a.startswith("--git-dir=") and inside(a[10:]) for a in argv)
        if inside(where) or named:
            out.append(dict(e))
    return out


def machine(looker: Looker, *more: Path) -> dict[str, Any]:
    """What is taken of the machine round the repo before and after: every entry of the home
    folder and the temporary folder's listing."""
    return {"home": s.snapshot(looker.home), "temp": sorted(os.listdir(looker.temp)), **{str(p): s.snapshot(p) for p in more}}


def port_listens(port: int) -> bool:
    import socket

    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def left_behind(looker: Looker, before: Mapping[str, Any], work: Path | None = None, grace: float = 2.0) -> list[str]:
    """What a look left on the machine, against `machine()` taken before it: nothing, when KD.33
    holds. The ports are the ones the look and the tools it started were seen to call (its own
    local server's, a job's gateway's): other programs of this machine open and close ports of
    their own all the time, so a listing of every port would tell nothing."""
    wrong = []
    if work is not None and os.path.lexists(work):
        wrong.append(f"the work folder is still there: {work}")
    now = machine(looker)
    wrong += [f"home changed: {k}" for k in s.moved(before["home"], now["home"])]
    wrong += [f"the temporary folder holds {name}" for name in now["temp"] if name not in before["temp"]]
    deadline = time.monotonic() + grace          # the look has ended: what it started has ended with it
    while any(alive(p) for p in looker.pids()) and time.monotonic() < deadline:
        time.sleep(0.1)
    wrong += [f"a process the look started still runs: {p}" for p in looker.pids() if alive(p)]
    wrong += [f"a process still names the test's folder: {line}" for line in s.processes_under(str(looker.tmp))]
    ports = sorted({int(r["port"]) for r in looker.requests() if r.get("host") in ("127.0.0.1", "localhost", "::1")})
    wrong += [f"a port the look used still listens: {p}" for p in ports if port_listens(p)]
    return wrong


# ---------------------------------------------------------------- fixtures, shared by the two test files

def built() -> bool:
    """Whether the demo's build is there to import. Before it is, no fixture here does anything,
    and each test fails inside its own call (`conftest.py`)."""
    import importlib

    try:
        for module in (s.DEMO, s.LOOK):
            importlib.import_module(module)
    except ImportError:
        return False
    return True


def make_fixtures() -> tuple[Any, Any]:
    import pytest

    @pytest.fixture
    def samples(tmp_path: Path) -> Any:
        """Make a sample repo with the person's machine round it (`kd_repo.sample`)."""
        import kd_repo

        made: list[Any] = []

        def make(**options: Any) -> Any:
            if not built():
                return None
            one = kd_repo.sample(tmp_path / f"sample{len(made)}", **options)
            made.append(one)
            return one

        yield make
        for one in made:
            one.close()

    @pytest.fixture
    def lookers(tmp_path: Path, fixture_demo: Any) -> Any:
        """Make a `Looker`. `None` when the lab's modules are not there."""
        made: list[Looker] = []

        def make(*, with_demo: bool = False, **options: Any) -> Any:
            if not built():
                return None
            one = Looker(tmp_path / f"looker{len(made)}", demo=fixture_demo if with_demo else None, **options)
            made.append(one)
            return one

        yield make
        for one in made:
            one.close()

    return samples, lookers
