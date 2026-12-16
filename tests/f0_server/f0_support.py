"""What F0's test modules share: a lab served through the loader, the dashboard's session, the
`poisson` command as a child process, snapshots of files, and the shared contract tests' run.

It shares no code with any build. What it takes from the contract tests package is that
package's public pieces: the fixture, the wire and the scripted session.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

REPO = Path(__file__).resolve().parents[2]
CONTRACT = REPO / "tests" / "contract"
sys.path.insert(0, str(CONTRACT))

import local_server  # noqa: E402
from poisson_contract_tests import fixture as fixture_module  # noqa: E402
from poisson_contract_tests.fixture import Fixture  # noqa: E402
from poisson_contract_tests.plugin import TEST_INSTALL  # noqa: E402
from poisson_contract_tests.tests import support as shared_support  # noqa: E402
from poisson_contract_tests.tests.support import Session, changes, plan, run_to_end, start, wait  # noqa: E402,F401
from poisson_contract_tests.wire import (ID, MONEY, RECORD_KEYS, UTC, Api, Reply, documents, fields, holds,  # noqa: E402,F401
                                         loads_exact, q, same_document, send, strings, walk)

names_of = shared_support.names
SERVER_MODULE = "poisson_labs.server"
LOADER = "tests.contract.local_server:loader"
#: The server's two fixed pages, as words: tags, backticks and runs of spaces are not held.
OPENS_FROM_TERMINAL = "This page opens from your terminal. Run poisson up and it opens here."
USED_OR_OLD = "This link has been used or is more than a minute old."
NOT_HERE_SENTENCE = "This kind of comparison runs from a later version of the lab."
PROPOSER_LINE = "The setup proposer is not in this version."
LIST_KEYS = {"schema", "tenant", "kind", "items", "limit", "next_cursor", "more_on_cloud"}


def words_of(html: str) -> str:
    """A served page as plain words: tags and backticks out, entities read, spaces single."""
    import html as html_module

    text = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    text = html_module.unescape(re.sub(r"<[^>]+>", "", text)).replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


#: The two headers every call carries, `GET /health` among them (contract 1.1).
CALL_HEADERS = {"X-Poisson-Client": "cli", "X-Poisson-Contract": "1.1"}


def answers(port: int, path: str = "/api/v1/health", timeout: float = 1.0) -> Reply | None:
    try:
        return send("GET", f"http://127.0.0.1:{port}{path}", CALL_HEADERS, None, timeout)
    except OSError:
        return None


def until(what: Callable[[], Any], seconds: float = 15.0, every: float = 0.05) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        got = what()
        if got:
            return got
        assert time.monotonic() < deadline, f"waited {seconds} seconds for nothing"
        time.sleep(every)


# ---------------------------------------------------------------- files

def stamp(root: Path, skip: Iterable[str] = ("/.git/",)) -> dict[str, tuple]:
    """Every file under `root` with the digest of its bytes, its inode and the time it was last
    written, so that a file written again with the same bytes is seen too."""
    out = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not any(s in "/" + rel for s in skip):
            st = p.stat()
            out[rel] = (hashlib.sha256(p.read_bytes()).hexdigest(), st.st_ino, st.st_mtime_ns)
    return out


def moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def digests(root: Path, skip: Iterable[str] = ("/.git/",)) -> dict[str, str]:
    return {k: v[0] for k, v in stamp(root, skip).items()}


# ---------------------------------------------------------------- a lab, served in this process

class Lab:
    """One scene of the contract fixture, loaded and served by the server's own loader."""

    def __init__(self, tmp: Path, scene: str = "base", mutate: Callable[[Path], None] | None = None, **options: Any):
        tmp.mkdir(parents=True)
        folder = fixture_module.build(scene, tmp / "fixture")
        if mutate:
            mutate(folder)
        self.fx = Fixture(folder)
        names = self.fx.environ_names
        env = {names["alerts"]: "http://127.0.0.1:9/alerts", names["names_key"]: self.fx.markers["names_key"]}
        if self.fx.flags.get("key", True):
            env[names["key"]] = self.fx.markers["key"]
        work = tmp / "backend"
        work.mkdir()
        if options.get("serve", True) is False:
            # A lab served by nothing here is served by `poisson up`, which reads the real clock,
            # and a conversation measures its scenario for thirty days. Laid at the fixture's own
            # clock, the home's measured conversations would age out and no live plan would be
            # priced; laid now, they are measured whatever the date.
            options.setdefault("measured_at", datetime.now(timezone.utc))
        self.backend = local_server.start_backend(self.fx.folder, work, env, **options)
        self.root: Path = self.backend.root
        self.home: Path = self.backend.home
        self.folder: Path = self.backend.folder
        self.tools = self.backend.tools
        self.api = Api(self.backend.address, self.backend.token, TEST_INSTALL) if options.get("serve", True) else None
        self.s = q(self.fx.system)

    def close(self) -> None:
        self.backend.close()

    @property
    def origin(self) -> str:
        return self.backend.origin

    # ---- records of the fixture

    @property
    def swap(self) -> dict:
        return self.fx.comparison("model_swap")

    @property
    def captured(self) -> str:
        return self.fx.captured_run["name"]

    def rows(self, run: str, **query: Any) -> list[dict]:
        return self.api.items(f"/runs/{q(run)}/rows", query=query or None)

    def row(self, run: str, scenario: str, replicate: int) -> dict:
        return next(r for r in self.rows(run) if r["scenario"] == scenario and r["replicate"] == replicate)

    def one_row(self, run: str, row_id: str) -> dict:
        return self.api.get(f"/runs/{q(run)}/rows/{q(row_id)}").must_be(200).json

    def stored(self, prove_run: str) -> list[dict]:
        """What the stand-in reader holds for a run: the records Prove's reader would give."""
        return self.backend.reader.Store(self.tools.store).read(prove_run, trace="full").to_dict("records")

    def session(self, **kw: Any) -> Session:
        return Session(self.api, self.fx, self.backend).run(**kw)

    # ---- the dashboard's session

    def code(self) -> str:
        return self.api.post("/session/code").must_be(201).json["code"]

    def open_page(self, page: str, code: str | None = None, cookie: str | None = None) -> Reply:
        url = page if code is None else page + ("&" if "?" in page else "?") + "code=" + urllib.parse.quote(code)
        return send("GET", url, {"Cookie": cookie} if cookie else {}, None)

    def cookie(self) -> str:
        """A session's cookie, as `name=value`, opened through a fresh one-time code."""
        reply = self.open_page(self.backend.pages[0], self.code())
        value = reply.header("set-cookie")
        assert value, f"a fresh code opened no session: {reply.status}"
        return value.split(";")[0]

    def as_dashboard(self, method: str, path: str, cookie: str, body: Any = None, **headers: str) -> Reply:
        """An API call the way the dashboard's page makes it: the cookie, and no token."""
        h = {"Cookie": cookie, "X-Poisson-Contract": "1.1", **headers}
        raw = None
        if body is not None:
            raw = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        return send(method, self.backend.address + path, h, raw)

    # ---- the tools' record

    def ran(self, tool: str) -> list[list[str]]:
        return [c[1:] for c in self.tools.commands(tool)]


