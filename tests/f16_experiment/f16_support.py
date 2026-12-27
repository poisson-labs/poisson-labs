"""What the experiment test modules share.

- **The server's lane** (`ExLab`): the server's own tests' lab (`tests/f0_server/f0_support.py`:
  the contract fixture, loaded and served through the server's loader), with the stand-in
  Prove (the action loop's one, `tests/action_loop/prove_cli.py`, with this folder's fixture
  `f16_prove.py`)
  in the place of the server's, and a `git` that writes down each command
  before real git runs it.
- **The MCP server's and the chat's lanes** (`ExBackend`, `mcp_calls`, `chat`): the contract
  tests' own fake backend with an experiment's plan, list and record laid over it, found by a
  client through a home folder's `service.address` and `service.token`, as the local server is.

Nothing here imports `poisson_labs` at import time. It shares no code with any build.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent
for _p in (str(HERE), str(TESTS / "f0_server"), str(TESTS / "f4_chat")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import f0_support  # noqa: E402
import lab_hosts  # noqa: E402 - beside the loader (tests/contract), on the path once f0_support is
import f16_documents as documents  # noqa: E402
import f16_text as text  # noqa: E402
from f0_support import Lab, loads_exact, moved, q, same_document, shared_support, stamp, value_of, wait  # noqa: E402,F401
from poisson_contract_tests.fake import FakeBackend, Seen  # noqa: E402
from poisson_contract_tests.wire import Api, Reply, strings, walk  # noqa: E402,F401

#: The action loop's one stand-in Prove, and this folder's fixture for it.
PROVE = HERE.parent / "action_loop" / "prove_cli.py"
PROVE_FIXTURE = HERE / "f16_prove.py"
MODEL_ARM = {"kind": "model", "model": "gpt-4.1-mini"}
SCENARIOS = ["refund-simple", "refund-partial"]
#: The number the power gate's refusal names, where a test makes it refuse. It is one no id, time
#: or count of these tests holds, so that it can be looked for in a plan.
NEEDED = 7919


def body(**over: Any) -> dict[str, Any]:
    """O20's body for an experiment: the working tree against a model, to see ten points."""
    made: dict[str, Any] = {"kind": "experiment", "arms": {"b": dict(MODEL_ARM)}, "max_mde": "0.10",
                            "scenarios": list(SCENARIOS), "cap_usd": "2.50"}
    made.update(over)
    return {k: v for k, v in made.items() if v is not ...}


def scenarios_in(argv: Sequence[str], known: Sequence[str]) -> set[str]:
    """The scenario ids a Prove command line names, by the stand-in's own rule (STAND-IN 1): an
    argument of its own, a comma list, a `name=value` pair, or a file the line names."""
    found: set[str] = set()
    for a in argv:
        for part in a.replace("=", ",").split(","):
            if part in known:
                found.add(part)
        for part in a.split("="):
            try:
                file = Path(part)
                if file.is_absolute() and file.is_file():
                    held = file.read_text(encoding="utf-8", errors="replace")
                    found |= {s for s in known if f'"{s}"' in held or f"'{s}'" in held}
            except (OSError, ValueError):
                continue
    return found


def git_verb(argv: Sequence[str]) -> str | None:
    """The subcommand of one git command line: the first word that is not an option of git's own."""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a
    return None


# ---------------------------------------------------------------- the server's lane

