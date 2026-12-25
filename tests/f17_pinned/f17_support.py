"""What F17's test modules share.

- **A bench** (`Bench`): a developer's folder with the stand-in system in it, the stand-in hosts,
  a recording made straight through the stand-in gateway, and a pin's folder written by the
  tests' own hand. `check` runs on it in a child process started in that folder, as a
  developer's own test run would. No server is involved.
- **A world** (`World`): the contract fixture, loaded and served in the test's own process by the
  server's own loader (`tests/contract/local_server.py`, as it stands), with F17's stand-ins for
  Prove, Trace and Break, the stand-in hosts, and the recorder and replayer behind their seams.
  The developer's folder is the fixture's repo, a real git checkout, with the stand-in system
  committed (the code before) and a change to it in the working tree.
- The lab's clients as child processes (the MCP server, the chat, the front door), behind a tap.

It shares no code with any build, and nothing here imports `poisson_labs` at import time.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONTRACT = REPO / "tests" / "contract"
STANDINS = HERE / "standins"
#: The action loop's one stand-in Prove, and F17's fixture for it.
SHARED_PROVE = HERE.parent / "action_loop" / "prove_cli.py"
PROVE_FIXTURE = HERE / "f17_prove.py"
SITE = STANDINS / "site"
for _p in (str(CONTRACT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import local_server  # noqa: E402
from poisson_contract_tests import fixture as fixture_module  # noqa: E402
from poisson_contract_tests.fixture import Fixture  # noqa: E402
from poisson_contract_tests.plugin import TEST_INSTALL  # noqa: E402
from poisson_contract_tests.wire import ID, RECORD_KEYS, Api, Reply, loads_exact, q, same_document  # noqa: E402,F401

import f17_documents as docs  # noqa: E402
import f17_gateway as gw  # noqa: E402
import f17_seams  # noqa: E402
import f17_text as text  # noqa: E402
from f17_tap import Tap  # noqa: E402

TERMINAL = ("done", "stopped", "failed")
SYSTEM = "cs-agents"
BASELINE = "cs-agents-base-1"
#: The comparison whose arm run holds the conversation most tests pin, and that run.
SELECTING = "cs-agents-compare-8"
SELECTING_RUN = "cs-agents-arm-8"
SELECTING_PROVE_RUN = "prove-run-arm-8"
SCENARIOS = ("refund-simple", "refund-partial", "order-status", "address-change", "sc-slow", "sc-flaky", "sc-flaky-2",
             "sc-costly")
RESOLVED = "resolved"
#: The scenario and seed of the conversation most tests pin: in the selecting run it ended `escalated`.
SCENARIO, SEED = "refund-simple", 101
TARGET = {"module": "agent.sim", "function": "converse"}
#: A pin's `target`: the setup's `[entry] target`, here the contract fixture's, which is no module
#: of the stand-in system's. `check` never imports it.
ENTRY_TARGET = {"module": "agent.app", "function": "answer"}

#: The git commands the lab may run in the developer's folder, by their first word.
GIT_ALLOWED = ("archive", "rev-parse", "diff", "status", "log", "ls-files", "ls-tree", "cat-file")

#: Markers planted where a recording must never keep them.
HEADER_MARKER = "PLANTED-HEADER-MARKER-51c7"
QUERY_MARKER = "PLANTED-QUERY-CREDENTIAL-88d1"

#: F11's published wire: the `[[hosts]]` rows a World's setup gives F11's gateway, each at a
#: stand-in host on the loopback address, and the key variables those rows name. The tool
#: server's credential goes in its query, so the value the gateway adds there is the planted
#: query credential.
TOOL_ROW = "cs-tools"
CUSTOMER_KEY_VARIABLE, CUSTOMER_KEY = "CS_AGENTS_CUSTOMER_KEY", "PLANTED-CUSTOMER-KEY-3e0a"
TOOLS_KEY_VARIABLE = "CS_TOOLS_KEY"
WIRE_NOT_BUILT = ("F11's recorder is not at `poisson_labs.server.engines.recorder`: this test holds F11's published "
                  "wire and seam, and is red until F11 is built")


def wire_setup(text_: str, hosts: gw.Hosts) -> str:
    """The setup file's `[[hosts]]` rows at the stand-in hosts, for F11's gateway: the client's
    provider's row (`openai`, the system's model and a judge's), the customer's (`anthropic`), and
    the tool server's (`cs-tools`). Put after the existing row, before `[outcomes]`, so a test's
    own change at the file's end stays at its end.
    2026-12-10: it no longer adds `[conversation] simuser_model`. The fixture's entry is a call
    entry, and only a conversation entry has that table: the harness refuses the file with it."""
    out = text_.replace('url = "https://api.openai.com/v1"', f'url = "{hosts.agent.address}/v1"')
    more = (f'\n[[hosts]]\nname = "anthropic"\nurl = "{hosts.user.address}"\nlocation = "header"\nfield = "x-api-key"\n'
            f'format = "{{key}}"\nenv = "{CUSTOMER_KEY_VARIABLE}"\n'
            f'\n[[hosts]]\nname = "{TOOL_ROW}"\nurl = "{hosts.tool.address}"\nlocation = "query"\nfield = "api_key"\n'
            f'format = "{{key}}"\nenv = "{TOOLS_KEY_VARIABLE}"\n\n')
    assert "\n[outcomes]" in out, "the fixture's setup file has no [outcomes] table to put the rows before"
    return out.replace("\n[outcomes]", more + "[outcomes]", 1)


def until(what: Callable[[], Any], seconds: float = 60.0, every: float = 0.05) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        got = what()
        if got:
            return got
        assert time.monotonic() < deadline, f"waited {seconds} seconds for nothing"
        time.sleep(every)


# ---------------------------------------------------------------- the stand-in system

_SIM = '''"""The example system's one conversation, as Prove's harness calls it. Made up.

It reads each client's address from the environment (F11 section 7.4)."""

import json
import os
import re
import socket
import urllib.request

PROMPT = "You are the support agent of a made-up shop. @VERSION@"
HANDLES_TIMEOUT = @HANDLES@
TURNS = @TURNS@
FIRST = @FIRST@
SKIP_LAST = @SKIP_LAST@
FORCE = @FORCE@
STRAY = @STRAY@
JUDGE = @JUDGE@


