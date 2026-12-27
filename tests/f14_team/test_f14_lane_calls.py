"""How the image lane runs a program in the `lab` container (`image_lane.lab_exec`), read with
no engine.

`docker exec -i` with nothing to send now and then never tells the program that its input has
ended: about one call in a thousand, on Docker 28.5.2. A program that reads its input to the end
then waits for good, and the call runs into its limit. Without `-i` the input is empty from the
start.
"""

from __future__ import annotations

import subprocess
from typing import Any

import image_lane as il
import pytest


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[str], bytes | None]]:
    """Each `docker` command line the lane runs, and what it sends."""
    seen: list[tuple[list[str], bytes | None]] = []

    def run(words: list[str], input: bytes | None = None, **_: Any) -> subprocess.CompletedProcess:
        seen.append((list(words), input))
        return subprocess.CompletedProcess(words, 0, b'{"status": 200, "body": "{}"}', b"")

    monkeypatch.setattr(il.subprocess, "run", run)
    return seen


def test_a_call_with_nothing_to_send_attaches_no_input(asked: list) -> None:
    il.lab_exec("cat", "/data/notes")
    il.lab_exec("cat", "/data/notes", input="")
    il.f0("/health")
    assert len(asked) == 3
    for words, _ in asked:
        assert words[:2] == ["docker", "exec"] and "poisson-team-lab" in words, words
        assert not {"-i", "-it", "--interactive"} & set(words[:words.index("poisson-team-lab")]), words


def test_a_call_with_something_to_send_attaches_it(asked: list) -> None:
    il.lab_exec("python", "-c", "…", user="0:0", input="a line")
    il.f0("/jobs", method="POST", body={"plan": "p"})
    assert [sent for _, sent in asked] == [b"a line", b'{"plan": "p"}']
    for words, _ in asked:
        assert "-i" in words[:words.index("poisson-team-lab")], words