class ExLab(Lab):
    """The contract fixture served by the lab's own server, with the stand-in Prove."""

    def __init__(self, tmp: Path, scene: str = "base", **options: Any):
        super().__init__(tmp, scene, **options)
        command = self.tools.bin / "poisson-prove"
        command.write_text(f'#!/bin/sh\nPOISSON_PROVE_FIXTURE="{PROVE_FIXTURE}" exec "{sys.executable}" "{PROVE}" "$@"\n',
                           encoding="utf-8")
        command.chmod(0o755)
        self.real_git = shutil.which("git", path=os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep)
                                                                   if p != str(self.tools.bin)))
        assert self.real_git, "git must be on PATH"
        self.git_log = self.tools.folder / "git.jsonl"
        self.git_log.write_text("", encoding="utf-8")
        shim = self.tools.bin / "git"
        shim.write_text("#!/bin/sh\n"
                        '{ printf "CWD %s\\n" "$PWD"; for a in "$@"; do printf "ARG %s\\n" "$a"; done; printf "END\\n"; } >> '
                        f'"{self.git_log}"\n'
                        f'exec "{self.real_git}" "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
        self.config: dict[str, Any] = {}
        self.prove()
        self.diff()

    # ---- scripting the stand-in

    def prove(self, **config: Any) -> None:
        """What the stand-in Prove does from now on (`f16_prove.py`): `replicates`, `gate`, `each`,
        `dry` (one entry for each side's dry run) and `run` (one entry for each side's run)."""
        self.config.update(config)
        (self.tools.data / "f16.json").write_text(json.dumps(self.config), encoding="utf-8")

    def measured(self) -> None:
        """Put one finished conversation of each scenario on record, on the setup's model and on
        the model of side `b`, in a smoke job of the world's own: a live plan is priced from
        finished conversations, and a world that files no record has none."""
        import measured as measure

        name = f"{self.fx.system}-smoke-1"
        at = self.backend.clock()
        assert measure.file_job(home=self.home, store=self.tools.store, folder=self.folder, install=self.backend.install,
                                system=self.fx.system, name=name, at=at)
        assert measure.lay(home=self.home, store=self.tools.store, folder=self.folder, job=name, at=at, agent_model=MODEL_ARM["model"])
        self.backend.restart()
        self.api = Api(self.backend.address, self.backend.token, f0_support.TEST_INSTALL)

    def replicates(self, n: int) -> None:
        """Make the setup's replicates `n`: in `poisson.toml`, and as Prove plans a sweep that
        names none. A build may hand Prove the setup's number or leave it to Prove's own reading
        of the setup; both then give `n`. The file as changed is the one the registration
        accepted, so a plan made after it is sized."""
        file = self.folder / "poisson.toml"
        held = file.read_text(encoding="utf-8")
        assert "replicates = 3" in held
        file.write_text(held.replace("replicates = 3", f"replicates = {n}"), encoding="utf-8")
        registration = self.folder / ".poisson" / "lab" / "registration.json"
        accepted = json.loads(registration.read_text(encoding="utf-8"))
        accepted["setup_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
        registration.write_text(json.dumps(accepted, indent=2) + "\n", encoding="utf-8")
        lab_hosts.accept(self.home, self.folder)      # where the lab reads acceptance: its home
        self.prove(replicates=n)

    def diff(self, doc: Mapping[str, Any] | None = None, check: Mapping[str, Any] | None = None) -> tuple[bytes, bytes]:
        """What Prove's `diff --json` and `check --json` print from now on, as bytes."""
        one = documents.text_of(doc if doc is not None else documents.diff("worse")).encode("utf-8")
        two = documents.text_of(check if check is not None else documents.check("worse")).encode("utf-8")
        (self.tools.data / "diff_default.json").write_bytes(one)
        (self.tools.data / "check_default.json").write_bytes(two)
        return one, two

    # ---- what the stand-ins saw

    def dry(self) -> list[dict[str, Any]]:
        """Every dry run asked of Prove, in order, each with what it printed."""
        file = self.tools.folder / "f16-dry.jsonl"
        return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.is_file() else []

    def sweeps(self) -> list[list[str]]:
        """Every sweep that was not a dry run: its command line."""
        return [c for c in self.ran("poisson-prove") if "sweep" in c and "--dry-run" not in c]

    def made(self) -> list[dict[str, Any]]:
        """The runs the stand-in made, oldest first: each one's manifest."""
        found = []
        for file in self.tools.store.glob("prove-run-made-*/manifest.json"):
            held = json.loads(file.read_text(encoding="utf-8"))
            found.append({"run_id": held["run_id"], "run_name": held["run_name"], **held["f16"]})
        return sorted(found, key=lambda m: m["began_ns"])

    def git_ran(self) -> list[dict[str, Any]]:
        """Every git command run through `PATH` since the lab was made: its words and its folder."""
        out: list[dict[str, Any]] = []
        one: dict[str, Any] | None = None
        for line in self.git_log.read_text(encoding="utf-8").splitlines():
            if line.startswith("CWD "):
                one = {"cwd": line[4:], "argv": []}
            elif line.startswith("ARG ") and one is not None:
                one["argv"].append(line[4:])
            elif line == "END" and one is not None:
                out.append(one)
                one = None
        return out

    def stored_runs(self) -> set[str]:
        """Every name and every id of a run the fixture's store held before any test ran one."""
        found: set[str] = set()
        for run in self.fx.runs:
            found |= {run["name"], run["tool_id"]}
        return found

    # ---- the calls

    def make(self, **over: Any) -> Reply:
        """O20 with an experiment's body."""
        return self.api.post(f"/systems/{self.s}/plans", body(**over))

    def plan(self, **over: Any) -> dict[str, Any]:
        return self.make(**over).must_be(201).json

    def plans(self) -> list[str]:
        return f0_support.names_of(self.api, f"/systems/{self.s}/plans")

    def jobs(self) -> list[str]:
        return f0_support.names_of(self.api, "/jobs")

    def run(self, seconds: float = 90.0, **over: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        """Plan an experiment, start it as a person does, and wait for its job to end."""
        made = self.plan(**over)
        assert made["ready"] is True, made.get("not_ready")
        job = shared_support.start(self.api, made["name"]).must_be(202).json
        return made, wait(self.api, job["name"], seconds=seconds)

    def experiments(self) -> Reply:
        return self.api.get(f"/systems/{self.s}/experiments")

    def experiment(self, name: str) -> Reply:
        return self.api.get(f"/experiments/{q(name)}")

    # ---- git, for the ref arm

    def git(self, *args: str) -> str:
        done = subprocess.run([str(self.real_git), "-c", "user.name=F16", "-c", "user.email=f16@example.invalid",
                               "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", *args],
                              cwd=str(self.folder), capture_output=True, text=True,
                              env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
                                   "GIT_OPTIONAL_LOCKS": "0"})
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def checkout(self) -> dict[str, str]:
        """Make the system's folder a git checkout with two commits: the agent's file as it was
        (`old`, also the branch `release`), and as it is now (`new`, `main`). Then one more edit
        left uncommitted, so the working tree is a third thing."""
        target = self.folder / "agent" / "app.py"
        original = target.read_bytes()
        self.git("init", "-q")
        target.write_bytes(original + b"\n# F16: the old code\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "old")
        old = self.git("rev-parse", "HEAD")
        self.git("branch", "release")
        target.write_bytes(original + b"\n# F16: the new code\n")
        self.git("commit", "-q", "-am", "new")
        new = self.git("rev-parse", "HEAD")
        target.write_bytes(original + b"\n# F16: the working tree\n")
        import hashlib

        return {"old": old, "new": new, "old_sha256": hashlib.sha256(original + b"\n# F16: the old code\n").hexdigest(),
                "tree_sha256": hashlib.sha256(original + b"\n# F16: the working tree\n").hexdigest()}


def reaching(lab: ExLab, reached: Sequence[str], not_known: Sequence[str] = ()) -> list[dict[str, Any]]:
    """Make the change library answer a `node` ask with exactly these scenarios as reached, these
    as not known, and every other scenario as not seen: the walk's own word, whatever the map's
    edges say. A scenario not seen has 32 runs, from 2026-11-04 to 2026-11-13; one reached has 50,
    from before those days to after them. Returns the list each ask is added to."""
    import poisson_graph.downstream as dwn1
    from change_library import Answer

    library = lab.backend.library
    case = next(c for c in library.manifest["upstream"]["cases"] if c["case"] == "node")
    envelope = json.loads((library.fixture / case["envelope"]).read_text(encoding="utf-8"))
    rows, held = [], []
    for name in lab.fx.scenarios:
        hit = name in reached
        if name in not_known:
            rows.append({"scenario": name, "outcome": "unknown", "reason": "no_runs", "runs": None, "reaching": None, "last_at": None,
                         "stale": False, "per_change": []})
            continue
        runs, since, last = (50, "2026-11-02T08:00:00Z", "2026-11-19T08:11:00Z") if hit else (32, "2026-11-04T08:00:00Z", "2026-11-13T08:11:00Z")
        rows.append({"scenario": name, "outcome": "reached" if hit else "not_seen", "reason": None, "runs": runs,
                     "reaching": runs if hit else 0, "last_at": last, "stale": False, "per_change": []})
        held.append({"scenario": name, "runs": runs, "since": since, "last_at": last, "reaches": [{"nodes": [], "runs": runs}]})
    envelope["walk"]["scenarios"], envelope["map"]["scenarios"] = rows, sorted(held, key=lambda row: row["scenario"])
    up = library.manifest["upstream"]
    asked: list[dict[str, Any]] = []
    before = dwn1.downstream

    def downstream(**call: Any) -> Any:
        if isinstance(call.get("ask"), dwn1.AskNode):
            asked.append({"name": call["ask"].name})
            library._record(call)
            return Answer(json.dumps(envelope), (library.fixture / up["map"]).read_text(encoding="utf-8"),
                          json.loads((library.fixture / up["declared"]).read_text(encoding="utf-8")))
        return before(**call)

    dwn1.downstream = downstream
    lab.backend._undo.append(lambda: setattr(dwn1, "downstream", before))
    return asked


def pair_with(argv: Sequence[str]) -> list[str]:
    return value_of(list(argv), "--pair-with")


def numbers_outside(record: Mapping[str, Any], skip: Sequence[str] = ("prove",)) -> list[tuple[tuple, Any]]:
    """Every JSON number in a record, with its path, outside the keys named."""
    return [(path, v) for path, v in walk({k: v for k, v in record.items() if k not in skip})
            if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)]


# ---------------------------------------------------------------- a backend for the clients' lanes

class ExBackend(FakeBackend):
    """The contract tests' fake backend, answering an experiment's calls as the server does: O20
    with `kind: "experiment"`, O22 for that plan, O49 and O50. It checks nothing and runs
    nothing. Every request is in `requests`, those of O49 and O50 with `call` `None`."""

    def __init__(self, fx: Any, *, plan: Mapping[str, Any] | None = None, records: Sequence[Mapping[str, Any]] = ()):
        super().__init__(fx)
        self.plan_given = plan
        self.records = list(records)
        self.made: dict[str, dict[str, Any]] = {}

    def home(self, folder: Path) -> Path:
        """A lab's home folder that names this backend as the local server."""
        folder.mkdir(parents=True, exist_ok=True)
        folder.chmod(0o700)
        (folder / "service.address").write_text(self.address + "\n", encoding="utf-8")
        token = folder / "service.token"
        token.write_text(self.token + "\n", encoding="utf-8")
        token.chmod(0o600)
        (folder / "install").write_text(self.fx.install + "\n", encoding="utf-8")
        return folder

    def _planned(self, sent: Mapping[str, Any], client: str) -> dict[str, Any]:
        n = 4 + len(self.made)
        arms = sent.get("arms") or {}
        made = documents.plain(self.plan_given) if self.plan_given is not None else documents.plain(documents.plan(
            a=arms.get("a"), b=arms.get("b") or documents.arm("model", "gpt-4.1-mini"), question=sent.get("question"),
            max_mde=sent.get("max_mde"), from_node=sent.get("from_node"), system=self.fx.system, n=n, made_by=client,
            scenarios=tuple(sent.get("scenarios") or documents.SCENARIOS), cap=sent.get("cap_usd") or "2.50",
            ready=True, not_ready=None))
        made["approve_with"]["url"] = f"http://{self.host}/{self.fx.system}/runs/{made['name']}"
        self.made[made["name"]] = made
        return made

    def _handle(self, method: str, target: str, headers: dict, raw: bytes) -> tuple[int, str, bytes, dict]:
        parts = urllib.parse.urlsplit(target)
        path = parts.path.removeprefix("/api/v1")
        low = {k.lower(): v for k, v in headers.items()}
        answer: Any = None
        status = 200
        listing = re.fullmatch(r"/systems/([^/]+)/experiments", path)
        one = re.fullmatch(r"/experiments/([^/]+)", path)
        plans = re.fullmatch(r"/systems/([^/]+)/plans", path)
        plan = re.fullmatch(r"/plans/([^/]+)", path)
        start = re.fullmatch(r"/plans/([^/]+)/start", path)
        sent = None
        if raw:
            try:
                sent = json.loads(raw)
            except ValueError:
                sent = None
        if method == "GET" and listing:
            newest = sorted(self.records, key=lambda r: r["created_at"], reverse=True)[:10]
            answer = {"schema": "poisson.api.list/1", "tenant": "local", "kind": "experiment",
                      "items": [{k: v for k, v in r.items() if k not in ("prove", "tested", "runs", "ran")} for r in newest],
                      "limit": 50, "next_cursor": None, "more_on_cloud": None}
        elif method == "GET" and one:
            name = urllib.parse.unquote(one.group(1))
            answer = next((r for r in self.records if name in (r["name"], r["id"])), None)
            if answer is None:
                status, answer = 404, {"schema": "poisson.api.error/1", "error": "not_found", "reason": None,
                                       "sentence": "No record of that name or id.", "next": None}
        elif method == "POST" and plans and isinstance(sent, dict) and sent.get("kind") == "experiment" \
                and sent.get("max_mde") is None and self.plan_given is None:
            # A request with no size of change is refused, and no plan is made.
            status, answer = 400, {"schema": "poisson.api.error/1", "error": "bad_request", "reason": "missing_field",
                                   "sentence": text.NO_MAX_MDE, "next": None}
        elif method == "POST" and plans and isinstance(sent, dict) and sent.get("kind") == "experiment":
            status, answer = 201, self._planned(sent, low.get("x-poisson-client", ""))
        elif method == "GET" and plan and urllib.parse.unquote(plan.group(1)) in self.made:
            answer = self.made[urllib.parse.unquote(plan.group(1))]
        elif method == "POST" and start and low.get("x-poisson-client") == "mcp":
            status, answer = 403, {"schema": "poisson.api.error/1", "error": "not_allowed", "reason": None,
                                   "sentence": "This client cannot start a plan.", "next": None}
        if answer is None:
            return super()._handle(method, target, headers, raw)
        seen = Seen(method, path, dict(urllib.parse.parse_qsl(parts.query)), low, raw, None, status)
        self.requests.append(seen)
        # Written with each of Prove's numbers as Prove wrote it (`f16_documents.Raw`).
        return status, "application/json", documents.dump(answer).encode("utf-8"), {}

    def asked(self, method: str | None = None, *, but: Sequence[str] = ("/health", "/contract")) -> list[tuple[str, str]]:
        """Each request received, as its method and path, without the two calls every client may
        make of a server it has just found (O1 and O2)."""
        return [(s.method, s.path) for s in self.requests if s.path not in but and (method is None or s.method == method)]

    def plans_sent(self) -> list[Seen]:
        return [s for s in self.requests if s.method == "POST" and re.fullmatch(r"/systems/[^/]+/plans", s.path)]


# ---------------------------------------------------------------- the MCP server, as a coding agent starts it

def lab_path() -> str:
    """Where this Python finds the lab's package, so a child process finds the same one."""
    import poisson_labs

    return str(Path(poisson_labs.__file__).resolve().parents[1])


def mcp_calls(tmp: Path, backend: ExBackend, *calls: tuple[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Start `poisson mcp` over stdio in a folder holding a setup file, with `backend` as the
    local server, and call each tool in turn. Each result is `{text, structured, is_error}`, or
    `{raised}` when the call itself could not be made; `tools` holds each tool listed, by name,
    with its description and its input schema."""
    import anyio
    from mcp import Client, StdioServerParameters

    project = tmp / "project"
    project.mkdir(parents=True, exist_ok=True)
    (project / "poisson.toml").write_text(f'[system]\nname = "{backend.fx.system}"\nid = "{backend.fx.system}"\n', encoding="utf-8")
    home = backend.home(tmp / "lab-home")
    user = tmp / "user-home"
    user.mkdir(exist_ok=True)
    env = {"HOME": str(user), "PATH": os.environ.get("PATH", ""), "POISSON_LAB_HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": os.pathsep.join([lab_path(), *[p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]])}
    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(project)],
                                   env=env, cwd=str(project))

    async def session() -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        async with Client(server, read_timeout_seconds=60) as client:
            listed = await client.list_tools()
            names = {tool.name: {"description": tool.description or "",
                                 "input_schema": getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}}
                     for tool in getattr(listed, "tools", listed)}
            for name, given in calls:
                try:
                    result = await client.call_tool(name, dict(given))
                except Exception as error:  # noqa: BLE001 - a tool that is not there is a result too
                    out.append({"raised": f"{type(error).__name__}: {error}", "tools": names})
                    continue
                texts = [block.text for block in result.content if block.type == "text"]
                out.append({"text": texts[0] if texts else "", "structured": result.structured_content,
                            "is_error": bool(result.is_error), "tools": names})
        return out

    return anyio.run(session)


# ---------------------------------------------------------------- the chat, in script mode

def chat(box: Any, backend: ExBackend, *lines: str, route: Sequence[Mapping[str, Any]] | None = None) -> Any:
    """Run the chat in script mode in the chat tests' own box (`tests/f4_chat/f4_support.py`),
    with `backend` as the local server, the lab's real words layer, and the chat tests' stand-in
    for the model (`route` scripts what ROUTE answers; with none there is no model)."""
    home = backend.home(box.root / "lab-home")
    box.setup(f'[system]\nname = "{backend.fx.system}"\nid = "{backend.fx.system}"\n')
    if route is None:
        box.no_model()
    else:
        box.model(route=list(route))
    return box.script(*lines, "/exit", env={"F4_WORDS": None, "POISSON_LAB_HOME": str(home)})


def shown(ran: Any) -> list[str]:
    """What the chat printed, a line each, with runs of spaces single and the ends trimmed."""
    return [re.sub(r"\s+", " ", line).strip() for line in ran.out.splitlines()]