def _post(variable, path, body, key=False):
    headers = {"Content-Type": "application/json", "X-Shop-Session": "PLANTED-HEADER-MARKER-51c7"}
    if key and os.environ.get("CS_AGENTS_MODEL_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["CS_AGENTS_MODEL_KEY"]
    request = urllib.request.Request(os.environ[variable].rstrip("/") + path, data=json.dumps(body, sort_keys=True).encode(),
                                     method="POST", headers=headers)
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.loads(answer.read())


def lookup_order(order, email=None):
    """A tool, one function, where break.toml's line says it is (`agent.sim:lookup_order`)."""
    return _post("CS_TOOLS_BASE_URL", "/tools/lookup_order?api_key=PLANTED-QUERY-CREDENTIAL-88d1", {"order": order, "email": email})


def check_policy(order):
    """A tool, one function (`agent.sim:check_policy`)."""
    return _post("CS_TOOLS_BASE_URL", "/tools/check_policy?api_key=PLANTED-QUERY-CREDENTIAL-88d1", {"order": order})


def _tool(name, arguments):
    # Looked up at the call, so a tool Break wrapped where it is is the one called.
    try:
        return globals()[name](**arguments)
    except TimeoutError:
        if not HANDLES_TIMEOUT:
            raise
        return {"tool": name, "error": "timeout"}


def _heard(said):
    """The customer's turn: Anthropic's messages shape, ended by exactly [DONE] (F11 section
    14.7), or the stand-in gateway's own {text, done}."""
    if isinstance(said.get("content"), list):
        text = "".join(part.get("text", "") for part in said["content"] if isinstance(part, dict))
        return text, text.strip() == "[DONE]"
    return said.get("text", ""), bool(said.get("done"))


def converse(config, seed=0):
    scenario = config["scenario"]
    if STRAY:
        socket.create_connection(("127.0.0.1", STRAY), timeout=5).close()
    closed = False
    for turn in range(TURNS):
        if turn == 0 and config.get("opening") is not None:
            heard, done = config["opening"], False      # the played customer's first turn (F11 section 14.7)
        else:
            first = dict({"model": "claude-haiku-5-5", "scenario": scenario, "seed": seed, "turn": turn}, **(FIRST if turn == 0 else {}))
            heard, done = _heard(_post("ANTHROPIC_BASE_URL", "/v1/messages", first))
        if done:
            break
        found = re.search(r"[A-Za-z0-9._+-]+@[A-Za-z0-9-]+[.][A-Za-z0-9.-]+", heard)
        results = [_tool("lookup_order", {"order": "A-17", "email": found.group(0) if found else None})]
        if "want a refund" in heard:
            results.append(_tool("check_policy", {"order": "A-17"}))
        if SKIP_LAST and turn == TURNS - 1:
            break
        reply = _post("OPENAI_BASE_URL", "/v1/chat/completions", {"model": "gpt-4.1", "system": PROMPT, "message": heard, "tools": results}, key=True)
        closed = bool(reply.get("closed"))
    if JUDGE:
        # A judge's model, on the published wire's chat completions path.
        closed = bool(_post("CS_JUDGE_BASE_URL", "/v1/chat/" + "completions", {"model": "gpt-4.1-mini", "scenario": scenario}).get("closed"))
    if FORCE:
        return FORCE
    return "resolved" if closed else "escalated"
'''


def sim(version: str = "v2", *, turns: int = 2, first: Mapping[str, Any] | None = None, skip_last: bool = False,
        force: str | None = None, stray: int | None = None, judge: bool = False) -> str:
    """The stand-in system's code. `v1` is the code before the change: its conversations end
    `escalated`, and it does not handle a tool's timeout. `v2` is the change: they resolve.

    turns      how many customer turns it asks for at most
    first      more fields on its first request: a system changed to send a different one
    skip_last  it leaves out its last model call: it ends one exchange early
    force      it ends with this outcome whatever was said
    stray      a port on this machine it opens a connection to, besides its clients'
    judge      a judge decides its outcome
    """
    out = _SIM
    for mark, value in (("@VERSION@", version), ("@HANDLES@", repr(version != "v1")), ("@TURNS@", repr(turns)),
                        ("@FIRST@", repr(dict(first or {}))), ("@SKIP_LAST@", repr(skip_last)), ("@FORCE@", repr(force)),
                        ("@STRAY@", repr(stray)), ("@JUDGE@", repr(judge))):
        out = out.replace(mark, value)
    return out


#: A whole `break.toml` for the stand-in system (Break 0.3.1's reference, "Re-applying a condition
#: around one run": `[tools]` lines class the tools and say where they are; `[target] entry` is
#: never imported).
BREAK_TOML = """version = 1

[target]
kind = "rollout"
entry = "agent.sim:converse"
cases = "cases.jsonl"

[tools]
lookup_order = { class = "read", at = "agent.sim:lookup_order" }
check_policy = { class = "read", at = "agent.sim:check_policy" }

[vary]
tools = ["error", "timeout"]
inputs = []
max_call = 1
"""


def write_break(folder: Path, text_: str = BREAK_TOML) -> Path:
    """The folder's whole `break.toml`."""
    (folder / "break.toml").write_text(text_, encoding="utf-8")
    return folder / "break.toml"


def write_sim(folder: Path, code: str) -> None:
    (folder / "agent").mkdir(parents=True, exist_ok=True)
    init = folder / "agent" / "__init__.py"
    if not init.exists():
        init.write_text("", encoding="utf-8")
    (folder / "agent" / "sim.py").write_text(code, encoding="utf-8")


def lab_path() -> str:
    """The folder this process found `poisson_labs` in, for a child's import path."""
    import importlib

    return str(Path(importlib.import_module("poisson_labs").__file__).resolve().parents[1])


def clean_env(extra: Mapping[str, str | None] | None = None) -> dict[str, str]:
    """An environment for a child that runs a developer's code: no key of any kind, the lab where
    this process found it, and F17's stand-ins behind `check`'s seams."""
    env = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET", k) and k not in gw.CLIENTS.values()
           and k != gw.CONTROL}
    path = [str(SITE), lab_path()]
    env.update({"PYTHONPATH": os.pathsep.join(path), "POISSON_F17_SEAMS": str(HERE), "PYTHONDONTWRITEBYTECODE": "1"})
    for k, v in (extra or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return env


def converse_in(folder: Path, scenario: str, seed: int, environ: Mapping[str, str]) -> str | None:
    """Run the stand-in system's conversation once, in a child started in `folder`. Returns its
    outcome, or None when it ended with an error."""
    script = ("import json, sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, '.')\n"
              "try:\n    from agent import sim\n    out = sim.converse({'scenario': sys.argv[1]}, seed=int(sys.argv[2]))\n"
              "except Exception as exc:\n    out = None\n    sys.stderr.write(repr(exc))\n"
              "print(json.dumps(out))\n")
    done = subprocess.run([sys.executable, "-c", script, scenario, str(seed)], cwd=str(folder), env=dict(environ),
                          capture_output=True, text=True, timeout=120)
    return json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else None


def record_direct(hosts: gw.Hosts, folder: Path, tapes: Path, scenario: str, seed: int, *, config_hash: str = "c0ffee0123456789",
                  script: Mapping[str, Any] | None = None, environ: Mapping[str, str] | None = None) -> tuple[Path | None, str | None]:
    """Record one conversation of the code in `folder` straight through the stand-in gateway, by
    the tests' own hand. Returns the tape and the outcome."""
    recorder = gw.Recorder()
    env = {**clean_env(), **hosts.environ(), **dict(environ or {})}
    session = recorder.record(tapes=tapes, scenarios=[scenario], environ=env, script=script)
    recording = recorder.recordings[-1]
    try:
        recording._handle("POST", "/__begin", {}, json.dumps({"config_hash": config_hash, "seed": seed, "scenario": scenario}).encode())
        outcome = converse_in(folder, scenario, seed, {**env, **session.environ})
        if outcome is not None:
            recording._handle("POST", "/__end", {}, json.dumps({"outcome": outcome, "t": 1.0}).encode())
    finally:
        session.close()
    return (recording.written[-1] if recording.written else None), outcome


_ON_WIRE = r'''
import json, sys
sys.dont_write_bytecode = True
args = json.loads(sys.argv[1])
out = None
try:
    from poisson_labs.harness import build_rollout
    rollout = build_rollout(args["setup"], repo=args["folder"])
    run = rollout
    if args.get("fault"):
        from poisson_break.reapply import conditioned
        run = conditioned(rollout, args["fault"], settings=args["folder"] + "/break.toml", hunt=args["hunt"],
                          case=args["scenario"], prepare=rollout.prepare)
    out = run({"scenario": args["scenario"]}, args["seed"]).outcome
except Exception as exc:
    out = None
    sys.stderr.write(repr(exc))
print(json.dumps(out))
'''


def record_on_wire(recorder: Any, folder: Path, tapes: Path, scenario: str, seed: int, *, config_hash: str,
                   environ: Mapping[str, str], script: Mapping[str, Any] | None = None,
                   child: Mapping[str, str] | None = None, fault: str | None = None,
                   hunt: str | None = None) -> tuple[Path | None, str | None]:
    """Record one conversation of the code in `folder` through F11's own recorder, by the tests'
    own hand, as a fix job's side records it: the session's two variables in a child
    started in `folder`, the harness's rollout in it (`f17_rollout.build_rollout`, built from the
    setup `POISSON_LABS_SETUP` names), with `child`'s variables besides. With a `fault`, the
    rollout is called under Break's real `conditioned`, with the folder's `break.toml`, the hunt
    `hunt` and the scenario as the case, as a finding's pin job calls it. Then sealed by the
    tests' own hand, as the laid job's end would seal it: the header's `outcome` and `t` from the
    conversation, and no tape for one that did not end. Returns the tape
    and the outcome."""
    # The recorder holds every session that can spend to a cap, as each job side gives it; one
    # well above what a stand-in conversation costs, so it never stops the recording.
    session = recorder.record(tapes=tapes, scenarios=[scenario], environ=dict(environ), cap_usd="5.00", script=script)
    outcome = None
    try:
        env = {**clean_env(), "POISSON_LABS_SETUP": str(environ["POISSON_LABS_SETUP"]), **dict(child or {}), **dict(session.environ)}
        args = {"setup": str(environ["POISSON_LABS_SETUP"]), "folder": str(folder), "scenario": scenario, "seed": int(seed),
                "fault": fault, "hunt": hunt}
        done = subprocess.run([sys.executable, "-c", _ON_WIRE, json.dumps(args)], cwd=str(folder),
                              env=env, capture_output=True, text=True, timeout=120)
        lines = done.stdout.strip().splitlines()
        outcome = json.loads(lines[-1]) if lines else None
    finally:
        session.close()
    tape = Path(tapes) / f"{config_hash}-{int(seed)}.jsonl.gz"
    if outcome is None or not tape.is_file():
        if tape.is_file():
            tape.unlink()
        return None, outcome
    header, exchanges = gw.read_tape(tape)
    header.update(outcome=outcome, t=1.0)
    tape.write_bytes(gw.encode_tape(header, exchanges))
    return tape, outcome


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def pin_json(name: str, tape: Path, *, scenario: str = SCENARIO, seed: int = SEED, expected: str = RESOLVED,
             config_hash: str = "c0ffee0123456789", before: Mapping[str, Any] | None = None, fault: str | None = None,
             commit: str = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678", **over: Any) -> dict[str, Any]:
    """A `pin.json` of the pin file's keys, written by the tests' own hand."""
    header, exchanges = gw.read_tape(tape)
    doc = {"schema": text.PIN_FILE_SCHEMA, "name": name, "system": SYSTEM, "scenario": scenario, "config_hash": config_hash,
           "config": {"scenario": scenario}, "seed": seed, "replicate_index": 0, "expected_outcome": expected,
           "decided_by": "code", "target": dict(ENTRY_TARGET),
           "recorded": {"commit": {"sha": commit, "dirty": True}, "job": f"{name}-job", "side": "new", "at": "2026-11-16T12:00:00Z"},
           "tape": {"file": tape.name, "sha256": sha256(tape), "bytes": tape.stat().st_size, "exchanges": len(exchanges)},
           "before": None if before is None else dict(before), "before_reason": None if before is not None else "no_recording",
           "fault": fault, "recorder": {"name": gw.NAME, "version": gw.VERSION}, "made_by": "cli", "made_at": "2026-11-16T12:00:00Z"}
    doc.update(over)
    return doc


# ---------------------------------------------------------------- running `check` in a child

_CHECK = r'''
import json, os, sys
from pathlib import Path
out = {"held": None, "pid": os.getpid()}
extra = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
read, opened = [], []
if extra.pop("watch", False):
    class Watching(type(os.environ)):
        def __getitem__(self, key):
            # Only what the lab's own code reads: the standard library reads variables of its own
            # (urllib walks every one for proxies; ssl reads SSLKEYLOGFILE).
            frame = sys._getframe(1)
            while frame is not None and (frame.f_code.co_filename.startswith("<") or os.sep + "os.py" in frame.f_code.co_filename
                                         or "_collections_abc" in frame.f_code.co_filename):
                frame = frame.f_back
            if frame is not None and os.sep + "poisson_labs" + os.sep in frame.f_code.co_filename:
                read.append(str(key))
            return super().__getitem__(key)
    os.environ.__class__ = Watching
    sys.addaudithook(lambda event, args: opened.append(os.fsdecode(args[0])) if event == "open" and isinstance(args[0], (str, bytes)) else None)
try:
    from poisson_labs import pinned
    from poisson_labs.pinned import check
    import inspect
    out["signature"] = [[p.name, p.kind.name, p.default is not inspect.Parameter.empty] for p in inspect.signature(check).parameters.values()]
    out["error_is_assertion"] = issubclass(pinned.PinnedConversationError, AssertionError)
    del read[:], opened[:]
    also = extra.pop("also", [])
    for folder in [sys.argv[1], *also]:
        for _ in range(int(extra.get("times", 1))):
            got = check(Path(folder), **{k: v for k, v in extra.items() if k != "times"})
    out.update(held=True, returned=repr(got))
except BaseException as exc:
    out.update(held=False, type=type(exc).__name__, module=type(exc).__module__, mro=[c.__name__ for c in type(exc).__mro__],
               message=str(exc))
out.update(read=sorted(set(read)), opened=sorted(set(opened)))
sys.stdout.write("\nF17-CHECK " + json.dumps(out) + "\n")
'''


class Checked:
    """What one run of `check` in a child came to."""

    def __init__(self, done: subprocess.CompletedProcess) -> None:
        self.out, self.err, self.code = done.stdout, done.stderr, done.returncode
        lines = [line for line in done.stdout.splitlines() if line.startswith("F17-CHECK ")]
        self.doc: dict[str, Any] = json.loads(lines[-1][len("F17-CHECK "):]) if lines else {"held": None}
        self.held = self.doc.get("held")
        self.message: str = self.doc.get("message", "")
        self.mro: list[str] = self.doc.get("mro", [])

    @property
    def failed(self) -> bool:
        """The test did not hold, as a failure pytest reports: a PinnedConversationError that is
        an AssertionError, and never a skip."""
        return self.held is False and "PinnedConversationError" in self.mro and "AssertionError" in self.mro

    @property
    def skipped(self) -> bool:
        return "Skipped" in self.mro or "SkipTest" in self.mro

    def said(self) -> str:
        return f"held={self.held} {self.doc.get('type')}: {self.message}\n--- stdout\n{self.out}\n--- stderr\n{self.err}"


def run_check(pin_folder: Path, cwd: Path, environ: Mapping[str, str | None] | None = None, *, times: int = 1,
              keywords: Mapping[str, Any] | None = None, log: Path | None = None, watch: bool = False,
              also: Iterable[Path] = ()) -> Checked:
    """`poisson_labs.pinned.check(pin_folder)` in a child Python started in `cwd`, with no key in
    its environment and F17's stand-ins in every process it starts (`f17_seams`); `also`, more
    pins checked after it in the same process."""
    env = clean_env(environ)
    if log is not None:
        env[f17_seams.LOG_VARIABLE] = str(log)
    extra = {"times": times, "watch": watch, "also": [str(p) for p in also], **dict(keywords or {})}
    done = subprocess.run([sys.executable, "-c", _CHECK, str(pin_folder), json.dumps(extra)], cwd=str(cwd), env=env,
                          capture_output=True, text=True, timeout=300)
    return Checked(done)


#: The bench's model key, which F11's gateway adds to the forwarded copy from the `openai` row's
#: `env` (the fixture's setup names `CS_AGENTS_MODEL_KEY`).
BENCH_MODEL_KEY_VARIABLE, BENCH_MODEL_KEY = "CS_AGENTS_MODEL_KEY", "PLANTED-BENCH-MODEL-KEY-5b2f"


def bench_setup(hosts: gw.Hosts) -> str:
    """The bench's setup file, `poisson.toml` in the developer's folder: the contract fixture's
    own, with the `[[hosts]]` rows at the bench's stand-in hosts (`wire_setup`). F11's gateway
    reads the rows when recording, and `check` names this file for the replayer as the setup of
    the folder it runs in."""
    return wire_setup((Path(fixture_module.SOURCE) / "repo" / "poisson.toml").read_text(encoding="utf-8"), hosts)


def standin_config_hash(scenario: str) -> str:
    """The cell's hash as the stand-in Prove gives it, worked out in a child Python under this
    process's environment. The stand-in's loader reads
    `POISSON_STANDIN_HOME` once, when it is first loaded, so loading it in the test process would
    keep the first world's home for every later world and bench."""
    script = ("import sys; sys.path.insert(0, sys.argv[1]); import f17_prove; "
              "print(f17_prove.shared.config_hash(sys.argv[2]))")
    done = subprocess.run([sys.executable, "-c", script, str(HERE), scenario], env=dict(os.environ),
                          capture_output=True, text=True, timeout=60, check=True)
    return done.stdout.strip()


def bench_config_hash(scenario: str) -> str:
    """The cell's hash as `check`'s conversation seam opens the episode by (`f17_seams`): the
    stand-in Prove's own."""
    return standin_config_hash(scenario)


class Bench:
    """A developer's folder with the stand-in system, its setup file, the stand-in hosts, and pins
    made by hand. Every recording is made through F11's own recorder, at
    `poisson_labs.server.engines.recorder`, on F11's published wire; with none built the bench
    fails on WIRE_NOT_BUILT when it first records."""

    def __init__(self, tmp: Path, code: str | None = None) -> None:
        self.tmp = tmp
        self.folder = tmp / "project"
        self.folder.mkdir(parents=True)
        write_sim(self.folder, code if code is not None else sim("v2"))
        self.hosts = gw.Hosts()
        self.setup = self.folder / "poisson.toml"
        self.setup.write_text(bench_setup(self.hosts), encoding="utf-8")
        write_break(self.folder)
        self.n = 0

    def close(self) -> None:
        self.hosts.close()

    def code(self, code: str) -> None:
        """Change the developer's code."""
        write_sim(self.folder, code)

    def recorder(self) -> Any:
        """F11's own recorder, where the build put it."""
        import importlib

        found = getattr(importlib.import_module("poisson_labs.server.engines"), "recorder", None)
        assert found is not None, WIRE_NOT_BUILT
        return found

    def record(self, scenario: str = SCENARIO, seed: int = SEED, *, script: Mapping[str, Any] | None = None,
               environ: Mapping[str, str] | None = None, fault: str | None = None) -> tuple[Path, str]:
        """Record the code as it stands, once, through F11's recorder: the job's environment holds
        the setup and the keys its `[[hosts]]` rows name; `environ` goes to the conversation's
        process; with a `fault`, the conversation runs under Break's `conditioned` (the hunt of
        `docs.finding_toml`)."""
        self.n += 1
        job = {**clean_env(), "POISSON_LABS_SETUP": str(self.setup), BENCH_MODEL_KEY_VARIABLE: BENCH_MODEL_KEY,
               CUSTOMER_KEY_VARIABLE: CUSTOMER_KEY, TOOLS_KEY_VARIABLE: QUERY_MARKER, **self.hosts.environ()}
        tape, outcome = record_on_wire(self.recorder(), self.folder, self.tmp / f"job{self.n}" / "tapes" / "new", scenario, seed,
                                       config_hash=bench_config_hash(scenario), environ=job, script=script, child=environ,
                                       fault=fault, hunt=docs.HUNT if fault else None)
        assert tape is not None and outcome is not None, "the stand-in system's conversation did not end"
        return tape, outcome

    def pin(self, name: str = "cs-agents-pin-1", *, to: str = "tests/poisson", tape: Path | None = None,
            expected: str | None = None, before: Path | None = None, production: Mapping[str, Any] | None = None,
            **over: Any) -> Path:
        """Record the code as it stands and lay a pin of it in the folder, as the copy command
        would have: the pin's files. Returns the pin's own folder."""
        outcome = expected
        if tape is None:
            tape, recorded = self.record(over.get("scenario", SCENARIO), over.get("seed", SEED))
            outcome = expected or recorded
        self.hosts.clear()
        folder = self.folder / to / "pinned" / name
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tape, folder / "conversation.jsonl.gz")
        held = None
        if before is not None:
            shutil.copyfile(before, folder / "before.jsonl.gz")
            held = {"file": "before.jsonl.gz", "sha256": sha256(before), "kind": "tape", "outcome": "escalated",
                    "commit": "0f1e2d3c4b5a69788796a5b4c3d2e1f001234567"}
        if over.get("fault") and before is None and production is None:
            # A pin with a fault keeps its finding's file as its "before": `check` reads the
            # hunt from it.
            (folder / "finding.toml").write_text(docs.finding_toml(condition=over["fault"], case=over.get("scenario", SCENARIO)),
                                                 encoding="utf-8")
            held = {"file": "finding.toml", "sha256": sha256(folder / "finding.toml"), "kind": "finding", "outcome": None,
                    "commit": None}
        if production is not None:
            (folder / "production.json").write_text(json.dumps(production, indent=2) + "\n", encoding="utf-8")
            held = {"file": "production.json", "sha256": sha256(folder / "production.json"), "kind": "production",
                    "outcome": "missed", "commit": None}
        over.setdefault("config_hash", gw.read_tape(folder / "conversation.jsonl.gz")[0]["config_hash"])
        doc = pin_json(name, folder / "conversation.jsonl.gz", expected=outcome or RESOLVED, before=held, **over)
        doc["tape"]["file"] = "conversation.jsonl.gz"
        (folder / "pin.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        function = text.function_name(doc["scenario"], doc["seed"], 1)
        (self.folder / to / f"test_pinned_{function.removeprefix('test_')}.py").write_text(
            text.test_file(name, doc["scenario"], doc["seed"], doc["recorded"]["commit"]["sha"][:7], function), encoding="utf-8")
        return folder

    def check(self, pin: Path, environ: Mapping[str, str | None] | None = None, **kw: Any) -> Checked:
        """`check` on the developer's code as it stands. The person's shell holds the hosts' own
        addresses, so a call that left the replay would reach one and be written down."""
        return run_check(pin, self.folder, {**self.hosts.environ(), **dict(environ or {})}, **kw)


# ---------------------------------------------------------------- git, by the tests' own hand

def git(repo: Path, *args: str, check: bool = True) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_AUTHOR_DATE": "2026-11-14T09:00:00Z", "GIT_COMMITTER_DATE": "2026-11-14T09:00:00Z"}
    done = subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], env=env, capture_output=True, text=True)
    if check and done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo}: {done.stderr.strip()}")
    return done.stdout.strip()


def commit_files(repo: Path, message: str, *files: str) -> str:
    git(repo, "add", "--", *files)
    git(repo, "-c", "user.name=Fixture Author", "-c", "user.email=fixture@example.invalid", "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def snapshot(root: Path, leave_out: Iterable[str] = ()) -> dict[str, tuple[str, int]]:
    """Every file and link under `root`, `.git` included, with the digest of its bytes and its
    mode. `leave_out` holds the paths under `root` whose contents are not held."""
    skip = tuple(leave_out)
    out: dict[str, tuple[str, int]] = {}
    for p in sorted(Path(root).rglob("*")):
        rel = p.relative_to(root).as_posix()
        if any(rel == s or rel.startswith(s + "/") for s in skip):
            continue
        if p.is_symlink():
            out[rel] = ("link:" + os.readlink(p), 0)
        elif p.is_file():
            out[rel] = (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode & 0o777)
        elif p.is_dir():
            out[rel] = ("dir", 0)
    return out


def moved(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def files_under(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file()) if Path(root).is_dir() else []


def all_text(root: Path, leave_out: Iterable[str] = ()) -> str:
    """Every file under `root` as one text, tapes decoded, to look for a marker in. The loader's
    own planted key file is not the lab's and is left out; so is any path holding one of
    `leave_out`."""
    parts = []
    for p in sorted(Path(root).rglob("*")):
        if not p.is_file() or p.name == "planted-key-file" or any(part in p.as_posix() for part in leave_out):
            continue
        if p.name.endswith(".jsonl.gz"):
            try:
                parts.append(gw.tape_text(p))
                continue
            except Exception:  # noqa: BLE001 - not a tape after all
                pass
        parts.append(p.read_bytes().decode("utf-8", "replace"))
    return "\n".join(parts)


def edit_manifest(folder: Path, change: Callable[[dict], Any]) -> None:
    file = folder / "fixture.json"
    m = json.loads(file.read_text(encoding="utf-8"))
    change(m)
    file.write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")


def _accept(folder: Path, setup: Path) -> None:
    """The setup file as changed is the one the fixture's registration accepted: its digest in
    the manifest and in the registration file, as the fixture had it for its own text."""
    digest = sha256(setup)
    edit_manifest(folder, lambda m: m["system"].update(setup_sha256=digest))
    registration = folder / "repo" / ".poisson" / "lab" / "registration.json"
    if registration.is_file():
        held = json.loads(registration.read_text(encoding="utf-8"))
        if "setup_sha256" in held:
            held["setup_sha256"] = digest
            registration.write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")


def edit_rows(folder: Path, run: str, change: Callable[[list[dict]], Any]) -> None:
    file = folder / "capture" / run / "rows.json"
    doc = json.loads(file.read_text(encoding="utf-8"))
    change(doc["rows"])
    file.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- a world

def measured_usd(world: Any, scenario: str) -> Any:
    """The measured price of one conversation of a scenario, worked out here and never by the
    lab's own code: of the finished conversations the world's jobs hold for the scenario, the
    costliest, each call's tokens at the shipped price table's row for its model, per million,
    rounded up to six places. `None` when the world holds no finished conversation of it."""
    import importlib
    from decimal import ROUND_CEILING, Decimal

    rows = {row["model"]: row for row in importlib.import_module("poisson_labs.model").prices()}
    found: list[Any] = []
    for file in sorted((world.home / "jobs").glob("*/conversations.jsonl")):
        for line in file.read_text(encoding="utf-8").splitlines():
            held = json.loads(line) if line.strip() else {}
            if held.get("scenario") != scenario:
                continue
            total = Decimal(0)
            for call in held["calls"]:
                row, usage = rows[call["model"]], call["usage"]
                exact = (Decimal(usage["prompt_tokens"]) * Decimal(str(row["input_usd_per_mtok"]))
                         + Decimal(usage.get("completion_tokens", 0)) * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000)
                total += exact.quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
            found.append(total)
    return max(found) if found else None


def no_conversation_on_record(world: Any) -> None:
    """Take away every finished conversation's line, so no scenario of the world's system is
    measured."""
    for file in (world.home / "jobs").glob("*/conversations.jsonl"):
        file.unlink()


class World:
    """The contract fixture, loaded and served by the server's own loader, with F17's stand-ins.

    The developer's folder (`folder`) is the fixture's repo with one more commit: the stand-in
    system as it was before the change (`v1`). Every run of the fixture ran on that commit
    (`old_commit`), and the selecting run's conversation of `SCENARIO` at `SEED` ended
    `escalated`. The working tree holds the change (`v2`), uncommitted.

    code           the working tree's code, in place of `sim("v2")`; None leaves the tree clean
    before         the committed code, in place of `sim("v1")`
    recorder       "stand-in" (the tests' gateway, where the build's seam holds None), None (no
                   recorder at all), or a `f17_gateway.Recorder` of the test's own
    control        the stand-in Prove's control file: `cost`, `outcome_by`, `sweep_fails`
    trace          the stand-in Trace's control file
    selecting      `{"commit": None}`: the selecting run ran on no commit
    setup          a change to the text of `poisson.toml`, committed with the code before
    mutate         a last change to the built fixture folder before it is loaded
    before_serving a last step with the world loaded and nothing served yet (to lay a job's files)
    environ        more variables for the server's process
    """

    def __init__(self, tmp: Path, *, code: str | None = "v2", before: str | None = None, recorder: Any = "stand-in",
                 control: Mapping[str, Any] | None = None, trace: Mapping[str, Any] | None = None,
                 selecting: Mapping[str, Any] | None = None, setup: Callable[[str], str] | None = None,
                 mutate: Callable[[Path], None] | None = None, before_serving: Callable[["World"], None] | None = None,
                 environ: Mapping[str, str] | None = None, **options: Any):
        tmp.mkdir(parents=True)
        self.tmp = tmp
        built = fixture_module.build("base", tmp / "fixture")
        repo = built / "repo"
        write_sim(repo, before if before is not None else sim("v1"))
        write_break(repo)
        self.hosts = gw.Hosts()
        file = repo / "poisson.toml"
        held = wire_setup(file.read_text(encoding="utf-8"), self.hosts)
        file.write_text(setup(held) if setup else held, encoding="utf-8")
        _accept(built, file)
        self.old_commit = commit_files(repo, "the conversation, as Prove's harness calls it", "agent/sim.py", "poisson.toml",
                                       "break.toml")
        #: The commit a laid fix's old side ran on: not the one its new side's tree stands on.
        self.laid_old_commit = git(repo, "rev-parse", "HEAD~1")
        selecting = dict(selecting or {})

        def commits(m: dict) -> None:
            for run in m["prove"]["runs"]:
                run["commit"] = {"sha": self.old_commit, "branch": "main", "dirty": False}
            m["prove"]["baseline"]["commit"] = {"sha": self.old_commit, "branch": "main", "dirty": False}
            if "commit" in selecting and selecting["commit"] is None:
                next(r for r in m["prove"]["runs"] if r["name"] == SELECTING_RUN)["commit"] = None

        def lay(rows: list[dict]) -> None:
            for row in rows:
                row["outcome"] = "escalated" if (row["scenario"], row["seed"]) == (SCENARIO, SEED) else RESOLVED

        edit_manifest(built, commits)
        edit_rows(built, SELECTING_RUN, lay)
        if mutate:
            mutate(built)
        self.fx = Fixture(built)
        names = self.fx.environ_names
        self.key = self.fx.markers["key"]
        env = {names["alerts"]: "http://127.0.0.1:9/alerts", names["names_key"]: self.fx.markers["names_key"],
               names["key"]: self.key, CUSTOMER_KEY_VARIABLE: CUSTOMER_KEY, TOOLS_KEY_VARIABLE: QUERY_MARKER,
               **self.hosts.environ(), **dict(environ or {})}
        work = tmp / "backend"
        work.mkdir()
        self.backend = local_server.start_backend(self.fx.folder, work, env, serve=False, **options)
        self.root: Path = self.backend.root
        self.home: Path = self.backend.home
        self.folder: Path = self.backend.folder
        self.tools = self.backend.tools
        self.store: Path = self.tools.store
        self.f17: Path = self.tools.data / "f17"
        self.f17.mkdir(parents=True)
        self._lay_commands()
        self.control(**{"cost": {"default": "0.04", "sc-costly": "0.90"}, "outcome_by": "code", **dict(control or {})})
        self.trace(**dict(trace or {}))
        (self.f17 / "sweeps.jsonl").write_text("", encoding="utf-8")
        (self.f17 / "trace.jsonl").write_text("", encoding="utf-8")
        if code is not None:
            write_sim(self.folder, sim(code) if code in ("v1", "v2") else code)
        self.backend._stand_in()
        # The contract's stand-in Prove, loaded in this process for the server, with Prove 0.6.0's
        # names Break's `chosen` and the lab read (`f17_seams.augment`).
        f17_seams.augment(None)
        self.backend._setenv("PYTHONPATH", os.pathsep.join([str(SITE), str(local_server.SITE), lab_path()]))
        self.backend._setenv("POISSON_F17_SEAMS", str(HERE))
        # Whether a child of the lab's writes bytecode beside the developer's code is the lab's to
        # settle, not this process's environment's (PT.29).
        self.backend._setenv("PYTHONDONTWRITEBYTECODE", None)
        self.seams_log = self.tools.folder / "seams.jsonl"
        self.backend._setenv(f17_seams.LOG_VARIABLE, str(self.seams_log))
        self.recorder: Any = None
        self._put_seams(recorder)
        if before_serving:
            before_serving(self)
        self.backend._serve(first=True)
        self.api = Api(self.backend.address, self.backend.token, TEST_INSTALL)
        self.s = q(SYSTEM)
        self._taps: list[Tap] = []

    # ---- laying the stand-ins

    def _lay_commands(self) -> None:
        theirs = {"poisson-prove": local_server.STANDINS / "prove_cli.py", "poisson-trace": local_server.STANDINS / "trace_cli.py"}
        file = self.tools.bin / "poisson-trace"
        lead = f'POISSON_F17_TRACE_STANDIN="{theirs["poisson-trace"]}" POISSON_F17_PROVE_STANDIN="{theirs["poisson-prove"]}" '
        file.write_text(f'#!/bin/sh\n{lead}exec "{sys.executable}" "{STANDINS / "trace_cli.py"}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        # No Break command runs (Break is read through `poisson_break.reapply`). One the lab ran
        # anyway is written down and refused.
        file = self.tools.bin / "poisson-break"
        file.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{STANDINS / "no_break_cli.py"}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        # Prove is the action loop's one stand-in, with F17's fixture.
        file = self.tools.bin / "poisson-prove"
        file.write_text(f'#!/bin/sh\nPOISSON_PROVE_FIXTURE="{PROVE_FIXTURE}" exec "{sys.executable}" "{SHARED_PROVE}" "$@"\n',
                        encoding="utf-8")
        file.chmod(0o755)

    def _put_seams(self, recorder: Any) -> None:
        """The recorder's place among the server's engines, and the seams of `check`, for a build
        that runs `check` in the server's own process. Where the build put something of its own,
        it is left there and used."""
        import importlib

        engines = importlib.import_module(local_server.ENGINES_MODULE)
        old = getattr(engines, "recorder", None)
        self.builds_recorder = old is not None
        #: "f11": a `wire` test, which holds F11's published wire and seam and so takes the
        #: build's recorder and no stand-in; with none built the seam stays empty and the test
        #: fails on WIRE_NOT_BUILT when it first records.
        self.wire = "f11" if recorder == "build" else "stand-in"
        if old is not None and recorder in ("stand-in", "build"):
            self.recorder = gw.Watched(old)
        elif recorder == "build":
            self.recorder = None
        else:
            self.recorder = gw.Recorder() if recorder == "stand-in" else recorder
        engines.recorder = self.recorder
        self.backend._undo.append(lambda: setattr(engines, "recorder", old))
        seams = importlib.import_module(text.SEAMS)
        was = f17_seams.put(seams)
        self.backend._undo.append(lambda: [setattr(seams, name, value) for name, value in was])

    def _wire_environ(self) -> dict[str, str]:
        """The environment a job builds for Prove's child, with the setup named for F11's
        gateway: the server's own, and `POISSON_LABS_SETUP`."""
        return {**self.backend.environment(), "POISSON_LABS_SETUP": str(self.folder / "poisson.toml")}

    def control(self, **changes: Any) -> dict:
        file = self.f17 / "control.json"
        held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        held.update(changes)
        file.write_text(json.dumps(held, indent=2), encoding="utf-8")
        return held

    def trace(self, **changes: Any) -> dict:
        file = self.f17 / "trace.json"
        held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        held.update(changes)
        file.write_text(json.dumps(held, indent=2), encoding="utf-8")
        return held

    def close(self) -> None:
        for tap in self._taps:
            tap.close()
        self.backend.close()
        self.hosts.close()

    # ---- the calls

    def plan(self, pin_of: Mapping[str, Any] | None = None, **body: Any) -> Reply:
        """O20 with `kind: "pin"`. By default the selecting comparison's conversation."""
        sent: dict[str, Any] = {"kind": "pin", "pin_of": dict(pin_of) if pin_of is not None else
                                {"comparison": SELECTING, "scenario": SCENARIO, "seed": SEED}, "cap_usd": "1.00"}
        sent.update(body)
        return self.api.post(f"/systems/{self.s}/plans", {k: v for k, v in sent.items() if v is not None})

    def planned(self, pin_of: Mapping[str, Any] | None = None, **body: Any) -> dict:
        return self.plan(pin_of, **body).must_be(201).json

    def start(self, plan: str, **kw: Any) -> Reply:
        return self.api.post(f"/plans/{q(plan)}/start", {}, **kw)

    def job(self, name: str) -> dict:
        return self.api.get(f"/jobs/{q(name)}").must_be(200).json

    def wait(self, name: str, seconds: float = 90.0) -> dict:
        return until(lambda: (lambda j: j if j["status"] in TERMINAL else None)(self.job(name)), seconds)

    def log(self, job: str) -> list[str]:
        return [item["line"] for item in self.api.items(f"/jobs/{q(job)}/log")]

    def on_wire(self) -> None:
        """A `wire` test records only through F11's own recorder."""
        if self.wire == "f11":
            assert self.builds_recorder, WIRE_NOT_BUILT

    def recorded(self, pin_of: Mapping[str, Any] | None = None, **body: Any) -> tuple[dict, dict]:
        """Plan a pin job, start it as a person's client does, and wait: the plan and the job."""
        self.on_wire()
        plan = self.planned(pin_of, **body)
        assert plan["ready"] is True, f"the pin plan is not ready: {plan['not_ready']}"
        started = self.start(plan["name"]).must_be(202).json
        return plan, self.wait(started["name"])

    def make(self, source: str, **body: Any) -> Reply:
        """O51."""
        return self.api.post(f"/systems/{self.s}/pins", {"from": source, **{k: v for k, v in body.items() if v is not None}})

    def pinned(self, pin_of: Mapping[str, Any] | None = None, **body: Any) -> dict:
        """A pin job run to its end and a pin made from it: the pin's record."""
        plan, job = self.recorded(pin_of)
        assert job["status"] == "done", self.log(job["name"])
        return self.make(job["name"], **body).must_be(201).json

    def pins(self) -> list[dict]:
        return self.api.items(f"/systems/{self.s}/pins")

    def pin(self, name: str) -> Reply:
        return self.api.get(f"/pins/{q(name)}")

    def verify(self, name: str, path: str | None = None, **kw: Any) -> Reply:
        """O54."""
        return self.api.post(f"/pins/{q(name)}/verify", {} if path is None else {"path": path}, **kw)

    def verified(self, name: str, path: str | None = None) -> dict:
        """O54 as a person's client, waited for: the finished job."""
        return self.wait(self.verify(name, path).must_be(202).json["name"])

    def read(self, reader: str, paths: Iterable[Any], flags: Iterable[str] = (), **kw: Any) -> Reply:
        """O55."""
        return self.api.post(f"/systems/{self.s}/production",
                             {"reader": reader, "paths": [str(p) for p in paths], "flags": list(flags)}, **kw)

    def reads(self) -> list[dict]:
        return self.api.items(f"/systems/{self.s}/production")

    def pick(self, read: str, conversation: int, keep: bool | None = None, **kw: Any) -> Reply:
        """O58."""
        body: dict[str, Any] = {"conversation": conversation}
        if keep is not None:
            body["keep_customer_text"] = keep
        return self.api.post(f"/production/{q(read)}/cases", body, **kw)

    # ---- what the stand-ins were asked

    def sweeps(self, dry_run: bool | None = None) -> list[dict]:
        found = [json.loads(line) for line in (self.f17 / "sweeps.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        return [s for s in found if dry_run is None or s["dry_run"] is dry_run]

    def runs_made(self) -> list[dict]:
        """The sweeps that stored a run. A pin job's conversation is a trial, which stores none."""
        return [s for s in self.sweeps(dry_run=False) if not s.get("trial")]

    def trials(self, made: bool | None = None) -> list[dict]:
        """Each one-conversation call, `sweep --try` (Prove 0.6.0's change 1); with `made`, only
        those whose call was made (`ok` or `failed`) or only those refused before it."""
        found = [s for s in self.sweeps(dry_run=False) if s.get("trial")]
        return [s for s in found if made is None or (s["end"] in ("tried", "failed")) is made]

    def calls(self) -> list[dict]:
        """Every sweep that was not a dry run: stored runs and trials. A trial is a call, so
        "nothing ran" holds only with none."""
        return self.sweeps(dry_run=False)

    def trace_calls(self, verb: str | None = None) -> list[dict]:
        found = [json.loads(line) for line in (self.f17 / "trace.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        return [c for c in found if verb is None or c["verb"] == verb]

    def commands(self, tool: str) -> list[dict]:
        return [r for r in self.tools.records() if r["tool"] == tool]

    def checks_run(self) -> list[dict]:
        """Each conversation the stand-in behind `check` ran, in any process, with its folder."""
        if not self.seams_log.is_file():
            return []
        found = [json.loads(line) for line in self.seams_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [c for c in found if c["what"] == "conversation" and not c.get("prove")]

    def rollouts(self) -> list[dict]:
        """Each conversation the stand-in harness rollout ran, in any process: a check's and a
        trial's (`prove` true)."""
        if not self.seams_log.is_file():
            return []
        found = [json.loads(line) for line in self.seams_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [c for c in found if c["what"] in ("rollout", "conversation", "prepare")]

    def lay_hunt(self, runs: Any = None, **finding: Any) -> Path:
        """A hunt's folder where Break writes one, `break-runs/` in the developer's folder
        (`f17_documents.lay_hunt`), its finding's seed in its own store. Returns the finding's file."""
        return docs.lay_hunt(self.folder / "break-runs", **({"runs": runs} if runs is not None else {}), **finding)

    def stored(self, prove_run: str, store: Path | None = None) -> list[dict]:
        return self.backend.reader.Store(store or self.store).read(prove_run, trace="full").to_dict("records")

    # ---- folders

    def job_folder(self, job: str) -> Path:
        return self.home / "jobs" / job

    def pin_folder(self, pin: str) -> Path:
        return self.home / "pins" / pin

    def tapes(self, job: str) -> dict[str, list[Path]]:
        """A job's tapes, by side."""
        out: dict[str, list[Path]] = {}
        root = self.job_folder(job) / "tapes"
        for tape in sorted(root.rglob("*.jsonl.gz")) if root.is_dir() else []:
            out.setdefault(tape.parent.name, []).append(tape)
        return out

    def copy_in(self, record: Mapping[str, Any]) -> subprocess.CompletedProcess:
        """Run the printed copy command in the developer's folder, as a person would."""
        return subprocess.run(record["copy"], shell=True, cwd=str(self.folder), capture_output=True, text=True, timeout=60)  # noqa: S602

    def tap(self, tmp: Path) -> Tap:
        tap = Tap(self.backend.address, self.home, tmp)
        self._taps.append(tap)
        return tap

    # ---- a job's files, laid by the tests' own hand

    def lay_source(self, name: str, conversations: Iterable[Mapping[str, Any]], kind: str = "fix") -> None:
        """A finished job that recorded, as O51 reads one: `job.json`, `tapes/<side>/`,
        `tapes.json`, and its runs in Prove's store. Each conversation is `{scenario, seed, old,
        new}`, the code of each side to record (None: that side has no tape), with `outcome_by`
        and `judge` where a test wants them. Call it before the world is served."""
        at = "2026-11-16T11:00:00Z"
        job = {"schema": "poisson.api.job/1", "id": local_server.made_id("job", self.backend._now, "job/" + name), "name": name,
               "tenant": "local", "install": self.backend.install, "by": {"id": "local", "name": None}, "created_at": at,
               "system": SYSTEM, "kind": kind, "status": "done", "started": None, "started_at": at, "ended_at": at,
               "progress": {"episodes_done": 0, "episodes_total": 0, "spent_usd": None, "cap_usd": "5.00", "failed_not_agent": 0,
                            "eta_s": None},
               "result": None, "stop_reason": None, "queued_behind": None, "where": "this_machine"}
        self.on_wire()
        folder = self.job_folder(name)
        runs, entries = [], []
        hashes = json.loads((self.tools.data / "config_hashes.json").read_text(encoding="utf-8"))
        for side in ("old", "new"):
            run_id = f"prove-run-{name}-{side}"
            rows = []
            for i, conv in enumerate(conversations):
                code = conv.get(side)
                scenario, seed = conv.get("scenario", SCENARIO), conv.get("seed", SEED)
                chash = hashes.get(scenario) or hashlib.sha256(f"scenario={scenario}".encode()).hexdigest()[:16]
                outcome = None
                if code is not None:
                    work = self.tmp / f"laid-{name}-{side}-{i}"
                    write_sim(work, code)
                    if self.wire == "f11":
                        tape, outcome = record_on_wire(self.recorder.inner, work, folder / "tapes" / side, scenario, seed,
                                                       config_hash=chash, environ=self._wire_environ())
                    else:
                        tape, outcome = record_direct(self.hosts, work, folder / "tapes" / side, scenario, seed, config_hash=chash)
                    assert tape is not None, "the laid conversation did not end"
                    entries.append({"side": side, "file": tape.name, "sha256": sha256(tape), "bytes": tape.stat().st_size,
                                    "scenario": scenario, "config_hash": chash, "seed": seed, "run": run_id})
                else:
                    outcome = conv.get(f"{side}_outcome", "escalated" if side == "old" else RESOLVED)
                span = {"span_id": f"s{i}", "parent_id": None, "kind": "agent", "name": "converse", "start_ns": 0, "end_ns": 1,
                        "outcome": outcome, "outcome_by": conv.get("outcome_by", "code")}
                rows.append({"run_id": run_id, "config_hash": chash, "config": {"scenario": scenario}, "seed": seed,
                             "replicate_index": conv.get("replicate_index", 0), "outcome": outcome, "t": 1.0, "horizon": 12.0,
                             "confidence": None, "meta": {"trace": {"schema": "poisson-prove.trace/1", "spans": [span]}},
                             "error": None, "wall_time": 0.01, "backend_meta": {}, "case_id": None})
            (self.store / run_id).mkdir(parents=True, exist_ok=True)
            (self.store / run_id / "manifest.json").write_text(json.dumps({"run_id": run_id, "run_name": f"{name}-{side}",
                                                                           "created_at": at}), encoding="utf-8")
            (self.store / run_id / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            # The old side ran on the commit before the change's; the new side on the working tree.
            sha = self.laid_old_commit if side == "old" else self.old_commit
            runs.append({"name": f"{name}-{side}", "role": side, "prove_run": run_id,
                         "commit": {"sha": sha, "branch": "main", "dirty": side == "new"}})
        self.hosts.clear()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "job.json").write_text(json.dumps({"schema": local_server.JOB_FILE_SCHEMA, "job": job, "plan": None,
                                                     "runs": runs, "comparison": None}, indent=2) + "\n", encoding="utf-8")
        (folder / "log.jsonl").write_text(json.dumps({"n": 1, "at": at, "line": "Laid by a test."}) + "\n", encoding="utf-8")
        (folder / "tapes.json").write_text(json.dumps({"schema": text.TAPES_SCHEMA, "tapes": entries}, indent=2) + "\n",
                                           encoding="utf-8")

    # ---- a git that writes down what it is asked

    def watch_git(self) -> Path:
        log = self.tools.folder / "git.jsonl"
        log.write_text("", encoding="utf-8")
        path = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p != str(self.tools.bin))
        real = subprocess.run(["which", "git"], capture_output=True, text=True, env={**os.environ, "PATH": path}).stdout.strip()
        assert real, "git is not on PATH"
        file = self.tools.bin / "git"
        file.write_text(f'#!/bin/sh\n"{sys.executable}" "{STANDINS / "git_log.py"}" "{log}" "$@"\nexec "{real}" "$@"\n', encoding="utf-8")
        file.chmod(0o755)
        return log

    def git_commands(self, log: Path, inside: Path | None = None) -> list[dict]:
        out = []
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            entry["verb"], entry["where"] = git_verb(entry["argv"], entry["cwd"])
            if inside is None or _within(entry["where"], inside):
                out.append(entry)
        return out


def _within(path: str, folder: Path) -> bool:
    a, b = os.path.realpath(path), os.path.realpath(folder)
    return a == b or a.startswith(b + os.sep)


_GIT_TAKES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--super-prefix", "--config-env")


def git_verb(argv: list[str], cwd: str) -> tuple[str | None, str]:
    where = cwd
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-C" and i + 1 < len(argv):
            where = os.path.join(where, argv[i + 1])
            i += 2
        elif a in _GIT_TAKES and i + 1 < len(argv):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a, where
    return None, where


def value_of(argv: list[str], option: str) -> list[str]:
    """Every value an option was given on one command line, as `--opt value` or `--opt=value`."""
    out = []
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            out.append(argv[i + 1])
        elif a.startswith(option + "="):
            out.append(a.split("=", 1)[1])
    return out


def loopback(host: str) -> bool:
    host = host.strip("[]").lower()
    return host in ("localhost", "::1") or host.startswith("127.")


# ---------------------------------------------------------------- the lab's clients, as child processes

F4 = REPO / "tests" / "f4_chat"


def child_env(world: World, tap: Tap | None = None, extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """What a client of the local server sees: the lab's package where this process found it,
    the stand-in tools, and a lab home whose address is the tap's."""
    env = world.backend.environment()
    env["PYTHONPATH"] = os.pathsep.join([str(SITE), env["PYTHONPATH"]])
    env["POISSON_F17_SEAMS"] = str(HERE)
    if tap is not None:
        env["POISSON_LAB_HOME"] = str(tap.home)
    env.update(extra or {})
    return env


class Called:
    """One MCP tool call's result."""

    def __init__(self, result: Any) -> None:
        texts = [block.text for block in result.content if block.type == "text"]
        self.text = texts[0] if texts else ""
        self.structured = result.structured_content
        self.is_error = bool(result.is_error)
        self.blocks = len(result.content)

    @property
    def doc(self) -> Any:
        return json.loads(self.text)


def mcp(world: World, tap: Tap, talk: Callable[[Any], Any]) -> Any:
    """Start `poisson mcp` in the developer's folder as a coding agent does, over stdio, and
    hand `talk` an MCP client that is already connected."""
    import anyio
    from mcp import Client, StdioServerParameters

    server = StdioServerParameters(command=sys.executable, args=["-m", "poisson_labs", "mcp", "--dir", str(world.folder)],
                                   env=child_env(world, tap), cwd=str(world.folder))

    async def session() -> Any:
        async with Client(server, read_timeout_seconds=120) as client:
            return await talk(client)

    return anyio.run(session)


def mcp_calls(world: World, tap: Tap, *calls: tuple[str, Mapping[str, Any]]) -> list[Called]:
    async def talk(client: Any) -> list[Called]:
        return [Called(await client.call_tool(name, dict(given))) for name, given in calls]

    return mcp(world, tap, talk)


def mcp_tools(world: World, tap: Tap) -> list[dict]:
    async def talk(client: Any) -> list[dict]:
        listed = await client.list_tools()
        return [tool.model_dump(by_alias=True, exclude_none=True) for tool in listed.tools]

    return mcp(world, tap, talk)


class Said:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code, self.out, self.err = code, out, err

    @property
    def lines(self) -> list[str]:
        return [line.rstrip() for line in self.out.splitlines()]

    @property
    def flat(self) -> str:
        """What was printed as one text, every run of spaces and line breaks one space, so a
        sentence can be looked for however it was wrapped."""
        return re.sub(r"\s+", " ", self.out).strip()


def flat(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def chat(world: World, tap: Tap, tmp: Path, *lines: str, route: Iterable[Mapping[str, Any]] | None = None) -> Said:
    """The chat in script mode: `poisson` in the developer's folder with these lines on
    a pipe. With `route`, a model is in use: F4's own stand-in for F8 (`tests/f4_chat/f4_model.py`),
    answering ROUTE from that script; without, there is no model."""
    import site

    harness = tmp / "chat-harness"
    harness.mkdir(parents=True, exist_ok=True)
    state = tmp / "chat-state" / "poisson-labs"
    state.mkdir(parents=True, exist_ok=True)
    (state / "first-run").write_text(json.dumps({"schema": "poisson.chat.first_run/1", "at": "2026-11-20T10:00:00Z",
                                                 "version": "0.1.0a1"}) + "\n", encoding="utf-8")
    env = world.backend.environment()
    env["POISSON_LAB_HOME"] = str(tap.home)
    sites = list(site.getsitepackages()) + ([site.getusersitepackages()] if site.ENABLE_USER_SITE else [])
    env.update({"PYTHONPATH": str(F4 / "f4_site") + os.pathsep + env["PYTHONPATH"], "F4_HARNESS": "1",
                "F4_SITES": os.pathsep.join(sites), "F4_MODEL": str(F4 / "f4_model.py"),
                "F4_MODEL_LOG": str(harness / "model.jsonl"), "XDG_STATE_HOME": str(tmp / "chat-state"), "TERM": "dumb",
                "PYTHONUTF8": "1", "HOME": str(tmp / "chat-home")})
    (tmp / "chat-home").mkdir(exist_ok=True)
    if route is not None:
        script = harness / "model-script.json"
        script.write_text(json.dumps({"name": "stand-in-4b", "where": "on this machine", "route": list(route), "word": []}),
                          encoding="utf-8")
        env["F4_MODEL_SCRIPT"] = str(script)
    done = subprocess.run([sys.executable, "-m", "poisson_labs"], cwd=str(world.folder), env=env,
                          input="".join(line + "\n" for line in lines).encode("utf-8"), capture_output=True, timeout=180)
    return Said(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))


def front_door(world: World, tap: Tap, *args: str, timeout: float = 180.0, typed: str = "") -> Said:
    """The `poisson` command with arguments, typed by a person in the developer's folder."""
    env = child_env(world, tap, {"TERM": "dumb", "PYTHONUTF8": "1"})
    done = subprocess.run([sys.executable, "-m", "poisson_labs", *args], cwd=str(world.folder), env=env,
                          input=typed.encode("utf-8"), capture_output=True, timeout=timeout)
    return Said(done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"))


def answer_text(answer: Any) -> str:
    """An F5 `Answer` as one text in the order a surface prints it: its word and label, its
    lines, its rows (label, then values), then `next`."""
    parts = [answer.word or "", answer.label or ""]
    parts += [line.text for line in answer.lines]
    for row in answer.rows:
        parts += [row.label, *row.values]
    parts += [answer.next or "", answer.open or "", answer.more or ""]
    return flat(" ".join(p for p in parts if p))


def fixed_lines(answer: Any) -> list[str]:
    """Every fixed line of an answer: its lines' text, its rows' labels and values, its word,
    label and next."""
    out = [answer.word or "", answer.label or "", answer.next or "", answer.more or ""]
    out += [line.text for line in answer.lines]
    for row in answer.rows:
        out += [row.label, *row.values]
    return [o for o in out if o]


# ---------------------------------------------------------------- where this process connects

class Connects:
    """Every address this process connected to while it was watched, on any thread but the one
    that started the watch (the test's own): the server's and F11's gateway's, which run in it.
    One audit hook for the process."""

    _installed = False
    _active: "Connects | None" = None

    def __init__(self) -> None:
        self.addresses: list[tuple[str, int]] = []
        self._thread = 0

    @classmethod
    def _hook(cls, event: str, args: tuple) -> None:
        import threading

        watch = cls._active
        if watch is None or event != "socket.connect" or threading.get_ident() == watch._thread:
            return
        try:
            address = args[1]
            if isinstance(address, tuple) and len(address) >= 2:
                watch.addresses.append((str(address[0]), int(address[1])))
        except Exception:  # noqa: BLE001 - an audit hook must never break what it watches
            pass

    def __enter__(self) -> "Connects":
        import threading

        if not Connects._installed:
            sys.addaudithook(Connects._hook)
            Connects._installed = True
        self._thread = threading.get_ident()
        Connects._active = self
        return self

    def __exit__(self, *exc: Any) -> None:
        Connects._active = None


def row_ports(world: "World") -> set[int]:
    """The ports of the stand-in hosts the setup's `[[hosts]]` rows name."""
    return {world.hosts.agent.port, world.hosts.user.port, world.hosts.tool.port}


# ---------------------------------------------------------------- what this process writes

class Writes:
    """Every file this process opened to write, made, renamed or removed while it was watched,
    on any thread but the one that started the watch (the test's own). One audit hook for the
    process, as the loader's own watch."""

    _installed = False
    _active: "Writes | None" = None
    _MODES = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
    _EVENTS = ("os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.symlink", "os.link", "shutil.copyfile", "shutil.copytree",
               "shutil.move", "shutil.rmtree")

    def __init__(self) -> None:
        self.paths: list[tuple[str, str]] = []
        self._thread = 0

    @classmethod
    def _hook(cls, event: str, args: tuple) -> None:
        import threading

        watch = cls._active
        if watch is None or threading.get_ident() == watch._thread:
            return
        try:
            if event == "open":
                mode, flags = args[1], args[2] if len(args) > 2 and isinstance(args[2], int) else 0
                writes = (isinstance(mode, str) and any(c in mode for c in "wax+")) or bool(flags & cls._MODES)
                if writes and isinstance(args[0], (str, bytes, os.PathLike)):
                    watch.paths.append(("open", os.fsdecode(args[0])))
            elif event in cls._EVENTS:
                for one in args[:2]:
                    if isinstance(one, (str, bytes, os.PathLike)):
                        watch.paths.append((event, os.fsdecode(one)))
        except Exception:  # noqa: BLE001 - an audit hook must never break what it watches
            pass

    def __enter__(self) -> "Writes":
        import threading

        if not Writes._installed:
            sys.addaudithook(Writes._hook)
            Writes._installed = True
        self._thread = threading.get_ident()
        Writes._active = self
        return self

    def __exit__(self, *exc: Any) -> None:
        Writes._active = None

    def outside(self, *roots: Path) -> list[tuple[str, str]]:
        allowed = [os.path.realpath(r) + os.sep for r in roots]
        out = []
        for event, path in self.paths:
            real = os.path.realpath(path) if os.path.isabs(path) else path
            if os.path.isabs(real) and not any((real + os.sep).startswith(a) for a in allowed) and not real.startswith(("/dev/", "/proc/")):
                out.append((event, path))
        return out
