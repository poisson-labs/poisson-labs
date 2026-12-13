"""Stand-in hosts on loopback: a model provider that answers OpenAI's and Anthropic's shapes with
scripted usage, and a tool host. They call no model, read no key and keep every request they got.

One `Host` serves any number of path prefixes, so one process stands in for a setup's
`[[hosts]]` rows: `http://127.0.0.1:<port>/openai`, `.../anthropic`, `.../orders`. A request is
kept as it arrived (method, path with its query, headers, body) and so are the exact bytes sent
back, which is what F11.30 compares.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

OPENAI_USAGE = {"prompt_tokens": 1000, "completion_tokens": 200, "total_tokens": 1200,
                "prompt_tokens_details": {"cached_tokens": 0}}
ANTHROPIC_USAGE = {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 0,
                   "cache_creation_input_tokens": 0}


@dataclass
class Got:
    """One request a host received."""
    method: str
    path: str                     # with its query
    headers: dict[str, str]       # names in lower case
    body: bytes
    sent: bytes = b""             # the exact bytes of the answer's body
    status: int = 0

    @property
    def json(self) -> Any:
        return json.loads(self.body)

    @property
    def route(self) -> str:
        return self.path.split("?", 1)[0]

    def everything(self) -> bytes:
        head = "\n".join(f"{k}: {v}" for k, v in self.headers.items())
        return f"{self.method} {self.path}\n{head}\n".encode() + self.body


@dataclass
class Answer:
    status: int = 200
    content_type: str = "application/json"
    chunks: list[bytes] = field(default_factory=list)     # one chunk, or several for a stream

    @property
    def body(self) -> bytes:
        return b"".join(self.chunks)


class Host:
    """A loopback HTTP host. `answer(got)` decides each answer."""

    def __init__(self, answer: Callable[[Got], Answer] | None = None):
        self.got: list[Got] = []
        self._lock = threading.Lock()
        self._answer = answer or (lambda got: Answer(chunks=[b"{}"]))
        host = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                return None

            def _serve(self) -> None:
                length = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(length) if length else b""
                got = Got(self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, body)
                with host._lock:
                    host.got.append(got)
                answer = host._answer(got)
                got.sent, got.status = answer.body, answer.status
                self.send_response(answer.status)
                self.send_header("Content-Type", answer.content_type)
                if len(answer.chunks) > 1:
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    for chunk in answer.chunks:
                        self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                        self.wfile.flush()
                    self.wfile.write(b"0\r\n\r\n")
                else:
                    self.send_header("Content-Length", str(len(answer.body)))
                    self.end_headers()
                    self.wfile.write(answer.body)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _serve

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port: int = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="f11-host", daemon=True)
        self._thread.start()

    def url(self, prefix: str = "", host: str = "127.0.0.1") -> str:
        return f"http://{host}:{self.port}" + (f"/{prefix.strip('/')}" if prefix else "")

    def under(self, prefix: str) -> list[Got]:
        with self._lock:
            return [g for g in self.got if g.path.startswith("/" + prefix.strip("/") + "/") or g.route == "/" + prefix.strip("/")]

    def count(self) -> int:
        with self._lock:
            return len(self.got)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(5)


# ---------------------------------------------------------------- a model provider

class Provider(Host):
    """Answers `…/chat/completions` in OpenAI's shape and `…/messages` in Anthropic's.

    `say` gives the reply's text for a request (the default repeats the last message back);
    `usage` gives the usage object, or `None` to leave it out; a request with `"stream": true`
    is answered as server-sent events, the usage in the last data line as OpenAI sends it.
    """

    def __init__(self) -> None:
        super().__init__(self._llm)
        self.say: Callable[[Got], str] = self._echo
        self.usage: Callable[[Got], dict | None] = lambda got: dict(ANTHROPIC_USAGE if got.route.endswith("/messages") else OPENAI_USAGE)
        self.queued: dict[str, list[str]] = {}            # per prefix: replies given first, in order
        self.fail: Callable[[Got], Answer | None] = lambda got: None
        self._n = 0

    @staticmethod
    def _echo(got: Got) -> str:
        try:
            last = got.json["messages"][-1]["content"]
        except Exception:
            last = ""
        return f"reply to: {last}"

    def queue(self, prefix: str, *replies: str) -> None:
        self.queued.setdefault(prefix.strip("/"), []).extend(replies)

    def _text(self, got: Got) -> str:
        prefix = got.route.strip("/").split("/", 1)[0]
        waiting = self.queued.get(prefix)
        return waiting.pop(0) if waiting else self.say(got)

    def _llm(self, got: Got) -> Answer:
        failed = self.fail(got)
        if failed is not None:
            return failed
        with self._lock:
            self._n += 1
            n = self._n
        try:
            asked = got.json
        except ValueError:
            return Answer(400, chunks=[b'{"error": {"type": "invalid_request_error"}}'])
        model = asked.get("model")
        text, usage = self._text(got), self.usage(got)
        if got.route.endswith("/messages"):
            doc = {"id": f"msg_f11_{n}", "type": "message", "role": "assistant", "model": model,
                   "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None}
            if usage is not None:
                doc["usage"] = usage
            return Answer(chunks=[json.dumps(doc).encode()])
        if asked.get("stream"):
            head = {"id": f"chatcmpl-f11-{n}", "object": "chat.completion.chunk", "created": 1, "model": model}
            parts = [text[: len(text) // 2], text[len(text) // 2:]]
            lines = [{**head, "choices": [{"index": 0, "delta": {"role": "assistant", "content": p}, "finish_reason": None}]} for p in parts]
            lines.append({**head, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            if usage is not None:
                lines.append({**head, "choices": [], "usage": usage})
            chunks = [b"data: " + json.dumps(line).encode() + b"\n\n" for line in lines] + [b"data: [DONE]\n\n"]
            return Answer(content_type="text/event-stream", chunks=chunks)
        doc = {"id": f"chatcmpl-f11-{n}", "object": "chat.completion", "created": 1, "model": model,
               "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}
        if usage is not None:
            doc["usage"] = usage
        return Answer(chunks=[json.dumps(doc, indent=1).encode()])        # indented: bytes a re-encoder would not give back


def reply_text(raw: bytes) -> str:
    """The words of a provider's answer, in either shape, streamed or not."""
    text = raw.decode("utf-8")
    if text.startswith("data: "):
        out = ""
        for line in text.splitlines():
            if line.startswith("data: ") and line != "data: [DONE]":
                for choice in json.loads(line[6:]).get("choices") or []:
                    out += (choice.get("delta") or {}).get("content") or ""
        return out
    doc = json.loads(text)
    if "choices" in doc:
        return doc["choices"][0]["message"]["content"]
    return "".join(b.get("text", "") for b in doc.get("content") or [] if b.get("type") == "text")


