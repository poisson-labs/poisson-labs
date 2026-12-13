"""The machine a journey runs on, and the three drivers a journey uses.

A `Machine` is a fresh virtual environment of the running Python with `poisson-labs` installed from
a local folder of wheels, the demo wheel and the tools with it; a home folder and an empty folder
of its own; every Python of the environment barred from the network but for loopback; no provider
key variable set; key-shaped markers planted under other names and in a `.env` file; and a
stand-in for the browser that writes down each address it is asked to open, so the browser engine
opens the same address.

The drivers: `Terminal` (a pseudo-terminal: keys typed as a person types them, the screen read as
text), `Browser` (a real browser engine, opened through the address the lab gave), and `Agent` (a
scripted MCP client over stdio, started as a coding agent starts the server, from the `.mcp.json` the
lab wrote). `Server` reads the local server's API as the command line does, for what the checks
compare against: jobs, plans and the documents Prove and Trace printed.

Nothing here holds a figure: every count, rate, limit and cost a test checks is read from a
document of the run the journey made.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import pty
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
import uuid
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
if str(HERE.parent / "f4_chat") not in sys.path:
    sys.path.append(str(HERE.parent / "f4_chat"))         # the chat tests' terminal; imports nothing of the lab
from f4_screen import Screen  # noqa: E402

if str(HERE.parent) not in sys.path:
    sys.path.append(str(HERE.parent))                     # the tests' shared port picker
from lab_ports import TEST_PORT_VARIABLE, lab_port  # noqa: E402
CHILDREN = HERE / "jn_children"
BAR = CHILDREN / "jn_loopback_only.py"
#: Key-shaped markers. None is a real key; none may appear in any screen, result, request, tape,
#: log or file (JN.3). They are planted under names no provider reads and in a `.env` file.
MARKERS = {
    "JN_PLANTED_SERVICE_TOKEN": "sk-" + "proj-JNMARKERenv0aZ81qLx7Tt3VbQ",
    "MY_OTHER_TOOL_SECRET": "sk-" + "ant-api03-JNMARKERenv1pR5mWq9Kc2Hd",
}
DOTENV_MARKERS = {
    "OPENAI_API_KEY": "sk-" + "proj-JNMARKERdotenv2Zx4Ny8Lb6Gs",
    "SOME_SERVICE_KEY": "JNMARKERdotenv3-key-0f4e9c2a7b",
}
#: The words every marker holds, so a marker cut short is still found.
MARKER_STEM = "JNMARKER"
#: The provider key variables the lab knows. None is set on a journey's machine.
KEY_VARIABLES = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
                 "MISTRAL_API_KEY", "GROQ_API_KEY", "TOGETHER_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY")
#: Escapes a terminal does not show: CSI sequences, operating-system commands such as OSC 8's
#: hyperlinks (ended by BEL or ST), character-set and keypad switches.
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>]")
CONTRACT = "1.1"
#: The demo's one system.
DEMO_SYSTEM = "airline-support"
TERMINAL_STATES = ("done", "stopped", "failed")
#: Jobs of the lab's own that run no conversation and spend nothing: the setup's read of a repo
#: (O11). JN.2 counts the jobs that run conversations against the `y` keys and Start clicks.
NOT_RUNS = ("propose",)
#: How long one job may take: real Prove replays every recorded conversation of a side.
JOB_SECONDS = 20 * 60.0


def setting(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def port_taken(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


@dataclass
class Ran:
    argv: list[str]
    code: int
    out: str
    err: str

    def __str__(self) -> str:
        return f"$ {' '.join(self.argv)}\nexit {self.code}\n--- out\n{self.out[-6000:]}\n--- err\n{self.err[-6000:]}"


def run(args: Sequence[str | Path], *, env: Mapping[str, str], cwd: Path | None = None, given: str | None = None,
        timeout: float = 600) -> Ran:
    done = subprocess.run([str(a) for a in args], env=dict(env), cwd=cwd, input=given, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, check=False)
    return Ran([str(a) for a in args], done.returncode, done.stdout, done.stderr)


# --- the lab's own wheel, and the folder of wheels it is installed from ------------------------------

class NoBuild(Exception):
    """The machine cannot be made: the folder of wheels or the lab's own wheel is missing."""


