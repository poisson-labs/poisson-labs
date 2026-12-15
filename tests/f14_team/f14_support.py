"""What the team container's tests share.

Nothing here imports `poisson_team` or `poisson_labs` at import time, so the folder collects
before either exists. `conftest.py` imports `poisson_team` at the start of every test, which is
how a test fails for one reason when the module is missing.

- The fixed words and numbers the team container uses.
- `Lab`: the local server serving the contract fixture's base scene, through the loader of
  `tests/contract/` in this process (no Prove, no Trace, no model; $0).
- `Recorder`: a relay between the gate and F0 that keeps every request F0 was sent.
- `Team`: the gate and the edge's relay in this process, in front of a `Lab`.
- `Client`: one browser's worth of HTTPS, with its own cookie jar, through the edge or straight
  to the gate with a PROXY line of a made-up address.
- `Term`: a command run in a pseudo-terminal, fed one line at a time.
- `FakeDocker`: the `docker` command and the Docker socket, faked for deploy.
"""

from __future__ import annotations

import base64
import contextlib
import copy
import hashlib
import http.client
import importlib
import json
import os
import re
import select
import shutil
import socket
import ssl
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SRC = REPO / "src"
TEAM_ROOT = REPO / "team"
TEAM_SRC = TEAM_ROOT / "src"
CONTRACT = REPO / "tests" / "contract"
for _p in (str(TEAM_SRC), str(SRC), str(CONTRACT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

TEAM_MODULE = "poisson_team"

# ---------------------------------------------------------------- fixed words and numbers

TEAM_NAME = "example-team"                      # every name is made up
ADDRESS = "127.0.0.1"                           # an IP address works as the address
SYSTEM = "cs-agents"
IMAGE_TAG = "poisson-labs/team:0.3.0a1-t1"      # the first build's tag
IMAGE_TAG_2 = "poisson-labs/team:0.3.0a1-t2"    # journey T step 12's second build
PASSPHRASE = "a-passphrase-the-team-typed-16+"  # at least 16 characters, typed twice
COOKIE = "poisson_team"                         # the gate's session cookie
SESSION_SECONDS = 7 * 24 * 3600                 # a session lasts 7 days
FAILS_PER_ADDRESS = 5                           # failed sign-ins per address
FAILS_ALL = 50                                  # failed sign-ins from all addresses
LIMIT_SECONDS = 15 * 60                         # the window the limits count in
HEALTH_SECONDS = 120                            # how long deploy waits for health
CERT_DAYS_MOST = 825                            # Apple's limit for a TLS server certificate
RENEW_DAYS = 30                                 # deploy renews with fewer days left
SCRYPT = {"n": 32768, "r": 8, "p": 1}           # login.json's hash
LOGIN_SCHEMA = "poisson.team.login/1"
DATA_SCHEMA = "poisson.team.data/1"
ENVS_SCHEMA = "poisson.team.envs/1"
WRONG = "That passphrase is not right."                                     # a wrong passphrase
NOTHING_WRITTEN = "Nothing was written."                                    # deploy, not y
ALREADY = "already deployed"                                                # deploy twice
NEVER_SIGNED_IN = "The team container is never signed in to Poisson Cloud."  # `poisson login`
NOT_ANSWERING = "The team's server is not answering."                        # the dashboard
TEAM_START = "Team · Start"                                                  # the dashboard
TEAM_TERMINAL = "Team · y in a terminal"                                     # the dashboard
SIGN_OUT = "Sign out"                                                        # the dashboard
#: The document every protected path answers with no session.
NO_SESSION = {"schema": "poisson.api.error/1", "error": "no_token", "reason": "team_login",
              "sentence": "Sign in with the team's passphrase first.", "next": None}
#: Exactly these paths under the team folder, with their modes.
WRITTEN = {"team.toml": 0o600, "compose.yaml": 0o644, "egress.txt": 0o644, "data": 0o700,
           "data/version.json": 0o600, "data/tls/cert.pem": 0o644, "data/tls/key.pem": 0o600,
           "data/gate/login.json": 0o600, "data/gate/secret": 0o600}
#: Deploy's nine questions, each known by words its question line holds.
#: Question 7's line names the import folder's path, which may hold any word, so it is known first.
QUESTIONS = (("key", r"or skip$"), ("name", r"^the team'?s name"), ("address", r"^the address people will open"),
             ("port", r"^the port on this server"), ("https", r"^https"), ("passphrase", r"^the team'?s passphrase"),
             ("checkout", r"^each checkout"), ("hosts", r"^the hosts the agents may reach"), ("cap", r"calendar month"))
PROMPT = re.compile(r"^(?P<words>.*?)(?: \[(?P<default>[^\]\n]*)\])?: $")
YES_NO = "[y/N]"
#: What the network never reaches.
STOP_ROUTE = "/_server/stop"
POISSON_HOSTS = ("poissonlabs.ai", "cloud.poissonlabs.ai", "api.poissonlabs.ai", "PoissonLabs.AI", "a.b.poissonlabs.ai")
PACKAGE_HOSTS = ("pypi.org", "files.pythonhosted.org")                      # question 8's default
MODEL_HOSTS = {"OPENAI_API_KEY": "api.openai.com", "ANTHROPIC_API_KEY": "api.anthropic.com"}
MAKE_PASSPHRASE = re.compile(r"\b[a-z]+(?:-[a-z]+){5}\b")                    # six words, hyphens
UTC_LINE = re.compile(r"^(?P<at>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<address>\S+) (?P<what>signed in|refused)$")


def team(name: str = "") -> Any:
    """`poisson_team`, or one of its modules (deploy, gate, edge, shim, health)."""
    return importlib.import_module(TEAM_MODULE + ("." + name if name else ""))


def money(text: str) -> str:
    """A money string as the cap sentence writes it: two places."""
    from decimal import Decimal
    return f"{Decimal(text):.2f}"


def month_sentence(cap: str) -> str:
    return (f"This plan's cap is more than is left of this month's ${money(cap)}. "
            "Lower its cap or wait for next month.")


def cap_in_words(cap: str) -> str:
    return f"All runs together may spend at most ${money(cap)} a calendar month."


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def utc(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def tree(root: Path, *, skip: Sequence[str] = ()) -> dict[str, tuple[str, int, bytes | None]]:
    """Every path under `root`: its kind, its mode and, for a file, its bytes."""
    found: dict[str, tuple[str, int, bytes | None]] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        if any(rel_dir == s or rel_dir.startswith(s + os.sep) for s in skip):
            dirnames[:] = []
            continue
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            rel = os.path.relpath(path, root)
            if any(rel == s or rel.startswith(s + os.sep) for s in skip):
                continue
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode):
                found[rel] = ("link", 0, os.readlink(path).encode())
            elif stat.S_ISDIR(info.st_mode):
                found[rel] = ("dir", stat.S_IMODE(info.st_mode), None)
            else:
                found[rel] = ("file", stat.S_IMODE(info.st_mode), path.read_bytes())
    return found


def holds_bytes(root: Path, needle: bytes, *, skip: Sequence[str] = ()) -> list[str]:
    """The files under `root` whose bytes hold `needle`, as relative paths."""
    return sorted(rel for rel, (kind, _, data) in tree(root, skip=skip).items() if kind == "file" and data and needle in data)


# ---------------------------------------------------------------- git checkouts

GIT_ENV = {"GIT_AUTHOR_NAME": "Example Author", "GIT_AUTHOR_EMAIL": "author@example.invalid",
           "GIT_COMMITTER_NAME": "Example Author", "GIT_COMMITTER_EMAIL": "author@example.invalid",
           "GIT_AUTHOR_DATE": "2026-11-01T10:00:00Z", "GIT_COMMITTER_DATE": "2026-11-01T10:00:00Z",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args], cwd=folder,
                          capture_output=True, text=True, env={**os.environ, **GIT_ENV}, timeout=60)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout


def fixture_setup() -> str:
    """The contract fixture's `poisson.toml`, as text (its `[system] name` is `cs-agents`)."""
    from poisson_contract_tests import fixture as fixture_module
    return (Path(fixture_module.__file__).resolve().parent / "fixture" / "repo" / "poisson.toml").read_text(encoding="utf-8")


def checkout(folder: Path, *, name: str = SYSTEM, key_env: str = "CS_AGENTS_MODEL_KEY", shallow_from: Path | None = None,
             setup: str | None = None) -> Path:
    """A full git clone holding a `poisson.toml` of system `name`: the agent."""
    folder.mkdir(parents=True)
    text = fixture_setup() if setup is None else setup
    text = re.sub(r'(?m)^name = "cs-agents"$', f'name = "{name}"', text, count=1)
    text = re.sub(r'(?m)^id = "cs-agents"$', f'id = "{name}"', text, count=1)
    # Since poisson-contract-tests 1.1.7 the fixture's file names its key's variable as its
    # `[[hosts]]` row's `env`, not as `[model] key_env`; a text given as `setup` may use either.
    text = re.sub(r'(?m)^((?:key_)?env) = "CS_AGENTS_MODEL_KEY"', lambda m: f'{m.group(1)} = "{key_env}"', text)
    (folder / "poisson.toml").write_text(text, encoding="utf-8")
    (folder / "agent").mkdir()
    (folder / "agent" / "app.py").write_text("def answer(message):\n    return {'reply': 'ok', 'closed': True}\n")
    (folder / "requirements.txt").write_text("")
    git(folder, "init", "-q")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "the agent")
    return folder


