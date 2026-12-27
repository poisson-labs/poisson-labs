"""A line typed in the plain chat counts once Enter ended it, at the prompt and at the question that hides what is
typed too; and in the drawn chat a Ctrl-C takes the line it was typed in, and none that Enter had ended."""

from __future__ import annotations

import os
import pty
import subprocess
import sys
import termios
import time

import pytest

PROMPT = """
import sys
from poisson_labs.chat._screen import Leave, Plain, Writer
shown, sys.stdout = sys.stdout, sys.stderr
out = Plain(Writer(), script=sys.argv[1] == "script")
said = []
try:
    while True:
        said.append(out.prompt(lambda: "", lambda: "", [], lambda: None))
except Leave as leave:
    said.append(leave.code)
print(said, file=shown)
"""


@pytest.mark.parametrize(("typed", "read"), [(b"/cloud send on", "[0]"), (b"one\n/cloud send on", "['one', 0]"), (b"one\r\ntwo\n", "['one', 'two', 0]")])
def test_a_line_at_the_prompt_ends_with_enter(typed: bytes, read: str) -> None:
    done = subprocess.run([sys.executable, "-c", PROMPT, "a person"], input=typed, capture_output=True, timeout=60)  # noqa: S603
    assert done.stdout.decode().strip() == read, done.stderr.decode()


def test_a_scripts_last_line_needs_no_line_end() -> None:
    done = subprocess.run([sys.executable, "-c", PROMPT, "script"], input=b"one\ntwo", capture_output=True, timeout=60)  # noqa: S603
    assert done.stdout.decode().strip() == "['one', 'two', 0]", done.stderr.decode()


SECRET = """
from poisson_labs.chat._screen import Plain, Writer
print("READ", repr(Plain(Writer(), script=False).secret("The key?")))
"""


@pytest.mark.parametrize(("typed", "read"), [(b"half a k\x04\x04", "None"), (b"a whole one\n", "'a whole one'"), (b"\n", "''"), (b"\x04", "None")])
def test_what_is_typed_unseen_ends_with_enter(typed: bytes, read: str) -> None:
    ours, theirs = pty.openpty()
    try:
        child = subprocess.Popen([sys.executable, "-c", SECRET], stdin=theirs, stdout=theirs, stderr=theirs, start_new_session=True)  # noqa: S603
        shown, ends = b"", time.monotonic() + 60
        while b"The key? " not in shown and time.monotonic() < ends:
            shown += os.read(ours, 4096)
        while termios.tcgetattr(theirs)[3] & termios.ECHO and time.monotonic() < ends:
            time.sleep(0.01)
        os.write(ours, typed)
        assert child.wait(60) == 0
        while b"READ" not in shown or not shown.endswith(b"\n"):
            shown += os.read(ours, 4096)
    finally:
        os.close(theirs)
        os.close(ours)
    assert shown.decode().replace("\r\n", "\n").rstrip("\n").split("READ ")[1] == read


STRUCK = """
import os, sys
from poisson_labs.chat._screen import Drawn
screen = object.__new__(Drawn)
screen._in, theirs = os.pipe()
screen._held = bytearray()
os.write(theirs, sys.argv[1].encode().decode("unicode_escape").encode("latin-1"))
print(screen.struck(), bytes(screen._held))
"""


@pytest.mark.parametrize(("typed", "left"), [
    (r"/cloud send off\r\x03", r"True b'/cloud send off\r'"),
    (r"one\rtw\x03three\r", r"True b'one\rthree\r'"),
    (r"on\x03\x03two", "True b'two'"),
    (r"one\ntwo\r", r"False b'one\ntwo\r'"),
    (r"\x03one\rtwo", r"True b'one\rtwo'"),
    ("", "False b''"),
])
def test_ctrl_c_takes_the_line_it_was_typed_in(typed: str, left: str) -> None:
    done = subprocess.run([sys.executable, "-c", STRUCK, typed], capture_output=True, text=True, timeout=60)  # noqa: S603
    assert done.stdout.strip() == left, done.stderr
