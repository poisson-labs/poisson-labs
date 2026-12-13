"""What F9's tests share.

Nothing here imports `poisson_labs` at import time, so the folder collects without the module.
`conftest.py` imports `poisson_labs.setup` at the start of every test, so where the module is
missing each test fails for that one reason.

- The proposal's shapes, the cap as typed, the block each table belongs to.
- The network made to raise, in this process and in a child (F9.1).
- A child Python run under an audit hook that records what it opened and started (F9.2, F9.3,
  F9.5).
- `Served`: the contract fixture served by the local server's own loader in this process, with
  F9's two engines bound by name, and a recording proxy in front of it whose address is the
  home folder's address file, so every command a test starts reaches the server through it and
  every call is seen (`calls()`, as contract call ids).
- `Term`: a command run in a pseudo-terminal, fed one key at a time.
"""

from __future__ import annotations

import http.client
import http.server
import importlib
import json
import os
import re
import select
import shutil
import socket
import subprocess
import sys
import threading
import time
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONTRACT = REPO / "tests" / "contract"
if str(CONTRACT) not in sys.path:
    sys.path.insert(0, str(CONTRACT))

SETUP = "poisson_labs.setup"
SKILL = "poisson_labs.setup_skill"
PROPOSAL_SCHEMA = "poisson.lab.proposal/1"
BASIS_SCHEMA = "poisson.lab.basis/1"
SETUP_SCHEMA = "poisson.setup/2"
BLOCKS = ("system", "scenarios", "outcomes", "cap")
CONFIRM = "# confirm"
ROUTE = "poisson mcp install --for claude-code --skill"
CAP_PROMPT = "cap, in dollars:"
WROTE = "wrote poisson.toml"
UP_TO_DATE = "up to date  poisson.toml matches this repo"
NOT_PLACED = ("Poisson could not place this change in poisson.toml as it is now. Edit the file, or run "
              "poisson init to propose it again.")
NEVER_ACCEPTED = "never accepted through Poisson"
UNACCEPTED = {"reason": "setup_unaccepted", "sentence": "poisson.toml has not been accepted by a person as it stands."}
RUN_IT = "Run it? [y/N]"
MEANING_KEYS = ("scenarios", "outcomes", "system.entry", "system.model")
#: The block each table of the file belongs to. Keys before the first table are block 1's.
TABLE_BLOCK = {"schema": "system", "system": "system", "entry": "system", "model": "system", "capture": "system",
               "hosts": "system", "sweep": "system", "depends": "system", "conversation": "system", "env": "system",
               "scenarios": "scenarios", "axes": "scenarios", "outcomes": "outcomes", "rule": "outcomes",
               "cap": "cap"}
#: The tables the harness's loader requires.
REQUIRED_TABLES = ("system", "entry", "model", "capture", "hosts", "scenarios", "outcomes", "rule", "axes", "sweep", "cap")
#: Key values, one of the five things O10 refuses, each planted as a marker.
KEY_VALUES = ("sk-" + "proj-F9KEYMARKERa1b2c3d4e5f6g7h8", "sk-" + "ant-api03-F9KEYMARKERz9y8x7w6", "sk-" + "F9KEYMARKERq1w2e3r4t5y6")
#: Where `--skill` writes the skill, per client; `generic` writes none.
SKILL_PATHS = {"claude-code": ".claude/skills/poisson-setup/SKILL.md", "codex": ".agents/skills/poisson-setup/SKILL.md",
               "cursor": ".cursor/skills/poisson-setup/SKILL.md"}


def lab(name: str = SETUP) -> Any:
    return importlib.import_module(name)


# ---------------------------------------------------------------- the proposal

def propose(folder: Path | str) -> dict[str, Any]:
    return lab().propose(str(folder))


def pending(folder: Path | str, accepted: str | None) -> list[dict[str, Any]]:
    return list(lab().pending(str(folder), accepted))


