"""The lifecycle of one conversation, as the rollout runs it against the gateway.

`make_rollout(app)` returns `rollout(cfg, seed) -> poisson_prove.Episode`. Making it reads nothing
and opens nothing. When called it checks `cfg` (step 1), reads `POISSON_LABS_GATEWAY` (the
gateway's address) from the environment, has the app prepare its process if it has not yet
(`app.prepare()`, once in a process, at its first conversation), then:

1. checks `cfg`: exactly the keys in `app.CFG_KEYS`, and `cfg["scenario"]` in `app.SCENARIOS`;
   otherwise `ScenarioError` before any request;
2. opens the episode on the gateway with `(app.APP, config_hash(cfg), seed, scenario)` and,
   for an app whose `t` counts model calls, `call_cap = HORIZON` (the gateway refuses the call
   past it), `config_hash` being `poisson_prove.store.config_hash`; a replay episode with no
   tape raises `EpisodeNotRecorded`; no gateway, or none answering, raises `GatewayDown`; a
   second open while one is open in this process raises a `HarnessFault`;
3. seeds `random` with `seed`, calls `app.pin_date` with the gateway's pinned date, sets the
   variables `app.episode_env` gives and puts the placeholder in every key variable;
4. calls `app.run_episode(cfg, seed, session)`; any exception from it that is not a
   `HarnessFault` becomes the outcome `app_error` with `{"type", "message"}` in
   `meta["lab"]["error"]`, the message cut to 800 characters;
5. closes the episode on the gateway;
6. raises `ReplayMiss` if the gateway counted a miss, `ReplayShort` if recorded exchanges were
   never asked for, `CapReached` if the episode was capped, `ProviderFailed` if the agent's
   provider failed a call of it (a 429, a 5xx, or no answer), `NetworkEscape` if the guard
   refused a connection during the episode, whatever the app returned; then, for an episode
   the app returned, gives `app.after_close` the close report and takes the result back;
7. returns `Episode(outcome, t, horizon=app.HORIZON, meta={"lab": {...}, "cost_usd": ...})`,
   `cost_usd` being `meta["lab"]["cost_usd"]` again.

`meta["lab"]` holds `app`, `mode`, `scenario`, `fork_repo` (the system's id, never a path),
`fork_commit` (the commit the run read), `harness_version`, `wrapper_version`, `tape_id`,
`model`, `pinned_date` (the date the gateway's open answer gave), `seed`, `calls` (counts by
namespace), `cost_usd` (the episode's spend where the gateway spent, null in replay), `misses`
(always 0), `abandoned` (the calls the app let go of while replay held them: the close
report's count), `tool_calls` (counts by tool), `tokens_by_ns` and the app's own fields from
`AppResult.meta`.

Importing this module loads the standard library alone; `poisson_prove` is imported when a
conversation runs.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import random
import secrets
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from poisson_prove import Episode

#: Where the gateway is, and its mode: set by the job in the environment of Prove's child.
GATEWAY_VARIABLE = "POISSON_LABS_GATEWAY"
MODE_VARIABLE = "POISSON_LABS_MODE"
#: The most of an app error's message a row keeps.
MESSAGE_CAP = 800
#: The gateway's answer to a replay open with no tape of that name: the wire's own word.
NOT_RECORDED = "demo_episode_not_recorded"


class HarnessFault(RuntimeError):
    """A fault that is the harness's, not the app's. It leaves `rollout` as an exception, so
    the row is errored and never given an outcome."""


class ReplayMiss(HarnessFault):
    """A request in replay that no recorded exchange answers."""


class EpisodeNotRecorded(ReplayMiss):
    """A replay of a conversation the recording has no tape of."""


class ReplayShort(HarnessFault):
    """Recorded exchanges the replayed conversation never asked for."""

    def __init__(self, unconsumed: int, message: str = "") -> None:
        super().__init__(message or f"{unconsumed} recorded exchanges were never asked for")
        self.unconsumed = unconsumed


class CapReached(HarnessFault):
    """The spend cap refused a call of the conversation."""


class ProviderFailed(HarnessFault):
    """The agent's provider failed a call of the conversation: an answer of 429 or 5xx, or no
    answer. What the agent did after that says nothing of the agent, so the row is errored."""


class NetworkEscape(HarnessFault):
    """The app's process tried to reach a host that is not this machine."""


class GatewayDown(HarnessFault):
    """No gateway is named, or none answers."""


