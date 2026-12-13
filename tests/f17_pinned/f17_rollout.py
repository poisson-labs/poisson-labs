"""STAND-IN for the open harness's rollout on F11's published wire.

Under the harness the lab's job gives Prove's child two variables, `POISSON_LABS_GATEWAY` and
`POISSON_LABS_MODE` (the session's `environ`), and the rollout inside the child does the rest.
F17's stand-in system is not run by the harness, so this file does for it what the rollout does,
and nothing more:

- one process token, 16 hex, minted once per process and again in a forked child;
- `POST /p/<proc>/episode/open` `{app, config_hash, seed, scenario, call_cap}` before each
  conversation, and `POST /p/<proc>/episode/close` `{}` after it, on every end;
- for the conversation's life, each of the stand-in system's clients pointed at the gateway with
  that process's path prefix, `<gateway>/p/<proc>/<ns>` (`agent`, `user`, `judge`), and its tools
  at the `[[hosts]]` row the World names, `<gateway>/p/<proc>/tool/<row>` (the harness's
  redirect of a tool host, here by the client's own base-address variable);
- every key variable of the app's process set to the placeholder `poisson-labs-no-key`:
  `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and each `[[hosts]]` row's `env`, read from the setup
  `POISSON_LABS_SETUP` names;
- the open answer's `opening` handed to the conversation in place of its first customer turn.

The variables `f17_gateway.CLIENTS` names are the stand-in system's own; which one is which
namespace follows the gateway's rule for base-address variables.

`build_rollout(setup, repo=…)` is the STAND-IN for `poisson_labs.harness.build_rollout`, put in
its place in every child F17's tests start (`f17_seams.hook`), because the stand-in system is not
an app the open harness runs. It is what the harness gives Prove and `check` and nothing more: a
callable `rollout(cfg, seed)` with a `prepare()`, which runs one conversation of the stand-in
system on this wire and returns a `poisson_prove.Episode`. Its `prepare()` is the harness's own:
the folder first on the import path, then `poisson_labs.harness.guard.prepare_process` (the real
network guard and the placeholder keys); a connection the guard refused during the conversation
raises the harness's own `NetworkEscape` at its end, as the lifecycle does. The Episode's
`meta["trace"]` is the harness's tracer's: one root span, its `outcome_by` the stand-in Prove's
control file's (`code` with none). Each building and each conversation is written down
(`f17_seams.LOG_VARIABLE`), with the process and its folder.

Standard library only. It shares no code with any build.
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import tomllib
import urllib.request
from pathlib import Path
from typing import Any, Iterator, Mapping

GATEWAY = "POISSON_LABS_GATEWAY"
MODE = "POISSON_LABS_MODE"
SETUP = "POISSON_LABS_SETUP"
PLACEHOLDER = "poisson-labs-no-key"
#: The stand-in system's clients, by namespace (`f17_gateway.CLIENTS`).
CLIENTS = {"agent": "OPENAI_BASE_URL", "user": "ANTHROPIC_BASE_URL", "judge": "CS_JUDGE_BASE_URL"}
TOOLS = "CS_TOOLS_BASE_URL"
#: The `[[hosts]]` row the World gives the stand-in system's tool server (`f17_support.TOOL_ROW`).
TOOL_ROW = "cs-tools"
KEY_VARIABLES = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY")

_proc: tuple[int, str] | None = None


def on_wire(environ: Mapping[str, str] | None = None) -> bool:
    """Whether this process was given a gateway on F11's wire."""
    return bool((os.environ if environ is None else environ).get(GATEWAY))


def proc() -> str:
    """This process's token: minted once, and again in a forked child."""
    global _proc
    if _proc is None or _proc[0] != os.getpid():
        _proc = (os.getpid(), secrets.token_hex(8))
    return _proc[1]