def block(proposal: Mapping[str, Any], name: str) -> dict[str, Any]:
    found = [b for b in proposal["blocks"] if b["block"] == name]
    assert len(found) == 1, f"block {name!r}: {[b['block'] for b in proposal['blocks']]}"
    return found[0]


def unmarked(text: str) -> str:
    """The text with each `# confirm` marker removed from the end of its line."""
    return re.sub(r"[ \t]*# confirm[ \t]*$", "", text, flags=re.M)


def with_cap(text: str, cap: str = "2.00") -> str:
    """The bare `[cap]` table of the proposal with the typed amount in it."""
    found = re.search(r"^\[cap\][ \t]*\r?\n", text, flags=re.M)
    assert found is not None, "the proposal has no bare [cap] table"
    return text[: found.end()] + f"usd = {cap}\n" + text[found.end():]


def accepted_text(proposal: Mapping[str, Any], cap: str = "2.00") -> str:
    """The file as O12 is sent it: markers removed, the cap typed (F9.14)."""
    return with_cap(unmarked(proposal["text"]), cap)


def table_of(header: str) -> str:
    """`[[hosts]]` -> `hosts`, `[depends.shop-agent]` -> `depends`, `[axes.scenario]` -> `axes`."""
    inner = header.strip().lstrip("[").split("]")[0].strip()
    return inner.split(".")[0].strip('"')


HEADER = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")


def headers(text: str) -> list[str]:
    return [line for line in text.splitlines() if HEADER.match(line)]


def toml(text: str) -> dict[str, Any]:
    return tomllib.loads(text)


