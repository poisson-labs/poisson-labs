"""Ctrl-C at `poisson mcp`, pressed as the server begins to wait.

Python acts on a Ctrl-C between two steps of Python code. One that comes after the event loop's
last step and before its wait is only noted, and is acted on when the wait ends. With no client
talking, nothing ends that wait unless the Ctrl-C itself does.

Pressed from outside, a Ctrl-C meets that moment about once in thousands of times. So the server
here runs with a selector, what its event loop waits with, that raises SIGINT itself, right
there: this file run as a script is the child process. The first three tests differ in what the
server waits for. The other two hold that a Ctrl-C still stops a call the loop itself is busy
with, and that a server that has ended leaves Ctrl-C as it found it.
"""

from __future__ import annotations

import ctypes
import functools
import json
import operator
import select
import selectors
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from f6_support import Box

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Ctrl-C is sent as SIGINT")

HELLO = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "f6-tests", "version": "0"}}}  # fmt: skip
READY = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def call(tool: str, **arguments: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}


class Server:
    """`poisson mcp` in a child process. Once the file `press` is there, the next wait with
    nothing to do begins with a Ctrl-C, and the file is gone."""

    def __init__(self, box: Box) -> None:
        self.press = box.harness / "press"
        self.command = [sys.executable, __file__, str(self.press), "mcp"]
        self.how = {"cwd": str(box.project), "env": box.environ(fake=False)}

    def __enter__(self) -> Server:
        self.child = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, **self.how)  # fmt: skip
        return self

    def __exit__(self, *_: object) -> None:
        self.child.kill()
        self.child.communicate()

    def say(self, *messages: dict[str, Any]) -> None:
        for message in messages:
            self.child.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.child.stdin.flush()

    def hello(self) -> None:
        self.say(HELLO)
        assert json.loads(self.child.stdout.readline())["id"] == 1

    def ends_at_once_with_exit_130_and_prints_nothing(self) -> None:
        try:
            code = self.child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            pytest.fail("the server never came to wait with nothing to do" if self.press.exists()
                        else "Ctrl-C was pressed, and the server has not ended")
        assert code == 130
        assert self.child.stdout.read() == b""
        assert self.child.stderr.read() == b""


def test_f6b_ctrl_c_as_the_wait_begins_ends_the_server_before_a_client_speaks(box: Box) -> None:
    with Server(box) as server:
        server.press.touch()
        server.ends_at_once_with_exit_130_and_prints_nothing()


def test_f6b_ctrl_c_as_the_wait_begins_ends_the_server_between_two_messages(box: Box) -> None:
    with Server(box) as server:
        server.hello()
        server.press.touch()
        server.ends_at_once_with_exit_130_and_prints_nothing()


def test_f6b_ctrl_c_as_the_wait_begins_ends_the_server_while_a_tools_call_runs(box: Box) -> None:
    with Server(box) as server:
        server.hello()
        server.say(READY, call("systems"))  # it asks for the Ctrl-C once it runs, and does not end
        server.ends_at_once_with_exit_130_and_prints_nothing()


def test_f6b_ctrl_c_ends_the_server_while_a_tools_call_keeps_its_loop_busy(box: Box) -> None:
    """`downstream` is answered in the event loop's own thread, so the loop does not wait again
    until the call has ended. This Ctrl-C is pressed from outside."""
    with Server(box) as server:
        server.hello()
        server.say(READY, call("downstream", ask="node", node="service-1"))
        until = time.monotonic() + 60
        while not server.press.exists():
            assert server.child.poll() is None and time.monotonic() < until, "the call never ran"
            time.sleep(0.01)
        server.press.unlink()
        server.child.send_signal(signal.SIGINT)
        server.ends_at_once_with_exit_130_and_prints_nothing()


LEFT = """
import signal, sys, threading
from poisson_labs.cli import main
ours = lambda *_: None
signal.signal(signal.SIGINT, ours)
codes = []
serve = lambda: codes.append(main(["mcp"]))
if sys.argv[1] == "main":
    serve()
else:
    other = threading.Thread(target=serve)
    other.start()
    other.join()
print(codes, signal.getsignal(signal.SIGINT) is ours, signal.set_wakeup_fd(-1))
"""


@pytest.mark.parametrize("thread", ["main", "other"])
def test_f6b_a_server_that_has_ended_leaves_ctrl_c_as_it_was(box: Box, thread: str) -> None:
    ran = subprocess.run([sys.executable, "-c", LEFT, thread], cwd=str(box.project), env=box.environ(fake=False),
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)  # fmt: skip
    assert (ran.returncode, ran.stdout, ran.stderr) == (0, "[0] True -1\n", "")


# --- the child process ----------------------------------------------------------------------------


class Pressed(selectors.DefaultSelector):
    """The selector of the server's event loop. A wait with no limit is made of short ones until
    the Ctrl-C is asked for and a short one has passed with nothing to do. Then SIGINT is raised
    and the wait with no limit begins, one call made straight after the other by `map`: there is
    no step of Python code between them, so no handler of Python's has run."""

    asked: Path

    def select(self, timeout: float | None = None) -> Any:
        if timeout is not None:
            return super().select(timeout)
        asked = False
        while not asked:
            asked = self.asked.exists()
            ready = super().select(0.1)
            if ready:
                return ready
        self.asked.unlink()
        press = functools.partial(ctypes.CDLL(None)["raise"], signal.SIGINT)
        wait = functools.partial(select.select, [self.fileno()], [], [])
        list(map(operator.call, (press, wait)))
        return super().select(0)


def main() -> None:
    import f6_child

    from poisson_labs import downstream, mcp_read

    Pressed.asked = Path(sys.argv.pop(1))

    def runs_on(*_: object, **__: object) -> None:
        Pressed.asked.touch()
        while True:
            time.sleep(0.01)

    downstream.answer = mcp_read.answer = runs_on
    selectors.DefaultSelector = Pressed
    f6_child.main()


if __name__ == "__main__":
    main()