def setup(environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    path = (os.environ if environ is None else environ).get(SETUP)
    if not path or not Path(path).is_file():
        return {}
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def _post(url: str, body: Mapping[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(url, data=json.dumps(dict(body)).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - the gateway's loopback address
        return json.loads(answer.read() or b"{}")


@contextlib.contextmanager
def episode(*, config_hash: str, seed: int, scenario: str, call_cap: Any = None,
            environ: Mapping[str, str] | None = None) -> Iterator[dict[str, Any]]:
    """One conversation on the gateway: open, point the clients, hand back the open answer,
    close on every end. The process's own environment is put back as it was."""
    env = os.environ if environ is None else environ
    base = str(env[GATEWAY]).rstrip("/")
    token = proc()
    held = setup(env)
    app = (held.get("system") or {}).get("name")
    opened = _post(f"{base}/p/{token}/episode/open",
                   {"app": app, "config_hash": config_hash, "seed": int(seed), "scenario": scenario, "call_cap": call_cap})
    keys = list(KEY_VARIABLES) + [str(row["env"]) for row in held.get("hosts", []) if row.get("env")]
    put = {var: f"{base}/p/{token}/{ns}" for ns, var in CLIENTS.items()}
    put[TOOLS] = f"{base}/p/{token}/tool/{TOOL_ROW}"
    put.update({var: PLACEHOLDER for var in keys})
    was = {var: os.environ.get(var) for var in put}
    os.environ.update(put)
    try:
        yield opened
    finally:
        for var, value in was.items():
            if value is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = value
        try:
            _post(f"{base}/p/{token}/episode/close", {})
        except OSError:
            pass                        # the gateway's answer to a close is not the conversation's


# ---------------------------------------------------------------- the stand-in for build_rollout

LOG_VARIABLE = "POISSON_F17_SEAMS_LOG"
STAND_IN_GATEWAY = "POISSON_F17_GATEWAY"
#: When set, the conversation's process writes down every file it opens (PT.61).
WATCH_VARIABLE = "POISSON_F17_WATCH_OPENED"
KEYISH = ("KEY", "TOKEN", "SECRET")



def _settings_digest() -> str | None:
    """The SHA-256 of the `break.toml` of the folder this process runs in, as it reads at this
    moment; `None` where the folder holds none. A test tells by it which settings file a
    conversation ran beside."""
    import hashlib

    try:
        return hashlib.sha256((Path(os.getcwd()) / "break.toml").read_bytes()).hexdigest()
    except OSError:
        return None


def note(what: str, **more: Any) -> None:
    log = os.environ.get(LOG_VARIABLE)
    if log:
        with open(log, "a", encoding="utf-8") as out:
            out.write(json.dumps({"what": what, "pid": os.getpid(), "cwd": os.getcwd(), "break_toml": _settings_digest(), **more}) + "\n")


def _outcome_by() -> str | None:
    """The stand-in Prove's control file's `outcome_by`, read where its home is named: `code` when
    the file names none, and `None` when it names `null` (a trace that does not say who decided the
    outcome)."""
    home = os.environ.get("POISSON_STANDIN_HOME")
    file = Path(home) / "data" / "f17" / "control.json" if home else None
    try:
        control = json.loads(file.read_text(encoding="utf-8")) if file else {}
    except (OSError, ValueError):
        return "code"
    if "outcome_by" not in control:
        return "code"
    return None if control["outcome_by"] is None else str(control["outcome_by"])


def _cell_hash(cfg: Mapping[str, Any]) -> str:
    """STAND-IN, part of Prove's one-conversation call: the cell's hash as the stand-in Prove
    gives it (`tests/action_loop/prove_cli.py`), which every F17 recording is named by."""
    import importlib.util
    import sys

    held = sys.modules.get("action_loop_prove_cli")
    if held is None:
        spec = importlib.util.spec_from_file_location("action_loop_prove_cli",
                                                      Path(__file__).resolve().parents[1] / "action_loop" / "prove_cli.py")
        held = importlib.util.module_from_spec(spec)
        sys.modules["action_loop_prove_cli"] = held
        spec.loader.exec_module(held)
    return held.config_hash(str(dict(cfg).get("scenario")))


class Rollout:
    """STAND-IN for the rollout `poisson_labs.harness.build_rollout(setup, repo=…)` gives."""

    def __init__(self, setup: str, repo: str) -> None:
        self.setup, self.repo = setup, repo
        self.prepared = 0

    def prepare(self) -> None:
        import sys

        self.prepared += 1
        note("prepare", setup=self.setup, repo=self.repo)
        if self.repo not in sys.path:
            sys.path.insert(0, self.repo)
        sys.dont_write_bytecode = True      # the stand-in leaves nothing beside the developer's code
        from poisson_labs.harness import guard

        guard.prepare_process([str(row["env"]) for row in setup().get("hosts", []) if row.get("env")])

    def __call__(self, cfg: Mapping[str, Any], seed: int) -> Any:
        import importlib
        import sys

        opened_files: list[str] = []
        if os.environ.get(WATCH_VARIABLE):
            sys.addaudithook(lambda event, args: opened_files.append(os.fsdecode(args[0]))
                             if event == "open" and isinstance(args[0], (str, bytes)) else None)
        note("conversation", config=dict(cfg), seed=seed, setup=os.environ.get(SETUP), wire=on_wire(),
             prove=bool(os.environ.get("POISSON_PROVE_FIXTURE")),
             mode=os.environ.get(MODE), keys=sorted(k for k in os.environ if any(w in k for w in KEYISH)
                                                    and os.environ[k] != PLACEHOLDER))
        self.prepare()
        from poisson_labs.harness import guard
        from poisson_labs.harness.lifecycle import NetworkEscape
        from poisson_prove import Episode

        guard.take_escapes()
        sim = importlib.import_module("agent.sim")
        if on_wire():
            with episode(config_hash=_cell_hash(cfg), seed=int(seed), scenario=str(dict(cfg).get("scenario"))) as answer:
                more = {"opening": answer["opening"]} if answer.get("opening") is not None else {}
                outcome = sim.converse({**dict(cfg), **more}, seed=int(seed))
        elif os.environ.get(STAND_IN_GATEWAY):
            # The stand-in gateway's own begin and end (`f17_gateway.py`), for a build with no
            # recorder of its own.
            base = os.environ[STAND_IN_GATEWAY]
            _post(base + "/__begin", {"config_hash": _cell_hash(cfg), "seed": int(seed), "scenario": dict(cfg).get("scenario")})
            outcome = sim.converse(dict(cfg), seed=int(seed))
            _post(base + "/__end", {"outcome": outcome, "t": 1.0})
        else:
            outcome = sim.converse(dict(cfg), seed=int(seed))
        escapes = guard.take_escapes()
        if opened_files:
            note("opened", files=sorted(set(opened_files)))
        if escapes:
            raise NetworkEscape(f"the guard refused {len(escapes)} connection(s)")
        root = {"span_id": "r0", "parent_id": None, "kind": "agent", "name": "converse", "start_ns": 0, "end_ns": 900_000_000,
                "outcome": outcome, "outcome_by": _outcome_by()}
        return Episode(outcome=outcome, t=1.0, horizon=12.0,
                       meta={"trace": {"schema": "poisson-prove.trace/1", "spans": [root]}})


def build_rollout(setup_path: Any, *, repo: Any = None) -> Rollout:
    """STAND-IN for `poisson_labs.harness.build_rollout`: reads no gateway and imports nothing."""
    where = str(Path(repo) if repo is not None else Path(setup_path).parent)
    note("rollout", setup=str(setup_path), repo=where)
    return Rollout(str(setup_path), where)
