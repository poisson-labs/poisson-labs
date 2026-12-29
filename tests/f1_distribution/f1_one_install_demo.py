"""Steps 17 to 21 of the one install's end-to-end test (F1.34, F1.38): the demo's first run, on the
installed wheel, driven once and kept.

The run is made in a fresh environment of its own with an empty home folder: `poisson` at a
pseudo-terminal in a new empty folder, the demo laid down, one conversation, then a baseline and
a comparison planned and started the way the dashboard's pages do it, over loopback. Every
Python the run starts has the loopback-only bar first on its path
(`f1_children/f1_loopback_only`). Nothing here asserts what a screen says: each step keeps what
it saw, and `test_f1_one_install_demo.py` holds it. A step whose mechanics broke keeps its
traceback, and the steps after it say which step they wait on.

Nothing of the demo is written here: its manifest is read from the installed distribution.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import pty
import re
import select
import signal
import subprocess
import sys
import time
import traceback
import urllib.parse
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

import f1_one_install as s5
import f1_support as s
from f1_support import Lab, Ran

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parents[1]))  # the tests' shared port picker
from lab_ports import TEST_PORT_VARIABLE, lab_port  # noqa: E402

LOOPBACK_ONLY = str(s.CHILDREN / "f1_loopback_only")
REFUSED_LOG = "F1_LOOPBACK_ONLY_LOG"
USE_THE_DEMO = "1 Use the demo repo"
RUN_IT = "Run it? [y/N]"
#: How long one job may take: real Prove replays every recorded conversation of a side.
JOB_SECONDS = 30 * 60.0
TERMINAL = ("done", "stopped", "failed")
CONTRACT = "1.1"
#: The steps in the order they are made. `install` is steps 1 to 3 in this journey's own
#: environment; `17` is the first run up to the repo choice; `17-demo` is the choice of the demo.
STEPS = ("install", "17", "17-demo", "18", "19", "20", "21")
#: The steps a stand-in tool or a stand-in demo cannot make.
NEEDS_REAL = ("17-demo", "18", "19", "20", "21")


# --- a command at a pseudo-terminal ---------------------------------------------------------------

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\x1b[=>]|\r")


class Terminal:
    """A command run at a pseudo-terminal in plain lines (`NO_COLOR` set, `TERM=dumb`): what it
    printed, and lines typed at it as a person types them."""

    def __init__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str]) -> None:
        self.argv = [str(one) for one in argv]
        self.master, slave = pty.openpty()
        self.child = subprocess.Popen(self.argv, cwd=str(cwd), env={**env, "NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "200", "LINES": "50"},
                                      stdin=slave, stdout=slave, stderr=slave, start_new_session=True, close_fds=True)  # fmt: skip
        os.close(slave)
        self.raw = b""
        self.typed: list[str] = []
        self.code: int | None = None
        self.ended = False

    @property
    def text(self) -> str:
        return ANSI.sub("", self.raw.decode("utf-8", "replace"))

    @property
    def flat(self) -> str:
        return re.sub(r"\s+", " ", self.text)

    def read(self, seconds: float) -> bool:
        """Read what was printed, waiting at most `seconds` for it. True when something came."""
        if self.ended:
            return False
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
            held = self.flat[after:]
            return bool(what.search(held)) if isinstance(what, re.Pattern) else what in held

        while not there():
            left = deadline - time.monotonic()
            if left <= 0 or (self.child.poll() is not None and not self.read(0.2)):
                return there()
            self.read(min(left, 0.2))
        return True

    def quiet(self, seconds: float, most: float = 60.0) -> None:
        """Read until nothing has been printed for `seconds`, or `most` seconds have passed."""
        deadline = time.monotonic() + most
        last = time.monotonic()
        while time.monotonic() < deadline and time.monotonic() - last < seconds and self.child.poll() is None:
            if self.read(0.2):
                last = time.monotonic()

    def type(self, line: str) -> int:
        """Type a line and Enter. Gives how much had been printed when it was typed."""
        at = len(self.flat)
        self.typed.append(line)
        os.write(self.master, (line + "\n").encode())
        return at

    def end(self, seconds: float = 30.0) -> int | None:
        """Wait for the command to end, and kill it, by its own process group, when it has not."""
        if self.ended:
            return self.code
        deadline = time.monotonic() + seconds
        while self.child.poll() is None and time.monotonic() < deadline:
            self.read(0.2)
        while self.read(0.2):
            pass
        self.code = self.child.poll()
        if self.code is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(self.child.pid, signal.SIGKILL)  # this journey's own process, by its id
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.child.wait(10)
        with contextlib.suppress(OSError):
            os.close(self.master)
        self.ended = True
        return self.code


def to_the_repo_choice(term: Terminal, seconds: float = 240.0) -> bool:
    """A first run taken to its repo choice: a `[y/N]` question on the way is answered `n`, and
    anything else that has waited five seconds with nothing printed is answered with Enter. True
    once `1 Use the demo repo` is on the screen."""
    deadline = time.monotonic() + seconds
    last = time.monotonic()
    answered = -1
    while time.monotonic() < deadline:
        if term.read(0.3):
            last = time.monotonic()
        if USE_THE_DEMO in term.flat:
            term.quiet(0.5, 2.0)  # the lines under it are written one at a time
            return True
        if term.child.poll() is not None:
            break
        tail = term.flat.rstrip()
        if tail.endswith("[y/N]") and len(tail) != answered and time.monotonic() - last >= 0.5:
            term.type("n")
            term.quiet(0.5, 2.0)
            answered, last = len(term.flat.rstrip()), time.monotonic()
        elif time.monotonic() - last >= 5.0:
            term.type("")
            last = time.monotonic()
    term.quiet(0.5, 2.0)
    return USE_THE_DEMO in term.flat


# --- the local server, over loopback, with the standard library ------------------------------------


@dataclass
class Reply:
    method: str
    path: str
    status: int
    headers: dict[str, str]
    text: str

    @property
    def json(self) -> Any:
        return json.loads(self.text)

    def must_be(self, status: int) -> Reply:
        assert self.status == status, f"{self.method} {self.path} answered {self.status}, not {status}:\n{self.text[:2000]}"
        return self

    def kept(self) -> dict[str, Any]:
        return {"call": f"{self.method} {self.path}", "status": self.status, "text": self.text}


def q(name: Any) -> str:
    return urllib.parse.quote(str(name), safe="")


class Server:
    """The lab's local server, found the way a client finds it: the address, token and install
    files of the lab's home. `ask` calls it as a command does, with the token; `page` calls it
    as the dashboard's page does, with the session's cookie and no token."""

    def __init__(self, home: Path) -> None:
        address = (home / "service.address").read_text(encoding="utf-8").strip()
        found = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/api/v1", address)
        assert found is not None, f"the address file names no loopback address: {address!r}"
        self.port = int(found.group(1))
        self.token = (home / "service.token").read_text(encoding="utf-8").strip()
        self.install = (home / "install").read_text(encoding="utf-8").strip()
        self.cookie: str | None = None
        self.session_from: str | None = None
        self.calls: list[dict[str, Any]] = []

    def send(self, method: str, path: str, headers: dict[str, str], body: Any = None, timeout: float = 120.0) -> Reply:
        raw = None if body is None else json.dumps(body).encode("utf-8")
        if raw is not None:
            headers["Content-Type"] = "application/json"
        headers.setdefault("Host", f"127.0.0.1:{self.port}")
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(method, path, body=raw, headers=headers)
            got = connection.getresponse()
            data = got.read()
            reply = Reply(method, path, got.status, {name.lower(): value for name, value in got.getheaders()}, data.decode("utf-8", "replace"))
        finally:
            connection.close()
        self.calls.append({"call": f"{method} {path}", "status": reply.status, "as": headers.get("X-Poisson-Client")})
        return reply

    def ask(self, method: str, path: str, body: Any = None, timeout: float = 120.0) -> Reply:
        headers = {"Authorization": f"Bearer {self.token}", "X-Poisson-Client": "cli", "X-Poisson-Contract": CONTRACT,
                   "X-Poisson-Install": self.install, "Accept": "application/json"}  # fmt: skip
        if method == "POST":
            headers["Idempotency-Key"] = uuid.uuid4().hex
        return self.send(method, "/api/v1" + path, headers, body, timeout)

    def health(self) -> int | None:
        try:
            return self.ask("GET", "/health", timeout=5.0).status
        except OSError:
            return None

    # the dashboard's side

    def open_session(self, opened: str | None) -> str:
        """A dashboard session: through the address the chat had the browser open, when it
        opened one and its one-time code is still good, else through a fresh one-time code, as
        opening the page from the terminal again gives. Says which."""
        if opened is not None:
            split = urllib.parse.urlsplit(opened)
            if split.hostname in ("localhost", "127.0.0.1") and split.port == self.port:
                target = (split.path or "/") + ("?" + split.query if split.query else "")
                reply = self.send("GET", target, {"Host": split.netloc})
                held = reply.headers.get("set-cookie")
                if held:
                    self.cookie, self.session_from = held.split(";")[0], "the address the chat opened"
                    return self.session_from
        code = self.ask("POST", "/session/code").must_be(201).json["code"]
        reply = self.send("GET", "/?code=" + q(code), {"Host": f"localhost:{self.port}"})
        held = reply.headers.get("set-cookie")
        assert held, f"a fresh one-time code opened no session: {reply.status}\n{reply.text[:1000]}"
        self.cookie, self.session_from = held.split(";")[0], "a fresh one-time code"
        return self.session_from

    def page(self, method: str, path: str, body: Any = None, query: Mapping[str, Any] | None = None, timeout: float = 120.0) -> Reply:
        """One call as the dashboard's page makes it: the cookie, the `dashboard` client word,
        its own origin on a call that changes something, and no token."""
        assert self.cookie is not None, "no dashboard session is open"
        headers = {"Cookie": self.cookie, "X-Poisson-Client": "dashboard", "X-Poisson-Contract": CONTRACT, "Accept": "application/json",
                   "Host": f"localhost:{self.port}"}  # fmt: skip
        if method == "POST":
            headers["Origin"] = f"http://localhost:{self.port}"
            headers["Idempotency-Key"] = uuid.uuid4().hex
        target = "/api/v1" + path + ("?" + urllib.parse.urlencode(query) if query else "")
        return self.send(method, target, headers, body, timeout)

    def listed(self, path: str, query: Mapping[str, Any] | None = None, *, page: bool = False) -> list[dict[str, Any]]:
        """Every item of a list, each page followed to the last."""
        out: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(500):
            asked = {"limit": 200, **(query or {}), **({"cursor": cursor} if cursor else {})}
            if page:
                reply = self.page("GET", path, query=asked)
            else:
                reply = self.ask("GET", path + "?" + urllib.parse.urlencode(asked))
            held = reply.must_be(200).json
            out += held["items"]
            cursor = held.get("next_cursor")
            if cursor is None:
                return out
        raise AssertionError(f"{path} did not reach its last page")

    def jobs(self) -> list[dict[str, Any]]:
        return self.listed("/jobs")


# --- what is under a folder, before and after ------------------------------------------------------


def written(root: Path) -> dict[str, tuple[Any, ...]]:
    """Every file and link under `root`: its size and when it was last written."""
    out: dict[str, tuple[Any, ...]] = {}
    for folder, _, names in os.walk(root):
        for name in names:
            path = Path(folder) / name
            try:
                held = path.lstat()
            except OSError:
                continue
            out[path.relative_to(root).as_posix()] = (held.st_size, held.st_mtime_ns)
    return out


# --- children of the journey's own environment ------------------------------------------------------

MANIFEST = (
    "import importlib.metadata as m, sys\n"
    "files = [f for f in (m.distribution('poisson-labs-demo').files or []) if f.name == 'demo.json' and len(f.parts) == 2]\n"
    "assert len(files) == 1, files\n"
    "sys.stdout.write(files[0].locate().read_text(encoding='utf-8'))\n"
)
ROWS = (
    "import json, sys\n"
    "from poisson_prove.store import Store\n"
    "frame = Store(sys.argv[1]).read(sys.argv[2], meta=False)\n"
    "out = [{'config_hash': str(r['config_hash']), 'seed': int(r['seed']), 'scenario': r['config'].get('scenario'),\n"
    "        'replicate_index': int(r['replicate_index']), 'outcome': r['outcome'] if isinstance(r['outcome'], str) else None}\n"
    "       for r in frame.to_dict('records')]\n"
    "print(json.dumps(out))\n"
)


class Demo:
    """The demo's first run in one fresh environment, each step's output kept."""

    def __init__(self, lab: Lab) -> None:
        import test_f1_one_install_end_to_end as end_to_end

        self.lab = lab
        self.journey = end_to_end.Journey(lab, "journey-demo")
        self.env = self.journey.env
        self.home = self.env.home
        #: The new empty folder `poisson` is run in.
        self.acted = self.journey.empty
        #: Where a clean machine keeps the lab's home and the chat's state folder.
        self.lab_home = self.home / ".poisson" / "lab"
        self.state = self.home / ".local" / "state" / "poisson-labs"
        #: This journey's own records, its stand-in for the browser, and the bar's log.
        self.kept = self.journey.folder / "kept"
        self.kept.mkdir()
        self.refused = self.kept / "refused.log"
        self.browser_log = self.kept / "browser.log"
        browser = self.kept / "browser"
        browser.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$@" >> "{self.browser_log}"\n', encoding="utf-8")
        browser.chmod(0o755)
        self.browser = browser
        # The keychain: a stand-in `security` first on the journey's PATH, as journey A's machine
        # has, so the keys step never looks in this computer's own keychain. It notes the command
        # lines it is started with and holds nothing: every look-up finds no item and every write
        # is refused.
        self.keychain_log = self.kept / "keychain.log"
        self.keychain = self.kept / "bin" / "security"
        self.keychain.parent.mkdir()
        self.keychain.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{self.keychain_log}"\nexit 44\n', encoding="utf-8")
        self.keychain.chmod(0o755)
        #: The port the lab's local server takes when it is started with no `--port` (the first
        #: run): one of the run's own, never 7878, so two runs on one computer keep apart.
        self.lab_port = lab_port()
        self.seen: dict[str, dict[str, Any]] = {}
        self.broke: dict[str, str] = {}
        self.waits: dict[str, str] = {}
        self.terms: list[Terminal] = []
        self.stand_ins: list[str] = []
        self.manifest: dict[str, Any] = {}
        self.versions: dict[str, str] = {}
        self.server: Server | None = None
        #: The home folder's files before the first run and after the last step, the journey's
        #: own folder at the end, what the bar refused, and whether the server outlived `poisson down`.
        self.before: dict[str, tuple[Any, ...]] = {}
        self.looked = False
        self.after: dict[str, tuple[Any, ...]] = {}
        self.left: list[str] = []
        self.refused_lines: list[str] = []
        self.still_answering: bool | None = None

    # ---- the environment every command of the journey is given

    def environ(self) -> dict[str, str]:
        """The journey's own environment (an empty home folder, no cache, no key), with the
        loopback-only bar first on the path of every Python, a stand-in for the browser that
        writes down the address it is asked to open, and the stand-in keychain first on PATH."""
        made = self.journey.environ()
        made.update({"PYTHONPATH": LOOPBACK_ONLY, REFUSED_LOG: str(self.refused), "BROWSER": str(self.browser),
                     "PATH": f"{self.keychain.parent}{os.pathsep}{made['PATH']}", TEST_PORT_VARIABLE: str(self.lab_port)})
        return made

    def keychain_lines(self) -> list[str]:
        """Each command line the stand-in keychain was started with, oldest first."""
        return [line for line in self.keychain_log.read_text(encoding="utf-8").splitlines() if line.strip()] if self.keychain_log.is_file() else []

    def sh(self, key: str, command: str, *, cwd: Path | None = None, timeout: float = 300) -> Ran:
        began = time.monotonic()
        ran = s.run(["/bin/sh", "-c", command], env=self.environ(), cwd=cwd or self.acted, timeout=timeout)
        self.journey.times[key] = time.monotonic() - began
        self.journey.kept[key] = ran
        return ran

    def py(self, code: str, *args: str | Path, timeout: float = 300) -> Ran:
        return s.run([self.env.python, "-c", code, *args], env=self.environ(), cwd=self.home, timeout=timeout)

    @property
    def term(self) -> Terminal:
        return self.terms[-1]

    @property
    def system(self) -> str:
        return str(self.manifest["system"])

    @property
    def demo_folder(self) -> Path:
        return self.acted / self.system

    def opened(self) -> list[str]:
        """Each address the browser was asked to open, oldest first."""
        return [line for line in self.browser_log.read_text(encoding="utf-8").splitlines() if line.strip()] if self.browser_log.is_file() else []

    def refusals(self) -> list[str]:
        """What a Python of the journey tried beyond loopback, as the bar wrote it down."""
        return [line for line in self.refused.read_text(encoding="utf-8").splitlines() if line.strip()] if self.refused.is_file() else []

    def screens(self, most: int = 4000) -> str:
        """The end of every chat's screen, for a failure's message."""
        return "\n".join(f"--- chat {at + 1} ({' '.join(term.argv)}), typed {term.typed}\n{term.text[-most:]}" for at, term in enumerate(self.terms))

    # ---- the steps

    def run(self) -> Demo:
        try:
            for name in STEPS:
                self._step(name, getattr(self, "_step_" + name.replace("-", "_")))
        finally:
            self._end()
        return self

    def _step(self, name: str, make: Callable[[], None]) -> None:
        if self.broke:
            self.waits[name] = next(iter(self.broke))
            return
        if name in NEEDS_REAL and self.stand_ins:
            return
        try:
            make()
        except Exception:  # noqa: BLE001 - kept, and said by every test that reads this step
            self.broke[name] = traceback.format_exc()

    def _step_install(self) -> None:
        env = self.env
        assert sorted(path.name for path in env.home.iterdir()) == ["tmp"], "the home folder is not empty at the start"
        made = s.run([sys.executable, "-m", "venv", env.folder], env=env.environ(path_first=False))
        self.journey.kept["1"] = made
        assert made.code == 0, str(made)
        began = time.monotonic()
        installed = self.journey.sh("2", "pip install --pre poisson-labs")
        assert installed.code == 0, str(installed)
        checked = self.journey.sh("3", "pip check")
        self.versions = env.versions()
        self.stand_ins = s5.stand_ins_in(env)
        read = self.py(MANIFEST)
        assert read.code == 0, f"the installed demo's demo.json could not be read\n{read}"
        self.manifest = dict(json.loads(read.out))
        self.seen["install"] = {"seconds": time.monotonic() - began, "check": checked.code, "stand_ins": list(self.stand_ins)}

    def _step_17(self) -> None:
        """`poisson` in the new empty folder, to the repo choice."""
        assert list(self.acted.iterdir()) == [], "the folder poisson is run in is not empty"
        self.before = written(self.home)
        self.looked = True
        term = Terminal([str(self.env.script)], self.acted, self.environ())
        self.terms.append(term)
        reached = to_the_repo_choice(term)
        health, port = None, None
        if (self.lab_home / "service.address").is_file():
            with contextlib.suppress(AssertionError, OSError):
                self.server = Server(self.lab_home)
                health, port = self.server.health(), self.server.port
        self.seen["17"] = {"screen": term.flat, "lines": term.text, "typed": list(term.typed), "reached": reached, "health": health,
                           "port": port, "ended": term.child.poll()}  # fmt: skip
        assert reached, f"the first run never showed {USE_THE_DEMO!r}\n{self.screens()}"

    def _step_17_demo(self) -> None:
        """`1` at the repo choice: the demo laid down, and what the chat shows next, up to the
        question of the plan for one conversation."""
        term = self.term
        at = term.type("1")
        record = self.demo_folder / ".poisson" / "lab" / "demo.json"
        deadline = time.monotonic() + 180
        while not record.is_file() and time.monotonic() < deadline and term.child.poll() is None:
            term.read(0.3)
        laid = record.is_file()
        followed = laid and term.until(RUN_IT, 240, after=at)
        term.quiet(1.0, 5.0)
        self.seen["17-demo"] = {"at": at, "laid": laid, "followed": followed, "screen": term.flat[at:], "lines": term.text,
                                "here": sorted(path.name for path in self.acted.iterdir())}  # fmt: skip
        assert laid, f"`1` laid no demo down at {self.demo_folder}\n{self.screens()}"

    def _server(self) -> Server:
        if self.server is None:
            self.server = Server(self.lab_home)
        return self.server

    def _wait(self, job: str, *, page: bool = False) -> dict[str, Any]:
        """A job to its end, the chat's screen read all the while so that nothing it prints waits."""
        server = self._server()
        deadline = time.monotonic() + JOB_SECONDS
        while True:
            held = (server.page("GET", f"/jobs/{q(job)}") if page else server.ask("GET", f"/jobs/{q(job)}")).must_be(200).json
            if held["status"] in TERMINAL:
                return dict(held)
            assert time.monotonic() < deadline, f"job {job} is still {held['status']} after {JOB_SECONDS:.0f} seconds\n{self.screens()}"
            for term in self.terms:
                term.read(0.5)

    def _step_18(self) -> None:
        """`y` at the plan for one conversation."""
        term = self.term
        at = self.seen["17-demo"]["at"]
        other_chat = not self.seen["17-demo"]["followed"]
        if other_chat:
            # The plan did not follow in the chat that laid the demo down, which step 17's own test
            # says. So that the steps after it are still seen, the one conversation is planned in a
            # chat opened in the demo's folder.
            term.type("/exit")
            term.end(30)
            term = Terminal([str(self.env.script)], self.demo_folder, self.environ())
            self.terms.append(term)
            term.quiet(3.0, 60.0)
            at = term.type("/plan smoke")
            asked = term.until(RUN_IT, 240, after=at)
            assert asked, f"no plan for one conversation asked {RUN_IT!r}\n{self.screens()}"
        server = self._server()
        before = server.jobs()
        at_y = term.type("y")
        deadline = time.monotonic() + 120
        jobs = before
        while len(jobs) <= len(before) and time.monotonic() < deadline:
            term.read(0.5)
            jobs = server.jobs()
        assert len(jobs) == len(before) + 1, f"`y` at the plan started {len(jobs) - len(before)} jobs\n{self.screens()}"
        name = next(job["name"] for job in jobs if job["name"] not in [one["name"] for one in before])
        job = self._wait(name)
        term.until(re.compile(r"resolved \d+ of \d+"), 120, after=at_y)
        deadline = time.monotonic() + 30
        while not self.opened() and time.monotonic() < deadline:
            term.read(0.5)
        term.quiet(1.0, 5.0)
        self.seen["18"] = {"other_chat": other_chat, "jobs_before": before, "job": job, "before_y": term.flat[at:at_y],
                           "after_y": term.flat[at_y:], "opened": self.opened(), "plan": self._plan_of(job)}  # fmt: skip

    def _plan_of(self, job: Mapping[str, Any]) -> dict[str, Any] | None:
        name = (job.get("started") or {}).get("plan")
        if not isinstance(name, str):
            return None
        reply = self._server().ask("GET", f"/plans/{q(name)}")
        return dict(reply.json) if reply.status == 200 else None

    def _started(self, kind: str) -> dict[str, Any]:
        """A plan made and started as the dashboard's page does it: the button's own body for the
        plan, then Start; the job run to its end."""
        server = self._server()
        before = server.jobs()
        plan = server.page("POST", f"/systems/{q(self.system)}/plans", {"kind": kind}).must_be(201).json
        time.sleep(1.0)
        between = server.jobs()
        unstarted = server.page("GET", f"/plans/{q(plan['name'])}").must_be(200).json
        started = server.page("POST", f"/plans/{q(plan['name'])}/start").must_be(202).json
        job = self._wait(started["name"], page=True)
        return {"plan": plan, "jobs_before": before, "jobs_after_plan": between, "plan_before_start": unstarted, "started": started,
                "job": job, "jobs_after": server.jobs()}  # fmt: skip

    def _git_status(self) -> Ran:
        return s.run(["git", "-C", self.demo_folder, "status", "--porcelain", "--untracked-files=all"], env=self.journey.environ(), cwd=self.acted)

    def _record(self) -> dict[str, Any]:
        return dict(json.loads((self.demo_folder / ".poisson" / "lab" / "demo.json").read_text(encoding="utf-8")))

    def _step_19(self) -> None:
        """In the dashboard: Run baseline, then Start."""
        server = self._server()
        opened = self.opened()
        session = server.open_session(opened[-1] if opened else None)
        seen: dict[str, Any] = {"session": session, "record_before": self._record(), "status_before": self._git_status().out}
        seen.update(self._started("baseline"))
        system = q(self.system)
        seen["baseline"] = server.page("GET", f"/systems/{system}/baseline").must_be(200).json
        seen["rows"] = server.listed(f"/runs/{q(seen['baseline']['run']['name'])}/rows", page=True)
        seen["setup"] = server.page("GET", f"/systems/{system}/setup").must_be(200).json
        self.seen["19"] = seen

    def _step_20(self) -> None:
        """Back to changes, Run simulation, then Start; then the verdict asked for in the chat, and
        its figures."""
        server = self._server()
        system = q(self.system)
        seen: dict[str, Any] = {"system": server.page("GET", f"/systems/{system}").must_be(200).json, "record": self._record(),
                                "status": self._git_status().out,
                                "reach": server.ask("POST", f"/systems/{system}/downstream", {"ask": "working_tree"}).kept()}  # fmt: skip
        seen.update(self._started("compare"))
        result = seen["job"].get("result") or {}
        if seen["job"]["status"] == "done" and isinstance(result.get("name"), str):
            comparison = server.page("GET", f"/comparisons/{q(result['name'])}").must_be(200).json
            seen["comparison"] = comparison
            seen["wording"] = server.page("POST", "/wording", {"record": comparison["id"], "part": "verdict"}).kept()
            seen["pairs"] = server.listed(f"/comparisons/{q(result['name'])}/rows", page=True)
        term = self.term
        at = term.type("/verdict")
        term.until("next ", 120, after=at)
        term.quiet(2.0, 10.0)
        seen["chat"] = term.flat[at:]
        at = term.type("/stats")
        term.until("catches a change of", 120, after=at)
        term.quiet(2.0, 10.0)
        seen["stats"] = term.flat[at:]
        self.seen["20"] = seen

    def _step_21(self) -> None:
        """What the checks after step 20 read: every job, the files each kept, the conversations
        Prove stored for it, and what was written and refused."""
        server = self._server()
        jobs = sorted(server.jobs(), key=lambda job: (job.get("created_at") or "", job.get("id") or ""))
        held: dict[str, Any] = {}
        for job in jobs:
            folder = self.lab_home / "jobs" / job["name"]

            def read(name: str, folder: Path = folder) -> Any:
                file = folder / name
                return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None

            file = read("job.json")
            ledger = folder / "ledger.jsonl"
            rows: list[dict[str, Any]] = []
            for run in (file or {}).get("runs") or []:
                ran = self.py(ROWS, self.demo_folder / "prove-runs", str(run["prove_run"]))
                assert ran.code == 0, f"Prove's store could not be read for {job['name']}\n{ran}"
                rows += json.loads(ran.out)
            held[job["name"]] = {"job": job, "file": file, "replay": read("replay.json"), "diff": read("diff.json"),
                                 "ledger": ledger.read_text(encoding="utf-8") if ledger.is_file() else None, "rows": rows}  # fmt: skip
        setup = (self.demo_folder / "poisson.toml").read_text(encoding="utf-8")
        self.seen["21"] = {"jobs": held, "order": [job["name"] for job in jobs], "systems": server.listed("/systems"), "setup": setup,
                           "record": self._record(), "status": self._git_status().out}  # fmt: skip

    # ---- the end: nothing is left running

    def _end(self) -> None:
        for at, term in enumerate(self.terms):
            if not term.ended:
                with contextlib.suppress(OSError):
                    term.type("/exit")
                term.end(30)
            self.journey.kept[f"chat-{at + 1}"] = Ran(term.argv, term.code if term.code is not None else -9, term.text, "")
        with contextlib.suppress(Exception):
            self.sh("down", "poisson down", timeout=120)
        with contextlib.suppress(Exception):
            # the same stop, asked outright, when `poisson down` left the journey's own server answering
            server = Server(self.lab_home) if (self.lab_home / "service.address").is_file() else self.server
            self.still_answering = server is not None and server.health() is not None
            if server is not None and self.still_answering:
                server.send("POST", "/_server/stop", {"Authorization": f"Bearer {server.token}", "X-Poisson-Client": "cli"})
        self.after = written(self.home) if self.looked else {}
        self.left = sorted(path.name for path in self.journey.folder.iterdir())
        self.refused_lines = self.refusals()
        with contextlib.suppress(Exception):
            self._write()

    def _write(self) -> None:
        """Every step's output and exit code, under the journey's own folder."""
        for key, ran in self.journey.kept.items():
            (self.kept / f"step-{key}.txt").write_text(str(ran), encoding="utf-8")
        (self.kept / "seen.json").write_text(json.dumps(self.seen, indent=1, default=str), encoding="utf-8")
        (self.kept / "broke.json").write_text(json.dumps({"broke": self.broke, "waits": self.waits}, indent=1), encoding="utf-8")
        if self.server is not None:
            (self.kept / "calls.json").write_text(json.dumps(self.server.calls, indent=1), encoding="utf-8")


def the_demo(lab: Lab) -> Demo:
    """The demo's journey, made once for the run."""
    return lab.once("journey-demo", lambda: Demo(lab).run())


def at_step(demo: Demo, step: str) -> dict[str, Any]:
    """What a step saw. A step that broke is a plain failure with what broke it and what the
    chats had printed; a step after it says which step it waits on. A step that needs the real
    tools and the real demo fails plainly while a stand-in is installed in place of one."""
    if "install" in demo.broke:
        pytest.fail(f"the journey's own install broke:\n{demo.broke['install']}", pytrace=False)
    if step in NEEDS_REAL and demo.stand_ins:
        pytest.fail("steps 17 to 21 need the real tools and the real demo on the index; installed in their place are stand-ins: "
                    + ", ".join(demo.stand_ins), pytrace=False)  # fmt: skip
    if step in demo.broke:
        pytest.fail(f"step {step} broke:\n{demo.broke[step]}\n{demo.screens()}", pytrace=False)
    if step in demo.waits:
        first = demo.waits[step]
        pytest.fail(f"step {step} waits on step {first}, which broke:\n{demo.broke[first]}", pytrace=False)
    return demo.seen[step]
