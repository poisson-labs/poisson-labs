"""A stand-in model provider on loopback, behind the lab's gateway: it answers
OpenAI's chat completion with a scripted `usage` and calls no model, reads no key and spends
nothing. The world points the setup's `openai` host row at it, so what the gateway forwards stops
here. Every request it got is kept. Standard library only; it shares no code with the lab."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

#: 50 000 input tokens at gpt-4.1's price (2.00 a million) is $0.10 a call, so a side's spend is
#: visible in the gateway's tally and well under the tests' cap.
USAGE = {"prompt_tokens": 50_000, "completion_tokens": 0, "total_tokens": 50_000, "prompt_tokens_details": {"cached_tokens": 0}}


class Provider:
    def __init__(self) -> None:
        self.got: list[dict[str, Any]] = []
        held = self.got

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def do_POST(self) -> None:  # noqa: N802
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                held.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                answer = json.dumps({"id": "chatcmpl-standin", "object": "chat.completion", "model": "gpt-4.1",
                                     "choices": [{"index": 0, "message": {"role": "assistant", "content": "Done."},
                                                  "finish_reason": "stop"}], "usage": USAGE}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}/v1"
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