# ---------------------------------------------------------------- the local server (F0)

class Lab:
    """The contract fixture's base scene, served by the local server's own loader in this process
    (tests/contract/local_server.py), with its stand-ins: no Prove, no Trace, no model, $0."""

    _fixture: dict[str, Path] = {}

    def __init__(self, tmp: Path, *, environ: Mapping[str, str] | None = None, scene: str = "base", **options: Any) -> None:
        import local_server
        from poisson_contract_tests import fixture as fixture_module
        from poisson_contract_tests.fixture import Fixture
        from poisson_contract_tests.plugin import TEST_INSTALL
        from poisson_contract_tests.wire import Api

        tmp.mkdir(parents=True, exist_ok=True)
        built = tmp / f"fixture-{scene}"
        self.fx = Fixture(fixture_module.build(scene, built))
        names = self.fx.environ_names
        env = {names["alerts"]: "http://127.0.0.1:9/alerts", names["names_key"]: self.fx.markers["names_key"],
               names["key"]: self.fx.markers["key"], **(environ or {})}
        work = tmp / "backend"
        work.mkdir()
        self.backend = local_server.start_backend(self.fx.folder, work, env, **{"drift": None, "wording": None, **options})
        self.home: Path = self.backend.home
        self.folder: Path = self.backend.folder
        self.port: int = self.backend.port
        self.token: str = self.backend.token
        self.install = TEST_INSTALL
        self.api = Api(self.backend.address, self.backend.token, TEST_INSTALL)
        self.clock = self.backend.clock

    def advance(self, seconds: float) -> None:
        self.backend.advance(seconds)

    def dashboard_cookie(self) -> str:
        """F0's own dashboard session, as a laptop's browser gets it: O45, then `/?code=`."""
        made = self.api.post("/session/code").must_be(201).json
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request("GET", "/?code=" + made["code"], headers={"Host": f"127.0.0.1:{self.port}"})
            reply = connection.getresponse()
            reply.read()
            cookie = reply.getheader("Set-Cookie") or ""
        finally:
            connection.close()
        assert "=" in cookie, "F0 gave no session cookie"
        return cookie.split(";")[0]

    def as_dashboard(self, method: str, path: str, cookie: str, body: Any = None) -> tuple[int, dict[str, str], bytes]:
        """One call of F0's API as the laptop's dashboard makes it, straight to F0."""
        headers = {"Host": f"127.0.0.1:{self.port}", "Cookie": cookie, "X-Poisson-Client": "dashboard",
                   "X-Poisson-Contract": "1.1"}
        data = None
        if method != "GET":
            headers["Origin"] = f"http://127.0.0.1:{self.port}"
            headers["Content-Type"] = "application/json"
            headers["Idempotency-Key"] = "laptop-" + os.urandom(6).hex()
            data = json.dumps(body if body is not None else {}).encode()
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            connection.request(method, path, body=data, headers=headers)
            reply = connection.getresponse()
            return reply.status, {k.lower(): v for k, v in reply.getheaders()}, reply.read()
        finally:
            connection.close()

    def plan(self, kind: str = "smoke", cap: str = "5.00", **more: Any) -> dict[str, Any]:
        reply = self.api.post(f"/systems/{SYSTEM}/plans", {"kind": kind, "cap_usd": cap, **more})
        assert reply.status in (200, 201), reply.text
        return reply.json

    def close(self) -> None:
        self.backend.close()


