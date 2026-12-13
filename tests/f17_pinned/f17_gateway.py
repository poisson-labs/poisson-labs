"""Stand-ins for what F17 needs of others' and has not got yet, all on the loopback address:

- **the hosts** a system calls: its model's provider, the simulated customer's provider, a tool
  server and a judge, each writing down every request it receives, headers included; and a
  stranger, a listener nothing should ever connect to;
- **the gateway**, a stand-in for the open recorder and replayer: one loopback HTTP server that
  records a conversation's exchanges to a tape in demo-stack's format, or replays one. In record
  mode it can play a production case's customer turns and answer tool calls from production's
  own results, and it reports both;
- **the recorder**, behind the seam `poisson_labs.server.engines.recorder`:
  `can_record(folder)`, `record(*, tapes, scenarios, environ, cap_usd=None, script=None)`, with
  `script` a production case's customer turns and tool results;
- **the replayer**, behind the seam `poisson_labs.pinned.engines.replayer`: `replay(tape)`.

A system is pointed at the gateway by a base-address variable for each client. The stand-in system (`f17_support.SIM`) reads four:

    OPENAI_BASE_URL      its model          namespace `agent`
    ANTHROPIC_BASE_URL   the customer       namespace `user`
    CS_TOOLS_BASE_URL    its tools          namespace `tool`
    CS_JUDGE_BASE_URL    a judge            namespace `judge`

STAND-IN, between the stand-in Prove and this gateway only: which conversation is being recorded
is said by `POST /__begin` and `POST /__end` to the address in `POISSON_F17_GATEWAY`. The real
recorder's own way is F11's published wire, which the tests marked `wire` hold against F11's
own recorder and replayer (`f17_rollout.py`, `World(recorder="build")`).

Standard library only. It shares no code with any build.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import socket
import threading
import urllib.error
import urllib.request
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import parse_qsl, urlencode, urlsplit

#: A namespace's base-address variable.
CLIENTS = {"agent": "OPENAI_BASE_URL", "user": "ANTHROPIC_BASE_URL", "tool": "CS_TOOLS_BASE_URL", "judge": "CS_JUDGE_BASE_URL"}
CONTROL = "POISSON_F17_GATEWAY"
#: Query parameters that carry a credential, never recorded.
QUERY_CREDENTIALS = ("api_key", "key", "token", "access_token")
HEADER_KEYS = ("config_hash", "seed", "scenario", "outcome", "t", "fingerprint")
EXCHANGE_KEYS = ("ordinal", "namespace", "key", "occurrence", "method", "path", "request_body", "status", "content_type",
                 "response_body", "usage", "cost_usd")
NAME = "f17-stand-in-gateway"
VERSION = "0"


# ---------------------------------------------------------------- a small server

class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _serve(handle: Callable[[str, str, dict[str, str], bytes], tuple[int, str, bytes]], name: str) -> _Server:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:
            return

        def _one(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            try:
                status, kind, answer = handle(self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, body)
            except Exception as exc:  # noqa: BLE001 - a stand-in answers, whatever went wrong inside it
                status, kind, answer = 500, "application/json", json.dumps({"error": f"stand-in: {exc!r}"}).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(answer)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(answer)
            self.close_connection = True

        do_GET = do_POST = do_PUT = do_DELETE = _one

    server = _Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, name=name, daemon=True).start()
    return server


def _json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True).encode("utf-8")


# ---------------------------------------------------------------- the hosts

class Host:
    """One stand-in host. Every request it receives is written down."""

    def __init__(self, name: str, reply: Callable[[str, Any], Any]) -> None:
        self.name, self._reply = name, reply
        self.received: list[dict[str, Any]] = []
        self._server = _serve(self._handle, f"f17-host-{name}")
        self.port: int = self._server.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}"

    def _handle(self, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, str, bytes]:
        self.received.append({"method": method, "path": path, "headers": headers, "body": body.decode("utf-8", "replace")})
        try:
            given = json.loads(body) if body else None
        except ValueError:
            given = None
        return 200, "application/json", _json(self._reply(path, given))

    def text(self) -> str:
        """Everything this host received, as one text, to look for a marker in."""
        return json.dumps(self.received)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class Stranger:
    """A listener nothing should connect to. It counts the connections it accepted."""

    def __init__(self) -> None:
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(8)
        self._sock.settimeout(0.2)
        self.port: int = self._sock.getsockname()[1]
        self.connections = 0
        self._stop = False
        threading.Thread(target=self._run, name="f17-stranger", daemon=True).start()

    def _run(self) -> None:
        while not self._stop:
            try:
                conn, _ = self._sock.accept()
            except (TimeoutError, OSError):
                continue
            self.connections += 1
            conn.close()

    def close(self) -> None:
        self._stop = True
        self._sock.close()


#: The models the stand-in system names, each a row of the lab's price table, since F11's
#: gateway prices every model call from it and refuses one it cannot price.
AGENT_MODEL, CUSTOMER_MODEL, JUDGE_MODEL = "gpt-4.1", "claude-haiku-5-5", "gpt-4.1-mini"


def agent_reply(path: str, given: Any) -> Any:
    """The model's provider (OpenAI's chat completions). STAND-IN for a model: the conversation
    closes exactly when the system's prompt holds `v2`. A judge's model is the same provider's
    (the judge's calls go to its model's provider's row), and decides `closed`. The usage is the provider's own shape, which F11's gateway prices."""
    if (given or {}).get("model") == JUDGE_MODEL:
        return dict(judge_reply(path, given), model=JUDGE_MODEL)
    prompt = str((given or {}).get("system", ""))
    closed = "v2" in prompt
    return {"reply": "Your order is sorted." if closed else "I will pass this on.", "closed": closed, "model": AGENT_MODEL,
            "usage": {"prompt_tokens": 12, "completion_tokens": 6}, "cost_usd": "0.01"}


def user_reply(path: str, given: Any) -> Any:
    """The simulated customer's provider (Anthropic's messages): two turns, then it ends the
    conversation with a reply that is exactly `[DONE]`."""
    turn = int((given or {}).get("turn", 0))
    scenario = str((given or {}).get("scenario", ""))
    said = "[DONE]" if turn >= 2 else f"customer turn {turn} about {scenario}"
    return {"type": "message", "role": "assistant", "model": CUSTOMER_MODEL, "content": [{"type": "text", "text": said}],
            "usage": {"input_tokens": 9, "output_tokens": 5}}


def tool_reply(path: str, given: Any) -> Any:
    name = urlsplit(path).path.rsplit("/", 1)[-1]
    return {"tool": name, "status": "delivered", "asked": given}


def judge_reply(path: str, given: Any) -> Any:
    return {"closed": True, "usage": {"prompt_tokens": 4, "completion_tokens": 1}}


class Hosts:
    """The four hosts a system calls, and the stranger."""

    def __init__(self) -> None:
        self.agent = Host("agent", agent_reply)
        self.user = Host("user", user_reply)
        self.tool = Host("tool", tool_reply)
        self.judge = Host("judge", judge_reply)
        self.stranger = Stranger()

    def by_namespace(self) -> dict[str, Host]:
        return {"agent": self.agent, "user": self.user, "tool": self.tool, "judge": self.judge}

    def environ(self) -> dict[str, str]:
        """The base-address variables as a person's own shell would hold them."""
        return {CLIENTS[ns]: host.address for ns, host in self.by_namespace().items()}

    def received(self) -> list[dict[str, Any]]:
        return [dict(r, host=host.name) for host in self.by_namespace().values() for r in host.received]

    def text(self) -> str:
        return json.dumps(self.received())

    def clear(self) -> None:
        for host in self.by_namespace().values():
            host.received.clear()

    def close(self) -> None:
        for host in self.by_namespace().values():
            host.close()
        self.stranger.close()


# ---------------------------------------------------------------- the tape

def recorded_path(path: str) -> str:
    """The path an exchange is keyed and recorded on: with no credential in its query."""
    parts = urlsplit(path)
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in QUERY_CREDENTIALS]
    return parts.path + ("?" + urlencode(kept) if kept else "")


