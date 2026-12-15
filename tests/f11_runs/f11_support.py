"""What F11's tests stand on: the bench (the gateway, the harness's rollout under the stand-in
Prove, and loopback hosts, with no server) and the things both it and the world share.

Nothing here imports `poisson_labs` when the file is loaded: the lab is fetched when a test
first needs it, so that before the build every test fails inside its own call.
"""

from __future__ import annotations

import contextlib
import importlib
import ipaddress
import json
import os
import signal
import socket
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

import f11_format as fmt
import f11_system as system
from f11_hosts import Provider, ToolHost

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
STANDINS = HERE / "standins"
SITE = STANDINS / "site"
PROVE = STANDINS / "prove_cli.py"

LAB = "poisson_labs"
RUNS = "poisson_labs.runs"
TAPE = "poisson_labs.tape"
HARNESS = "poisson_labs.harness"
ENGINES = "poisson_labs.server.engines"
MODULES = (RUNS, TAPE, HARNESS)

#: Real-looking keys, planted in the job's environment. No test reads a key file; these are
#: made up here and must never be found where a key may not be.
KEYS = {
    system.KEY_ENV: "sk-" + "proj-PLANTED-OPENAI-KEY-9c1f4b7a2d",
    system.ANTHROPIC_ENV: "sk-ant-PLANTED-ANTHROPIC-KEY-51c7e0",
    system.ORDERS_ENV: "ord-PLANTED-ORDERS-KEY-88d1f3",
}
PATH_MARKER = "PLANTED-MACHINE-PATH-c0ffee"          # part of the system folder's own path
JOB = "cs-agents-baseline-1"


def lab(name: str = LAB) -> Any:
    return importlib.import_module(name)


#: The cap a bench session runs under when its test names none: far above what any bench conversation
#: spends at the stand-in's prices, so only a test that means to meet a cap meets one.
BENCH_CAP = "5.00"


def recorder() -> Any:
    """The seam F15 froze: `poisson_labs.server.engines.recorder`."""
    return getattr(lab(ENGINES), "recorder")


def price_row(model: str) -> dict | None:
    """The lab's one price table's row for a model, or None."""
    return next((dict(r) for r in lab("poisson_labs.model").prices() if r["model"] == model), None)


def no_known_maximum(monkeypatch: Any = None) -> Any:
    """Make every model one whose maximum output is not known, for a test whose fixture agent
    names no output limit and whose cap is a few calls' real cost: its calls then hold all that
    is left of the cap and leave one at a time, as a model with no `max_output_tokens` does. With
    the table's own maximum each call would hold the cost of the model's whole maximum output,
    which no cap of that size holds. With no `monkeypatch`, returns what puts the table back."""
    prices = lab("poisson_labs.tape._prices")
    shipped = prices.table
    rows = [{key: value for key, value in row.items() if not key.startswith("max_output")} for row in shipped()]

    def table() -> list[dict]:
        return [dict(row) for row in rows]

    if monkeypatch is not None:
        monkeypatch.setattr(prices, "table", table)
        return None
    prices.table = table
    return lambda: setattr(prices, "table", shipped)


def lab_version() -> str:
    return str(lab().__version__)


def install_command(*requirements: str) -> str:
    """The command that installs these requirements, each named exactly, in the form of the
    installer that made the environment the tests run in: `uv pip install` when the lab's own
    `INSTALLER` file says `uv`, and `pip install` otherwise. The tests do not run in an
    environment made by `uv tool install`, so that form is not written here."""
    from importlib import metadata

    try:
        said = (metadata.distribution("poisson-labs").read_text("INSTALLER") or "").strip()
    except metadata.PackageNotFoundError:
        said = ""
    return ("uv pip install " if said == "uv" else "pip install ") + " ".join(f'"{one}"' for one in requirements)


def clean_env(**more: str) -> dict[str, str]:
    """An environment with no key, no proxy and no lab variable of the tester's own."""
    drop = ("KEY", "TOKEN", "SECRET", "PROXY", "POISSON_", "OPENAI_", "ANTHROPIC_", "PYTHONPATH", "F11_")
    env = {k: v for k, v in os.environ.items() if not any(d in k.upper() for d in drop)}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "*", **more})
    return env