# ---------------------------------------------------------------- what F0 was sent

def stop_listening(server: socket.socket, thread: threading.Thread) -> None:
    """Close a listening socket and wait for the thread that accepts on it to end.

    `close()` alone does not wake a thread waiting in `accept()` on Linux. The thread would stay,
    and when the kernel starts its `accept()` again after a signal it does so by the socket's
    descriptor number, which by then is a later listener's: the closed stand-in would take one
    of that listener's connections. `shutdown()` wakes the thread there; on macOS it is refused
    for a listening socket, and `close()` wakes the thread."""
    with contextlib.suppress(OSError):
        server.shutdown(socket.SHUT_RDWR)
    with contextlib.suppress(OSError):
        server.close()
    if thread is not threading.current_thread():
        thread.join(10)
        assert not thread.is_alive(), f"the thread {thread.name} is still accepting after its socket was closed"


class Recorder:
    """A relay on loopback between the gate and F0. It keeps each request as F0 was sent it
    (method, target, headers, body), and changes nothing but `Host` and `Origin`, which name this
    relay's port and are put back to F0's so F0's own checks hold (F0.13)."""

    def __init__(self, f0_port: int) -> None:
        self.f0_port = f0_port
        self.seen: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._server = socket.socket()
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(64)
        self.port = self._server.getsockname()[1]
        self._closed = False
        self._thread = threading.Thread(target=self._accept, daemon=True, name="f14-recorder")
        self._thread.start()

    def _accept(self) -> None:
        while not self._closed:
            try:
                conn, _ = self._server.accept()
            except OSError:
                if self._closed:
                    return
                time.sleep(0.05)        # one failed accept() is not the end of the stand-in
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    @staticmethod
    def _read_request(stream: Any) -> tuple[str, list[tuple[str, str]], bytes] | None:
        line = stream.readline(65537)
        if not line:
            return None
        headers: list[tuple[str, str]] = []
        while True:
            h = stream.readline(65537)
            if h in (b"\r\n", b"\n", b""):
                break
            name, _, value = h.decode("latin-1").partition(":")
            headers.append((name.strip(), value.strip()))
        length = next((int(v) for k, v in headers if k.lower() == "content-length" and v.isdigit()), 0)
        body = stream.read(length) if length else b""
        return line.decode("latin-1").rstrip("\r\n"), headers, body

    def _serve(self, conn: socket.socket) -> None:
        stream = conn.makefile("rb")
        try:
            while True:
                got = self._read_request(stream)
                if got is None:
                    return
                start, headers, body = got
                method, target, _ = (start.split(" ") + ["", "", ""])[:3]
                with self._lock:
                    self.seen.append({"method": method, "target": target, "headers": list(headers), "body": body})
                out = []
                for k, v in headers:
                    if k.lower() == "host":
                        v = f"127.0.0.1:{self.f0_port}"
                    elif k.lower() == "origin":
                        v = v.replace(f"127.0.0.1:{self.port}", f"127.0.0.1:{self.f0_port}")
                    elif k.lower() == "connection":
                        continue
                    out.append((k, v))
                upstream = http.client.HTTPConnection("127.0.0.1", self.f0_port, timeout=120)
                try:
                    upstream.putrequest(method, target, skip_host=True, skip_accept_encoding=True)
                    for k, v in out:
                        if k.lower() != "content-length":
                            upstream.putheader(k, v)
                    upstream.putheader("Content-Length", str(len(body)))
                    upstream.endheaders(body)
                    reply = upstream.getresponse()
                    data = reply.read()
                    head = [f"HTTP/1.1 {reply.status} {reply.reason}".encode()]
                    for k, v in reply.getheaders():
                        if k.lower() not in ("content-length", "connection", "transfer-encoding"):
                            head.append(f"{k}: {v}".encode("latin-1"))
                    head.append(f"Content-Length: {len(data)}".encode())
                    conn.sendall(b"\r\n".join(head) + b"\r\n\r\n" + data)
                finally:
                    upstream.close()
        except OSError:
            return
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def mark(self) -> int:
        with self._lock:
            return len(self.seen)

    def since(self, mark: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.seen[mark:])

    def close(self) -> None:
        self._closed = True
        stop_listening(self._server, self._thread)