class ScenarioError(HarnessFault):
    """A cell the setup does not have: wrong keys, or an unknown scenario."""


@dataclass(frozen=True)
class Session:
    """What `run_episode` gets: the gateway, this process's token, the mode, the scenario, and
    what the gateway's open answer said of this conversation: the pinned date, the agent's
    model after any swap, and the opening line of a played customer (None in any other job)."""

    gateway: str
    proc: str
    mode: str
    scenario: Any
    pinned_date: str
    model: str | None = None
    opening: str | None = None

    def base_url(self, namespace: str) -> str:
        """`<gateway>/p/<proc>/<namespace>/v1` for `agent` and `user`."""
        if namespace not in ("agent", "user"):
            raise ValueError(f"a model namespace is agent or user, not {namespace!r}")
        return f"{self.gateway.rstrip('/')}/p/{self.proc}/{namespace}/v1"

    def tool_url(self, name: str) -> str:
        """`<gateway>/p/<proc>/tool/<name>`."""
        return f"{self.gateway.rstrip('/')}/p/{self.proc}/tool/{name}"


@dataclass
class AppResult:
    """What `run_episode` returns. `t_from = "agent_calls"` asks the lifecycle to take `t` from
    the gateway's count of calls in the `agent` namespace."""

    outcome: str
    t: float
    meta: dict[str, Any] = field(default_factory=dict)
    error: BaseException | None = None
    t_from: str | None = None


class AppWrapper:
    """One app's declarations and its episode. Subclasses set every class attribute."""

    APP: ClassVar[str]
    HORIZON: ClassVar[int]
    T_UNIT: ClassVar[str]
    OUTCOMES: ClassVar[tuple[str, ...]]
    CFG_KEYS: ClassVar[frozenset[str]] = frozenset({"scenario"})
    SCENARIOS: ClassVar[Mapping[str, Any]]
    VOLATILE_FIELDS: ClassVar[tuple[str, ...]] = ()
    ENV: ClassVar[Mapping[str, str]] = {}
    KEY_VARS: ClassVar[tuple[str, ...]] = ()
    MODEL: ClassVar[str] = "gpt-4.1-mini"
    #: What names the system in a row: its `[system] id`, the same on every machine.
    SYSTEM_ID: ClassVar[str]
    #: The commit the run read, or None where the code folder is no checkout.
    COMMIT: ClassVar[str | None] = None
    WRAPPER_VERSION: ClassVar[str] = "0"

    def prepare(self) -> None:
        """Prepare this process for the app's conversations. The lifecycle calls it before each
        conversation, once the gateway is known to be named; a wrapper does its work the first
        time and nothing after. The default prepares nothing."""

    def pin_date(self, date: str) -> None:
        """Make the app's date helpers return `date` (ISO `YYYY-MM-DD`)."""
        raise NotImplementedError

    def episode_env(self, session: Session) -> Mapping[str, str]:
        """The variables set in the process before each episode; the default is `ENV`."""
        return self.ENV

    def run_episode(self, cfg: Mapping[str, Any], seed: int, session: Session) -> AppResult:
        """Run one conversation of the app and say how it went."""
        raise NotImplementedError

    def after_close(self, result: AppResult, closed: Mapping[str, Any]) -> AppResult:
        """The gateway's close report for the episode `run_episode` returned, once the episode
        is closed and no fault was raised. A wrapper that judges from that report returns the
        result to record; the default returns `result` unchanged. A `HarnessFault` raised here
        leaves `rollout` and errors the row."""
        return result


Rollout = Callable[[Mapping[str, Any], int], "Episode"]


# ---------- the process ----------

_token_lock = threading.Lock()
_token: tuple[int, str] | None = None
_episode_lock = threading.Lock()
_episode_open: int | None = None


def process_token() -> str:
    """The token this process uses on the gateway, 16 hex, minted once per process and again
    in a forked child, whose pid differs."""
    global _token
    with _token_lock:
        pid = os.getpid()
        if _token is None or _token[0] != pid:
            _token = (pid, secrets.token_hex(8))
        return _token[1]


def gateway_url() -> str:
    """The gateway's address from the environment, or `GatewayDown` when none is named."""
    url = os.environ.get(GATEWAY_VARIABLE)
    if not url:
        raise GatewayDown(f"{GATEWAY_VARIABLE} is not set: the rollout runs under a job of the lab, which starts the gateway")
    return url.rstrip("/")


