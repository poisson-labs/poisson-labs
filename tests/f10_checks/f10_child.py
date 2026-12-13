"""What runs round `poisson` in a child process of F10's tests: every connection and every name
lookup the command tries is written down, and anything that is not this machine's loopback is
refused before it is tried. Nothing here is the lab's code.

    python f10_child.py <log file> <args of `python -m poisson_labs` ...>

`F10_NO_SOCKETS=1` refuses every socket call, loopback too (PR.2). `F10_MODEL_RAISES=1` makes
every way to a model raise (PR.65): importing `poisson_labs.model` is refused.
"""

from __future__ import annotations

import json
import os
import runpy
import sys

LOG = sys.argv[1]
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def note(kind: str, host: str) -> None:
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"kind": kind, "host": host, "pid": os.getpid()}) + "\n")


def hook(event: str, args: tuple) -> None:
    if event == "socket.connect":
        address = args[1]
        host = str(address[0]) if isinstance(address, tuple) else str(address)
    elif event == "socket.getaddrinfo":
        host = str(args[0])
    elif event in ("socket.bind", "socket.__new__") and os.environ.get("F10_NO_SOCKETS"):
        note("socket", event)
        raise OSError("F10's tests: this command may open no socket")
    elif event == "import" and os.environ.get("F10_MODEL_RAISES") and str(args[0]).split(".")[:2] == ["poisson_labs", "model"]:
        note("model", str(args[0]))
        raise ImportError("F10's tests: the run loads no model")
    else:
        return
    note("connect" if event == "socket.connect" else "lookup", host)
    if os.environ.get("F10_NO_SOCKETS") or host not in LOOPBACK:
        raise OSError(f"F10's tests: no connection beyond loopback ({host})")


sys.addaudithook(hook)
sys.argv = ["poisson", *sys.argv[2:]]
runpy.run_module("poisson_labs", run_name="__main__", alter_sys=True)