# ---------------------------------------------------------------- deploy, faked Docker

FAKE_DOCKER = HERE / "fake_docker.py"


class FakeDocker:
    """The `docker` command on PATH and a socket at DOCKER_HOST, both answered by `fake_docker.py`.
    The image's own commands, run by `docker run`, run here on this machine, so a
    checkout is read as the image would read it. Every command is kept in `commands()`."""

    def __init__(self, root: Path, *, host_name: str = "lab-host-1", health: str = "healthy", socket_present: bool = True,
                 image: str = IMAGE_TAG) -> None:
        self.root = root
        self.state = root / "fake-docker"
        self.state.mkdir(parents=True, exist_ok=True)
        self.bin = root / "fake-bin"
        self.bin.mkdir(exist_ok=True)
        docker = self.bin / "docker"
        docker.write_text(f"#!{sys.executable}\nimport runpy, sys\nsys.argv[0] = 'docker'\n"
                          f"runpy.run_path({str(FAKE_DOCKER)!r}, run_name='__main__')\n", encoding="utf-8")
        docker.chmod(0o755)
        self.image = image
        self.host_name = host_name
        self.health = health
        # A Unix socket's path is held to 104 bytes on macOS, so it lives in a short folder.
        import tempfile
        self._socket_folder = Path(tempfile.mkdtemp(prefix="f14d", dir="/tmp"))
        self.socket_path = self._socket_folder / "docker.sock"
        self._socket: Any = None
        if socket_present:
            import fake_docker
            self._socket = fake_docker.serve_socket(self.socket_path, self.state)
        (self.state / "settings.json").write_text(json.dumps({"host_name": host_name, "health": health, "image": image}))

    def set(self, **settings: Any) -> None:
        held = json.loads((self.state / "settings.json").read_text())
        held.update(settings)
        (self.state / "settings.json").write_text(json.dumps(held))

    def environ(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if not k.startswith("DOCKER_")}
        env.update({"PATH": f"{self.bin}{os.pathsep}{env.get('PATH', '')}", "DOCKER_HOST": f"unix://{self.socket_path}",
                    "FAKE_DOCKER_STATE": str(self.state), "POISSON_TEAM_IMAGE": self.image,
                    "PYTHONPATH": os.pathsep.join([str(TEAM_SRC), str(SRC), env.get("PYTHONPATH", "")]),
                    "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "TERM": "xterm", "COLUMNS": "200", "LINES": "60"})
        env.update(extra or {})
        return env

    def commands(self) -> list[list[str]]:
        log = self.state / "commands.jsonl"
        if not log.exists():
            return []
        return [json.loads(line)["argv"] for line in log.read_text().splitlines() if line.strip()]

    def api_calls(self) -> list[str]:
        log = self.state / "api.jsonl"
        if not log.exists():
            return []
        return [json.loads(line)["path"] for line in log.read_text().splitlines() if line.strip()]

    def started(self) -> list[list[str]]:
        """Every command that starts, stops or recreates a container."""
        return [c for c in self.commands() if c[:1] == ["compose"] and any(w in c for w in ("up", "start", "restart", "stop", "down", "create"))
                or c[:1] in (["start"], ["restart"], ["stop"], ["create"])]

    def remove_socket(self) -> None:
        """The deploy line run without `-v /var/run/docker.sock:…` (TC.7)."""
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def close(self) -> None:
        self.remove_socket()
        shutil.rmtree(self._socket_folder, ignore_errors=True)


# ---------------------------------------------------------------- a pseudo-terminal

class Term:
    """A command in a pseudo-terminal: `expect` waits for text, `line` types a line and Enter."""

    def __init__(self, argv: Sequence[str], *, env: Mapping[str, str], cwd: Path | None = None, tty: bool = True) -> None:
        import pty
        self.tty = tty
        self.transcript = ""
        self._seen = 0
        if tty:
            self.master, slave = pty.openpty()
            import termios
            attrs = termios.tcgetattr(slave)
            attrs[1] = attrs[1] & ~termios.ONLCR
            termios.tcsetattr(slave, termios.TCSANOW, attrs)
            self.proc = subprocess.Popen(list(argv), stdin=slave, stdout=slave, stderr=slave, env=dict(env), cwd=cwd,
                                         start_new_session=True, close_fds=True)
            os.close(slave)
        else:
            r, w = os.pipe()
            self.proc = subprocess.Popen(list(argv), stdin=subprocess.PIPE, stdout=w, stderr=w, env=dict(env), cwd=cwd,
                                         start_new_session=True, close_fds=True)
            os.close(w)
            self.master = r

    def _pump(self, timeout: float) -> bool:
        ready, _, _ = select.select([self.master], [], [], timeout)
        if not ready:
            return False
        try:
            data = os.read(self.master, 65536)
        except OSError:
            data = b""
        if not data:
            return False
        self.transcript += data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
        return True

    def expect(self, pattern: str | re.Pattern[str], timeout: float = 60.0) -> re.Match[str]:
        rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        deadline = time.monotonic() + timeout
        while True:
            found = rx.search(self.transcript, self._seen)
            if found and found.end() == len(self.transcript) and self._pump(0.3):
                continue        # more came: the match was a line cut by a read, not a question waiting
            if found:
                self._seen = found.end()
                return found
            left = deadline - time.monotonic()
            if left <= 0 or (not self._pump(min(left, 0.2)) and self.proc.poll() is not None and not self._pump(0.05)):
                if found := rx.search(self.transcript, self._seen):
                    self._seen = found.end()
                    return found
                raise AssertionError(f"waited for {rx.pattern!r}; the screen so far:\n{self.transcript[-3000:]}")

    def prompt(self, timeout: float = 60.0) -> tuple[str, str | None, str]:
        """The next question line: its words, its default (None when it has none) and
        the whole line."""
        found = self.expect(re.compile(r"(?m)[^\n]*: $"), timeout)
        line = found.group(0)
        parsed = PROMPT.match(line)
        assert parsed, f"not a question line: {line!r}"
        return parsed.group("words"), parsed.group("default"), line

    def pending(self) -> str:
        """What arrived since the last `expect`."""
        while self._pump(0.1):
            pass
        return self.transcript[self._seen:]

    def line(self, text: str) -> None:
        data = (text + ("\r" if self.tty else "\n")).encode()
        if self.tty:
            os.write(self.master, data)
        else:
            assert self.proc.stdin is not None
            self.proc.stdin.write(data)
            self.proc.stdin.flush()

    def end_input(self) -> None:
        if self.tty:
            os.write(self.master, b"\x04")
        else:
            assert self.proc.stdin is not None
            self.proc.stdin.close()

    def wait(self, timeout: float = 180.0) -> int:
        deadline = time.monotonic() + timeout
        while self.proc.poll() is None and time.monotonic() < deadline:
            self._pump(0.1)
        while self._pump(0.05):
            pass
        if self.proc.poll() is None:
            self.proc.kill()
            raise AssertionError(f"still running after {timeout} s:\n{self.transcript[-3000:]}")
        return self.proc.returncode

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)
        with contextlib.suppress(OSError):
            os.close(self.master)


def which_question(words: str) -> str:
    for name, rx in QUESTIONS:
        if re.search(rx, words, re.I):
            return name
    raise AssertionError(f"a question deploy should not ask: {words!r}")


def team_command(verb: str, *args: str) -> list[str]:
    return [sys.executable, "-m", TEAM_MODULE, verb, *args]


class Answers:
    """The answers to deploy's nine questions, for a deploy run in a `Term`. A value of `None` takes
    the default (an empty line)."""

    def __init__(self, folder: Path, checkouts: Sequence[Path], *, name: str | None = TEAM_NAME, address: str | None = ADDRESS,
                 port: str | None = "8443", https: str | None = "1", passphrase: str | None = PASSPHRASE,
                 keys: Mapping[str, str] | None = None, hosts: str | None = None, cap: str | None = "40.00") -> None:
        self.folder, self.checkouts = folder, list(checkouts)
        self.values = {"name": name, "address": address, "port": port, "https": https, "passphrase": passphrase,
                       "hosts": hosts, "cap": cap}
        self.keys = dict(keys or {})

    def run(self, term: Term, *, until_confirm: bool = True) -> list[tuple[str, str | None, str]]:
        """Answer each question as it comes, in the order deploy asks, until the `[y/N]` line.
        Returns each question as (which, default, line), in order."""
        asked: list[tuple[str, str | None, str]] = []
        paths = list(self.checkouts)
        passphrase_typed = 0
        while True:
            found = term.expect(re.compile(r"(?m)[^\n]*(?:: |\[y/N\] ?)$"), 120)
            line = found.group(0)
            if YES_NO in line:
                asked.append(("confirm", None, line))
                return asked
            parsed = PROMPT.match(line)
            assert parsed, f"not a question line: {line!r}"
            words, default = parsed.group("words"), parsed.group("default")
            if re.match(r"(?i)^\s*again\s*$", words):
                which = "again"
            else:
                which = which_question(words)
            asked.append((which, default, line))
            if which == "checkout":
                term.line(str(paths.pop(0)) if paths else "")
            elif which == "key":
                name = next((k for k in self.keys if k in words), None)
                term.line(self.keys.get(name, "") if name else "")
            elif which in ("passphrase", "again"):
                passphrase_typed += 1
                term.line(self.values["passphrase"] or "")
            else:
                value = self.values[which]
                term.line("" if value is None else value)


def deploy(folder: Path, fake: FakeDocker, answers: Answers | None, *args: str, confirm: str | None = "y",
           tty: bool = True, extra_env: Mapping[str, str] | None = None) -> tuple[Term, int]:
    """Run `python -m poisson_team deploy --folder FOLDER [ARGS]` in a terminal, answer the
    questions, and type `confirm` at the `[y/N]` line. Returns the finished terminal and the
    exit code."""
    term = Term(team_command("deploy", "--folder", str(folder), *args), env=fake.environ(extra_env), tty=tty)
    try:
        if answers is not None:
            answers.run(term)
            if confirm is None:
                term.end_input()
            else:
                term.line(confirm)
        code = term.wait(HEALTH_SECONDS + 120)
    finally:
        term.close()
    return term, code


# ---------------------------------------------------------------- the gate and the edge in this process

def https_context(cert: Path) -> ssl.SSLContext:
    """A client's TLS, trusting only the team's certificate (checked by its
    fingerprint, or installed on the machine)."""
    context = ssl.create_default_context(cafile=str(cert))
    return context


class Answer:
    def __init__(self, status: int, headers: list[tuple[str, str]], body: bytes) -> None:
        self.status, self.headers, self.body = status, headers, body

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    def all(self, name: str) -> list[str]:
        return [v for k, v in self.headers if k.lower() == name.lower()]

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    @property
    def json(self) -> Any:
        return json.loads(self.body)

    def __repr__(self) -> str:
        return f"<{self.status} {self.headers} {self.body[:400]!r}>"


class Client:
    """One browser's worth of HTTPS to the team container, with its own cookie jar.

    By default it comes in through the edge's relay, so the gate sees this machine's address in
    the PROXY line. With `address`, it connects straight to the gate and sends the PROXY line
    itself, as the edge would for a person at that address."""

    def __init__(self, team: "Team", address: str | None = None) -> None:
        self.team = team
        self.address = address
        self.cookies: dict[str, str] = {}
        self.sent_cookies: list[str] = []

    @property
    def origin(self) -> str:
        return self.team.origin

    def _connect(self) -> Any:
        if self.address is None:
            sock = socket.create_connection(("127.0.0.1", self.team.port), timeout=60)
        else:
            sock = socket.create_connection(("127.0.0.1", self.team.gate.port), timeout=60)
            family = "TCP6" if ":" in self.address else "TCP4"
            dest = "::1" if family == "TCP6" else "127.0.0.1"
            sock.sendall(f"PROXY {family} {self.address} {dest} {40000 + len(self.address)} {self.team.port}\r\n".encode())
        if self.team.https == 3:
            return sock
        return self.team.context.wrap_socket(sock, server_hostname=ADDRESS)

    def request(self, method: str, path: str, *, headers: Mapping[str, str] | None = None, body: bytes | None = None,
                form: Mapping[str, str] | None = None, json_body: Any = None, origin: str | bool = True,
                cookies: bool = True, api: bool | None = None) -> Answer:
        hdrs: dict[str, str] = {"Host": self.team.host}
        is_api = path.startswith("/api/") if api is None else api
        if is_api:
            hdrs.update({"X-Poisson-Client": "dashboard", "X-Poisson-Contract": "1.1"})
        if method not in ("GET", "HEAD") and origin:
            hdrs["Origin"] = self.origin if origin is True else str(origin)
        if form is not None:
            body = urllib.parse.urlencode(form).encode()
            hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        elif json_body is not None:
            body = json.dumps(json_body).encode()
            hdrs["Content-Type"] = "application/json"
            hdrs.setdefault("Idempotency-Key", "f14-" + os.urandom(8).hex())
        if method == "POST" and is_api:
            hdrs.setdefault("Idempotency-Key", "f14-" + os.urandom(8).hex())
        if cookies and self.cookies:
            hdrs["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            self.sent_cookies.append(hdrs["Cookie"])
        hdrs.update(headers or {})
        hdrs = {k: v for k, v in hdrs.items() if v is not None}
        sock = self._connect()
        try:
            lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in hdrs.items()]
            data = body or b""
            if body is not None or method not in ("GET", "HEAD"):
                lines.append(f"Content-Length: {len(data)}")
            lines.append("Connection: close")
            sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + data)
            reply = http.client.HTTPResponse(sock, method=method)
            reply.begin()
            payload = reply.read()
            answer = Answer(reply.status, list(reply.getheaders()), payload)
        finally:
            with contextlib.suppress(OSError):
                sock.close()
        for value in answer.all("Set-Cookie"):
            self._take_cookie(value)
        return answer

    def _take_cookie(self, value: str) -> None:
        first, *attrs = [p.strip() for p in value.split(";")]
        name, _, val = first.partition("=")
        lowered = {a.split("=", 1)[0].strip().lower(): (a.split("=", 1)[1].strip() if "=" in a else "") for a in attrs}
        if lowered.get("max-age") is not None and lowered.get("max-age", "").lstrip("-").isdigit() and int(lowered["max-age"]) <= 0:
            self.cookies.pop(name, None)
        elif val == "" and "expires" in lowered:
            self.cookies.pop(name, None)
        else:
            self.cookies[name] = val

    def get(self, path: str, **kw: Any) -> Answer:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw: Any) -> Answer:
        return self.request("POST", path, **kw)

    def sign_in(self, passphrase: str = PASSPHRASE, next_path: str | None = None) -> Answer:
        form = {"passphrase": passphrase}
        if next_path is not None:
            form["next"] = next_path
        return self.post("/_team/login", form=form, api=False)

    def sign_out(self) -> Answer:
        return self.post("/_team/logout", body=b"", api=False)


