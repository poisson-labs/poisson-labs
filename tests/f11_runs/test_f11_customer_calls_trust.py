"""The simulated customer and the judge read the machine's certificates once in a process.

Each of their calls goes to the gateway on this machine. Each call was made through a client
of its own, and every new client read the whole bundle of certificate authorities again: a
few milliseconds, five or six times in every conversation of a replay that otherwise takes a
tenth of a second. The trust settings are now built once in a process and given to every call.
"""

from __future__ import annotations

import http.server
import importlib
import json
import ssl
import threading
from collections.abc import Iterator
from typing import Any

import pytest

import f11_support as s  # noqa: F401 - puts the lab's source on the path, as every file of this folder does

pytestmark = pytest.mark.recorder


class _Answers(http.server.BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        said = {"content": [{"type": "text", "text": "thanks"}], "choices": [{"message": {"content": "thanks"}}]}
        body = json.dumps(said).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return None


@pytest.fixture
def answers() -> Iterator[str]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Answers)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def bundles_read(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Counts each reading of a bundle of certificate authorities in this process."""
    read: list[int] = []
    loads = ssl.SSLContext.load_verify_locations

    def counted(context: ssl.SSLContext, *args: Any, **more: Any) -> Any:
        read.append(1)
        return loads(context, *args, **more)

    monkeypatch.setattr(ssl.SSLContext, "load_verify_locations", counted)
    return read


def test_six_customer_calls_read_the_certificates_at_most_once(answers: str, bundles_read: list[int]) -> None:
    simuser = importlib.import_module("poisson_labs.harness.simuser")
    for _ in range(6):
        assert simuser._ask_messages(answers, "claude-test", "be a customer", [("agent", "hello")]) == "thanks"
    assert len(bundles_read) <= 1, f"six calls read the certificate bundle {len(bundles_read)} times"


def test_six_judge_calls_read_the_certificates_at_most_once(answers: str, bundles_read: list[int]) -> None:
    adapters = importlib.import_module("poisson_labs.harness.adapters")
    judge = next(value for value in vars(adapters).values()
                 if isinstance(value, type) and hasattr(value, "ask") and "base_url" in value.__init__.__code__.co_varnames)
    for _ in range(6):
        assert judge("gpt-test", answers, "no-key").ask("is it right?") == "thanks"
    assert len(bundles_read) <= 1, f"six calls read the certificate bundle {len(bundles_read)} times"