def _post(gateway: str, path: str, doc: Mapping[str, Any]) -> tuple[int, Any]:
    """POST JSON to the gateway with `http.client`: no proxies, no instrumented client.
    Raises GatewayDown when nothing answers."""
    parts = urlsplit(gateway)
    if parts.scheme != "http" or not parts.hostname:
        raise GatewayDown(f"{GATEWAY_VARIABLE} is not an http URL: {gateway!r}")
    body = json.dumps(dict(doc)).encode("utf-8")
    try:
        conn = http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=600)
        try:
            conn.request(
                "POST",
                parts.path.rstrip("/") + path,
                body=body,
                headers={"content-type": "application/json"},
            )
            response = conn.getresponse()
            status, data = response.status, response.read()
        finally:
            conn.close()
    except (OSError, http.client.HTTPException) as exc:
        raise GatewayDown(f"no gateway answers at {gateway}: {exc}") from exc
    try:
        return status, json.loads(data) if data else None
    except ValueError:
        return status, None


def _error_type(doc: Any) -> str | None:
    if isinstance(doc, dict) and isinstance(doc.get("error"), dict):
        value = doc["error"].get("type")
        return str(value) if value is not None else None
    return None


def validate_cfg(app: AppWrapper, cfg: Any) -> str:
    """The scenario name, or ScenarioError; nothing has been sent when this raises."""
    keys = set(cfg.keys()) if isinstance(cfg, Mapping) else None
    if keys is None or keys != set(app.CFG_KEYS):
        raise ScenarioError(f"cfg keys {sorted(keys or ())} are not {app.APP}'s {sorted(app.CFG_KEYS)}")
    scenario = cfg.get("scenario")
    if not isinstance(scenario, str) or scenario not in app.SCENARIOS:
        raise ScenarioError(f"{app.APP} has no scenario {scenario!r}")
    return scenario


def _labelled(exc: BaseException) -> dict[str, str]:
    return {"type": type(exc).__name__, "message": str(exc)[:MESSAGE_CAP]}


def make_rollout(app: AppWrapper) -> Rollout:
    """The rollout Prove calls for one cell and seed: one conversation of `app`, start to end."""

    def rollout(cfg: Mapping[str, Any], seed: int) -> Episode:
        global _episode_open
        scenario = validate_cfg(app, cfg)
        gateway = gateway_url()
        pid = os.getpid()
        with _episode_lock:
            # One episode at a time in a process. A forked child starts with none open, whatever
            # its parent had open when it forked.
            if _episode_open == pid:
                raise HarnessFault("an episode is already open in this process")
            _episode_open = pid
        try:
            # Prove's `--json` document is the sweep's stdout, and the app runs in its process:
            # what the app prints during its episode goes to stderr, beside Prove's progress.
            with contextlib.redirect_stdout(sys.stderr):
                # The process is prepared at its first conversation, never when the rollout is
                # built: a dry run imports the rollout with no gateway up and none of this runs.
                app.prepare()
                return _run(app, gateway, cfg, scenario, int(seed))
        finally:
            with _episode_lock:
                if _episode_open == pid:
                    _episode_open = None

    def prepare() -> None:
        # A function of no arguments, safe to call before every conversation, so Break's
        # `conditioned` can prepare the process before it reaches the agent's tools.
        with contextlib.redirect_stdout(sys.stderr):
            app.prepare()

    rollout.prepare = prepare  # type: ignore[attr-defined]
    return rollout