class Team:
    """The gate and the edge's relay, in this process, in front of a `Lab`.

    The data folder is a copy of what deploy wrote (`template`), with `data/lab` the `Lab`'s
    home, as `POISSON_LAB_HOME=/data/lab` makes it inside the container. Between the gate and F0
    sits a `Recorder`. The clock is the `Lab`'s, so the gate and F0 read one time."""

    def __init__(self, tmp: Path, template: Path, *, https: int = 1, month_cap: str = "40.00", environ: Mapping[str, str] | None = None,
                 lab: Lab | None = None, clock: Callable[[], datetime] | None = None, lab_options: Mapping[str, Any] | None = None) -> None:
        tmp.mkdir(parents=True, exist_ok=True)
        self.tmp = tmp
        self.lab = lab or Lab(tmp / "lab", environ=environ, **dict(lab_options or {}))
        self.folder = tmp / "team"
        shutil.copytree(template, self.folder, symlinks=True)
        self.data = self.folder / "data"
        lab_link = self.data / "lab"
        if lab_link.is_symlink() or lab_link.exists():
            if lab_link.is_dir() and not lab_link.is_symlink():
                shutil.rmtree(lab_link)
            else:
                lab_link.unlink()
        lab_link.symlink_to(self.lab.home, target_is_directory=True)
        self.recorder = Recorder(self.lab.port)
        self.https = https
        self.port = free_port()
        self.host = f"{ADDRESS}:{self.port}"
        self.origin = f"{'http' if https == 3 else 'https'}://{ADDRESS}:{self.port}"
        self.settings = {"name": TEAM_NAME, "address": ADDRESS, "port": self.port, "https": https, "month_cap_usd": month_cap}
        self.lines: list[str] = []
        self.clock = clock or self.lab.clock
        self.context = https_context(self.data / "tls" / "cert.pem")
        self.gate: Any = None
        self.relay: Any = None
        self.start()

    def start(self) -> None:
        gate, edge = team("gate"), team("edge")
        self.gate = gate.serve(data=self.data, team=dict(self.settings), listen=("127.0.0.1", 0), lab_port=self.recorder.port,
                               clock=self.clock, log=self.lines.append)
        self.relay = edge.relay(listen=("127.0.0.1", self.port), gate=("127.0.0.1", self.gate.port))

    def restart(self) -> None:
        self.stop()
        self.start()

    def stop(self) -> None:
        for one in (self.relay, self.gate):
            if one is not None:
                one.close()
        self.relay = self.gate = None

    def client(self, address: str | None = None) -> Client:
        return Client(self, address)

    def signed_in(self, address: str | None = None) -> Client:
        c = self.client(address)
        answer = c.sign_in()
        assert answer.status == 303 and COOKIE in c.cookies, f"sign-in failed: {answer!r}"
        return c

    def login_verb(self, passphrase: str | None, *, env: Mapping[str, str] | None = None) -> tuple[Term, int]:
        """`poisson-team login` on this data folder: a new passphrase typed twice, or an
        empty line to have one made."""
        environ = {**os.environ, "POISSON_TEAM_DATA": str(self.data),
                   "PYTHONPATH": os.pathsep.join([str(TEAM_SRC), str(SRC), os.environ.get("PYTHONPATH", "")]),
                   **(env or {})}
        term = Term(team_command("login"), env=environ)
        try:
            for _ in range(2):
                term.expect(re.compile(r"(?mi)^[^\n]*(?:passphrase|again)[^\n]*: $"), 60)
                term.line(passphrase or "")
                if not passphrase:
                    break
            code = term.wait(120)
        finally:
            term.close()
        return term, code

    def close(self) -> None:
        try:
            self.stop()
        finally:
            self.recorder.close()
            self.lab.close()


