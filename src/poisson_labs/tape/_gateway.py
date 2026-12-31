"""The lab's gateway: one loopback HTTP server in front of one side of a job, in one mode.

    record    forwards each request to the address the setup's `[[hosts]]` row names, returns the
              answer unchanged, prices it, and writes each conversation's exchanges to a tape
    live      the same, and writes no tape
    replay    answers each request from the conversation's tape and holds no upstream address

The system's process only ever holds a placeholder for a key. The gateway reads each key from
the job's environment at the moment it forwards a request, puts it where the host row says, and
keeps it nowhere: not on a tape, not in the ledger, not in a message.

The wire, over loopback, `<proc>` being the calling process's own token:

    POST /p/<proc>/episode/open                    {app, config_hash, seed, scenario, call_cap}
    POST /p/<proc>/episode/close                   {}
    POST /p/<proc>/<ns>/v1/chat/completions        ns: agent, user, judge
    POST /p/<proc>/<ns>/v1/messages
    any  /p/<proc>/tool/<name>/<path>[?query]
"""

from __future__ import annotations

import datetime
import gzip
import http.client
import ipaddress
import json
import os
import re
import threading
import time
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote_plus, urlsplit

from . import _format as fmt
from . import _play as play
from . import _prices as prices

#: The longest the gateway waits on a host for one answer.
UPSTREAM_SECONDS = 300.0
#: The longest a call that does not fit what is left of the cap waits for the calls of its run
#: that are on their way to a host. It is the longest the gateway waits on a host for one
#: answer: a call in flight has settled by then or its host is given up on, and the caller's own
#: client is owed an answer before it gives up.
WAIT_SECONDS = UPSTREAM_SECONDS
#: The statuses a model host refuses a request with for what the request itself says, and the
#: most of the host's own message that is kept.
REJECTED = (400, 404, 422)
REJECTED_CHARS = 300
#: The longest `close()` waits for requests already on their way to a host.
CLOSE_SECONDS = 10.0
NOT_RECORDED = "demo_episode_not_recorded"
MODEL_HOSTS = ("openai", "anthropic")
#: What a gateway says of a row a person has not agreed to send a key to.
NOT_AGREED = "[[hosts]] {name}: {env} is not sent to {url} until a person has agreed to it; plan the run again and approve it."
#: Each provider's well-known key variable: its key wherever a setup's own row names another.
PROVIDER_KEY_VARIABLES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}

#: A refused request's status and error type.
REFUSALS: dict[str, tuple[int, str]] = {
    "tape_miss": (404, "poisson_labs_tape_miss"),
    "cap": (402, "poisson_labs_cap"),
    "call_cap": (402, "poisson_labs_call_cap"),
    "cannot_price": (422, "poisson_labs_cannot_price"),
    "no_host": (502, "poisson_labs_no_host"),
    "no_key": (401, "poisson_labs_no_key"),
    "upstream": (502, "poisson_labs_upstream"),
    "no_route": (404, "poisson_labs_no_route"),
    "no_episode": (409, "poisson_labs_no_episode"),
    "episode_open": (409, "poisson_labs_episode_open"),
    "closed": (503, "poisson_labs_closed"),
    "bad_request": (400, "poisson_labs_bad_request"),
    "tape_refused": (422, "poisson_labs_tape_refused"),
    "provider_tool": (422, "poisson_labs_provider_tool"),
    "billing_tier": (422, "poisson_labs_billing_tier"),
}

#: What the gateway says of a call that names a tool its provider runs itself.
PROVIDER_TOOL = ("The call names {named}, which its provider runs itself and can bill beyond what the request "
                 "bounds; the lab does not yet hold such a call against the run's spending cap, so it was not sent.")

#: What the gateway says of a call whose JSON body names one field twice.
REPEATED_NAME = ("The call's body names {named} more than once in one object, and which value its provider reads is not "
                 "known, so it was not sent. Name each field once.")
#: What the gateway says of a call that names a tier its provider bills above the standard rates.
BILLING_TIER = ("The call sets {named}, which its provider bills above the standard rates a call is held at; "
                "the lab does not yet hold such a call against the run's spending cap, so it was not sent.")

#: What a stopped job's gateway says to every request but the close of an open conversation.
STOPPED = "The run was stopped; no further request is answered."

_PROC = re.compile(r"[A-Za-z0-9_-]{1,64}")
_HOP = frozenset({"host", "content-length", "transfer-encoding", "connection", "keep-alive", "proxy-authenticate",
                  "proxy-authorization", "proxy-connection", "te", "trailer", "upgrade", "accept-encoding", "expect"})


@dataclass(frozen=True)
class _Answer:
    """What the gateway sends back for one request, and what to call once it is sent."""

    status: int
    content_type: str | None
    body: bytes
    then: tuple[Callable[[], Any], ...] = ()


@dataclass(frozen=True)
class _Row:
    """A `[[hosts]]` row: where a host is, and where its key goes. `url` is `None` in replay."""

    name: str
    url: str | None
    location: str
    field: str
    format: str
    env: str


@dataclass
class _Episode:
    """One open conversation of one process."""

    config_hash: str
    seed: int
    scenario: Any
    call_cap: int | None
    taped: bool
    cursor: play.Cursor | None = None
    opening: str | None = None
    requests: int = 0
    agent_admitted: int = 0
    exchanges: list[dict[str, Any]] = field(default_factory=list)
    seen: dict[str, int] = field(default_factory=dict)
    calls: dict[str, int] = field(default_factory=dict)
    tools: dict[str, int] = field(default_factory=dict)
    tokens: dict[str, dict[str, int]] = field(default_factory=dict)
    model_calls: list[dict[str, Any]] = field(default_factory=list)
    cost: Decimal = Decimal(0)
    capped: bool = False
    reached_cap: bool = False
    call_capped: bool = False
    #: How the gateway cut the conversation off (`cut_off`); `None` for one it refused no call.
    cut: str | None = None
    provider_failed: str | None = None
    misses: list[dict[str, Any]] = field(default_factory=list)
    tape: list[dict[str, Any]] | None = None
    used: list[bool] = field(default_factory=list)

    def cut_off(self, how: str) -> None:
        """Keep that the gateway refused the conversation a call: `stop` (its job was stopped or
        had failed), `cap`, or `call_limit` for the agent's call past the limit. The first of
        them stands, except that one at the limit may still be cut off by the cap or a stop."""
        if self.cut is None or (self.cut == "call_limit" and how != "call_limit"):
            self.cut = how


def _refusal(word: str, message: str, then: tuple[Callable[[], Any], ...] = ()) -> _Answer:
    status, kind = REFUSALS[word]
    return _Answer(status, "application/json", json.dumps({"error": {"type": kind, "message": message}}).encode("utf-8"), then)


def _json(status: int, document: Any) -> _Answer:
    return _Answer(status, "application/json", json.dumps(document).encode("utf-8"))


def _loopback(host: str | None) -> bool:
    if not host:
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def head_commit(folder: Path) -> str | None:
    """The commit a folder's checkout stands on, read from git's own files, or `None` where the
    folder is not the top of a checkout. No program is started."""
    try:
        marker = folder / ".git"
        if marker.is_file():
            text = marker.read_text(encoding="utf-8").strip()
            if not text.startswith("gitdir:"):
                return None
            git = (folder / text[len("gitdir:"):].strip()).resolve()
        elif marker.is_dir():
            git = marker
        else:
            return None
        common = git
        if (git / "commondir").is_file():
            common = (git / (git / "commondir").read_text(encoding="utf-8").strip()).resolve()
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head if re.fullmatch(r"[0-9a-f]{40,64}", head) else None
        ref = head[4:].strip()
        for base in (git, common):
            if (base / ref).is_file():
                found = (base / ref).read_text(encoding="utf-8").strip()
                return found if re.fullmatch(r"[0-9a-f]{40,64}", found) else None
        packed = common / "packed-refs"
        if packed.is_file():
            for line in packed.read_text(encoding="utf-8").splitlines():
                sha, _, name = line.partition(" ")
                if name.strip() == ref and re.fullmatch(r"[0-9a-f]{40,64}", sha):
                    return sha
    except (OSError, UnicodeDecodeError):
        return None
    return None