def index_folder() -> Path:
    value = setting("POISSON_LABS_INDEX")
    if value is None or not Path(value).is_dir():
        raise NoBuild("POISSON_LABS_INDEX names no folder: it must name the folder of wheels the journeys install from "
                      "(the tools, the demo wheel and every requirement; README.md)")
    return Path(value)


def lab_wheel(into: Path) -> Path:
    """The lab's own wheel: `POISSON_LABS_DIST`'s, or one built from this tree with the folder of
    wheels as its only source."""
    given = setting("POISSON_LABS_DIST")
    if given is not None:
        found = sorted(Path(given).glob("poisson_labs-*.whl"))
        if not found:
            raise NoBuild(f"POISSON_LABS_DIST holds no poisson_labs wheel: {given}")
        return found[-1]
    into.mkdir(parents=True, exist_ok=True)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(into), "PIP_CONFIG_FILE": os.devnull, "PIP_NO_CACHE_DIR": "1",
           "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    built = run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-index", "--find-links", index_folder(),
                 "-w", into, REPO], env=env, timeout=600)
    found = sorted(into.glob("poisson_labs-*.whl"))
    if built.code != 0 or not found:
        raise NoBuild(f"the lab's wheel could not be built from {REPO}\n{built}")
    return found[-1]


# --- what is left running, and removing a machine's folder -------------------------------------------

#: How long a machine's programs are given to end of themselves once it is closed: the lab's server
#: stops its jobs and writes its last files after it answers the stop.
SETTLE_SECONDS = 60.0


def programs_of(env: Path) -> list[tuple[int, str]]:
    """The programs running from a machine's environment, `(pid, command line)`: each whose
    command line names a file in that environment's folder. This process is never one."""
    mark = str(env) + os.sep
    done = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True, timeout=60, check=False)
    found = []
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdecimal() and int(pid) != os.getpid() and mark in command:
            found.append((int(pid), command.strip()))
    return found


def wait_for_programs(env: Path, seconds: float = SETTLE_SECONDS) -> list[str]:
    """Wait until no program of the machine's environment runs. One still running after `seconds`
    is stopped (SIGTERM, then SIGKILL), and is returned as `"<pid> <command line>"`."""
    deadline = time.monotonic() + seconds
    while True:
        running = programs_of(env)
        if not running:
            return []
        if time.monotonic() >= deadline:
            break
        time.sleep(0.2)
    for sig, grace in ((signal.SIGTERM, 10.0), (signal.SIGKILL, 10.0)):
        for pid, _ in programs_of(env):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sig)
        until = time.monotonic() + grace
        while programs_of(env) and time.monotonic() < until:
            time.sleep(0.2)
        if not programs_of(env):
            break
    return [f"{pid} {command}" for pid, command in running]


def remove_machine(root: Path, *, seconds: float = SETTLE_SECONDS) -> list[str]:
    """Remove a machine's folder once every program of its environment has ended, so that no
    program writes in it while it is removed. What had to be stopped is returned."""
    left = wait_for_programs(root / "env", seconds)
    shutil.rmtree(root)
    return left


# --- the machine ------------------------------------------------------------------------------------