def forwarded(recorder: Recorder, mark: int = 0) -> list[dict[str, Any]]:
    """What F0 was sent since `mark`, leaving out the gate's own two calls for F0's dashboard
    session (O45 as `cli`, then `/?code=` on loopback)."""
    out = []
    for r in recorder.since(mark):
        if r["target"].startswith("/api/v1/session/code"):
            continue
        if r["target"].startswith("/?code=") and not any(k.lower() == "cookie" for k, _ in r["headers"]):
            continue
        out.append(r)
    return out


def header_of(request: Mapping[str, Any], name: str) -> list[str]:
    return [v for k, v in request["headers"] if k.lower() == name.lower()]


# ---------------------------------------------------------------- certificates, for the tests' own servers

def openssl(*args: str, input: bytes | None = None) -> str:
    tool = shutil.which("openssl")
    assert tool is not None, "openssl must be on PATH for the certificate tests"
    done = subprocess.run([tool, *args], capture_output=True, input=input, timeout=60)
    assert done.returncode == 0, f"openssl {' '.join(args)}: {done.stderr.decode(errors='replace')}"
    return done.stdout.decode("utf-8", "replace")


def make_cert(folder: Path, name: str, *, days: int = 30, ip: bool = False) -> tuple[Path, Path]:
    """A certificate and key the tests make for a server of their own (not the gate's)."""
    folder.mkdir(parents=True, exist_ok=True)
    cert, key = folder / f"{name}.cert.pem", folder / f"{name}.key.pem"
    san = f"IP:{name}" if ip else f"DNS:{name}"
    openssl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", str(key),
            "-out", str(cert), "-days", str(days), "-subj", f"/CN={name}", "-addext", f"subjectAltName={san}")
    return cert, key