# ---------------------------------------------------------------- a watch on this process's sockets

def _loopback(host: Any) -> bool:
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    name = str(host).strip("[]").split("%")[0].lower()
    if name in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


class Watch:
    """Every connection and name lookup this process makes while it is on. One that is not to
    loopback is refused, so nothing leaves the machine, and is kept in `left`."""

    def __init__(self) -> None:
        self.on = False
        self.connects: list[tuple[str, int]] = []
        self.left: list[str] = []

    def _audit(self, event: str, args: tuple[Any, ...]) -> None:
        if not self.on:
            return
        if event == "socket.connect" and len(args) > 1 and isinstance(args[1], tuple):
            host, port = args[1][0], args[1][1]
            if _loopback(host):
                self.connects.append((str(host), int(port)))
            else:
                self.left.append(f"connect {host}:{port}")
                raise ConnectionRefusedError(61, "F11's tests let no call leave this machine")
        elif event in ("socket.getaddrinfo", "socket.gethostbyname") and args and not _loopback(args[0]):
            self.left.append(f"lookup {args[0]!r}")
            raise socket.gaierror(socket.EAI_NONAME, "F11's tests look no name up")

    def to(self, port: int) -> int:
        return sum(1 for _, p in self.connects if p == port)


WATCH = Watch()
_HOOKED = False


@contextlib.contextmanager
def watching() -> Iterator[Watch]:
    global _HOOKED
    if not _HOOKED:
        sys.addaudithook(WATCH._audit)
        _HOOKED = True
    WATCH.connects, WATCH.left, WATCH.on = [], [], True
    try:
        yield WATCH
    finally:
        WATCH.on = False


