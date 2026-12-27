"""A question in plain words that names the change and the size, through a model's own reply.

The other tests of a routed `/plan fix` put a stand-in in the model layer's place, so they never
meet the reply's own limits. Here the lab's model layer is the real one and asks an
OpenAI-compatible server on this machine, which answers as a model would.
"""

from __future__ import annotations

import http.server
import importlib.util
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f15_support as f15
from f15_support import SELECTING

pytestmark = pytest.mark.chat

FROM_AND_SIZE = ["fix", "--from", SELECTING, "--detect", "10"]
#: Each option of `/plan fix` once: the longest command the chat's own list of forms holds.
EVERY_OPTION = [*FROM_AND_SIZE, "--scenario", "refund-simple", "--base", "HEAD", "--cap", "5", "--old-size", "6"]


@contextmanager
def answering(args: list[str]) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """An OpenAI-compatible server whose every answer is `/plan` with these arguments."""
    asked: list[dict[str, Any]] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            pass

        def do_POST(self) -> None:
            asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            reply = {"id": "c1", "object": "chat.completion", "created": 1, "model": "stand-in",
                     "choices": [{"index": 0, "finish_reason": "stop",
                                  "message": {"role": "assistant", "content": json.dumps({"command": "/plan", "args": args})}}],
                     "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
            body = json.dumps(reply).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/v1", asked
    finally:
        server.shutdown()
        server.server_close()


def ask(world: Any, tap: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], question: str) -> tuple[Any, list[dict[str, Any]]]:
    """The question typed into the chat, with the lab's own model layer and the server as its choice."""
    state = tmp_path / "chat-state" / "poisson-labs"
    state.mkdir(parents=True)
    # The chat tests' file of the model layer's name hands back the real one.
    folder = tmp_path / "f4"
    folder.mkdir()
    (folder / "f4_site").symlink_to(f15.F4 / "f4_site")
    package = Path(str(importlib.util.find_spec("poisson_labs.model").origin))      # of the lab this process found
    (folder / "f4_model.py").write_text(
        "import importlib.util, sys\n"
        f"spec = importlib.util.spec_from_file_location('poisson_labs.model', {str(package)!r}, "
        f"submodule_search_locations=[{str(package.parent)!r}])\n"
        "real = importlib.util.module_from_spec(spec)\nsys.modules['poisson_labs.model'] = real\nspec.loader.exec_module(real)\n",
        encoding="utf-8")
    monkeypatch.setattr(f15, "F4", folder)
    with answering(args) as (url, asked):
        (state / "model.json").write_text(json.dumps({"schema": "poisson.chat.model/1", "kind": "api", "provider": "url", "model": "stand-in",
                                                      "url": url, "key_env": None, "chosen_at": "2026-11-24T18:30:00Z"}), encoding="utf-8")
        (state / "model.json").chmod(0o600)
        return f15.chat(world, tap, tmp_path, question), asked


@pytest.mark.parametrize("args, question", [
    (FROM_AND_SIZE, f"plan a fix check from {SELECTING}, enough to see a drop of 10 points"),
    (EVERY_OPTION, f"plan a fix check of refund-simple from {SELECTING} against HEAD, enough to see a drop of 10 points, with a cap of 5 and 6 on the old side"),
], ids=["a change and a size", "every option"])
def test_a_change_and_a_size_asked_in_plain_words_reach_the_plan(world: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                args: list[str], question: str) -> None:
    tap = world.tap(tmp_path / "tap-home")
    said, asked = ask(world, tap, tmp_path, monkeypatch, args, question)
    assert len(asked) >= 1, said.out + said.err
    sent = tap.named("O20")
    assert len(sent) == 1, f"the question did not reach a plan: {said.out}"
    assert sent[0].json["kind"] == "fix" and Decimal(sent[0].json["max_mde"]) == Decimal("0.10")
    if args is EVERY_OPTION:
        assert Decimal(sent[0].json["cap_usd"]) == 5
    assert tap.named("O24") == [] and world.sweeps(dry_run=False) == [], "something ran"