def fingerprint(cert_pem: Path) -> str:
    der = ssl.PEM_cert_to_DER_cert(cert_pem.read_text())
    return hashlib.sha256(der).hexdigest()


def hex_runs(text: str) -> set[str]:
    """Every SHA-256 written in `text` as 64 hex digits, with or without colons, lower-cased."""
    found = set()
    for m in re.finditer(r"(?i)\b(?:[0-9a-f]{2}:){31}[0-9a-f]{2}\b|\b[0-9a-f]{64}\b", text):
        found.add(m.group(0).replace(":", "").lower())
    return found


def scrypt_matches(login: Mapping[str, Any], passphrase: str) -> bool:
    """Whether `login.json`'s scrypt hash is that of `passphrase`, with its salt and hash
    held as hex or as base64: either is accepted."""
    s = login["scrypt"]

    def decode(value: str) -> list[bytes]:
        out = []
        with contextlib.suppress(ValueError):
            out.append(bytes.fromhex(value))
        for fn in (base64.b64decode, base64.urlsafe_b64decode):
            with contextlib.suppress(ValueError, TypeError):
                out.append(fn(value + "=" * (-len(value) % 4)))
        return out

    for salt in decode(s["salt"]):
        for want in decode(s["hash"]):
            got = hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=int(s["n"]), r=int(s["r"]), p=int(s["p"]),
                                 maxmem=128 * 1024 * 1024, dklen=len(want))
            if got == want:
                return True
    return False