def listening(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def port_of(url: str) -> int:
    from urllib.parse import urlsplit
    return int(urlsplit(url).port or 80)


# ---------------------------------------------------------------- what one sweep gave

@dataclass
class Ran:
    code: int
    stderr: str
    stdout: str
    run_id: str | None
    rows: list[dict]
    seen: list[dict] = field(default_factory=list)

    def row(self, scenario: str, replicate: int = 0) -> dict:
        return next(r for r in self.rows if r["config"]["scenario"] == scenario and r["replicate_index"] == replicate)

    @property
    def outcomes(self) -> dict[str, Any]:
        return {(r["config"]["scenario"], r["replicate_index"]): r["outcome"] for r in self.rows}

    @property
    def errored(self) -> list[dict]:
        return [r for r in self.rows if r["outcome"] is None]

    def held(self, what: str = "env") -> list[dict]:
        return [s for s in self.seen if s.get("what") == what]

    def lab_meta(self, scenario: str, replicate: int = 0) -> dict:
        return self.row(scenario, replicate)["meta"]["lab"]


# ---------------------------------------------------------------- the bench

class Bench:
    """One system on disk, loopback hosts in front of it, a job's folder, and Prove's store.
    The lab's gateway is started through the build's own entry (`poisson_labs.tape.gateway`, or
    the recorder seam), and each sweep is the stand-in Prove as a child process running the
    harness's rollout: as a job does it, with no server."""

    def __init__(self, tmp: Path, **options: Any):
        self.tmp = Path(tmp)
        self.tmp.mkdir(parents=True, exist_ok=True)
        self.provider = Provider()
        self.tools = ToolHost()
        self.folder = self.tmp / f"checkout-{PATH_MARKER}"
        self.home = self.tmp / "home"
        self.job = self.home / "jobs" / JOB
        self.job.mkdir(parents=True)
        self.store = self.tmp / "store"
        self.standin = self.tmp / "standin"
        self.standin.mkdir()
        (self.standin / "commands.jsonl").write_text("", encoding="utf-8")
        self.seen_file = self.tmp / "seen.jsonl"
        self.options = dict(options)
        self.setup = system.lay(self.folder, provider=self.provider.url(), orders=self.orders_url, **options)
        self.keys = dict(KEYS)
        self._sessions: list[Any] = []
        self._specs = 0

    # ---- the system
    @property
    def orders_url(self) -> str:
        return self.tools.url(host="localhost")

    def relay(self, **options: Any) -> Path:
        """Write the system again with other options (a changed prompt, cap, comment…)."""
        merged = {**self.options, **options}
        self.options = merged
        self.setup = system.lay(self.folder, provider=self.provider.url(), orders=self.orders_url, **merged)
        return self.setup

    # ---- the job's environment, and the gateway
    def environ(self, **more: str) -> dict[str, str]:
        """The environment a job builds for Prove's child: the person's keys among it, and the
        setup's path where the gateway reads it (`POISSON_LABS_SETUP`)."""
        return clean_env(**self.keys, **{fmt.SETUP_VAR: str(self.setup)}, **more)

    def gateway(self, mode: str, *, side: str = "new", scenarios: Sequence[str] | None = None, cap_usd: str | None = None,
                script: Mapping[str, Any] | None = None, environ: Mapping[str, str] | None = None, folder: Path | None = None) -> Any:
        if cap_usd is None and mode != "replay":
            cap_usd = BENCH_CAP                              # the seam takes no live or recording session without a cap
        session = lab(TAPE).gateway(mode=mode, folder=folder or self.job, side=side, scenarios=scenarios,
                                    environ=dict(environ if environ is not None else self.environ()), cap_usd=cap_usd, script=script)
        self._sessions.append(session)
        return session

    def record(self, *, side: str = "new", scenarios: Sequence[str] | None = None, environ: Mapping[str, str] | None = None,
               **more: Any) -> Any:
        """A recording session through the seam, as F15's and F17's jobs reach it."""
        more.setdefault("cap_usd", BENCH_CAP)
        session = recorder().record(tapes=self.job / "tapes" / side, scenarios=scenarios,
                                    environ=dict(environ if environ is not None else self.environ()), **more)
        self._sessions.append(session)
        return session

    def close(self, session: Any) -> Any:
        if session in self._sessions:
            self._sessions.remove(session)
        return session.close()

    # ---- files of the job
    def tapes(self, side: str = "new") -> list[Path]:
        return fmt.tapes_in(self.job / "tapes" / side)

    def tape(self, scenario: str, side: str = "new") -> tuple[dict, list[dict]]:
        found = [fmt.read_tape(p) for p in self.tapes(side)]
        return next(t for t in found if t[0]["scenario"] == scenario)

    def ledger(self) -> list[dict]:
        file = self.job / "ledger.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()] if file.is_file() else []

    def json(self, name: str) -> Any:
        return json.loads((self.job / name).read_text(encoding="utf-8"))

    # ---- a sweep: the stand-in Prove, as a child, on a spec this bench writes
    def spec(self, scenarios: Sequence[str], replicates: int = 1, code: Path | None = None, setup: Path | None = None,
             extra: str = "", axes: Mapping[str, Sequence[Any]] | None = None) -> Path:
        """A Prove spec as a job lays one out, written by the bench (a job writes its own)."""
        self._specs += 1
        folder = self.tmp / f"spec-{self._specs}"
        folder.mkdir()
        (folder / "rollout.py").write_text(
            "from poisson_labs.harness import build_rollout\n\n"
            f"rollout = build_rollout({str(setup or self.setup)!r}, repo={str(code or self.folder)!r})\n", encoding="utf-8")
        more = "".join(f'\n[axes.{k}]\ntype = "categorical"\nvalues = {json.dumps(list(v))}\n' for k, v in (axes or {}).items())
        (folder / "prove.toml").write_text(
            f'target = "rollout:rollout"\ntarget_id = "{system.SYSTEM_ID}"\nt_unit = "calls"\nreplicates = {replicates}\n\n'
            f'[axes.scenario]\ntype = "categorical"\nvalues = {json.dumps(list(scenarios))}\n{more}\n'
            '[declare]\noutcomes = ["resolved", "wrong_refund", "escalated", "app_error"]\n'
            'failures = ["wrong_refund", "escalated", "app_error"]\nsuccesses = ["resolved"]\n\n'
            '[capture]\ninstrument = ["openai"]\ncontent = true\nmax_observation_bytes = "none"\n' + extra, encoding="utf-8")
        return folder / "prove.toml"

    def child_env(self, session: Any, **more: str) -> dict[str, str]:
        env = self.environ()
        env.update({k: str(v) for k, v in dict(session.environ).items()})
        found = str(Path(lab().__file__).resolve().parents[1])
        env.update({"PYTHONPATH": os.pathsep.join([str(SITE), found]), "POISSON_STANDIN_HOME": str(self.standin),
                    "POISSON_PROVE_STORE": str(self.store), "F11_SEEN": str(self.seen_file), **more})
        return env

    def sweep(self, session: Any, scenarios: Sequence[str] = ("order-status",), *, replicates: int = 1, pair_with: str | None = None,
              name: str = "run", spec: Path | None = None, env: Mapping[str, str] | None = None, cwd: Path | None = None,
              timeout: float = 120.0, **spec_options: Any) -> Ran:
        spec = spec or self.spec(scenarios, replicates, **spec_options)
        argv = [sys.executable, str(PROVE), "sweep", str(spec), "--json", "--yes", "--name", name, "--store", str(self.store),
                "--replicates", str(replicates)]
        if pair_with:
            argv += ["--pair-with", pair_with]
        before = set(self._runs())
        self.seen_file.write_text("", encoding="utf-8")
        out = subprocess.run(argv, cwd=str(cwd or self.folder), env={**self.child_env(session), **(env or {})},
                             capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        made = sorted(set(self._runs()) - before)
        run_id = made[0] if made else None
        rows = self.rows(run_id) if run_id else []
        seen = [json.loads(line) for line in self.seen_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        return Ran(out.returncode, out.stderr, out.stdout, run_id, rows, seen)

    def start(self, session: Any, scenarios: Sequence[str], *, replicates: int = 1, name: str = "run", **spec_options: Any) -> subprocess.Popen:
        """The same sweep, left running, for a test that stops it."""
        spec = self.spec(scenarios, replicates, **spec_options)
        argv = [sys.executable, str(PROVE), "sweep", str(spec), "--json", "--yes", "--name", name, "--store", str(self.store),
                "--replicates", str(replicates)]
        return subprocess.Popen(argv, cwd=str(self.folder), env=self.child_env(session), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)

    def _runs(self) -> list[str]:
        return sorted(p.name for p in self.store.iterdir() if (p / "manifest.json").is_file()) if self.store.is_dir() else []

    def rows(self, run_id: str) -> list[dict]:
        file = self.store / run_id / "rows.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]

    def manifest(self, run_id: str) -> dict:
        return json.loads((self.store / run_id / "manifest.json").read_text(encoding="utf-8"))

    def how(self, **how: Any) -> None:
        """Script the stand-in Prove (see its docstring)."""
        (self.standin / "f11.json").write_text(json.dumps(how), encoding="utf-8")

    # ---- everything this bench's lab side wrote, as bytes, for a marker hunt
    def kept(self) -> dict[str, bytes]:
        out: dict[str, bytes] = {}
        for root in (self.home, self.store):
            for p in sorted(root.rglob("*")) if root.is_dir() else []:
                if p.is_file():
                    out[str(p.relative_to(self.tmp))] = fmt.tape_bytes(p) if p.name.endswith(".jsonl.gz") else p.read_bytes()
        return out

    def shut(self) -> None:
        for session in reversed(self._sessions):
            with contextlib.suppress(Exception):
                session.close()
        self._sessions.clear()
        self.provider.close()
        self.tools.close()


# ---------------------------------------------------------------- the wire, spoken by hand

@dataclass
class Said:
    status: int
    content_type: str | None
    body: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.body)


class Wire:
    """One process's side of the gateway's wire, spoken by the test itself: the open and the
    close, model calls in a namespace, tool calls. `proc` is this process's token (16 hex)."""

    def __init__(self, session: Any, proc: str | None = None):
        self.base = str(dict(session.environ)[fmt.GATEWAY_VAR]).rstrip("/")
        self.proc = proc or os.urandom(8).hex()

    def send(self, method: str, path: str, body: bytes | None = None, headers: Mapping[str, str] | None = None) -> Said:
        import http.client
        from urllib.parse import urlsplit

        parts = urlsplit(self.base)
        conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=30)
        try:
            conn.request(method, parts.path.rstrip("/") + f"/p/{self.proc}/" + path.lstrip("/"), body=body,
                         headers={"Content-Type": "application/json", **(headers or {})} if body is not None else dict(headers or {}))
            answer = conn.getresponse()
            return Said(answer.status, answer.getheader("Content-Type"), answer.read())
        finally:
            conn.close()

    def open(self, scenario: str = "order-status", seed: int = 7, config_hash: str | None = None, app: str = system.NAME,
             call_cap: int | None = None) -> Said:
        ch = config_hash or config_hash_of({"scenario": scenario})
        doc = {"app": app, "config_hash": ch, "seed": seed, "scenario": scenario, "call_cap": call_cap}
        return self.send("POST", "episode/open", json.dumps(doc).encode())

    def close(self) -> Said:
        return self.send("POST", "episode/close", b"{}")

    def chat(self, ns: str, text: str, model: str = system.MODEL, headers: Mapping[str, str] | None = None, **more: Any) -> Said:
        body = {"model": model, "messages": [{"role": "user", "content": text}], **more}
        return self.send("POST", f"{ns}/v1/chat/completions", json.dumps(body).encode(),
                         {"Authorization": f"Bearer {fmt.PLACEHOLDER}", **(headers or {})})

    def messages(self, ns: str, text: str, model: str = system.CUSTOMER_MODEL_ANTHROPIC, **more: Any) -> Said:
        body = {"model": model, "max_tokens": 64, "messages": [{"role": "user", "content": text}], **more}
        return self.send("POST", f"{ns}/v1/messages", json.dumps(body).encode(),
                         {"x-api-key": fmt.PLACEHOLDER, "anthropic-version": "2023-06-01"})

    def tool(self, name: str, method: str, path: str, body: bytes | None = None, headers: Mapping[str, str] | None = None) -> Said:
        return self.send(method, f"tool/{name}/{path.lstrip('/')}", body, headers)


def config_hash_of(cfg: Mapping[str, Any]) -> str:
    """Prove's hash of a cell, as the stand-in `poisson_prove.store.config_hash` gives it."""
    import hashlib
    text = json.dumps(dict(cfg), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def head_commit(folder: Path) -> str:
    return system.git(folder, "rev-parse", "HEAD")


def stop(process: subprocess.Popen) -> tuple[int, str, str]:
    """Interrupt a child this test started, by its own id, as Ctrl-C would."""
    process.send_signal(signal.SIGINT)
    try:
        out, err = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        out, err = process.communicate()
    return process.returncode, out, err


def spans(row: Mapping[str, Any]) -> list[dict]:
    return list(((row.get("meta") or {}).get("trace") or {}).get("spans") or [])


def money_sum(values: Sequence[Any]) -> Decimal:
    return sum((Decimal(str(v)) for v in values), Decimal(0))


def in_thread(fn: Any) -> threading.Thread:
    thread = threading.Thread(target=fn, daemon=True)
    thread.start()
    return thread


def until(what: Any, seconds: float = 30.0, every: float = 0.05) -> None:
    import time
    deadline = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < deadline, f"waited {seconds} seconds for nothing"
        time.sleep(every)


CUSTOMER_PROMPT = "You are playing a customer"


def by_role(bench: Any) -> tuple[list[Any], list[Any]]:
    """The provider's requests: the agent's, and the simulated customer's own."""
    agent, customer = [], []
    for got in bench.provider.got:
        doc = got.json
        prompt = doc.get("system") or doc["messages"][0]["content"]
        (customer if str(prompt).startswith(CUSTOMER_PROMPT) else agent).append(got)
    return agent, customer