#: Stands for "as the setup names it" where a job gives the gateway no model of its own.
_SETUPS: Any = object()


def judge_models(setup: Any) -> list[str]:
    """The models a setup's metric rules name, each once, sorted."""
    return sorted({str(rule.model) for rule in getattr(setup, "rules", ()) or ()
                   if getattr(rule, "when", None) == "metric" and getattr(rule, "model", None)})


def load_setup(path: str | os.PathLike[str]) -> Any:
    """The setup at `path`, through the open harness's loader."""
    from poisson_labs.harness.setup import load_setup as load

    return load(Path(path))


def _key_before_the_limit(namespace: str, path: str, doc: Any) -> str | None:
    """The key a request of the harness's own had before the harness named an output limit on
    Chat Completions: the simulated customer's and a judge's, without that one field. `None` for
    every other request, a judge's with a limit that is not the harness's among them."""
    if path != "v1/chat/completions" or not isinstance(doc, dict) or namespace not in ("user", "judge"):
        return None
    if doc.get("max_completion_tokens") != prices.harness_limit(namespace, "openai"):
        return None
    return fmt.request_key(namespace, "POST", path, _dumped({name: value for name, value in doc.items() if name != "max_completion_tokens"}))


def _usage_of(content_type: str | None, body: bytes) -> Any:
    """The provider's usage object in an answer: the `usage` of a JSON answer, or of a stream of
    server-sent events (the last one OpenAI sends; Anthropic's start and delta events merged)."""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if "event-stream" in (content_type or "") or text.lstrip().startswith(("data:", "event:")):
        found: dict[str, Any] | None = None
        for line in text.splitlines():
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except ValueError:
                continue
            if not isinstance(event, Mapping):
                continue
            usage = event.get("usage")
            if not isinstance(usage, Mapping) and isinstance(event.get("message"), Mapping):
                usage = event["message"].get("usage")
            if isinstance(usage, Mapping):
                if event.get("type") in ("message_start", "message_delta") and found is not None:
                    found = {**found, **{k: v for k, v in usage.items() if v is not None}}
                else:
                    found = dict(usage)
        return found
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    usage = doc.get("usage") if isinstance(doc, Mapping) else None
    return dict(usage) if isinstance(usage, Mapping) else None


def _decoded(encoding: str | None, body: bytes) -> bytes:
    """An answer's body with a content coding the host applied all the same taken off."""
    try:
        if encoding in ("gzip", "x-gzip"):
            return gzip.decompress(body)
        if encoding == "deflate":
            return zlib.decompress(body)
    except (OSError, EOFError, zlib.error):
        return body
    return body