# ---------------------------------------------------------------- an upstream that a tunnel reaches

class Echo:
    """A TCP server on loopback: with a certificate it speaks TLS and echoes, else it echoes plain."""

    def __init__(self, cert: tuple[Path, Path] | None = None) -> None:
        self.context = None
        if cert is not None:
            self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.context.load_cert_chain(str(cert[0]), str(cert[1]))
        self._server = socket.socket()
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(16)
        self.port = self._server.getsockname()[1]
        self.received: list[bytes] = []
        self.connections = 0
        self._closed = False
        self._thread = threading.Thread(target=self._accept, daemon=True, name="f14-echo")
        self._thread.start()

    def _accept(self) -> None:
        while not self._closed:
            try:
                conn, _ = self._server.accept()
            except OSError:
                if self._closed:
                    return
                time.sleep(0.05)        # one failed accept() is not the end of the stand-in
                continue
            self.connections += 1
            threading.Thread(target=self._echo, args=(conn,), daemon=True).start()

    def _echo(self, conn: socket.socket) -> None:
        try:
            if self.context is not None:
                conn = self.context.wrap_socket(conn, server_side=True)
            while True:
                data = conn.recv(65536)
                if not data:
                    return
                self.received.append(data)
                conn.sendall(data)
        except (OSError, ssl.SSLError):
            return
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def close(self) -> None:
        self._closed = True
        stop_listening(self._server, self._thread)


def connect_through(proxy_port: int, host: str, port: int = 443, timeout: float = 10.0) -> tuple[int, socket.socket, bytes]:
    """`CONNECT host:port` through the edge's proxy; returns its status, the open socket and the
    bytes of its answer's head."""
    sock = socket.create_connection(("127.0.0.1", proxy_port), timeout=timeout)
    sock.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode())
    head = b""
    while b"\r\n\r\n" not in head:
        chunk = sock.recv(1)
        if not chunk:
            break
        head += chunk
    m = re.match(rb"HTTP/1\.[01] (\d{3})", head)
    return (int(m.group(1)) if m else 0), sock, head


# ---------------------------------------------------------------- the browser lane

def playwright_engines() -> tuple[str, ...]:
    return ("chromium", "firefox", "webkit")


def poll(until: Callable[[], Any], timeout: float = 60.0, every: float = 0.2) -> Any:
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        last = until()
        if last:
            return last
        time.sleep(every)
    return last
