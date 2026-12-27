"""A question asked at a terminal is answered by a line that Enter ended. Where input ends first, nothing was
answered, whatever had been typed until then."""

from __future__ import annotations

import subprocess
import sys

import pytest

TYPED = "from poisson_labs._terminal import typed_line; print([typed_line(), typed_line()])"
CHAT = """
import sys
from poisson_labs.chat._screen import Plain, Writer
shown, sys.stdout = sys.stdout, sys.stderr       # the questions go aside, and the answers are what is read
out = Plain(Writer(), script=False)
ask = {"answer": lambda: out.answer("Go on? [y/N]"), "choose": lambda: out.choose("Go on? ", "yn"), "read_line": lambda: out.read_line("Go on?")}[sys.argv[1]]
print([ask(), ask()], file=shown)
"""


def said(source: str, typed: bytes, *args: str) -> str:
    done = subprocess.run([sys.executable, "-c", source, *args], input=typed, capture_output=True, timeout=60)  # noqa: S603
    assert done.returncode == 0, done.stderr.decode()
    return done.stdout.decode().strip()


@pytest.mark.parametrize(("typed", "read"), [(b"y", "[None, None]"), (b"y\x04", "[None, None]"), (b"y\n", "['y', None]"),
                                             (b"y\r\nn\n", "['y', 'n']"), (b"\ny", "['', None]"), (b"", "[None, None]")])
def test_a_typed_line_ends_with_enter(typed: bytes, read: str) -> None:
    assert said(TYPED, typed) == read


@pytest.mark.parametrize(("ask", "none"), [("answer", "''"), ("choose", "''"), ("read_line", "None")])
def test_a_plain_chats_question_is_answered_with_enter(ask: str, none: str) -> None:
    assert said(CHAT, b"y", ask) == f"[{none}, {none}]"
    assert said(CHAT, b"y\nn", ask) == f"['y', {none}]"
    assert said(CHAT, b"y\r\nn\n", ask) == "['y', 'n']"