def _send(url: str, method: str, headers: Mapping[str, str], body: bytes) -> tuple[int, str | None, bytes]:
    """One request to a host, and its whole answer: status, content type, body. The connection
    is closed on every path."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise OSError("not an http address")
    connection_class = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    connection = connection_class(parts.hostname, parts.port, timeout=UPSTREAM_SECONDS)
    try:
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        sent = dict(headers)
        sent["Accept-Encoding"] = "identity"
        if body or method in ("POST", "PUT", "PATCH"):
            sent["Content-Length"] = str(len(body))
        connection.request(method, target, body=body or None, headers=sent)
        answer = connection.getresponse()
        return answer.status, answer.getheader("Content-Type"), _decoded(answer.getheader("Content-Encoding"), answer.read())
    finally:
        connection.close()


def _without_placeholder(doc: Any, drop: str | None = None) -> tuple[Any, bool]:
    """A JSON object without the field `drop` and without any top-level field whose text holds
    the placeholder; and whether anything was removed."""
    if not isinstance(doc, dict):
        return doc, False
    kept = {k: v for k, v in doc.items() if k != drop and not (isinstance(v, str) and fmt.PLACEHOLDER in v)}
    return kept, len(kept) != len(doc)


def _dumped(doc: Any) -> bytes:
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "surrogatepass")


class Session:
    """One side's gateway, from its start to its `close()`.

    `environ` holds exactly the two variables to add to the environment of the process the system
    runs in; `port` is the gateway's port; `spent_usd` the tally so far, a money string;
    `pinned_date` the date every conversation of the side is opened on; `dropped` the count of
    tapes the key check deleted. `stop()` ends what the side may spend: from then on no
    conversation is opened and no call is answered or sent. `close()` writes the side's files,
    stops the gateway, and returns the played script's report, or `None` when no script was given.
    """

    def __init__(self, *, mode: str, folder: Path | None, side: str, scenarios: Any, environ: Mapping[str, str],
                 cap_usd: Any, script: Mapping[str, Any] | None, tapes: Path | None, model: str | None, local: str | None,
                 commit: str | None, pinned_date: Any, on_cap: Callable[[], Any] | None, on_fault: Callable[..., Any] | None,
                 one_tape: Path | None = None, user_model: Any = _SETUPS, judge_model: Any = _SETUPS,
                 scenario_sha256: Mapping[str, str] | None = None) -> None:
        if mode not in fmt.MODES:
            raise ValueError(f"mode is one of {', '.join(fmt.MODES)}")
        if not fmt.safe_part(side):
            raise ValueError("side is a plain name")
        path = environ.get(fmt.SETUP_VARIABLE)
        if not path:
            raise ValueError(f"{fmt.SETUP_VARIABLE} is not set: the gateway reads the setup's path from it")
        setup = load_setup(path)
        self.mode = mode
        self.side = side
        self._folder = None if folder is None else Path(folder)
        self._one_tape = one_tape
        self._tapes = Path(tapes) if tapes is not None else (None if self._folder is None else self._folder / "tapes" / side)
        self._scenarios = None if scenarios is None else frozenset(scenarios)
        self._environ = environ
        self._on_cap, self._on_fault = on_cap, on_fault
        try:
            self._cap = None if cap_usd is None else Decimal(str(cap_usd))
        except InvalidOperation:
            raise ValueError("cap_usd is a money string") from None
        if mode != "replay" and (self._cap is None or not self._cap.is_finite() or self._cap < 0):
            # A session that can spend has a cap it can hold: an amount of zero or more.
            raise ValueError("cap_usd is a finite amount of zero or more in a mode that can spend")
        self._script = None if script is None or mode == "replay" else play.Script(script)

        system = setup.system
        self._app = getattr(system, "name", None) or str(system)
        self._system_id = getattr(system, "id", None)
        self._requested = str(setup.model.requested)
        # The setup's `[model]`: it may carry the price of the model it requests, which the
        # table may not have (`prices.rows_for`).
        self._model_table = setup.model
        self._model = str(model) if model else self._requested
        self._swap = self._model if self._model != self._requested else None
        conversation = getattr(setup, "conversation", None)
        self._user_model = getattr(conversation, "simuser_model", None)
        # What each conversation's line says it ran on: the customer's model and the judges'
        # models as the job names them, else as this setup does.
        self._line_user = self._user_model if user_model is _SETUPS else user_model
        self._line_judges = judge_models(setup) if judge_model is _SETUPS else sorted({str(one) for one in judge_model or []})
        self._digests = {str(key): str(held) for key, held in dict(scenario_sha256 or {}).items()}
        self._rows = {row.name: _Row(row.name, None if mode == "replay" else str(row.url).rstrip("/"), row.location,
                                     row.field, row.format, row.env) for row in setup.hosts}
        # The rows a person agreed may be sent their key, when the job that starts this gateway
        # says which: a row that asks and is not among them is sent nothing, and a run that
        # could send is not started on a file that holds one.
        self._agreed = fmt.agreed_hosts(environ)
        self._withheld: dict[str, tuple[str, str, str]] = {}
        if self._agreed is not None and mode != "replay":
            for row in setup.hosts:
                ask = fmt.host_ask(row.name, str(row.url), row.env)
                if ask is not None and ask not in self._agreed:
                    self._withheld[row.name] = ask
            if self._withheld:
                raise ValueError(" ".join(NOT_AGREED.format(name=name, env=env, url=url) for name, url, env in self._withheld.values()))
        self._local: str | None = None
        if local is not None and mode != "replay":
            if urlsplit(str(local)).scheme != "http" or not _loopback(urlsplit(str(local)).hostname):
                raise ValueError("local is a loopback http address")
            self._local = str(local).rstrip("/")
        self._commit = commit if commit is not None else head_commit(Path(path).resolve().parent)
        self.pinned_date = self._date(pinned_date, getattr(getattr(setup, "pin", None), "date", None))
        self._tape_id = self._recording_name()

        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._busy = 0
        self._episodes: dict[str, _Episode] = {}
        self._spent = Decimal(0)
        self._reserved = Decimal(0)
        self._settled = threading.Condition(self._lock)
        self._flying = 0
        #: The first call refused before it was sent while the tally was under the cap.
        self.refused_call: dict[str, Any] | None = None
        #: The first requests a model host refused for what they said: `{namespace, model, status, message}`.
        self.rejected: list[dict[str, Any]] = []
        self._cap_called = False
        self._fault_called = False
        self._closed = False
        self._stopped = False
        self._result: Any = None
        self._misses: list[dict[str, Any]] = []
        self._unconsumed: list[dict[str, Any]] = []
        self._judge_served = False
        self._last_unconsumed: int | None = None
        self.dropped = 0
        self.conversations_missed = 0
        self.faults: list[dict[str, str]] = []

        self._server = _Server(("127.0.0.1", 0), _Handler)
        self._server.session = self
        self.port: int = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05},
                                        name=f"poisson-labs-gateway-{side}", daemon=True)
        self._thread.start()

    # --- what a job reads ---------------------------------------------------------------------------

    @property
    def environ(self) -> dict[str, str]:
        """The two variables the system's process is started with: the gateway's address and the
        mode. No key's value."""
        return {fmt.GATEWAY_VARIABLE: f"http://127.0.0.1:{self.port}", fmt.MODE_VARIABLE: self.mode}

    @property
    def spent_usd(self) -> str:
        """The tally so far: the sum of the side's ledger lines, as a money string."""
        with self._lock:
            return prices.money(self._spent)

    def stop(self) -> None:
        """The job was stopped: from now on no conversation is opened and no model or tool call
        is answered, sent or held for, so nothing more is spent. A call that waits for room
        under the cap is refused now. A call already on its way keeps its answer and its line
        in the ledger, and a conversation that is open can still be closed, so what it spent
        is kept. The gateway stays up until `close()`."""
        with self._lock:
            self._stop()

    def _stop(self) -> None:
        """`stop`, called with the lock held."""
        self._stopped = True
        self._settled.notify_all()

    def close(self) -> Any:
        """Stop the gateway and write the side's files. A second call returns what the first did
        and does nothing."""
        with self._idle:
            if self._closed:
                return self._result
            self._closed = True
            self._settled.notify_all()
            self._idle.wait_for(lambda: self._busy == 0, timeout=CLOSE_SECONDS)
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(CLOSE_SECONDS)
        with self._lock:
            for episode in self._episodes.values():
                self._after_replay(episode, ended=False)
            self._episodes.clear()
            if self.mode == "record" and self._tapes is not None:
                self._write_manifest()
            if self.mode == "replay" and self._folder is not None:
                self._write_replay()
            if self._one_tape is not None:
                self._result = self._one_tape_report()
            elif self._script is not None:
                self._write_played()
                self._result = self._script.report()
            # A closed gateway forwards nothing more, so it keeps no key: whoever still holds
            # the session holds none of the environment its keys were read from.
            self._environ = {}
            return self._result

    # --- how it starts ------------------------------------------------------------------------------

    def _date(self, given: Any, pinned: Any) -> str:
        """The date the side serves: the one handed in; else, in replay, the recording's
        manifest's; else the setup's `[pin] date`; else today in UTC."""
        if given:
            return str(given)
        if self.mode == "replay":
            beside = self._one_tape.parent if self._one_tape is not None else self._tapes
            manifest = fmt.read_json(beside / fmt.MANIFEST_NAME) if beside is not None else None
            if isinstance(manifest, Mapping) and isinstance(manifest.get("pinned_date"), str):
                return manifest["pinned_date"]
        if pinned:
            return str(pinned)
        return datetime.datetime.now(datetime.timezone.utc).date().isoformat()

    def _recording_name(self) -> str | None:
        """What names the side's recording: `<job>/<side>`, of the job whose tapes these are."""
        if self.mode == "live" or self._one_tape is not None or self._tapes is None:
            return None
        return f"{self._tapes.parent.parent.name}/{self._tapes.name}"

    # --- one request --------------------------------------------------------------------------------

    def answer(self, method: str, target: str, headers: Mapping[str, str], body: bytes) -> _Answer:
        """The answer to one request on the wire."""
        path, _, query = target.partition("?")
        parts = path.split("/")
        if len(parts) < 4 or parts[0] != "" or parts[1] != "p" or _PROC.fullmatch(parts[2]) is None:
            return _refusal("no_route", "The gateway serves /p/<proc>/… and nothing else.")
        proc, where, rest = parts[2], parts[3], parts[4:]
        if where == "episode" and method == "POST" and rest == ["open"]:
            return self._open(proc, body)
        if where == "episode" and method == "POST" and rest == ["close"]:
            return self._close_episode(proc)
        if where in fmt.MODEL_NAMESPACES and method == "POST" and "/".join(rest) in fmt.MODEL_PATHS:
            return self._model_call(proc, where, "/".join(rest), query, headers, body)
        if where == "tool" and rest and rest[0]:
            return self._tool_call(proc, method, rest[0], "/" + "/".join(rest[1:]), query, headers, body)
        return _refusal("no_route", "The gateway's wire names no such path.")

    # --- the open and the close ---------------------------------------------------------------------

    def _open(self, proc: str, body: bytes) -> _Answer:
        try:
            asked = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            asked = None
        if not isinstance(asked, Mapping):
            return _refusal("bad_request", "An episode opens with a JSON object.")
        config_hash, seed, call_cap = asked.get("config_hash"), asked.get("seed"), asked.get("call_cap")
        if not fmt.safe_part(config_hash) or isinstance(seed, bool) or not isinstance(seed, int):
            return _refusal("bad_request", "An episode opens with its config_hash and its seed.")
        if isinstance(call_cap, bool) or not (call_cap is None or isinstance(call_cap, int)):
            return _refusal("bad_request", "call_cap is a whole number or null.")
        scenario = asked.get("scenario")
        with self._lock:
            if self._stopped:
                return _refusal("closed", STOPPED)
            if proc in self._episodes:
                return _refusal("episode_open", "This process already has an episode open.")
            episode = _Episode(config_hash=config_hash, seed=seed, scenario=scenario, call_cap=call_cap,
                               taped=self.mode == "record" and (self._scenarios is None or scenario in self._scenarios))
            if self.mode == "replay":
                try:
                    found = self._find_tape(config_hash, seed)
                except fmt.TapeError as error:
                    return _refusal("tape_refused", str(error))
                if found is None:
                    return _json(404, {"error": {"type": NOT_RECORDED}})
                header, exchanges = found
                episode.tape, episode.used = exchanges, [False] * len(exchanges)
                opening = header.get("opening")
                episode.opening = opening if isinstance(opening, str) else None
            elif self._script is not None:
                episode.cursor = play.Cursor(self._script)
                episode.opening = self._script.opening
            self._episodes[proc] = episode
            return _json(200, {"mode": self.mode, "pinned_date": self.pinned_date, "fork_commit": self._commit,
                               "tape_id": self._tape_id, "model": self._model, "opening": episode.opening})

    def _find_tape(self, config_hash: str, seed: int) -> tuple[dict[str, Any], list[dict[str, Any]]] | None:
        """The tape of a conversation: in a side's folder by its name; for the one-tape replayer
        by its header, whatever the file is called."""
        if self._one_tape is not None:
            header, exchanges = fmt.read_tape(self._one_tape)
            return (header, exchanges) if (header["config_hash"], header["seed"]) == (config_hash, seed) else None
        if self._tapes is None:
            return None
        path = self._tapes / fmt.tape_name(config_hash, seed)
        return fmt.read_tape(path) if path.is_file() else None

    def _close_episode(self, proc: str) -> _Answer:
        with self._lock:
            episode = self._episodes.pop(proc, None)
            if episode is None:
                return _refusal("no_episode", "This process has no episode open.")
            unconsumed = self._after_replay(episode, ended=True)
            whole = episode.cut not in ("cap", "stop") and episode.provider_failed is None
            if self.mode != "replay" and whole and episode.taped:
                self._write_tape(episode)
            # A conversation's line is kept when it ran whole, and also when the cap or a stop cut
            # it off after it spent: its calls are what a later plan knows of the agent's. The line
            # of one that was cut off says so, and no price is made from it. One a provider failed
            # keeps none.
            if self.mode != "replay" and episode.provider_failed is None and (whole or episode.cost > 0):
                if self._folder is not None:
                    fmt.append_line(self._folder / fmt.CONVERSATIONS_NAME, {
                        "side": self.side, "scenario": episode.scenario, "config_hash": episode.config_hash,
                        "seed": episode.seed, "calls": episode.model_calls,
                        # What a later plan needs to know whether this conversation still measures
                        # what it would run: the models, the scenario as it was, the commit, the time.
                        "agent_model": self._model, "user_model": self._line_user, "judge_model": list(self._line_judges),
                        "scenario_sha256": self._digests.get(episode.scenario) if isinstance(episode.scenario, str) else None,
                        "commit": self._commit, "at": _now(),
                        **({} if episode.cut is None else {"cut": {
                            "how": episode.cut, **({"limit": episode.call_cap} if episode.cut == "call_limit" else {})}})})
            report: dict[str, Any] = {
                "misses": len(episode.misses), "unconsumed": unconsumed, "capped": episode.capped,
                "call_capped": episode.call_capped, "calls_by_ns": dict(episode.calls),
                "cost_usd": prices.money(episode.cost), "abandoned": 0, "tool_calls": dict(episode.tools),
                "tokens_by_ns": {ns: dict(tokens) for ns, tokens in episode.tokens.items()}, "tool_urls": []}
            if episode.provider_failed is not None:
                # One more key, and only for a conversation a provider failed: every other
                # close report holds the published keys and no other.
                report["provider_failed"] = episode.provider_failed
            # The conversation whose call brought the tally to the cap has now closed, with its
            # line and its tape kept: the cap stop comes here unless a refusal already made it.
            then = self._cap_stop() if episode.reached_cap else ()
            return _Answer(200, "application/json", json.dumps(report).encode("utf-8"), then)

    def _after_replay(self, episode: _Episode, *, ended: bool) -> int:
        """Keep a replayed conversation's misses, and for one that ended its exchanges never
        asked for; the count of those."""
        if episode.tape is None:
            return 0
        self._misses.extend(episode.misses)
        if episode.misses:
            self.conversations_missed += 1
        left = [exchange for exchange, used in zip(episode.tape, episode.used) if not used]
        self._last_unconsumed = len(left)
        if ended:
            self._unconsumed.extend({"side": self.side, "ordinal": exchange["ordinal"], "namespace": exchange["namespace"]} for exchange in left)
        return len(left)

    # --- a model call -------------------------------------------------------------------------------

    def _admit(self, proc: str, namespace: str) -> tuple[_Episode | None, _Answer | None]:
        """The open episode a request belongs to, or the refusal it gets: no episode, the cap
        reached, or the agent's call past the episode's call cap."""
        episode = self._episodes.get(proc)
        if self._stopped:
            if episode is not None:
                episode.cut_off("stop")
            return None, _refusal("closed", STOPPED)
        if episode is None:
            return None, _refusal("no_episode", "This process has no episode open.")
        if self.mode != "replay" and self._cap is not None and self._spent >= self._cap:
            episode.capped = True
            episode.cut_off("cap")
            return None, _refusal("cap", "The run reached its spending cap; no further request is answered.", self._cap_stop())
        if namespace == "agent" and episode.call_cap is not None:
            if episode.agent_admitted >= episode.call_cap:
                episode.call_capped = True
                episode.cut_off("call_limit")
                return None, _refusal("call_cap", f"The agent's call is past the episode's call cap of {episode.call_cap}.")
            episode.agent_admitted += 1
        return episode, None

    def _cap_stop(self) -> tuple[Callable[[], Any], ...]:
        """What to call to stop the job at its cap: `on_cap`, the first time, and nothing after.
        Called with the lock held; the callback itself runs once the answer is sent."""
        if self._cap_called:
            return ()
        self._cap_called = True
        return () if self._on_cap is None else (self._on_cap,)

    def _reserve(self, episode: _Episode, namespace: str, model: str | None, request_bytes: int, doc: Any,
                 row: Mapping[str, Any], retention: str | None = None,
                 path: str = prices.CHAT_COMPLETIONS) -> tuple[Decimal | None, _Answer | None]:
        """Hold a call's worst case against the cap before it is sent, or refuse it: every byte
        of the request as an input token and its output limit as output, at the row's dearest
        rates (for an OpenAI call, its cache-write rate for `retention` among them). The limit
        is read from the fields the call's own endpoint (`path`) takes, and counts once for
        each answer the request asks for. A call that names no output limit is held at the most
        its model can answer, the row's `max_output_tokens`; on a row without one it holds all
        that is left, so no other call leaves while it is on its way. An image, a file or a
        document in the request is held at the most it can be billed, whatever its bytes
        (`prices.call_hold`).

        A call whose hold does not fit what is left waits while other calls of the session are
        on their way, and is looked at again each time one settles. It is refused only when it
        does not fit with none on its way, or after `WAIT_SECONDS`. Nothing is sent and nothing
        is held for a call that waits. Called with the lock held."""
        assert self._cap is not None
        limit = prices.output_limit(doc, path)
        most = prices.max_output(row)
        wanted = prices.call_hold(request_bytes, doc, path, row, retention)
        until = time.monotonic() + WAIT_SECONDS
        waited = False
        while True:
            left = self._cap - self._spent - self._reserved
            if self._stopped:
                # The job was stopped while this call waited for room: it is not sent.
                episode.cut_off("stop")
                return None, _refusal("closed", STOPPED)
            if left > 0 and (wanted is None or wanted <= left):
                break
            remaining = until - time.monotonic()
            if self._flying == 0 or self._closed or remaining <= 0:
                episode.capped = True
                episode.cut_off("cap")
                if self.refused_call is None and wanted is not None and self._spent < self._cap:
                    self.refused_call = {
                        "namespace": namespace, "model": model, "output_limit": limit, "max_output_tokens": most,
                        "held_usd": prices.money(wanted), "left_usd": prices.money(max(left, Decimal(0))), "waited": waited,
                        **({"max_output_from": "table"} if row.get("from_file") is True else {})}
                return None, _refusal("cap", "The call's worst case would pass what is left of the run's spending cap; it was not sent.",
                                      self._cap_stop())
            waited = True
            self._settled.wait(remaining)
        held_now = left if wanted is None else wanted
        self._reserved += held_now
        self._flying += 1
        return held_now, None

    def _settle(self, reserved: Decimal | None) -> None:
        """Give back what was held for a call that has its answer or never reached its host, and
        wake the calls that wait for room. Called with the lock held."""
        if reserved is not None:
            self._reserved -= reserved
            self._flying -= 1
            self._settled.notify_all()

    def _rejected(self, namespace: str, model: str | None, status: int, content_type: str | None, answer: bytes) -> None:
        """Keep why a model host refused a request for what it said: the host's own message, on
        one line and cut short. A message that holds the value of a key the run uses is not
        kept. Called with the lock held."""
        if status not in REJECTED or len(self.rejected) >= 8:
            return
        message: str | None = None
        try:
            error = json.loads(answer.decode("utf-8")).get("error")
            found = error.get("message") if isinstance(error, Mapping) else error
            message = " ".join(found.split())[:REJECTED_CHARS] if isinstance(found, str) and found.strip() else None
        except (ValueError, UnicodeDecodeError, AttributeError):
            message = None
        if message is not None:
            values = [value for value in (self._environ.get(row.env) for row in self._rows.values()) if value]
            if any(value in message for value in values) or fmt.PLACEHOLDER in message:
                message = None
        self.rejected.append({"namespace": namespace, "model": model, "status": status, "message": message})

    def _model_call(self, proc: str, namespace: str, path: str, query: str, headers: Mapping[str, str], body: bytes) -> _Answer:
        with self._lock:
            episode, refused = self._admit(proc, namespace)
        if episode is None:
            return refused  # type: ignore[return-value]
        is_json, doc = fmt.parsed_body(body)
        changed = False
        if is_json and isinstance(doc, dict):
            if namespace == "agent" and self._swap is not None and doc.get("model") != self._swap:
                doc = {**doc, "model": self._swap}
                changed = True
            doc, stripped = _without_placeholder(doc)
            changed = changed or stripped
        recorded = _dumped(doc) if changed else body
        key = fmt.request_key(namespace, "POST", path, recorded)
        model = doc.get("model") if is_json and isinstance(doc, dict) and isinstance(doc.get("model"), str) else None
        if self.mode == "replay":
            return self._from_tape(episode, namespace, key, before=_key_before_the_limit(namespace, path, doc))
        if namespace == "user" and episode.cursor is not None:
            with self._lock:
                text = episode.cursor.next_turn()
                said = play.customer_answer(path, model, text, episode.requests)
                self._keep(episode, namespace, key, "POST", path, recorded, 200, "application/json", said, None, "0")
            return _Answer(200, "application/json", said)

        local = namespace == "agent" and self._local is not None
        provider = "anthropic" if path == "v1/messages" else "openai"
        row = None if local else prices.price_row(model, prices.rows_for(self._model_table), provider=provider)
        # OpenAI's reply does not count its cache writes apart from its prompt tokens: the call is
        # held and billed with its uncached prompt tokens at the write rate of the longest
        # retention it asked, for the whole request or at any part's breakpoint.
        retention = prices.retention_of(doc if is_json else None) if provider == "openai" and not local else None
        if not local:
            # A body that names one field twice is read here by one of its values and sent with
            # both, and the provider may read the other: a tier, a tool or an output limit the
            # hold did not count. Such a call is not sent.
            repeated = fmt.repeated_names(body) if is_json else []
            if repeated:
                named = ", ".join(f"`{name[:64]}`" for name in repeated[:8])
                return self._fault("bad_request", ", ".join(name[:64] for name in repeated[:8]), REPEATED_NAME.format(named=named))
            # A tool the provider runs (a server tool, a remote MCP server, a web search) can
            # call the model again and bill fees of its own, which no hold read from the
            # request bounds: such a call is not sent, so the cap stays a hard stop.
            named = prices.provider_tools(doc if is_json else None, path)
            if named:
                return self._fault("provider_tool", ", ".join(named), PROVIDER_TOOL.format(named=", ".join(named)))
            # A tier billed above the standard rates (a faster mode, a single region) bills
            # every token at more than the table's row, which is all a hold is made from.
            tiers = prices.billing_tiers(doc if is_json else None, path)
            if tiers:
                return self._fault("billing_tier", ", ".join(tiers), BILLING_TIER.format(named=", ".join(tiers)))
        if not local and row is None:
            return self._cannot_price(episode, model)
        if local:
            base, host = self._local, None
        else:
            host = self._rows.get(provider)
            if host is None or host.url is None:
                return self._fault("no_host", provider, f"The setup has no [[hosts]] row named {provider}.")
            base = host.url
        tail = path[3:] if base.endswith("/v1") and path.startswith("v1/") else path  # type: ignore[union-attr]
        pieces = [piece for piece in query.split("&") if piece and fmt.PLACEHOLDER not in unquote_plus(piece)]
        sent_headers = self._forwarded_headers(headers)
        # The forwarded copy of a streamed OpenAI-shaped request asks for its usage, whatever the
        # caller sent: without it the stream reports no tokens. The recorded request is the caller's.
        sent_doc, sent_body = (doc if is_json else None), recorded
        if is_json and isinstance(doc, dict) and path == "v1/chat/completions" and doc.get("stream") is True:
            options = doc.get("stream_options")
            if not (isinstance(options, Mapping) and options.get("include_usage") is True):
                sent_doc = {**doc, "stream_options": {**(options if isinstance(options, Mapping) else {}), "include_usage": True}}
                sent_body = _dumped(sent_doc)
        if host is not None:
            credential = self._credential(host)
            if credential is None:
                return self._no_key(host)
            sent_body = self._place(host, credential, sent_headers, pieces, sent_doc, sent_body)
            del credential
        url = f"{base}/{tail}" + (f"?{'&'.join(pieces)}" if pieces else "")
        reserved: Decimal | None = None
        if not local:
            with self._lock:
                reserved, refused = self._reserve(episode, namespace, model, len(recorded), doc if is_json else None, row, retention, path)  # type: ignore[arg-type]
            if reserved is None:
                del sent_headers, sent_body, url, pieces
                return refused  # type: ignore[return-value]
        try:
            status, content_type, answer = _send(url, "POST", sent_headers, sent_body)
        except (OSError, http.client.HTTPException) as error:
            self._release(reserved)
            named = provider if host is not None else "local"
            if namespace == "agent":
                self._provider_failed(episode, f"the agent's model host {named} did not answer: {type(error).__name__}")
            return self._fault("upstream", named, f"The model host did not answer: {type(error).__name__}.")
        finally:
            del sent_headers, sent_body, url, pieces
        if namespace == "agent" and (status == 429 or status >= 500):
            self._provider_failed(episode, f"the agent's model host {provider if host is not None else 'local'} answered HTTP {status}")
        usage = _usage_of(content_type, answer)
        counted_whole = False
        if local:
            cost: Decimal | None = Decimal(0)
        elif 200 <= status < 300:
            cost = prices.cost(usage, row, retention)
            if cost is None:
                # An answered call that reports no usage was still paid for: it counts at what
                # was held for it, the most it can have cost.
                cost, counted_whole = reserved, True
        else:
            cost = Decimal(0)
        then: tuple[Callable[[], Any], ...] = ()
        with self._lock:
            self._settle(reserved)
            if not local:
                self._rejected(namespace, model, status, content_type, answer)
            ordinal = self._keep(episode, namespace, key, "POST", path, recorded, status, content_type, answer, usage, prices.money(cost))
            tokens = prices.usage_tokens(usage) or (0, 0, 0, 0)
            held = episode.tokens.setdefault(namespace, {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0})
            held["input_tokens"] += tokens[0]
            held["cached_input_tokens"] += tokens[1]
            held["output_tokens"] += tokens[2]
            # A call the local model server answered is marked: it cost nothing, and no price row names its model.
            # A call that asked for 12-hour retention says so, so its line is priced as it was billed.
            # The output limit the request named (`null` for none) is kept with the call, and
            # the input tokens it was held at (its bytes, what its images and other unsized
            # parts are held at, and the tokens its tools add): a later plan reads both to know
            # what one call of this agent holds against a cap.
            episode.model_calls.append({"namespace": namespace, "model": model, "usage": usage,
                                        "output_limit": prices.output_limit(doc if is_json else None, path),
                                        "input_held": len(recorded) + prices.media_tokens(*prices.media_parts(doc if is_json else None), row)
                                        + prices.tool_tokens(doc if is_json else None, path),
                                        **({"local": True} if local else {}),
                                        **({"cache_retention": "12h"} if retention == "12h" else {}),
                                        **({"usage": None, "counted_usd": prices.money(cost)} if counted_whole else {})})
            if not local:
                episode.cost += cost
                self._spent += cost
                if self._folder is not None:
                    fmt.append_line(self._folder / fmt.LEDGER_NAME, {
                        "side": self.side, "ordinal": ordinal, "namespace": namespace, "model": model,
                        "input_tokens": tokens[0], "cached_input_tokens": tokens[1], "output_tokens": tokens[2],
                        "cost_usd": prices.money(cost), "at": _now()})
                if self._cap is not None and self._spent >= self._cap:
                    # This call brought the tally to the cap. Its conversation is let finish, so
                    # its line and its tape are kept: the stop comes at its close, or at the
                    # first request refused at the cap, whichever is first.
                    episode.reached_cap = True
        return _Answer(status, content_type, answer, then)

    def _release(self, reserved: Decimal | None) -> None:
        """Give back what was held for a call that never reached its host."""
        with self._lock:
            self._settle(reserved)

    def _provider_failed(self, episode: _Episode, reason: str) -> None:
        """Keep why the agent's provider failed a call of this conversation: an answer of 429 or
        5xx, or no answer at all. The first failure is the reason. The conversation is then the
        harness's to leave out: it keeps no tape, and its close says why. The answer still goes
        back to the app as it came, and the gateway asks nothing twice."""
        with self._lock:
            if episode.provider_failed is None:
                episode.provider_failed = reason

    def _cannot_price(self, episode: _Episode, model: str | None) -> _Answer:
        """Refuse a call the price table cannot price, and tell the job once. A job that is told
        fails, so nothing more is sent for it from here on, without waiting for it to say so."""
        then: tuple[Callable[[], Any], ...] = ()
        with self._lock:
            self.faults.append({"type": "cannot_price", "name": str(model)})
            if not self._fault_called:
                self._fault_called = True
                on_fault = self._on_fault
                if on_fault is not None:
                    self._stop()
                    episode.cut_off("stop")
                    then = (lambda: on_fault("cannot_price", model),)
        return _refusal("cannot_price", f"The price table (version {prices.prices_version()}) cannot price this call "
                                        f"for the model {model}: no row for it, or an answer with no usage.", then)

    def _fault(self, word: str, name: str, message: str) -> _Answer:
        """Refuse a request for a reason that is the run's own, and keep its name for the job's
        log: a host, a variable. Never a value."""
        with self._lock:
            self.faults.append({"type": word, "name": name})
        return _refusal(word, message)

    # --- a tool call --------------------------------------------------------------------------------

    def _tool_call(self, proc: str, method: str, name: str, path: str, query: str, headers: Mapping[str, str], body: bytes) -> _Answer:
        with self._lock:
            episode, refused = self._admit(proc, "tool")
        if episode is None:
            return refused  # type: ignore[return-value]
        host = self._rows.get(name)
        if host is None or name in MODEL_HOSTS:
            return self._fault("no_host", name, f"The setup has no [[hosts]] row for the tool host {name}.")
        pieces = []
        for piece in query.split("&") if query else []:
            field_name = unquote_plus(piece.partition("=")[0])
            if (host.location == "query" and field_name == host.field) or fmt.PLACEHOLDER in unquote_plus(piece):
                continue
            pieces.append(piece)
        recorded_path = name + path + (f"?{'&'.join(pieces)}" if pieces else "")
        is_json, doc = fmt.parsed_body(body) if body else (False, None)
        doc, changed = _without_placeholder(doc, host.field if host.location == "body" else None) if is_json else (doc, False)
        recorded = _dumped(doc) if changed else body
        key = fmt.request_key("tool", method, recorded_path, recorded)
        if self.mode == "replay":
            return self._from_tape(episode, "tool", key, tool=name)
        if episode.cursor is not None:
            with self._lock:
                call = episode.cursor.tool(path, recorded)
                if call is not None:
                    status, content_type, said = play.tool_answer(call)
                    self._keep(episode, "tool", key, method, recorded_path, recorded, status, content_type, said, None, None)
                    episode.tools[name] = episode.tools.get(name, 0) + 1
                    return _Answer(status, content_type, said)
        if host.url is None:
            return self._fault("no_host", name, f"The tool host {name} has no address.")
        credential = self._credential(host)
        if credential is None:
            return self._no_key(host)
        sent_headers = self._forwarded_headers(headers)
        sent_body = self._place(host, credential, sent_headers, pieces, doc if is_json else None, recorded)
        del credential
        url = host.url + path + (f"?{'&'.join(pieces)}" if pieces else "")
        try:
            status, content_type, answer = _send(url, method, sent_headers, sent_body)
        except (OSError, http.client.HTTPException) as error:
            return self._fault("upstream", name, f"The tool host {name} did not answer: {type(error).__name__}.")
        finally:
            del sent_headers, sent_body, url, pieces
        with self._lock:
            self._keep(episode, "tool", key, method, recorded_path, recorded, status, content_type, answer, None, None)
            episode.tools[name] = episode.tools.get(name, 0) + 1
            if episode.cursor is not None:
                episode.cursor.script.forwarded += 1
        return _Answer(status, content_type, answer)

    # --- keys, read at the forward and kept nowhere -------------------------------------------------

    def _foreign(self, host: _Row) -> bool:
        """Whether a host row names a key that is another host's to receive: a provider's key
        goes to that provider's own host and nowhere else. A provider's key variables are its
        well-known one and the one its own row names; a tool host's row, or another provider's
        row, that names either is given nothing."""
        for provider, known in PROVIDER_KEY_VARIABLES.items():
            if provider == host.name:
                continue
            own = self._rows.get(provider)
            if host.env == known or (own is not None and host.env == own.env):
                return True
        return False

    def _credential(self, host: _Row) -> str | None:
        """A host row's credential as its `format` writes it, the key read from the run's
        environment now; `None` when the variable is not set, and for a row that names a key
        that is another host's to receive."""
        if self._foreign(host) or host.name in self._withheld:
            return None
        value = self._environ.get(host.env)
        if not value:
            return None
        return host.format.replace("{key}", value)

    def _no_key(self, host: _Row) -> _Answer:
        """Refuse a request that has no key to carry: the row's variable is not set, or names a
        key that is another host's. The variable is named, never a value."""
        if self._foreign(host):
            return self._fault("no_key", host.env, f"[[hosts]] {host.name}: a provider's key goes only to that provider's own host.")
        if host.name in self._withheld:
            name, url, env = self._withheld[host.name]
            return self._fault("no_key", host.env, NOT_AGREED.format(name=name, env=env, url=url))
        return self._fault("no_key", host.env, f"The key variable {host.env} is not set in the run's environment.")

    @staticmethod
    def _forwarded_headers(headers: Mapping[str, str]) -> dict[str, str]:
        """The client's headers as they go on: none that belongs to the connection, and none
        that carries the placeholder."""
        return {name: value for name, value in headers.items()
                if name.lower() not in _HOP and fmt.PLACEHOLDER not in value}

    @staticmethod
    def _place(host: _Row, credential: str, headers: dict[str, str], pieces: list[str], doc: Any, recorded: bytes) -> bytes:
        """Put a credential where its host row says, in the forwarded copy alone: a header, a
        query parameter, or a field of a JSON body. Gives the body to send."""
        if host.location == "header":
            for name in [name for name in headers if name.lower() == host.field.lower()]:
                del headers[name]
            headers[host.field] = credential
        elif host.location == "query":
            pieces.append(f"{quote(host.field, safe='')}={quote(credential, safe='')}")
        elif host.location == "body" and isinstance(doc, dict):
            return _dumped({host.field: credential, **doc})
        return recorded

    # --- the exchanges of a conversation ------------------------------------------------------------

    def _keep(self, episode: _Episode, namespace: str, key: str, method: str, path: str, request: bytes, status: int,
              content_type: str | None, response: bytes, usage: Any, cost: str | None) -> int:
        """Count one answered request in its conversation, and keep it for the tape when the
        conversation is taped. Gives its ordinal."""
        ordinal = episode.requests
        episode.requests += 1
        occurrence = episode.seen.get(key, 0)
        episode.seen[key] = occurrence + 1
        episode.calls[namespace] = episode.calls.get(namespace, 0) + 1
        if episode.taped:
            episode.exchanges.append({
                "ordinal": ordinal, "namespace": namespace, "key": key, "occurrence": occurrence, "method": method,
                "path": path, "request_body": fmt.b64(request), "status": status, "content_type": content_type,
                "response_body": fmt.b64(response), "usage": usage, "cost_usd": cost})
        return ordinal

    def _from_tape(self, episode: _Episode, namespace: str, key: str, tool: str | None = None, before: str | None = None) -> _Answer:
        """Answer a request from its conversation's tape: the next exchange with the same key
        that was not yet given. A request with none is a miss, and is never forwarded. `before`
        is the key the request had in a recording made before the harness named its output
        limit, looked for when the tape holds none under `key`."""
        with self._lock:
            ordinal = episode.requests
            episode.requests += 1
            tape = episode.tape or []
            for wanted, index, exchange in ((wanted, *held) for wanted in (key, before) if wanted for held in enumerate(tape)):
                if not episode.used[index] and exchange["key"] == wanted and exchange["namespace"] == namespace:
                    episode.used[index] = True
                    episode.calls[namespace] = episode.calls.get(namespace, 0) + 1
                    if tool is not None:
                        episode.tools[tool] = episode.tools.get(tool, 0) + 1
                    if namespace == "judge":
                        self._judge_served = True
                    return _Answer(int(exchange["status"]), exchange["content_type"], fmt.unb64(exchange["response_body"]))
            episode.misses.append({"side": self.side, "ordinal": ordinal, "namespace": namespace})
            return _refusal("tape_miss", "The conversation's tape holds no exchange for this request; it is never asked live.")

    def _write_tape(self, episode: _Episode) -> None:
        """Write a closed conversation's tape, unless it would hold the value of a key the run
        uses: then nothing is written, and the drop is counted."""
        if self._tapes is None:
            return
        header: dict[str, Any] = {"config_hash": episode.config_hash, "seed": episode.seed, "scenario": episode.scenario,
                                  "outcome": None, "t": None, "fingerprint": None}
        if episode.cursor is not None:
            header["opening"] = episode.opening
        path = self._tapes / fmt.tape_name(episode.config_hash, episode.seed)
        if self._holds_a_key(header, episode.exchanges):
            self.dropped += 1
            try:
                path.unlink()
            except OSError:
                pass
            return
        fmt.write_tape(path, header, episode.exchanges)

    def _holds_a_key(self, header: Mapping[str, Any], exchanges: list[dict[str, Any]]) -> bool:
        """Whether a tape's lines, or either body of any of its exchanges, hold the value of a
        key variable a host row names. The values are read now and kept nowhere."""
        names = {row.env for row in self._rows.values()}
        values = [value.encode("utf-8") for value in (self._environ.get(name) for name in names) if value]
        if not values:
            return False
        held = [json.dumps(header).encode("utf-8"), json.dumps(header, ensure_ascii=False).encode("utf-8", "surrogatepass")]
        for exchange in exchanges:
            held += [json.dumps(exchange).encode("utf-8"), fmt.unb64(exchange["request_body"]), fmt.unb64(exchange["response_body"])]
        return any(value in piece for value in values for piece in held)

    # --- the side's files, at its close -------------------------------------------------------------

    def _write_manifest(self) -> None:
        """The side's `manifest.json`, holding what the gateway knows: no Prove run yet, and each
        tape's digest as it was closed. `model` is the setup's requested model, before any swap,
        and `model_map` names the swap; `price_row` is the row of the model the agent's calls
        were priced at: the arm's on a model arm, the requested model's otherwise (a local arm's
        calls cost nothing and have no row)."""
        assert self._tapes is not None
        row = prices.price_row(self._requested if self._local is not None else self._model, prices.rows_for(self._model_table))
        tapes = [{"file": tape.name, "sha256": fmt.sha256_of(tape), "bytes": tape.stat().st_size} for tape in fmt.tapes_in(self._tapes)]
        version = prices.prices_version()
        fmt.write_json(self._tapes / fmt.MANIFEST_NAME, {
            "app": self._app, "fork_repo": self._system_id, "fork_commit": self._commit, "patches_sha256": None,
            "wrapper_version": version, "harness_version": version, "model": self._requested,
            "model_map": {} if self._swap is None else {self._requested: self._swap}, "user_model": self._user_model,
            "prices_version": version, "price_row": prices.published_row(row), "prove_run_ids": [], "run_salt": None,
            "run": self._tapes.parent.parent.name, "pinned_date": self.pinned_date, "template_constants": None,
            "created_at": _now(), "tapes": tapes})

    def _write_replay(self) -> None:
        """This side's entries into the job's `replay.json`, another side's kept."""
        assert self._folder is not None
        path = self._folder / fmt.REPLAY_NAME
        held = fmt.read_json(path)
        held = held if isinstance(held, Mapping) and held.get("schema") == fmt.REPLAY_SCHEMA else {}

        def others(key: str) -> list[Any]:
            return [entry for entry in held.get(key) or [] if isinstance(entry, Mapping) and entry.get("side") != self.side]

        fmt.write_json(path, {
            "schema": fmt.REPLAY_SCHEMA, "misses": [*others("misses"), *self._misses],
            "unconsumed": [*others("unconsumed"), *self._unconsumed],
            "judge_served": bool(self._judge_served or held.get("judge_served")), "unfaithful": held.get("unfaithful")})

    def _write_played(self) -> None:
        """This side's counts into the job's `played.json`: its four keys for one recorded side;
        with a second, each side's counts under `sides`, the top level being side `new`'s, or
        the side closed last where none is named `new`."""
        assert self._script is not None
        if self._folder is None:
            return
        path = self._folder / fmt.PLAYED_NAME
        mine = self._script.counts()
        held = fmt.read_json(path)
        sides: dict[str, Any] = {}
        if isinstance(held, Mapping) and held.get("schema") == fmt.PLAYED_SCHEMA and held.get("case") == self._script.case:
            if isinstance(held.get("sides"), Mapping):
                sides = {name: counts for name, counts in held["sides"].items() if name != self.side}
            else:
                recorded = self._folder / "tapes"
                names = sorted(p.name for p in recorded.iterdir() if p.is_dir() and p.name != self.side) if recorded.is_dir() else []
                if names:
                    earliest = min(names, key=lambda name: (_made(recorded / name / fmt.MANIFEST_NAME), name))
                    sides = {earliest: {"turns": held.get("turns"), "tool_calls": held.get("tool_calls")}}
        document: dict[str, Any] = {"schema": fmt.PLAYED_SCHEMA, "case": self._script.case}
        if not sides:
            document.update(mine)
        else:
            sides[self.side] = mine
            document.update(sides["new"] if "new" in sides else mine)
            document["sides"] = sides
        fmt.write_json(path, document)

    def _one_tape_report(self) -> dict[str, Any]:
        """What the one-tape replayer's `close()` returns."""
        unconsumed = self._last_unconsumed
        if unconsumed is None:
            try:
                unconsumed = len(fmt.read_tape(self._one_tape)[1])  # type: ignore[arg-type]
            except fmt.TapeError:
                unconsumed = 0
        return {"misses": [{"ordinal": miss["ordinal"], "namespace": miss["namespace"]} for miss in self._misses],
                "unconsumed": unconsumed, "judge_served": self._judge_served}

    # --- requests on their way ----------------------------------------------------------------------

    def enter(self) -> bool:
        """Count a request in. False once the session is closed: a connection left open from
        before the close gets one refusal and is then shut."""
        with self._idle:
            if self._closed:
                return False
            self._busy += 1
            return True

    def leave(self) -> None:
        with self._idle:
            self._busy -= 1
            self._idle.notify_all()