# ---------------------------------------------------------------- a tool host

class ToolHost(Host):
    """Answers any path with a small JSON document that names the path, so that an answer from
    the host is told from an answer out of a script."""

    FROM_HOST = "answered-by-the-stand-in-tool-host"

    def __init__(self) -> None:
        super().__init__(self._tool)

    def _tool(self, got: Got) -> Answer:
        return Answer(chunks=[json.dumps({"from": self.FROM_HOST, "path": got.route, "n": self.count()}).encode()])


# ---------------------------------------------------------------- a model server on this machine

class LocalServer(Provider):
    """A stand-in for a local model server (Ollama's shape): its own list of models at
    `/api/tags`, and chat completions. It holds `models` and nothing is ever pulled into it."""

    def __init__(self, *models: str) -> None:
        super().__init__()
        self.models = list(models)
        llm = self._answer

        def answer(got: Got) -> Answer:
            if got.method == "GET" and got.route.rstrip("/").endswith("/api/tags"):
                return Answer(chunks=[json.dumps({"models": [{"name": m, "model": m} for m in self.models]}).encode()])
            if got.route.rstrip("/").endswith(("/api/pull", "/api/create")):
                self.models.append("pulled")
                return Answer(chunks=[b"{}"])
            return llm(got)

        self._answer = answer