def _run(app: AppWrapper, gateway: str, cfg: Mapping[str, Any], scenario: str, seed: int) -> Episode:
    from poisson_prove import Episode
    from poisson_prove.store import config_hash

    import poisson_labs

    from . import guard, seen
    from .keys import SENTINEL

    proc = process_token()
    ch = config_hash(cfg)
    call_cap = app.HORIZON if app.T_UNIT == "model_calls" else None
    status, opened = _post(
        gateway,
        f"/p/{proc}/episode/open",
        {
            "app": app.APP,
            "config_hash": ch,
            "seed": seed,
            "scenario": scenario,
            "call_cap": call_cap,
        },
    )
    if status == 404 and _error_type(opened) == NOT_RECORDED:
        raise EpisodeNotRecorded(f"no tape for {app.APP} {ch} seed {seed}")
    if status == 409:
        raise HarnessFault(f"the gateway refused a second open for this process: {opened!r}")
    if status != 200 or not isinstance(opened, dict):
        raise HarnessFault(f"episode open answered HTTP {status}: {opened!r}")
    mode = str(opened.get("mode"))
    pinned_date = str(opened.get("pinned_date"))
    model = opened.get("model")
    opening = opened.get("opening")
    commit = opened.get("fork_commit") if isinstance(opened.get("fork_commit"), str) else None
    guard.take_escapes()

    result: AppResult | None = None
    fault: BaseException | None = None
    error: dict[str, str] | None = None
    try:
        random.seed(seed)
        app.pin_date(pinned_date)
        session = Session(
            gateway=gateway,
            proc=proc,
            mode=mode,
            scenario=app.SCENARIOS[scenario],
            pinned_date=pinned_date,
            model=model if isinstance(model, str) and model else None,
            opening=opening if isinstance(opening, str) else None,
        )
        for name, value in app.episode_env(session).items():
            os.environ[name] = value
        for name in ("OPENAI_API_KEY", *app.KEY_VARS):
            os.environ[name] = SENTINEL
        result = app.run_episode(cfg, seed, session)
        if result.error is not None:
            if isinstance(result.error, HarnessFault):
                fault = result.error
            else:
                error = _labelled(result.error)
    except HarnessFault as exc:
        fault = exc
    except Exception as exc:
        error = _labelled(exc)
    status, closed = _post(gateway, f"/p/{proc}/episode/close", {})
    if status != 200 or not isinstance(closed, dict):
        raise HarnessFault(f"episode close answered HTTP {status}: {closed!r}")
    escapes = guard.take_escapes()
    if int(closed.get("misses") or 0):
        raise ReplayMiss(
            f"{closed['misses']} replay miss(es) in {app.APP} {ch} seed {seed}; "
            "replay.json in the job's folder says where"
        )
    if int(closed.get("unconsumed") or 0):
        raise ReplayShort(int(closed["unconsumed"]))
    if closed.get("capped"):
        raise CapReached(f"the spend cap refused a call in {app.APP} {ch} seed {seed}")
    if closed.get("provider_failed"):
        raise ProviderFailed(f"{closed['provider_failed']} in {app.APP} {ch} seed {seed}")
    if escapes:
        raise NetworkEscape("the network guard refused: " + "; ".join(escapes))
    if fault is not None:
        raise fault
    if result is not None and error is None:
        result = app.after_close(result, closed)

    calls = {str(k): int(v) for k, v in (closed.get("calls_by_ns") or {}).items()}
    if error is not None or result is None:
        outcome, t = "app_error", 0.0
        app_meta: dict[str, Any] = dict(result.meta) if result is not None else {}
    else:
        outcome, t, app_meta = result.outcome, result.t, dict(result.meta)
        if result.t_from == "agent_calls":
            t = float(min(calls.get("agent", 0), app.HORIZON))
    if closed.get("call_capped") and "call_cap" in app.OUTCOMES:
        # The gateway refused a call past the horizon; whatever the app did after that, the
        # cap is the episode's outcome.
        outcome, t = "call_cap", float(app.HORIZON)
    lab: dict[str, Any] = {
        "app": app.APP,
        "mode": mode,
        "scenario": scenario,
        "fork_repo": app.SYSTEM_ID,
        # The gateway names the commit the run read (an exported commit has no checkout to
        # ask); a gateway that names none leaves the one read when the rollout was built.
        "fork_commit": commit if "fork_commit" in opened else app.COMMIT,
        "harness_version": poisson_labs.__version__,
        "wrapper_version": app.WRAPPER_VERSION,
        "tape_id": opened.get("tape_id"),
        "model": opened.get("model"),
        "pinned_date": pinned_date,
        "seed": seed,
        "calls": calls,
        "cost_usd": closed.get("cost_usd") if mode != "replay" else None,
        "misses": 0,
        "abandoned": int(closed.get("abandoned") or 0),
        "tool_calls": {str(k): int(v) for k, v in (closed.get("tool_calls") or {}).items()},
        "tokens_by_ns": closed.get("tokens_by_ns"),
    }
    for key, value in app_meta.items():
        lab.setdefault(key, value)
    if error is not None:
        lab["error"] = error
    # Whether this process wrote down every file of the checkout it opened. Without this word no
    # one can say which agent the conversation was with.
    lab.pop("files_seen", None)
    if seen.whole():
        lab["files_seen"] = True
    # The cost is also at the top of the row's meta, under the plain name, for a reader that
    # knows nothing of the lab's own keys. The two are one value.
    return Episode(outcome, t, horizon=app.HORIZON, meta={"lab": lab, "cost_usd": lab["cost_usd"]})