def _made(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return float("inf")


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    session: Session


class _Handler(BaseHTTPRequestHandler):
    """One connection of the system's process. It keeps no log and prints nothing."""

    protocol_version = "HTTP/1.1"
    #: Each piece of an answer is sent when it is written. A conversation keeps one connection
    #: open for all its calls, and an answer goes out as two small writes, its head and its
    #: body: left to wait, the second is held on Linux until the reader acknowledges the first,
    #: about 40 ms later, on every call.
    disable_nagle_algorithm = True
    server: _Server

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return None

    def finish(self) -> None:
        try:
            super().finish()
        except OSError:
            pass

    def _body(self) -> bytes:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            out = b""
            while True:
                size = int(self.rfile.readline().split(b";", 1)[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline().strip():
                        pass
                    return out
                out += self.rfile.read(size)
                self.rfile.readline()
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length > 0 else b""

    def _serve(self) -> None:
        session = self.server.session
        try:
            body = self._body()
        except (ValueError, OSError):
            self.close_connection = True
            return
        if not session.enter():
            answer = _refusal("closed", "The gateway's session is closed.")
            self.close_connection = True
        else:
            try:
                answer = session.answer(self.command, self.path, {name: value for name, value in self.headers.items()}, body)
            finally:
                session.leave()
        try:
            self.send_response(answer.status)
            if answer.content_type is not None:
                self.send_header("Content-Type", answer.content_type)
            self.send_header("Content-Length", str(len(answer.body)))
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(answer.body)
            self.wfile.flush()
        except OSError:
            self.close_connection = True
        finally:
            for call in answer.then:
                try:
                    call()
                except Exception:  # noqa: BLE001, S110 - a job's own callback must not end the connection's thread
                    pass

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _serve


def gateway(*, mode: str, folder: str | os.PathLike[str], side: str, scenarios: Any = None, environ: Mapping[str, str],
            cap_usd: Any = None, script: Mapping[str, Any] | None = None, tapes: str | os.PathLike[str] | None = None,
            model: str | None = None, local: str | None = None, commit: str | None = None, pinned_date: Any = None,
            on_cap: Callable[[], Any] | None = None, on_fault: Callable[..., Any] | None = None,
            user_model: Any = _SETUPS, judge_model: Any = _SETUPS, scenario_sha256: Mapping[str, str] | None = None) -> Session:
    """Start one side's gateway on `127.0.0.1` and give its session.

    `mode` is `record`, `live` or `replay`. `folder` is the job's folder, where the session
    writes `ledger.jsonl`, `conversations.jsonl`, `replay.json` and `played.json`; `side` names
    the side, whose tapes are in `<folder>/tapes/<side>/`. `environ` is the environment the job
    built for the system's process: the setup's path is read from `POISSON_LABS_SETUP` in it
    (`ValueError` without it), and each key is read from it at the moment a request is
    forwarded. `scenarios` names the scenarios whose conversations are taped (`None`: every
    one). `cap_usd` is the spending cap, a money string: in `live` and `record` a finite amount of
    zero or more (`ValueError` otherwise), each call's worst case being held against it before
    the call is sent; a call that does not fit waits for the session's calls on their way before
    it is refused. The session's `refused_call` is the first call refused before it was sent while
    the tally was under the cap, and `rejected` the requests a model host refused for what they said. `script` is a production case's script,
    which turns on the played customer and production's tool answers.

    `tapes` is the side folder a replay plays from, where it is another job's. `model` is the
    arm's model, written into every `agent` request. `local` is a local model server's loopback
    address, where the `agent` requests then go, with no key and at no cost. `commit` is the
    commit the run read; without it, the commit the setup's folder stands on. `pinned_date` is
    the date every conversation opens on. `on_cap()` is called once, when a request is first refused
    at the cap or when the conversation whose call reached the cap closes, and `on_fault("cannot_price", model)` once when a call cannot be priced:
    a session with an `on_fault` answers no call after that one.

    `user_model` and `judge_model` are the simulated customer's model and the judges' models
    each conversation's line is to name; without them, the setup's own. `scenario_sha256` gives
    each scenario's digest by its id, which the line of a conversation of that scenario carries.
    """
    return Session(mode=mode, folder=Path(folder), side=side, scenarios=scenarios, environ=environ, cap_usd=cap_usd,
                   script=script, tapes=None if tapes is None else Path(tapes), model=model, local=local, commit=commit,
                   pinned_date=pinned_date, on_cap=on_cap, on_fault=on_fault, user_model=user_model, judge_model=judge_model,
                   scenario_sha256=scenario_sha256)


def replay(tape: str | os.PathLike[str]) -> Session:
    """A replay session over one tape.

    It serves an `episode/open` whose `config_hash` and `seed` equal the tape's header's,
    whatever the file is called, and answers any other open as not recorded. The setup's path is
    read from `POISSON_LABS_SETUP` in this process's environment. It holds no upstream address
    and writes nothing. Its `close()` returns
    `{"misses": [{"ordinal", "namespace"}], "unconsumed": <count>, "judge_served": <bool>}`.
    """
    path = Path(tape)
    return Session(mode="replay", folder=None, side="new", scenarios=None, environ=os.environ, cap_usd=None, script=None,
                   tapes=None, model=None, local=None, commit=None, pinned_date=None, on_cap=None, on_fault=None, one_tape=path)