def verbs(commands: list[list[str]]) -> list[str]:
    known = ("runs", "sweep", "diff", "check", "serve", "where", "compare", "downstream")
    return [next((a for a in c if a in known), "") for c in commands]


def value_of(argv: list[str], option: str) -> list[str]:
    """Every value an option was given on one command line, as `--opt value` or `--opt=value`."""
    out = []
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            out.append(argv[i + 1])
        elif a.startswith(option + "="):
            out.append(a.split("=", 1)[1])
    return out


# ---------------------------------------------------------------- the command, as a child process

def _take_interrupts() -> None:
    """A child takes an interrupt whatever the test run itself was told: a run started in the
    background has interrupts ignored, and a child would inherit that."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


#: The variables a provider's key is read from by default, which no child of a test may hold.
PROVIDER_KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "AZURE_OPENAI_API_KEY",
                 "POISSON_LAB_KEYS_DIR")


class Box:
    """A home folder and a project folder for the `poisson` command, run as a child process.

    `loaded` is a lab loaded and not served (the contract fixture's home, with its plans and
    jobs, and the stand-in tools); without one the home folder is fresh and empty of everything."""

    def __init__(self, tmp: Path, loaded: Lab | None = None):
        self.tmp = tmp
        self.lab = loaded
        if loaded is not None:
            self.home = loaded.home
            self.env = loaded.backend.environment()
            self.cwd = loaded.root
        else:
            self.home = tmp / "lab-home"
            self.cwd = tmp / "elsewhere"
            self.cwd.mkdir(parents=True)
            import poisson_labs

            found = str(Path(poisson_labs.__file__).resolve().parents[1])
            self.env = {**os.environ, "POISSON_LAB_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1",
                        "PYTHONPATH": os.pathsep.join([str(local_server.SITE), found] + [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p])}
        self.browser_log = tmp / "browser.log"
        bin_ = tmp / "box-bin"
        bin_.mkdir(parents=True, exist_ok=True)
        for name in ("open", "xdg-open", "wslview", "sensible-browser", "x-www-browser", "firefox"):
            f = bin_ / name
            f.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.browser_log}"\n', encoding="utf-8")
            f.chmod(0o755)
        self.env["PATH"] = str(bin_) + os.pathsep + self.env.get("PATH", "")
        self.env["BROWSER"] = str(bin_ / "open")
        self.env["HOME"] = str(tmp / "user-home")
        (tmp / "user-home").mkdir(exist_ok=True)
        # `up` with no `--port` takes this variable's port when it is set; a box starts without
        # it, so the tests of the default port read the default. A test that wants it sets it.
        self.env.pop("POISSON_LAB_TEST_PORT", None)
        # No child of a test reads a person's keys or state: the provider keys are dropped and the
        # state folder is the test's own.
        for name in PROVIDER_KEYS:
            self.env.pop(name, None)
        self.env["XDG_STATE_HOME"] = str(tmp / "xdg-state")
        self.port = free_port()
        self.children: list[subprocess.Popen] = []

    def run(self, *args: str, cwd: Path | None = None, timeout: float = 30.0) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(cwd or self.cwd), env=self.env,
                              capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)

    def up(self, *args: str, port: bool = True, **kw: Any) -> subprocess.CompletedProcess:
        return self.run("up", *(["--port", str(self.port)] if port else []), *args, **kw)

    def start(self, *args: str, cwd: Path | None = None) -> subprocess.Popen:
        child = subprocess.Popen([sys.executable, "-m", "poisson_labs", *args], cwd=str(cwd or self.cwd), env=self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL,
                                 preexec_fn=_take_interrupts)
        self.children.append(child)
        return child

    @property
    def address_file(self) -> Path:
        return self.home / "service.address"

    @property
    def token(self) -> str:
        return (self.home / "service.token").read_text(encoding="utf-8").strip()

    def api(self, port: int | None = None) -> Api:
        return Api(f"http://127.0.0.1:{port or self.port}/api/v1", self.token, TEST_INSTALL)

    def close(self) -> None:
        """Stop whatever a test left serving. Never part of what a test holds."""
        for child in self.children:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    child.kill()
        try:
            self.run("down", timeout=20)
        except Exception:
            pass


def said(done: subprocess.CompletedProcess) -> str:
    return done.stdout + done.stderr


# ---------------------------------------------------------------- the shared contract tests

class Shared:
    """Groups O and L, run once through the loader in a process of their own."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self._outcomes: dict[str, str] | None = None
        self.output = ""

    @property
    def outcomes(self) -> dict[str, str]:
        """Each shared test's id (`OT12`, `LT3`) with `passed`, `failed`, `error` or `skipped`."""
        if self._outcomes is None:
            report = self.tmp / "shared.xml"
            done = subprocess.run(
                [sys.executable, "-m", "pytest", "--pyargs", "poisson_contract_tests.tests", f"--contract-loader={LOADER}",
                 "-q", "-p", "no:cacheprovider", f"--junitxml={report}", f"--basetemp={self.tmp / 'tmp'}"],
                cwd=str(REPO), env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True)
            self.output = done.stdout[-6000:] + done.stderr[-2000:]
            assert report.is_file(), f"the shared contract tests did not run:\n{self.output}"
            found: dict[str, str] = {}
            for case in ET.parse(report).getroot().iter("testcase"):
                match = re.match(r"test_([OL]T\d+)_", case.get("name", ""))
                if match:
                    kinds = {child.tag for child in case}
                    found[match.group(1)] = next((k for k in ("failure", "error", "skipped") if k in kinds), "passed")
            self._outcomes = {k: {"failure": "failed"}.get(v, v) for k, v in found.items()}
        return self._outcomes

    def holds(self, *ids: str) -> None:
        """Each of these shared tests ran against the server through its loader, and passed."""
        got = self.outcomes
        wrong = {i: got.get(i, "not run") for i in ids if got.get(i) != "passed"}
        assert not wrong, f"the shared contract tests the server does not hold: {wrong}\n{self.output[-1500:]}"


def ids(prefix: str, first: int, last: int) -> list[str]:
    return [f"{prefix}{n}" for n in range(first, last + 1)]


# ---- changing the fixture's rows before a lab loads them


def rows_file(folder: Path, run: str) -> Path:
    return folder / "capture" / run / "rows.json"


def edit_rows(run: str, change: Any) -> Any:
    def mutate(folder: Path) -> None:
        file = rows_file(folder, run)
        doc = json.loads(file.read_text(encoding="utf-8"))
        change(doc["rows"])
        file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")

    return mutate