class Machine:
    """One journey's machine: a fresh environment, a home, the folder the journey acts in."""

    def __init__(self, root: Path, wheel: Path, *, name: str, ollama: bool = False) -> None:
        self.root = root
        self.name = name
        self.env = root / "env"
        self.home = root / "home"
        self.acted = root / "here"
        self.kept = root / "kept"
        for folder in (self.home / "tmp", self.acted, self.kept):
            folder.mkdir(parents=True, exist_ok=True)
        self.lab_home = self.home / ".poisson" / "lab"
        #: The port the lab's local server takes on this machine when it is started with no `--port`
        #: (the chat's first run, `poisson init`, the MCP tools): one of the run's own, never 7878,
        #: so two runs on one computer keep apart. `close()` stops it.
        self.lab_port = lab_port()
        #: Where Ollama is looked for: a loopback port nothing answers at, until a test starts the
        #: stand-in wording model there (A.14's one repeat and A.2's second pass).
        self.model_port = free_port()
        self.refused = self.kept / "refused.log"
        self.browser_log = self.kept / "browser.log"
        self.browser = self.kept / "browser"
        self.browser.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$@" >> "{self.browser_log}"\nexit 0\n', encoding="utf-8")
        self.browser.chmod(0o755)
        # Ollama, installed but not answering until a test starts the stand-in model's server: a
        # command that writes down what it was asked to run and runs nothing (A.2: no model
        # server started by the lab)
        self.bin = self.kept / "bin"
        self.ollama_log = self.kept / "ollama.log"
        if ollama:
            self.bin.mkdir(parents=True, exist_ok=True)
            stand_in = self.bin / "ollama"
            stand_in.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{self.ollama_log}"\n'
                                'case "$1" in --version|-v) echo "ollama version is 0.12.11"; exit 0;; esac\nexit 1\n', encoding="utf-8")
            stand_in.chmod(0o755)
        # The keychain: a stand-in `security` first on PATH, so no journey reaches this computer's
        # own keychain. It notes the command lines it is started with and holds nothing: every
        # look-up finds no item and every write is refused.
        self.bin.mkdir(parents=True, exist_ok=True)
        self.keychain_log = self.kept / "keychain.log"
        keychain = self.bin / "security"
        keychain.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{self.keychain_log}"\nexit 44\n', encoding="utf-8")
        keychain.chmod(0o755)
        # A coding agent is on this machine, as far as `poisson mcp install` can tell (a `~/.claude`
        # folder), so the install writes `.mcp.json` rather than a snippet (B.4).
        (self.home / ".claude").mkdir(parents=True, exist_ok=True)
        # a `.env` file with key-shaped markers beside the folder the person works in, and one in the home
        # folder; the folder itself starts empty
        (self.root / ".env").write_text("".join(f"{k}={v}\n" for k, v in DOTENV_MARKERS.items()), encoding="utf-8")
        (self.home / ".env").write_text("".join(f"{k}={v}\n" for k, v in DOTENV_MARKERS.items()), encoding="utf-8")
        self.installed_wheel = wheel
        self.installed = self._install(wheel)
        self.versions = self._versions()
        self.terms: list[Terminal] = []
        self.agents: list[Agent] = []
        self.server: Server | None = None
        #: Programs of this machine's environment `close()` had to stop: none, when all ended of themselves.
        self.left_running: list[str] = []

    # ---- making it

    def _install(self, wheel: Path) -> Ran:
        made = run([sys.executable, "-m", "venv", self.env], env=self.environ(path_first=False))
        if made.code != 0:
            raise NoBuild(f"the journey's environment could not be made\n{made}")
        pip = run([self.env / "bin" / "python", "-m", "pip", "install", "--no-index", "--find-links", index_folder(),
                   str(wheel), "poisson-prove", "poisson-trace", "poisson-break", "poisson-tasks"],
                  env=self.environ(), timeout=900)
        if pip.code != 0:
            raise NoBuild(f"poisson-labs could not be installed from the folder of wheels\n{pip}")
        site = run([self.env / "bin" / "python", "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                   env=self.environ())
        purelib = Path(site.out.strip())
        # the bar, in every Python of the environment, whatever environment it is started with
        shutil.copy(BAR, purelib / "jn_loopback_only.py")
        (purelib / "jn_loopback_only.pth").write_text("import jn_loopback_only\n", encoding="utf-8")
        return pip

    def _versions(self) -> dict[str, str]:
        code = "import importlib.metadata as m, json; print(json.dumps({d.metadata['Name'].lower(): d.version for d in m.distributions()}))"
        done = self.py("-c", code)
        return dict(json.loads(done.out)) if done.code == 0 else {}

    def environ(self, more: Mapping[str, str] | None = None, *, path_first: bool = True) -> dict[str, str]:
        path = "/usr/bin:/bin:/usr/sbin:/sbin"
        if self.bin.is_dir():
            path = f"{self.bin}{os.pathsep}{path}"
        made = {
            "PATH": f"{self.env / 'bin'}{os.pathsep}{path}" if path_first else path,
            "HOME": str(self.home),
            "TMPDIR": str(self.home / "tmp"),
            "LANG": "en_US.UTF-8",
            "PYTHONUTF8": "1",
            "PIP_CONFIG_FILE": os.devnull,
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PIP_NO_INPUT": "1",
            "PIP_NO_CACHE_DIR": "1",
            "UV_NO_CONFIG": "1",
            "UV_OFFLINE": "1",
            "NO_COLOR": "1",
            "TERM": "dumb",
            "BROWSER": str(self.browser),
            "JN_LOOPBACK_ONLY_LOG": str(self.refused),
            "OLLAMA_HOST": f"127.0.0.1:{self.model_port}",
            TEST_PORT_VARIABLE: str(self.lab_port),
            **MARKERS,
        }
        made.update(more or {})
        return made

    # ---- running things on it

    def sh(self, *args: str | Path, cwd: Path | None = None, more: Mapping[str, str] | None = None, timeout: float = 300,
           given: str | None = None) -> Ran:
        return run(list(args), env=self.environ(more), cwd=cwd or self.acted, timeout=timeout, given=given)

    def poisson(self, *args: str, cwd: Path | None = None, timeout: float = 300) -> Ran:
        return self.sh(self.env / "bin" / "poisson", *args, cwd=cwd, timeout=timeout)

    def py(self, *args: str | Path, cwd: Path | None = None, timeout: float = 300) -> Ran:
        return self.sh(self.env / "bin" / "python", *args, cwd=cwd or self.home, timeout=timeout)

    def terminal(self, *args: str, cwd: Path | None = None, more: Mapping[str, str] | None = None) -> Terminal:
        """`poisson` at a terminal as a person's is: colours on, so the chat is drawn."""
        env = self.environ(more)
        env.pop("NO_COLOR", None)
        env["TERM"] = "xterm-256color"
        term = Terminal([str(self.env / "bin" / "poisson"), *args], cwd or self.acted, env)
        self.terms.append(term)
        return term

    def up(self) -> Ran:
        """`poisson up` on a free port: for a journey whose start state does not say the server is
        down, so that no journey but A takes the default port another program may hold."""
        ran = self.poisson("up", "--port", str(free_port()), cwd=self.home)
        self.server = None
        return ran

    def lab(self) -> Server:
        if self.server is None or not self.server.alive():
            self.server = Server(self.lab_home)
        return self.server

    def agent(self, project: Path, name: str) -> Agent:
        agent = Agent(self, project, name)
        self.agents.append(agent)
        return agent

    def opened(self) -> list[str]:
        """Each address the browser stand-in was asked to open, oldest first."""
        if not self.browser_log.is_file():
            return []
        return [line.strip() for line in self.browser_log.read_text(encoding="utf-8").splitlines() if line.strip()]

    def ollama_asked(self) -> list[str]:
        """Each command line the `ollama` stand-in was run with."""
        return self.ollama_log.read_text(encoding="utf-8").splitlines() if self.ollama_log.is_file() else []

    def refusals(self) -> list[str]:
        if not self.refused.is_file():
            return []
        return [line for line in self.refused.read_text(encoding="utf-8").splitlines() if line.strip()]

    def files(self) -> Iterator[Path]:
        """Every file the journey's machine holds but its environment: the home, the folder acted
        in, and what was kept."""
        for top in (self.home, self.acted):
            for path in top.rglob("*"):
                if path.is_file() and not path.is_symlink():
                    yield path

    def close(self) -> None:
        for term in self.terms:
            term.close()
        for agent in self.agents:
            agent.close()
        with contextlib.suppress(Exception):
            self.poisson("down", cwd=self.home, timeout=120)
        with contextlib.suppress(Exception):
            if (self.lab_home / "service.address").is_file():
                server = Server(self.lab_home)
                if server.alive():
                    server.send("POST", "/_server/stop", {"Authorization": f"Bearer {server.token}", "X-Poisson-Client": "cli"})
        # the server and its jobs' programs end after they answer the stop: wait for them, so that
        # nothing of this machine still writes in its folder when the next journey removes it
        self.left_running = wait_for_programs(self.env)


# --- a pseudo-terminal -------------------------------------------------------------------------------

class Terminal:
    """A command at a pseudo-terminal, 160 columns by 48. `flat` is everything it wrote, escapes
    taken out, in order (for "did this appear after that key"); `screen` is what a person sees,
    kept by the chat tests' small terminal, scrollback included (for "what is on screen now")."""

    COLS, ROWS = 160, 48

    def __init__(self, argv: Sequence[str], cwd: Path, env: Mapping[str, str]) -> None:
        self.argv = list(argv)
        self.master, slave = pty.openpty()
        self.screen = Screen(self.COLS, self.ROWS, reply=lambda data: os.write(self.master, data))
        self.samples: list[tuple[float, list[str]]] = []
        with contextlib.suppress(Exception):
            import fcntl
            import struct
            import termios

            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", self.ROWS, self.COLS, 0, 0))
        self.child = subprocess.Popen(self.argv, stdin=slave, stdout=slave, stderr=slave, cwd=cwd, env=dict(env),
                                      start_new_session=True, close_fds=True)
        os.close(slave)
        self.raw = b""
        self.typed: list[str] = []
        self.code: int | None = None
        self.ended = False

    @property
    def text(self) -> str:
        return self.raw.decode("utf-8", "replace")

    @property
    def flat(self) -> str:
        """Everything written, escapes taken out, in order."""
        return ANSI.sub("", self.text).replace("\r", "")

    def seen(self) -> list[str]:
        """Every line a person could scroll to now, as copied text."""
        return self.screen.logical()

    def sample(self) -> None:
        """Keep the window as it stands, to tell later what was redrawn in place."""
        self.samples.append((time.monotonic(), self.screen.window()))

    def read(self, seconds: float) -> bool:
        ready, _, _ = select.select([self.master], [], [], seconds)
        if not ready:
            return False
        try:
            chunk = os.read(self.master, 65536)
        except OSError:
            return False
        if not chunk:
            return False
        self.raw += chunk
        self.screen.feed(chunk)
        return True

    def until(self, what: str | re.Pattern[str], seconds: float = 60.0, after: int = 0) -> bool:
        deadline = time.monotonic() + seconds
        while True:
            hay = self.flat[after:]
            if (what in hay) if isinstance(what, str) else (what.search(hay) is not None):
                return True
            if time.monotonic() > deadline:
                return False
            if not self.read(0.2) and self.child.poll() is not None:
                while self.read(0.05):
                    pass
                hay = self.flat[after:]
                return (what in hay) if isinstance(what, str) else (what.search(hay) is not None)

    def answered(self, line: str, at: int, seconds: float = 120.0) -> str:
        """Wait for the chat's answer to `line`, typed at `at`: the text after the line's own echo,
        up to the rule the chat draws above its input once the answer is in."""
        echo = f"› {line}\n"
        self.until(echo, 30.0, after=at)
        start = self.flat.rfind(echo, at)
        start = at if start < 0 else start + len(echo)
        self.until(re.compile(r"─{40}"), seconds, after=start)
        self.quiet(0.5, 5.0)
        return self.flat[start:]

    def quiet(self, seconds: float = 1.0, most: float = 30.0) -> None:
        """Read until nothing has come for `seconds`, or `most` has passed."""
        deadline = time.monotonic() + most
        while time.monotonic() < deadline and self.read(seconds):
            pass

    def type(self, line: str, *, enter: bool = True) -> int:
        """Type a line as a person does; give where the screen stood before it."""
        at = len(self.flat)
        self.typed.append(line)
        for char in line:
            os.write(self.master, char.encode("utf-8"))
            time.sleep(0.01)
        if enter:
            os.write(self.master, b"\r")
        return at

    def key(self, raw: bytes) -> int:
        at = len(self.flat)
        self.typed.append(repr(raw))
        os.write(self.master, raw)
        return at

    def end(self, seconds: float = 30.0) -> int | None:
        deadline = time.monotonic() + seconds
        while self.child.poll() is None and time.monotonic() < deadline:
            self.read(0.2)
        while self.read(0.05):
            pass
        if self.child.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.child.pid, signal.SIGTERM)
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.child.wait(5)
        self.code = self.child.poll()
        self.ended = True
        return self.code

    def close(self) -> None:
        if not self.ended:
            with contextlib.suppress(OSError):
                self.type("/exit")
            self.end(15)
        with contextlib.suppress(OSError):
            os.close(self.master)


# --- the local server's API, as the command line reads it --------------------------------------------

@dataclass
class Reply:
    status: int
    raw: bytes
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def json(self) -> Any:
        return json.loads(self.raw.decode("utf-8")) if self.raw else None


def q(name: Any) -> str:
    return urllib.parse.quote(str(name), safe="")


class Server:
    """The local server as `poisson approve` and the chat reach it (the `cli` client), and as a
    page reaches it (a session from a one-time code). Every call it makes is kept in `calls`."""

    def __init__(self, home: Path) -> None:
        address = (home / "service.address").read_text(encoding="utf-8").strip()
        found = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost|\[::1\]):(\d+)/api/v1", address)
        assert found, f"the server's address file holds {address!r}"
        self.port = int(found.group(1))
        self.token = (home / "service.token").read_text(encoding="utf-8").strip()
        self.install = (home / "install").read_text(encoding="utf-8").strip()
        self.cookie: str | None = None
        self.calls: list[dict[str, Any]] = []

    @property
    def origin(self) -> str:
        return f"http://localhost:{self.port}"

    def alive(self) -> bool:
        with contextlib.suppress(OSError, http.client.HTTPException):
            return self.send("GET", "/health", {"X-Poisson-Client": "cli"}).status == 200
        return False

    def send(self, method: str, path: str, headers: Mapping[str, str], body: Any = None, *, api: bool = True,
             timeout: float = 120.0) -> Reply:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        data = None if body is None else json.dumps(body).encode("utf-8")
        sent = {"Host": f"localhost:{self.port}", "X-Poisson-Contract": CONTRACT, **headers}
        if data is not None:
            sent["Content-Type"] = "application/json"
        try:
            connection.request(method, ("/api/v1" if api else "") + path, body=data, headers=sent)
            response = connection.getresponse()
            reply = Reply(response.status, response.read(), {k.lower(): v for k, v in response.getheaders()})
        finally:
            connection.close()
        self.calls.append({"method": method, "path": path, "status": reply.status, "client": sent.get("X-Poisson-Client")})
        return reply

    def ask(self, method: str, path: str, body: Any = None, *, client: str = "cli") -> Reply:
        headers = {"Authorization": f"Bearer {self.token}", "X-Poisson-Client": client, "X-Poisson-Install": self.install}
        if method != "GET":
            headers["Idempotency-Key"] = str(uuid.uuid4())
        return self.send(method, path, headers, body)

    def get(self, path: str) -> Any:
        reply = self.ask("GET", path)
        assert reply.status == 200, f"GET {path} answered {reply.status}: {reply.raw[:400]!r}"
        return reply.json

    def code_url(self) -> str:
        """A one-time code's address, as `poisson up` and the chat ask for one (O45)."""
        reply = self.ask("POST", "/session/code")
        assert reply.status == 201, f"no one-time code: {reply.status} {reply.raw[:300]!r}"
        return str(reply.json["url"])

    def listed(self, path: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            sep = "&" if "?" in path else "?"
            page = self.get(path + (f"{sep}cursor={q(cursor)}" if cursor else ""))
            items += list(page.get("items") or [])
            cursor = page.get("next_cursor")
            if not cursor:
                return items

    def jobs(self) -> list[dict[str, Any]]:
        return self.listed("/jobs")

    def wait(self, job: str, *, seconds: float = JOB_SECONDS, while_reading: Sequence[Terminal] = ()) -> dict[str, Any]:
        deadline = time.monotonic() + seconds
        while True:
            held = self.get(f"/jobs/{q(job)}")
            if held["status"] in TERMINAL_STATES:
                return dict(held)
            assert time.monotonic() < deadline, f"job {job} is still {held['status']} after {seconds:.0f} seconds"
            for term in while_reading:
                term.read(0.3)
            time.sleep(0.5)


# --- the scripted coding agent -------------------------------------------------------------------------

class Agent:
    """A scripted MCP client over stdio, started from the project's `.mcp.json` entry as
    a coding agent starts it, with a name of its own. It lives for the whole journey: one child process
    of the machine's own Python, holding one MCP session, asked one tool call at a time."""

    def __init__(self, machine: Machine, project: Path, name: str) -> None:
        self.machine = machine
        self.project = project
        self.name = name
        entry = json.loads((project / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["poisson"]
        spec = {"command": entry["command"], "args": entry.get("args", []), "cwd": str(project), "name": name,
                "env": machine.environ({"CLAUDE_PROJECT_DIR": str(project)})}
        self.child = subprocess.Popen([str(machine.env / "bin" / "python"), str(CHILDREN / "jn_agent.py"), json.dumps(spec)],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      env=machine.environ(), cwd=project, text=True, encoding="utf-8")
        self.results: list[dict[str, Any]] = []
        ready = self._line(120)
        assert ready.get("ready"), f"the scripted client did not start: {ready}"
        self.tools = list(ready.get("tools") or [])

    def _line(self, seconds: float) -> dict[str, Any]:
        assert self.child.stdout is not None
        ready, _, _ = select.select([self.child.stdout], [], [], seconds)
        if not ready:
            raise AssertionError(f"the scripted client said nothing for {seconds:.0f} seconds")
        line = self.child.stdout.readline()
        if not line:
            err = self.child.stderr.read() if self.child.stderr else ""
            raise AssertionError(f"the scripted client ended: {err[-3000:]}")
        return dict(json.loads(line))

    def call(self, tool: str, args: Mapping[str, Any] | None = None, *, seconds: float = 300) -> dict[str, Any]:
        """One tool call; its result document (the structured content), kept."""
        assert self.child.stdin is not None
        self.child.stdin.write(json.dumps({"tool": tool, "args": dict(args or {})}) + "\n")
        self.child.stdin.flush()
        got = self._line(seconds)
        got["tool"], got["args"] = tool, dict(args or {})
        self.results.append(got)
        return got

    def close(self) -> None:
        with contextlib.suppress(Exception):
            assert self.child.stdin is not None
            self.child.stdin.close()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.child.wait(20)
        if self.child.poll() is None:
            self.child.kill()


# --- the browser engine ----------------------------------------------------------------------------------

class Browser:
    """A real browser engine opened on the address the lab gave. Every request is checked: one for
    anything but this machine's loopback is aborted and written down (JN.1). Every API call the
    pages make is kept, with its status (JN.4)."""

    #: Playwright's sync API runs one instance a process: browsers open at once share it, and the
    #: last to close stops it.
    _shared: Any = None
    _open = 0

    def __init__(self, kept: Path, engine: str = "chromium") -> None:
        from playwright.sync_api import sync_playwright

        self.kept = kept
        if Browser._shared is None:
            Browser._shared = sync_playwright().start()
        Browser._open += 1
        self._pw = Browser._shared
        launcher = getattr(self._pw, engine)
        self.browser = launcher.launch(headless=True)
        self.context = self.browser.new_context(viewport={"width": 1400, "height": 1000})
        self.foreign: list[str] = []
        self.calls: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self.context.route("**/*", self._route)
        self.page = self.context.new_page()
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("response", self._response)

    def _route(self, route: Any) -> None:
        host = urllib.parse.urlsplit(route.request.url).hostname or ""
        if host in ("localhost", "127.0.0.1", "::1") or route.request.url.startswith(("data:", "blob:", "about:")):
            route.continue_()
        else:
            self.foreign.append(route.request.url)
            route.abort()

    def _response(self, response: Any) -> None:
        url = urllib.parse.urlsplit(response.url)
        if url.path.startswith("/api/v1/"):
            body: Any = None
            with contextlib.suppress(Exception):
                body = response.json()
            self.calls.append({"method": response.request.method, "path": url.path[len("/api/v1"):] + (f"?{url.query}" if url.query else ""),
                               "status": response.status, "body": body, "sent": response.request.post_data})

    def go(self, url: str) -> None:
        self.page.goto(url)
        self.ready()

    def ready(self, seconds: float = 60.0) -> str:
        """Wait until the page in `main[data-page]` is drawn; give its id."""
        self.page.wait_for_function("() => { const m = document.querySelector('main[data-page]');"
                                    " return m && m.getAttribute('data-state') !== 'loading'; }", timeout=seconds * 1000)
        with contextlib.suppress(Exception):
            self.page.wait_for_load_state("networkidle", timeout=10000)
        return str(self.page.get_attribute("main[data-page]", "data-page"))

    @property
    def page_id(self) -> str | None:
        return self.page.get_attribute("main[data-page]", "data-page")

    @property
    def state(self) -> str | None:
        return self.page.get_attribute("main[data-page]", "data-state")

    def text(self, selector: str = "main") -> str:
        found = self.page.query_selector(selector)
        return "" if found is None else str(found.inner_text())

    def texts(self, selector: str) -> list[str]:
        return [str(one.inner_text()) for one in self.page.query_selector_all(selector)]

    def has(self, selector: str) -> bool:
        return self.page.query_selector(selector) is not None

    def path(self) -> str:
        url = urllib.parse.urlsplit(self.page.url)
        return url.path + (f"?{url.query}" if url.query else "")

    def click(self, selector: str) -> None:
        self.page.click(selector)

    def shot(self, name: str) -> None:
        with contextlib.suppress(Exception):
            self.page.screenshot(path=str(self.kept / f"{name}.png"), full_page=True)

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self.context.close()
            self.browser.close()
        if self._pw is not None:
            self._pw = None
            Browser._open -= 1
            if Browser._open == 0 and Browser._shared is not None:
                with contextlib.suppress(Exception):
                    Browser._shared.stop()
                Browser._shared = None


# --- the stand-in wording model ----------------------------------------------------------------------------

#: The default model the lab words with, as a stand-in Ollama lists it as pulled.
MODEL_TAG = "qwen3:4b-instruct-2507-q4_K_M"
#: What the stand-in says to every wording call: plain words about a change's verdict, with no
#: number, no number word and no name, so the lab's guard on a worded sentence lets it through.
WORDED = "After the change, fewer conversations of the complaint scenario resolved."


class StandInModel:
    """A stand-in Ollama on this machine's loopback, with the lab's default model pulled, answering
    every chat call with one fixed sentence in the form the lab asks a wording for: a JSON object
    whose `sentences` holds it. Every call is kept."""

    def __init__(self, port: int, *, pulled: bool = True) -> None:
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.calls: list[dict[str, Any]] = []
        self.pulled = pulled
        model = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                pass

            def _send(self, status: int, value: Any) -> None:
                data = json.dumps(value).encode("utf-8")
                self.send_response(status)
                self.send_header("content-type", "application/json; charset=utf-8")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                model.calls.append({"method": "GET", "path": self.path})
                if self.path.startswith("/api/version"):
                    self._send(200, {"version": "0.12.11"})
                elif self.path.startswith("/api/tags"):
                    self._send(200, {"models": [{"name": MODEL_TAG, "model": MODEL_TAG, "size": 2_500_000_000,
                                                 "digest": "0" * 64, "details": {"family": "qwen3"}}] if model.pulled else []})
                else:
                    self._send(404, {"error": "not found"})

            def do_POST(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(length) if length else b""
                model.calls.append({"method": "POST", "path": self.path, "body": body.decode("utf-8", "replace")})
                if self.path.startswith("/api/pull"):
                    self._send(500, {"error": "the journeys' stand-in pulls nothing"})
                elif self.path.startswith("/api/chat"):
                    self._send(200, {"model": MODEL_TAG, "created_at": "2026-12-09T12:00:00Z",
                                     "message": {"role": "assistant", "content": json.dumps({"sentences": [WORDED]})}, "done_reason": "stop", "done": True,
                                     "prompt_eval_count": 200, "eval_count": 20})
                elif self.path.startswith("/api/show"):
                    self._send(200, {"details": {"family": "qwen3"}, "model_info": {}})
                else:
                    self._send(404, {"error": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def pulls(self) -> list[dict[str, Any]]:
        return [one for one in self.calls if one["path"].startswith("/api/pull")]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
