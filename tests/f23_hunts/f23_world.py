"""The world of these tests: the desk of `f23_desk.py` in a person's home folder made for the test,
the lab's home beside it, and the lab's local server started by `poisson up` as a person starts it.

Nothing is stood in. Break, Prove and Trace are the installed ones, the server is a process of its
own, and a hunt is made by running Break's own command in the system's folder: through the lab
(`poisson break hunt`) or with `poisson-break` itself. No model is called and nothing is priced.

A world reads no configuration of the machine's or the person's, no key, and no store or agent
version that the machine's environment names.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import f23_desk as desk
import f23_rules as rules
from f0_support import PROVIDER_KEYS, Api, Reply, free_port, q, until
from poisson_contract_tests.plugin import TEST_INSTALL

#: Variables of the lab's, of Break's and of Prove's that no child of a test inherits.
NOT_INHERITED = ("F23_STARTED", "F23_CONNECTED", "F23_PROCESSES", "F23_SLOW", "F23_SLOW_WRITES", "F23_EDIT", "POISSON_PROVE_STORE", "POISSON_AGENT_VERSION", "POISSON_LAB_TEST_PORT", "POISSON_LAB_HOME", "POISSON_CLOUD_ADDRESS",
                 "PYTHONSTARTUP", "F23_STOP", desk.NAMES_KEY_ENV)


#: Read by every Python a world starts, before anything else of it runs: each start leaves its
#: command line in one file, and each connection it opens leaves its address in another. A test
#: reads them to say that a program was not started, or that nothing was reached but the local server.
WATCH = '''import json
import os
import socket
import sys


def _note(variable, what):
    path = os.environ.get(variable)
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps(what) + "\\n")
    except OSError:
        pass


_note("F23_STARTED", list(getattr(sys, "orig_argv", [])))
_note("F23_PROCESSES", {"pid": os.getpid(), "argv": list(getattr(sys, "orig_argv", [])), "version": os.environ.get("POISSON_AGENT_VERSION")})
_connect, _connect_ex = socket.socket.connect, socket.socket.connect_ex


def _address(address):
    return [str(part) for part in address] if isinstance(address, tuple) else [str(address)]


def connect(self, address):
    _note("F23_CONNECTED", _address(address))
    return _connect(self, address)


def connect_ex(self, address):
    _note("F23_CONNECTED", _address(address))
    return _connect_ex(self, address)


socket.socket.connect, socket.socket.connect_ex = connect, connect_ex

# A test may slow each write under one folder, so that a kill lands while the command still writes.
_slow = os.environ.get("F23_SLOW_WRITES")
if _slow:
    import time

    _under, _, _seconds = _slow.rpartition("=")

    def _pause(event, args):
        writes = event == "open" and len(args) > 2 and (
            (isinstance(args[1], str) and set(args[1]) & set("wxa")) or (isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)))
        if event == "os.rename" or writes:
            try:
                path = os.fspath(args[0])
            except TypeError:
                return
            if isinstance(path, bytes):
                path = os.fsdecode(path)
            if os.path.abspath(path).startswith(_under):
                time.sleep(float(_seconds))

    sys.addaudithook(_pause)
'''


def lab_source() -> str:
    """The folder the lab is imported from, so that a child process runs the same code."""
    import poisson_labs

    return str(Path(poisson_labs.__file__).resolve().parents[1])


class World:
    """One desk, one home, one server. `lay` holds the options of `f23_desk.lay`. With `up` false no
    server is started and the folder is not registered."""

    def __init__(self, tmp: Path, *, up: bool = True, environ: Mapping[str, str] | None = None, at: str = desk.SYSTEM, **lay: Any) -> None:
        self.tmp = tmp
        self.person = tmp / "person"
        self.home = tmp / "lab-home"
        self.person.mkdir(parents=True)
        self.folder = desk.lay(self.person / at, **lay)
        self.sys = (lay.get("setup") or {}).get("name", desk.SYSTEM)
        #: Break's output folder, as the settings name it.
        self.kept_in = (lay.get("settings") or {}).get("output") or "break-runs"
        self.port = free_port()
        watch = tmp / "watch"
        watch.mkdir()
        (watch / "sitecustomize.py").write_text(WATCH, encoding="utf-8")
        self._started, self._connected, self._processes = tmp / "started.jsonl", tmp / "connected.jsonl", tmp / "processes.jsonl"
        self.env = {key: value for key, value in os.environ.items() if key not in (*PROVIDER_KEYS, *NOT_INHERITED)}
        self.env.update({
            "HOME": str(self.person), "POISSON_LAB_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1", "XDG_STATE_HOME": str(tmp / "xdg-state"),
            "XDG_CONFIG_HOME": str(tmp / "xdg-config"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "NO_COLOR": "1",
            "BROWSER": "true", desk.NAMES_KEY_ENV: desk.NAMES_KEY,
            "PYTHONPATH": os.pathsep.join([str(watch), lab_source(), *[p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]]),
            "F23_STARTED": str(self._started), "F23_CONNECTED": str(self._connected), "F23_PROCESSES": str(self._processes),
            # The installed tools' commands stand beside this Python; a person's own are not looked for.
            "PATH": os.pathsep.join([str(Path(sys.executable).parent), "/usr/bin", "/bin", "/usr/local/bin", "/opt/homebrew/bin"]),
            **(environ or {})})
        self.served = False
        if up:
            self.up()

    # ---- the commands, each a child process in the system's folder

    def run(self, argv: Sequence[str], *, cwd: Path | None = None, environ: Mapping[str, str | None] | None = None,
            timeout: float = 180.0) -> subprocess.CompletedProcess[str]:
        env = dict(self.env)
        for key, value in (environ or {}).items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return subprocess.run(list(argv), cwd=str(cwd or self.folder), env=env, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, check=False)

    def poisson(self, *args: str, **how: Any) -> subprocess.CompletedProcess[str]:
        """The lab's command."""
        return self.run([sys.executable, "-m", "poisson_labs", *args], **how)

    def breaks(self, *args: str, **how: Any) -> subprocess.CompletedProcess[str]:
        """Break's own command, with no lab in between."""
        return self.run([sys.executable, "-m", "poisson_break", *args], **how)

    def up(self, environ: Mapping[str, str | None] | None = None) -> None:
        """Start the server, which registers this folder. `environ` is for the server alone."""
        done = self.poisson("up", "--port", str(self.port), environ=environ)
        assert done.returncode == 0, done.stdout + done.stderr
        self.served = True

    def down(self) -> None:
        if self.served:
            self.poisson("down", timeout=30)
            self.served = False

    def restart(self, environ: Mapping[str, str | None] | None = None) -> None:
        self.down()
        self.up(environ)

    def close(self) -> None:
        """Stop the server. Never part of what a test holds."""
        try:
            self.down()
        except Exception:  # noqa: BLE001 - a world that would not stop is stopped with the run
            pass

    # ---- what was started, and what was reached

    @staticmethod
    def _lines(file: Path) -> list[list[str]]:
        try:
            return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:
            return []

    def started(self) -> list[list[str]]:
        """The command line of each Python this world has started, the server's children among them."""
        return self._lines(self._started)

    def processes(self) -> list[dict[str, Any]]:
        """Each Python this world has started: its process id, its command line, and the agent
        version its environment named as it began."""
        return self._lines(self._processes)  # type: ignore[return-value]

    def connected(self) -> list[list[str]]:
        """The address of each connection a Python of this world has opened."""
        return self._lines(self._connected)

    # ---- the server

    @property
    def install(self) -> str:
        """The install's id, once the server has made it."""
        return rules.install_of(self.home) if (self.home / "install").is_file() else ""

    @property
    def api(self) -> Api:
        token = (self.home / "service.token").read_text(encoding="utf-8").strip()
        return Api(f"http://127.0.0.1:{self.port}/api/v1", token, TEST_INSTALL)

    def preview(self, key: str, *, system: str | None | bool = True) -> Reply:
        """The preview call for one record, of this world's system unless told otherwise."""
        named = self.sys if system is True else system
        return self.api.get(f"/results/{q(key)}/preview", query=None if not named else {"system": named})

    def record(self, key: str, **how: Any) -> dict[str, Any]:
        """A record the server answers with, or the test's failure with what it said."""
        reply = self.preview(key, **how)
        assert reply.status == 200, f"no record for {key}: {reply.status} {str(reply.raw)[:400]}"
        return read(reply.raw)

    def answer(self, key: str) -> dict[str, Any]:
        """One run as the server answers for it, by its name or its id."""
        return dict(self.api.get(f"/runs/{q(key)}").must_be(200).json)

    def here_now(self) -> dict[str, Any]:
        """Which agent version the folder holds, as the server answers."""
        return dict(self.api.get(f"/systems/{q(self.sys)}/agent-version").must_be(200).json)

    def listed(self) -> list[dict[str, Any]]:
        return list(self.api.items(f"/systems/{q(self.sys)}/runs"))

    # ---- the setup, as a person changes it

    def write_setup(self, **options: Any) -> None:
        """Write the setup file anew and commit it; the server reads it as it stands."""
        (self.folder / "poisson.toml").write_text(desk.setup_text(**options), encoding="utf-8")
        desk.git(self.folder, "add", "-A")
        desk.git(self.folder, "commit", "-q", "--allow-empty", "-m", "the setup")
        self.sys = options.get("name", desk.SYSTEM)

    def write_settings(self, **options: Any) -> None:
        (self.folder / "break.toml").write_text(desk.break_text(**options), encoding="utf-8")
        self.kept_in = options.get("output", "break-runs") or "break-runs"
        desk.git(self.folder, "add", "-A")
        desk.git(self.folder, "commit", "-q", "--allow-empty", "-m", "the settings")

    def keyed(self) -> str:
        """Tool names keyed from here on, under the tests' own key. The key."""
        self.write_setup(cloud={"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV})
        return desk.NAMES_KEY

    # ---- hunts

    def do(self, command: str, *args: str, lab: bool = True, stop_at: int | None = None, environ: Mapping[str, str | None] | None = None,
           check: bool = True, saves: Path | None = None) -> subprocess.CompletedProcess[str]:
        """Run one of Break's commands in the system's folder, to its end: through the lab, or with
        Break alone. `stop_at` ends Break's process, as a kill does, before that run of the command
        is made; the runs before it are kept. With `saves`, a line is saved in that file as the
        command's first run of the agent begins."""
        env = dict(environ or {})
        if saves is not None:
            note = self.tmp / f"edit-{time.monotonic_ns()}"
            note.write_text(str(saves), encoding="utf-8")
            env["F23_EDIT"] = str(note)
        if stop_at is not None:
            stop = self.tmp / f"stop-{time.monotonic_ns()}"
            stop.write_text(f"{stop_at} 0", encoding="utf-8")
            env["F23_STOP"] = str(stop)
        words = [command, *args, "--yes"]
        done = self.poisson("break", *words, environ=env) if lab else self.breaks(*words, environ=env)
        if stop_at is not None:
            assert done.returncode == 26, f"{command} was to be cut before its run {stop_at}:\n{done.stdout}\n{done.stderr}"
        elif check:
            assert done.returncode == 0, f"poisson-break {' '.join(words)}:\n{done.stdout}\n{done.stderr}"
        return done

    def hunt(self, name: str, **how: Any) -> subprocess.CompletedProcess[str]:
        """A new hunt of this name: its control, its search and its shrink."""
        return self.do("hunt", "--name", name, **how)

    def go_on(self, name: str, **how: Any) -> subprocess.CompletedProcess[str]:
        """The same hunt opened again, under the settings as they are now."""
        return self.do("hunt", "--hunt", name, **how)

    def confirm(self, name: str, *more: str, **how: Any) -> subprocess.CompletedProcess[str]:
        return self.do("confirm", "--hunt", name, *more, **how)

    def recheck(self, name: str, *more: str, **how: Any) -> subprocess.CompletedProcess[str]:
        return self.do("recheck", "--hunt", name, *more, **how)

    def rate(self, *more: str, **how: Any) -> str:
        """A rate, which Break names itself. The name of the hunt it is kept as."""
        before = {path.name for path in self.output().iterdir()} if self.output().is_dir() else set()
        self.do("rate", *more, **how)
        made = sorted({path.name for path in self.output().iterdir()} - before)
        assert len(made) == 1, f"a rate makes one hunt's folder, and this one made {made}"
        return made[0]

    def output(self) -> Path:
        return self.folder / self.kept_in

    @property
    def aside(self) -> Path:
        """A folder beside the system's, for what a test sets apart."""
        return self.person

    def hunt_folder(self, name: str, *, output: Path | None = None) -> Path:
        return (output or self.output()) / name

    def runs_of(self, name: str, *, output: Path | None = None) -> list[rules.Run]:
        """The runs a hunt's store holds, each read from Break's and Prove's own files."""
        return rules.runs_of(self.hunt_folder(name, output=output), self.sys, self.install)

    def runs_at(self, name: str, stage: str, *, output: Path | None = None) -> list[rules.Run]:
        return [run for run in self.runs_of(name, output=output) if run.stage == stage]

    def run_of(self, name: str, stage: str, *, output: Path | None = None) -> rules.Run:
        found = [run for run in self.runs_of(name, output=output) if run.stage == stage]
        assert len(found) == 1, f"the hunt {name} holds {len(found)} runs of the stage {stage}"
        return found[0]

    # ---- the command that writes a hunt's records

    def write(self, *args: str, **how: Any) -> subprocess.CompletedProcess[str]:
        return self.poisson("results", "write", *args, **how)

    # ---- the lab's home, as a person changes it

    def forget(self) -> None:
        """Stop the server and take this system out of the lab's home, as a person does before a
        folder is registered again from another place or under another name. The install stays."""
        self.down()
        for pointer in (self.home / "systems").glob(f"{self.sys}.json"):
            pointer.unlink()

    def rename(self, name: str) -> None:
        """The same folder, registered under another name."""
        self.forget()
        self.write_setup(name=name)
        self.up()

    def move(self, to: Path) -> None:
        """The folder moved to another place, and registered from there."""
        self.forget()
        shutil.move(str(self.folder), str(to))
        self.folder = to
        self.up()

    def second(self, at: str, *, copy_of: Path | None = None, **lay: Any) -> "World":
        """Another system's folder beside this one, served by the same server from the same home.
        With `copy_of`, the folder is a copy of that one as it stands, under the name `lay` gives."""
        other = World.__new__(World)
        other.__dict__.update(self.__dict__)
        other.env = dict(self.env)
        other.sys = (lay.get("setup") or {}).get("name", desk.SYSTEM)
        other.kept_in = (lay.get("settings") or {}).get("output") or self.kept_in
        if copy_of is None:
            other.folder = desk.lay(self.person / at, **lay)
        else:
            other.folder = self.person / at
            shutil.copytree(copy_of, other.folder, symlinks=True)
            other.write_setup(**(lay.get("setup") or {}))
        done = other.poisson("up", "--port", str(self.port))
        assert done.returncode == 0 and "not registered" not in done.stdout, done.stdout + done.stderr
        return other


def lay_ordinary_run(world: World, source: Path, name: str = "an-ordinary-sweep") -> str:
    """Lay a run in the system's own Prove store that is no hunt's: the rows of one run of a hunt,
    Break's record on each and all, under a manifest without Break's mark. Prove's id for it."""
    import f23_made as made

    store = world.folder / "prove-runs"
    shutil.copytree(source, store / name)

    def unmark(manifest: dict[str, Any]) -> None:
        manifest.update(backend="callable", run_id=name)
        manifest["environment"] = {key: value for key, value in manifest["environment"].items() if key not in ("hunt", "stage")}

    made.edit_manifest(store / name, unmark)
    made.edit_rows(store / name, lambda _, row: row.update(run_id=name))
    return name


def read(raw: bytes) -> dict[str, Any]:
    """A record's bytes as plain values, each number of the type its text has: `1` a whole number,
    `1.0` not."""
    held = json.loads(raw)
    assert isinstance(held, dict)
    return held


def kill_at(world: World, argv: Sequence[str], seen: Any, *, timeout: float = 60.0, environ: Mapping[str, str] | None = None) -> int:
    """Start a command and kill it the moment `seen()` is true. The exit status."""
    child = subprocess.Popen(list(argv), cwd=str(world.folder), env={**world.env, **(environ or {})}, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + timeout
        while child.poll() is None and not seen() and time.monotonic() < deadline:
            time.sleep(0.001)
        if child.poll() is None:
            child.send_signal(signal.SIGKILL)
        return child.wait(10)
    finally:
        if child.poll() is None:
            child.kill()


__all__ = ["World", "kill_at", "lay_ordinary_run", "read", "until"]
