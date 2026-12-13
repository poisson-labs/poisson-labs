"""How the MCP server's tests start the lab's command in a child process.

    python f6_child.py mcp --dir FOLDER
    python f6_child.py mcp install --for claude-code

It runs `poisson_labs.cli:main` with the arguments given, which is what the `poisson` script and
`python -m poisson_labs` run. Before that, and only when the test asks through the
environment:

- `F6_FAKE`: the stand-in for the downstream layer (`f6_fake_downstream.py`) takes the place
  of `poisson_labs.downstream`, so nothing here depends on the real layer.
- `F6_AUDIT`: every file opened for writing, every rename, removal and new folder, every
  program started and every network call attempted is written to that file, one JSON line each,
  before it happens. The tests read it; the lab's code cannot tell it is there.
- `F6_NO_NETWORK`: connect, bind, listen, accept and every name lookup raise (F6.6; the event
  loop's own local socket pair is left alone).
- `F6_DIE_AT=rename`: the process ends at once, before its first rename happens, as an
  interrupted install would (F6.28).
"""

from __future__ import annotations

import json
import os
import sys

_WRITES = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_FILE_EVENTS = (
    "os.rename",
    "os.mkdir",
    "os.remove",
    "os.rmdir",
    "os.symlink",
    "os.link",
    "os.truncate",
    "os.chmod",
    "shutil.copyfile",
    "shutil.copytree",
    "shutil.move",
    "shutil.rmtree",
)
_PROGRAM_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork")
_NETWORK_EVENTS = (
    "socket.connect",
    "socket.bind",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.sendto",
    "socket.sendmsg",
)


def _text(value: object) -> object:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if isinstance(value, (list, tuple)):
        return [_text(v) for v in value]
    return repr(value)


def _watch(log: str, die_at: str | None) -> None:
    out = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)

    def note(kind: str, event: str, args: tuple[object, ...]) -> None:
        try:
            line = json.dumps(
                {"kind": kind, "event": event, "args": [_text(a) for a in args], "cwd": os.getcwd()}
            )
            os.write(out, (line + "\n").encode("utf-8"))
        except Exception:  # the hook must never change what the command does
            pass

    def hook(event: str, args: tuple[object, ...]) -> None:
        if event == "open":
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            if flags & _WRITES:
                note("write", event, args[:1])
        elif event in _FILE_EVENTS:
            if event == "os.rename" and die_at == "rename":
                note("died", event, args[:2])
                os._exit(97)
            note("file", event, args[:2])
        elif event in _PROGRAM_EVENTS:
            note("program", event, args[:2])
        elif event in _NETWORK_EVENTS:
            note("network", event, ())

    sys.addaudithook(hook)


def _no_network() -> None:
    import socket

    def refuse(*args: object, **kwargs: object) -> None:
        raise OSError("F6's tests allow no network")

    for name in ("connect", "connect_ex", "bind", "listen", "accept", "sendto", "sendmsg"):
        setattr(socket.socket, name, refuse)
    for name in (
        "create_connection",
        "create_server",
        "getaddrinfo",
        "gethostbyname",
        "gethostbyname_ex",
        "gethostbyaddr",
        "getnameinfo",
    ):
        setattr(socket, name, refuse)


def main() -> None:
    sys.dont_write_bytecode = True
    here = os.path.dirname(os.path.abspath(__file__))
    if os.environ.get("F6_FAKE"):
        import poisson_labs

        sys.path.insert(0, here)
        import f6_fake_downstream as fake

        sys.modules["poisson_labs.downstream"] = fake
        poisson_labs.downstream = fake  # type: ignore[attr-defined]
    if os.environ.get("F6_NO_NETWORK"):
        _no_network()
    if os.environ.get("F6_AUDIT"):
        _watch(os.environ["F6_AUDIT"], os.environ.get("F6_DIE_AT"))

    from poisson_labs.cli import main as lab

    raise SystemExit(lab(sys.argv[1:]))


if __name__ == "__main__":
    main()
