"""A stand-in model provider behind the lab's gateway, for the shared contract tests
(poisson-contract-tests 1.2.2).

It calls no model, reads no key and spends nothing. It listens on loopback in the loader's own
process and answers an OpenAI chat completion with a `usage` the gateway prices at the
conversation's `cost_usd` in the fixture's script (`script/upstream.json`), the scenario read from
the one message the loader's stand-in Prove sends ("scenario <id>"). So a job's conversations of a
scenario marked `through_gateway` (in a sweep of such scenarios alone) cost what the script says,
and the gateway's tally, which holds
the plan's cap, reaches it and stops the job: the shared OT31 and OT110.

The fixture's `[[hosts]]` row names the provider's real address, which no test may reach. The
loader carries a request the gateway sends to that address to this stand-in instead (`redirect`):
the server asked for the row's host, and that name is what `outbound()` records. A row whose host
is already loopback (the runs tests' own fixture system, `tests/f11_runs/`) is left as it is.

The request's headers are never kept, written or printed: the key marker the gateway puts in them
goes nowhere.
"""

from __future__ import annotations

import json
import re
import threading
from decimal import ROUND_CEILING, Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

GATEWAY_MODULE = "poisson_labs.tape._gateway"
PRICES_MODULE = "poisson_labs.tape._prices"
SAID = re.compile(r"\bscenario ([A-Za-z0-9_.-]+)")


class Provider:
    """The stand-in provider: `url`, `count()`, `close()`."""

    def __init__(self, script: Mapping[str, Any], price: Callable[[str | None], Any]):
        self.script = script
        self.price = price
        self._lock = threading.Lock()
        self._count = 0
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802 - the http.server name
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                status, body = provider.answer(self.path, raw)
                data = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def count(self) -> int:
        with self._lock:
            return self._count

    def cost_of(self, scenario: str | None) -> Decimal:
        how = {**self.script.get("default", {}), **self.script.get("scenarios", {}).get(scenario or "", {})}
        return Decimal(str(how.get("cost_usd", "0")))

    def answer(self, path: str, raw: bytes) -> tuple[int, dict]:
        with self._lock:
            self._count += 1
            n = self._count
        if not path.rstrip("/").endswith("chat/completions"):
            return 404, {"error": {"type": "not_found", "message": "The stand-in provider answers chat completions alone."}}
        try:
            asked = json.loads(raw or b"{}")
        except ValueError:
            return 400, {"error": {"type": "invalid_request_error", "message": "The body is no JSON."}}
        model = asked.get("model") if isinstance(asked, dict) else None
        text = " ".join(str(m.get("content", "")) for m in (asked.get("messages") or []) if isinstance(m, dict)) if isinstance(asked, dict) else ""
        found = SAID.search(text)
        scenario = found.group(1) if found else None
        row = self.price(model)
        if row is None:
            return 400, {"error": {"type": "invalid_request_error", "message": "The stand-in provider has no price for that model."}}
        per_token = Decimal(str(row["input_usd_per_mtok"])) / Decimal(1_000_000)
        tokens = int((self.cost_of(scenario) / per_token).to_integral_value(rounding=ROUND_CEILING)) if per_token else 0
        return 200, {"id": f"chatcmpl-standin-{n}", "object": "chat.completion", "created": 0, "model": model,
                     "choices": [{"index": 0, "message": {"role": "assistant", "content": "The stand-in provider's answer."},
                                  "finish_reason": "stop"}],
                     "usage": {"prompt_tokens": tokens, "completion_tokens": 0, "total_tokens": tokens}}

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(5)


def _loopback(host: str | None) -> bool:
    return bool(host) and (host == "localhost" or host.startswith("127.") or host == "::1")


def redirect(gateway: Any, hosts: Mapping[str, str], provider: Provider, record: Callable[[str], None]) -> Callable[[], None]:
    """Carry what the gateway sends to a `[[hosts]]` row's host (not loopback) to the stand-in
    provider, the path kept. `hosts` maps a row's name to its address. Gives the undo."""
    carried = {urlsplit(url).hostname for url in hosts.values()} - {None}
    carried = {h for h in carried if not _loopback(h)}
    original = gateway._send

    def send(url: str, method: str, headers: Mapping[str, str], body: bytes) -> Any:
        parts = urlsplit(url)
        if parts.hostname in carried:
            record(parts.hostname)
            url = provider.url + (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        return original(url, method, headers, body)

    gateway._send = send

    def undo() -> None:
        if gateway._send is send:
            gateway._send = original

    return undo