def exchange_key(method: str, path: str, body: bytes) -> str:
    return hashlib.sha256(method.encode() + b"\n" + recorded_path(path).encode() + b"\n" + body).hexdigest()


def encode_tape(header: Mapping[str, Any], exchanges: list[Mapping[str, Any]]) -> bytes:
    lines = [json.dumps(dict(header))] + [json.dumps(dict(e)) for e in exchanges]
    return gzip.compress(("\n".join(lines) + "\n").encode("utf-8"), mtime=0)


def decode_tape(data: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    lines = [x for x in gzip.decompress(data).decode("utf-8").splitlines() if x.strip()]
    return json.loads(lines[0]), sorted((json.loads(x) for x in lines[1:]), key=lambda e: int(e["ordinal"]))


def read_tape(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return decode_tape(Path(path).read_bytes())


def body_of(exchange: Mapping[str, Any], which: str) -> bytes:
    return base64.b64decode(exchange[f"{which}_body"])


def tape_text(path: Path) -> str:
    """A tape as one text with its bodies decoded, to look for a marker in."""
    header, exchanges = read_tape(path)
    parts = [json.dumps(header)]
    for e in exchanges:
        parts.append(json.dumps({k: v for k, v in e.items() if not k.endswith("_body")}))
        parts.append(body_of(e, "request").decode("utf-8", "replace"))
        parts.append(body_of(e, "response").decode("utf-8", "replace"))
    return "\n".join(parts)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


# ---------------------------------------------------------------- the gateway

def _split(path: str) -> tuple[str | None, str]:
    """`/agent/v1/chat` is the namespace `agent` and the path `/v1/chat`."""
    first, _, rest = path.lstrip("/").partition("/")
    return (first, "/" + rest) if first in CLIENTS else (None, path)


class Recording:
    """The gateway in record mode, for one session (one side of one job)."""

    def __init__(self, tapes: Path, upstream: Mapping[str, str], cap_usd: Any, script: Mapping[str, Any] | None) -> None:
        self.tapes, self.upstream = Path(tapes), dict(upstream)
        self.cap = None if cap_usd is None else Decimal(str(cap_usd))
        self.play = None if script is None else {"turns": list(script.get("turns") or []), "tool_calls": list(script.get("tool_calls") or [])}
        self.spent = Decimal("0")
        self.header: dict[str, Any] | None = None
        self.exchanges: list[dict[str, Any]] = []
        self.written: list[Path] = []
        self.forwarded: list[dict[str, Any]] = []
        self.turn = 0
        self.ran_out = False
        self.tools = {"from_production": 0, "forwarded": 0}
        self._asked: dict[tuple[str, str], int] = {}
        self._used: set[int] = set()
        self._lock = threading.Lock()
        self._server = _serve(self._handle, "f17-gateway-record")
        self.port: int = self._server.server_address[1]

    # ---- what a request is answered with

    def _played(self, namespace: str, path: str, body: bytes) -> bytes | None:
        """The answer the script gives this request, or None when it is forwarded."""
        if self.play is None:
            return None
        if namespace == "user":
            turns = self.play["turns"]
            if self.turn < len(turns):
                said = {"text": turns[self.turn], "done": False}
                self.turn += 1
            else:
                # STAND-IN: how the stand-in system's customer ends a conversation.
                said, self.ran_out = {"text": "", "done": True}, True
            return _json(said)
        if namespace == "tool":
            name = urlsplit(path).path.rsplit("/", 1)[-1]
            try:
                arguments = canonical(json.loads(body) if body else None)
            except ValueError:
                return None
            nth = self._asked.get((name, arguments), 0)
            self._asked[(name, arguments)] = nth + 1
            for i, call in enumerate(self.play["tool_calls"]):
                if (i not in self._used and call.get("name") == name and canonical(call.get("arguments")) == arguments
                        and int(call.get("occurrence", 0)) == nth):
                    self._used.add(i)
                    self.tools["from_production"] += 1
                    result = call.get("result")
                    return result.encode("utf-8") if isinstance(result, str) else _json(result)
            self.tools["forwarded"] += 1
        return None

    def _forward(self, namespace: str, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, str, bytes]:
        base = self.upstream.get(namespace)
        if not base:
            return 502, "application/json", _json({"error": "the stand-in gateway has no address for this client"})
        sent = {k: v for k, v in headers.items() if k not in ("host", "content-length", "connection", "accept-encoding")}
        request = urllib.request.Request(base.rstrip("/") + path, data=body or None, method=method, headers=sent)
        self.forwarded.append({"namespace": namespace, "to": base, "path": path})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - a loopback address a test gave
                return answer.status, answer.headers.get("Content-Type", "application/octet-stream"), answer.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers.get("Content-Type", "application/octet-stream"), err.read()

    def _handle(self, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, str, bytes]:
        with self._lock:
            if path == "/__begin":
                told = json.loads(body)
                self.header = {"config_hash": told["config_hash"], "seed": told["seed"], "scenario": told["scenario"],
                               "outcome": None, "t": None, "fingerprint": None}
                self.exchanges = []
                return 200, "application/json", b"{}"
            if path == "/__end":
                told = json.loads(body)
                if self.header is not None:
                    self.header.update(outcome=told.get("outcome"), t=told.get("t"))
                    self.tapes.mkdir(parents=True, exist_ok=True)
                    file = self.tapes / f"{self.header['config_hash']}-{int(self.header['seed'])}.jsonl.gz"
                    file.write_bytes(encode_tape(self.header, self.exchanges))
                    self.written.append(file)
                self.header = None
                return 200, "application/json", b"{}"
            namespace, rest = _split(path)
            if namespace is None:
                return 404, "application/json", _json({"error": "no such client"})
            if self.cap is not None and self.spent >= self.cap:
                return 599, "application/json", _json({"error": "the cap was reached"})
            played = self._played(namespace, rest, body)
            if played is not None:
                status, kind, answer = 200, "application/json", played
            else:
                status, kind, answer = self._forward(namespace, method, rest, headers, body)
            usage, cost = None, None
            try:
                said = json.loads(answer)
                usage = said.get("usage") if isinstance(said, dict) else None
                cost = said.get("cost_usd") if isinstance(said, dict) else None
            except ValueError:
                pass
            if cost is not None:
                self.spent += Decimal(str(cost))
            if self.header is not None:
                key = exchange_key(method, rest, body)
                self.exchanges.append({
                    "ordinal": len(self.exchanges), "namespace": namespace, "key": key,
                    "occurrence": sum(1 for e in self.exchanges if e["key"] == key and e["namespace"] == namespace),
                    "method": method, "path": recorded_path(rest), "request_body": base64.b64encode(body).decode("ascii"),
                    "status": status, "content_type": kind, "response_body": base64.b64encode(answer).decode("ascii"),
                    "usage": usage, "cost_usd": cost})
            return status, kind, answer

    def report(self) -> dict[str, Any] | None:
        """The played case's report, in production.json's own words; None for a job that plays no case."""
        if self.play is None:
            return None
        return {"turns": {"played": self.turn, "ran_out": self.ran_out},
                "tool_calls": {"from_production": self.tools["from_production"], "forwarded": self.tools["forwarded"],
                               "not_asked": len(self.play["tool_calls"]) - len(self._used)}}

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class RecordSession:
    def __init__(self, recording: Recording, closed: list[str]) -> None:
        self._recording, self._closed = recording, closed
        base = f"http://127.0.0.1:{recording.port}"
        self.environ = {var: f"{base}/{ns}" for ns, var in CLIENTS.items()}
        self.environ[CONTROL] = base

    def close(self) -> dict[str, Any] | None:
        self._recording.stop()
        self._closed.append(str(self._recording.tapes))
        return self._recording.report()


class Recorder:
    """The stand-in recorder behind `poisson_labs.server.engines.recorder`. Every call is
    written down."""

    def __init__(self, can: bool = True, reason: str | None = None) -> None:
        self.can, self.reason = can, reason
        self.asked: list[str] = []
        self.sessions: list[dict[str, Any]] = []
        self.recordings: list[Recording] = []
        self.closed: list[str] = []

    def can_record(self, folder: Any) -> tuple[bool, str | None]:
        self.asked.append(str(folder))
        return (True, None) if self.can else (False, self.reason or "cannot_record")

    def record(self, *, tapes: Any, scenarios: Any, environ: Any, cap_usd: Any = None, script: Any = None,
               **more: Any) -> RecordSession:
        upstream = {ns: environ.get(var) for ns, var in CLIENTS.items() if environ.get(var)}
        self.sessions.append({"tapes": str(Path(tapes)), "scenarios": None if scenarios is None else list(scenarios),
                              "cap_usd": None if cap_usd is None else str(cap_usd),
                              "script": None if script is None else json.loads(json.dumps(script)), "upstream": dict(upstream),
                              "passed": sorted(more)})
        recording = Recording(Path(tapes), upstream, cap_usd, script)
        self.recordings.append(recording)
        return RecordSession(recording, self.closed)


class Watched:
    """A build's own recorder, used as it is, with every call written down as the stand-in
    writes its own down, so the same tests hold either."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.asked: list[str] = []
        self.sessions: list[dict[str, Any]] = []
        self.closed: list[str] = []
        self._before = len(getattr(inner, "recordings", []))

    @property
    def recordings(self) -> list[Any]:
        """The recordings this world's jobs made: a build's recorder outlives one world."""
        return list(getattr(self.inner, "recordings", []))[self._before:]

    def can_record(self, folder: Any) -> Any:
        self.asked.append(str(folder))
        return self.inner.can_record(folder)

    def record(self, *, tapes: Any, scenarios: Any, environ: Any, **more: Any) -> Any:
        upstream = {ns: environ.get(var) for ns, var in CLIENTS.items() if environ.get(var)}
        cap, script = more.get("cap_usd"), more.get("script")
        self.sessions.append({"tapes": str(Path(tapes)), "scenarios": None if scenarios is None else list(scenarios),
                              "cap_usd": None if cap is None else str(cap),
                              "script": None if script is None else json.loads(json.dumps(script)), "upstream": dict(upstream),
                              # The names of what else the job passed (`on_cap`, `on_fault`).
                              "passed": sorted(k for k in more if k not in ("cap_usd", "script"))})
        session = self.inner.record(tapes=tapes, scenarios=scenarios, environ=environ, **more)
        # What the session gives Prove's child, and the setup the job named for the gateway, as
        # the `wire` tests hold them.
        self.sessions[-1].update(environ=dict(getattr(session, "environ", {}) or {}), setup=environ.get("POISSON_LABS_SETUP"))
        closed, told, close, entry = self.closed, str(Path(tapes)), session.close, self.sessions[-1]

        def watched_close() -> Any:
            closed.append(told)
            report = close()
            # The side's spend as the gateway tallied it (`spent_usd`).
            entry["spent_usd"] = getattr(session, "spent_usd", None)
            return report

        session.close = watched_close
        return session

    def __getattr__(self, name: str) -> Any:
        """F11's seam's entry for sealing a side, passed on as the build's recorder offers it, and
        written down. A recorder without one has none here."""
        if name != "seal":
            raise AttributeError(name)
        inner_seal = getattr(self.inner, "seal")
        sealed = self.__dict__.setdefault("sealed", [])

        def watched_seal(*, tapes: Any, rows: Any, run: Any, **more: Any) -> Any:
            sealed.append({"tapes": str(Path(tapes)), "run": run, "rows": None if rows is None else len(list(rows))})
            return inner_seal(tapes=tapes, rows=rows, run=run, **more)

        return watched_seal


# ---------------------------------------------------------------- the replayer

class Replay:
    def __init__(self, tape: Path) -> None:
        self.header, self.exchanges = read_tape(Path(tape))
        self.served: set[int] = set()
        self.misses: list[dict[str, Any]] = []
        self.judge_served = False
        self.requests = 0
        self._seen: dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()
        self._server = _serve(self._handle, "f17-gateway-replay")
        self.port: int = self._server.server_address[1]
        base = f"http://127.0.0.1:{self.port}"
        self.environ = {var: f"{base}/{ns}" for ns, var in CLIENTS.items()}

    def _handle(self, method: str, path: str, headers: dict[str, str], body: bytes) -> tuple[int, str, bytes]:
        with self._lock:
            ordinal = self.requests
            self.requests += 1
            namespace, rest = _split(path)
            key = exchange_key(method, rest, body)
            nth = self._seen.get((str(namespace), key), 0)
            self._seen[(str(namespace), key)] = nth + 1
            for i, e in enumerate(self.exchanges):
                if i not in self.served and e["namespace"] == namespace and e["key"] == key and int(e["occurrence"]) == nth:
                    self.served.add(i)
                    if namespace == "judge":
                        self.judge_served = True
                    return int(e["status"]), str(e["content_type"]), base64.b64decode(e["response_body"])
            # A miss is a failure, never a live call: the replayer holds no other address.
            self.misses.append({"ordinal": ordinal, "namespace": namespace})
            return 599, "application/json", _json({"error": "this request is not on the tape"})

    def close(self) -> dict[str, Any]:
        self._server.shutdown()
        self._server.server_close()
        return {"misses": list(self.misses), "unconsumed": len(self.exchanges) - len(self.served),
                "judge_served": self.judge_served}


class Replayer:
    """The stand-in replayer behind `poisson_labs.pinned.engines.replayer`."""

    def replay(self, tape: Any) -> Replay:
        return Replay(Path(tape))