def citations(value: Any) -> list[str]:
    """Every `path:line` string found anywhere inside `value`'s `cited` lists."""
    out: list[str] = []
    if isinstance(value, Mapping):
        for k, v in value.items():
            if k == "cited" and isinstance(v, list):
                out += [c for c in v if isinstance(c, str)]
            else:
                out += citations(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            out += citations(v)
    return out


def findings(proposal: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [f for b in proposal["blocks"] for f in b["findings"]]


def cite_exists(folder: Path, cite: str) -> bool:
    """A citation `path:line`: relative, no `..`, the file in the folder and the line in it."""
    path, _, line = cite.rpartition(":")
    if not path or not line.isdigit() or path.startswith(("/", "~")) or ".." in Path(path).parts or "\\" in path:
        return False
    file = folder / path
    if not file.is_file():
        return False
    return 1 <= int(line) <= len(file.read_text(encoding="utf-8", errors="replace").splitlines())


def all_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for k, v in value.items():
            yield str(k)
            yield from all_strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from all_strings(v)


def basis(folder: Path) -> dict[str, Any] | None:
    file = folder / ".poisson" / "lab" / "basis.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


def registration(folder: Path) -> dict[str, Any] | None:
    file = folder / ".poisson" / "lab" / "registration.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


def digest(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- the network made to raise (F9.1)

class NetworkUsed(AssertionError):
    pass


@contextmanager
def no_network() -> Iterator[list[str]]:
    """connect, bind, listen and name lookup raise in this process while inside."""
    tried: list[str] = []

    def refuse(what: str) -> Any:
        def raised(*args: Any, **kwargs: Any) -> Any:
            tried.append(what)
            raise NetworkUsed(f"{what} was tried")
        return raised

    saved = (socket.socket.connect, socket.socket.connect_ex, socket.socket.bind, socket.socket.listen,
             socket.getaddrinfo, socket.gethostbyname, socket.create_connection)
    socket.socket.connect = refuse("connect")  # type: ignore[method-assign]
    socket.socket.connect_ex = refuse("connect")  # type: ignore[method-assign]
    socket.socket.bind = refuse("bind")  # type: ignore[method-assign]
    socket.socket.listen = refuse("listen")  # type: ignore[method-assign]
    socket.getaddrinfo = refuse("getaddrinfo")  # type: ignore[assignment]
    socket.gethostbyname = refuse("gethostbyname")  # type: ignore[assignment]
    socket.create_connection = refuse("create_connection")  # type: ignore[assignment]
    try:
        yield tried
    finally:
        (socket.socket.connect, socket.socket.connect_ex, socket.socket.bind, socket.socket.listen,
         socket.getaddrinfo, socket.gethostbyname, socket.create_connection) = saved  # type: ignore[misc]


# ---------------------------------------------------------------- a watched child (F9.2, F9.3, F9.5)

WATCHED = r'''
import json, os, sys
seen = {"open": [], "start": [], "net": [], "import": []}
def hook(event, args):
    try:
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            seen["open"].append(os.fsdecode(args[0]))
        elif event in ("subprocess.Popen", "os.posix_spawn", "os.exec", "os.spawn", "os.system"):
            what = args[1] if event in ("subprocess.Popen", "os.posix_spawn", "os.exec") else args
            seen["start"].append([str(a) for a in (what if isinstance(what, (list, tuple)) else [what])])
        elif event in ("socket.connect", "socket.bind", "socket.getaddrinfo", "socket.listen"):
            seen["net"].append(event)
        elif event == "import":
            seen["import"].append(str(args[0]))
    except Exception:
        pass
sys.addaudithook(hook)
import importlib
setup = importlib.import_module("poisson_labs.setup")
ask = json.loads(sys.argv[1])
if ask["call"] == "propose":
    out = setup.propose(ask["folder"])
else:
    out = list(setup.pending(ask["folder"], ask.get("accepted")))
sys.stdout.write("\n" + json.dumps({"seen": seen, "out": out}) + "\n")
'''


def watched(folder: Path, call: str = "propose", accepted: str | None = None, *, env: Mapping[str, str] | None = None,
            cwd: Path | None = None) -> dict[str, Any]:
    """Run `propose` or `pending` in a child Python under an audit hook: what it opened, started,
    tried on the network and imported, and what it gave back."""
    environ = {**os.environ, **(env or {})}
    environ["PYTHONPATH"] = os.pathsep.join([str(REPO / "src")] + [p for p in environ.get("PYTHONPATH", "").split(os.pathsep) if p])
    done = subprocess.run([sys.executable, "-c", WATCHED, json.dumps({"call": call, "folder": str(folder), "accepted": accepted})],
                          capture_output=True, text=True, env=environ, cwd=str(cwd or folder.parent), timeout=120)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- the proxy, and the calls seen

#: (method, pattern) -> call id, for the calls F9's tests count.
CALLS = (
    ("O8", "POST", r"/systems"), ("O9", "GET", r"/systems/[^/]+/setup"), ("O10", "POST", r"/setup/check"),
    ("O11", "POST", r"/systems/[^/]+/setup/proposals"), ("O12", "PUT", r"/systems/[^/]+/setup"),
    ("O13", "GET", r"/systems/[^/]+/setup/changes"), ("O14", "POST", r"/systems/[^/]+/setup/changes/[^/]+/accept"),
    ("O15", "POST", r"/systems/[^/]+/setup/changes/[^/]+/skip"), ("O17", "PUT", r"/systems/[^/]+/send"),
    ("O20", "POST", r"/systems/[^/]+/plans"), ("O22", "GET", r"/plans/[^/]+"), ("O23", "POST", r"/plans/[^/]+/revise"),
    ("O24", "POST", r"/plans/[^/]+/start"), ("O28", "POST", r"/jobs/[^/]+/stop"),
)


def call_id(method: str, path: str) -> str:
    bare = path.split("?", 1)[0]
    bare = bare[len("/api/v1"):] if bare.startswith("/api/v1") else bare
    for cid, verb, pattern in CALLS:
        if verb == method and re.fullmatch(pattern, bare):
            return cid
    return f"{method} {bare}"


class Proxy:
    """A loopback proxy in front of the served backend: it records each call and passes it on
    with the backend's own `Host`."""

    def __init__(self, port: int) -> None:
        self.target = port
        self.seen: list[dict[str, Any]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                pass

            def _pass(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else None
                headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection", "content-length")}
                headers["Host"] = f"127.0.0.1:{outer.target}"
                outer.seen.append({"method": self.command, "path": self.path, "client": self.headers.get("X-Poisson-Client"),
                                   "body": body.decode("utf-8", "replace") if body else None})
                connection = http.client.HTTPConnection("127.0.0.1", outer.target, timeout=60)
                try:
                    connection.request(self.command, self.path, body=body, headers=headers)
                    reply = connection.getresponse()
                    data = reply.read()
                    self.send_response(reply.status)
                    for k, v in reply.getheaders():
                        if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                            self.send_header(k, v)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(data)
                finally:
                    connection.close()

            do_GET = do_POST = do_PUT = do_DELETE = _pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class Served:
    """The contract fixture's base scene, served by the local server's loader in this process,
    with F9's real engines bound by name, and a proxy whose address is the home
    folder's address file."""

    def __init__(self, tmp: Path, scene: str = "base", *, engines: Mapping[str, Any] | None = None) -> None:
        import local_server
        from poisson_contract_tests import fixture as fixture_module
        from poisson_contract_tests.fixture import Fixture
        from poisson_contract_tests.plugin import TEST_INSTALL
        from poisson_contract_tests.wire import Api

        tmp.mkdir(parents=True, exist_ok=True)
        self.fx = Fixture(fixture_module.build(scene, tmp / "fixture"))
        names = self.fx.environ_names
        env = {names["alerts"]: "http://127.0.0.1:9/alerts", names["names_key"]: self.fx.markers["names_key"],
               names["key"]: self.fx.markers["key"]}
        work = tmp / "backend"
        work.mkdir()
        setup = lab()
        bound = dict(engines) if engines is not None else {"propose": setup.propose, "pending": setup.pending}
        self.backend = local_server.start_backend(self.fx.folder, work, env, engines=bound, drift=None, wording=None)
        self.home: Path = self.backend.home
        self.fixture_folder: Path = self.backend.folder
        self.install = TEST_INSTALL
        self.api = Api(self.backend.address, self.backend.token, TEST_INSTALL)
        self.mcp = self.api.with_(client="mcp")
        self.proxy = Proxy(self.backend.port)
        (self.home / "service.address").write_text(f"http://127.0.0.1:{self.proxy.port}/api/v1\n", encoding="utf-8")
        os.chmod(self.home / "service.address", 0o600)

    def close(self) -> None:
        try:
            self.proxy.close()
        finally:
            self.backend.close()

    # ---- what was asked

    def calls(self, *, since: int = 0) -> list[str]:
        return [call_id(c["method"], c["path"]) for c in self.proxy.seen[since:]]

    def mark(self) -> int:
        return len(self.proxy.seen)

    # ---- systems

    def register(self, folder: Path, api: Any = None) -> dict[str, Any]:
        reply = (api or self.api).post("/systems", {"dir": str(folder)})
        assert reply.status in (200, 201), reply.text
        return reply.json

    def accept(self, name: str, text: str, api: Any = None) -> Any:
        return (api or self.api).call("PUT", f"/systems/{name}/setup", json_body={"text": text})

    def setup_of(self, name: str) -> dict[str, Any]:
        return self.api.get(f"/systems/{name}/setup").must_be(200).json

    def changes(self, name: str) -> dict[str, Any]:
        return self.api.get(f"/systems/{name}/setup/changes").must_be(200).json

    def plan(self, name: str, **body: Any) -> Any:
        return self.api.post(f"/systems/{name}/plans", {"kind": "smoke", "cap_usd": "5.00", **body})

    def environ(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        env = self.backend.environment()
        env.pop("EDITOR", None)
        env.pop("VISUAL", None)
        env.update({"NO_COLOR": "1", "TERM": "xterm-256color", "COLUMNS": "120", "LINES": "60"})
        env.update(extra or {})
        return env

    def up(self, folder: Path, *, stdin_text: str | None = None) -> None:
        """A repo set up and accepted through the server, as a person's `a` on all four blocks
        would leave it: registered (O8), the proposal accepted (O12)."""
        name = self.register(folder)["name"]
        proposal = propose(folder)
        self.accept(name, accepted_text(proposal)).must_be(200)


def system_name(folder: Path) -> str:
    """The folder's name made a slug: the system's `[system] name`."""
    return re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-")


# ---------------------------------------------------------------- commands

def poisson(*args: str, env: Mapping[str, str], cwd: Path, stdin: str | None = None, timeout: float = 120) -> subprocess.CompletedProcess:
    """`poisson ARGS` as `python -m poisson_labs`, with standard input not a terminal."""
    return subprocess.run([sys.executable, "-m", "poisson_labs", *args], input=stdin if stdin is not None else "",
                          capture_output=True, text=True, env=dict(env), cwd=str(cwd), timeout=timeout)


class Term:
    """A command in a pseudo-terminal. `key()` sends one answer the way a person types it: the
    key alone, and Enter after it only when the command waits for a whole line."""

    def __init__(self, args: Sequence[str], *, env: Mapping[str, str], cwd: Path) -> None:
        import pty

        self.master, slave = pty.openpty()
        import termios
        import tty  # noqa: F401

        size = termios.tcgetwinsize(slave) if hasattr(termios, "tcgetwinsize") else None
        if size is not None:
            termios.tcsetwinsize(slave, (60, 120))
        self.process = subprocess.Popen([sys.executable, "-m", "poisson_labs", *args], stdin=slave, stdout=slave, stderr=slave,
                                        env=dict(env), cwd=str(cwd), start_new_session=True, close_fds=True)
        os.close(slave)
        self.out = ""

    def read(self, quiet: float = 0.6, limit: float = 30.0) -> str:
        """Read until the command has said nothing for `quiet` seconds, or has ended."""
        start, last = time.monotonic(), time.monotonic()
        got = ""
        while time.monotonic() - start < limit:
            ready, _, _ = select.select([self.master], [], [], 0.05)
            if ready:
                try:
                    chunk = os.read(self.master, 65536).decode("utf-8", "replace")
                except OSError:
                    break
                if not chunk:
                    break
                got += chunk
                last = time.monotonic()
            elif time.monotonic() - last > quiet and (got or time.monotonic() - start > quiet * 3):
                break
            if self.process.poll() is not None and not ready:
                break
        self.out += got
        return got

    def wait_for(self, text: str, limit: float = 60.0) -> str:
        start = time.monotonic()
        while text not in plain(self.out) and time.monotonic() - start < limit:
            if self.process.poll() is not None:
                self.read(0.2, 2)
                break
            self.read(0.3, 2)
        assert text in plain(self.out), f"{text!r} never shown:\n{plain(self.out)[-3000:]}"
        return self.out

    def send(self, text: str) -> None:
        try:
            os.write(self.master, text.encode("utf-8"))
        except OSError:
            pass  # the command has ended: nothing is there to read the key

    def key(self, key: str) -> str:
        self.send(key)
        said = self.read()
        if self.process.poll() is None and plain(said).strip() in ("", key):
            self.send("\r")
            said += self.read()
        return said

    def line(self, text: str) -> str:
        self.send(text + "\r")
        return self.read()

    def end(self, limit: float = 60.0) -> int:
        start = time.monotonic()
        while self.process.poll() is None and time.monotonic() - start < limit:
            self.read(0.2, 1)
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(10)
        self.read(0.1, 1)
        try:
            os.close(self.master)
        except OSError:
            pass
        return self.process.returncode

    def close_input(self) -> None:
        self.send("\x04")


def plain(text: str) -> str:
    """Terminal output without its control sequences and carriage returns."""
    text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"\x1b\][^\x07]*\x07", "", text)
    return text.replace("\r", "")


def snapshot(root: Path, skip: Sequence[str] = (".git",)) -> dict[str, bytes]:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_file() and not any(part in skip for part in rel.parts):
            out[rel.as_posix()] = p.read_bytes()
    return out


def copy_repo(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst, symlinks=True)
    return dst
