"""What the tests of signing in put round the lab's command in a child process, and round every
process that child starts.

Python imports a module named `sitecustomize` at start when one is on its path. The tests put this
folder first on `PYTHONPATH`, so it runs before `poisson` does. The lab's code cannot tell it is
there. Always on, wherever `F3_LOG` is set:

- **No network.** A connection to an address that is not this machine's is refused, and so is
  looking a name up, each written down with the host and the port it was for. A connection to this
  machine is let through and written down too.
- **No real keychain.** Starting `/usr/bin/security`, in any form, is refused and written down. The
  box a test runs in fails that test for it, whatever the command did next (`f3_support.Box`).
- Every program started is written down with its arguments and its environment, and so is every
  file opened or changed under `.poisson/cloud`.

Asked for through the environment:

- `F3_SECURITY`: the one name the cloud package has for the keychain program,
  `poisson_labs.cloud._keep.SECURITY`, is set to it: the stand-in keychain, or a file that is not
  there. A cloud package with no such name cannot be loaded, so that no test can miss.
- `F3_CLOCK`: a file holding how many seconds have passed since `F3_START`. The cloud package's
  clock, `poisson_labs.cloud._clock`, reads it, and its `sleep` adds to it and returns at once.
- `F3_INTERRUPT`: at that many sleeps, counted from one, the process gets the signal Ctrl-C sends.
- `F3_LATE`: `N:SECONDS`, so many seconds more pass at that sleep, as when the machine was asleep.
- `F3_STRIKE`: at that line the cloud package runs, counted from one, the process gets the signal
  Ctrl-C sends; `N+`, and at the lines after it too. `F3_LINES`: a file the lines are written to, one a line, as they are run.
- `F3_HOLDS_FILES`: `on`, and no file under `.poisson/cloud` that a sign-in left can be removed; or
  the name of the one that cannot.
- `F3_REFUSES_FILE`: `N`, and the Nth thing done to a file under `.poisson/cloud` is refused; `N+`,
  and so is all after it.
- `F3_CLOUD`: `on` sets `poisson_labs._released.CLOUD`.
- `F3_TIMEOUT`: the longest any socket waits, in seconds. What it was told to wait is written down.
"""

from __future__ import annotations

import os
import sys

KEYCHAIN = "/usr/bin/security"
HOOKED = ("poisson_labs._released", "poisson_labs.cloud._keep", "poisson_labs.cloud._clock")


# --- the log ------------------------------------------------------------------------------------


def _logger(path: str):  # noqa: ANN202
    import json

    out = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)

    def note(kind: str, **what: object) -> None:
        line = json.dumps({"kind": kind, "pid": os.getpid(), **what}, default=repr)
        try:
            os.write(out, (line + "\n").encode("utf-8", "backslashreplace"))
        except OSError:
            pass                    # a process that closed every descriptor of its own

    return note


def _text(value: object) -> object:
    if isinstance(value, bytes):
        return value.decode("utf-8", "backslashreplace")
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    return value


# --- the network --------------------------------------------------------------------------------


def _here(host: object) -> bool:
    """Whether this is one of this machine's own addresses, written as a number."""
    text = str(_text(host)).strip("[]")
    return text == "::1" or (text.startswith("127.") and text.replace(".", "").isdigit())


def _a_number(host: object) -> bool:
    """Whether this is an address written as a number, which asking about looks nothing up."""
    import ipaddress

    try:
        ipaddress.ip_address(str(_text(host)).strip("[]").partition("%")[0])
    except ValueError:
        return False
    return True


def _network(note, longest: float | None) -> None:  # noqa: ANN001
    import socket

    def refuse(kind: str, host: object, port: object) -> None:
        note(kind, host=_text(host), port=_text(port))
        raise OSError("the tests of signing in allow no network")

    real = socket.socket

    class Guarded(real):  # type: ignore[misc, valid-type]
        def _to(self, address: object) -> None:
            if self.family not in (socket.AF_INET, socket.AF_INET6):
                return
            host, port = (address[0], address[1]) if isinstance(address, tuple) and len(address) > 1 else (address, None)
            if not _here(host):
                refuse("refused", host, port)
            note("connected", host=host, port=port, waits=getattr(self, "_told", None))

        def settimeout(self, value: float | None) -> None:
            self._told = value
            super().settimeout(value if longest is None or value is None else min(value, longest))

        def connect(self, address: object) -> None:  # type: ignore[override]
            self._to(address)
            return super().connect(address)

        def connect_ex(self, address: object) -> int:  # type: ignore[override]
            self._to(address)
            return super().connect_ex(address)

        def sendto(self, *args: object) -> int:  # type: ignore[override]
            self._to(args[-1])
            return super().sendto(*args)

    socket.socket = Guarded  # type: ignore[misc]

    def looked_up(inner):  # noqa: ANN001, ANN202
        def look(host: object, *args: object, **kwargs: object) -> object:
            if host not in (None, "", b"") and not _here(host):
                refuse("refused" if _a_number(host) else "looked up", host, args[0] if args else kwargs.get("port"))
            return inner(host, *args, **kwargs)

        return look

    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        setattr(socket, name, looked_up(getattr(socket, name)))


# --- programs and files -------------------------------------------------------------------------

_STARTS = ("subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn", "os.system", "pty.spawn")
_CHANGES = ("os.rename", "os.mkdir", "os.remove", "os.rmdir", "os.symlink", "os.link", "os.chmod", "os.truncate", "shutil.rmtree")


def _watch(note) -> None:  # noqa: ANN001
    folder = os.path.join(".poisson", "cloud")
    holds = {"on": ("account.json", "token.cli")}.get(os.environ.get("F3_HOLDS_FILES", ""), (os.environ.get("F3_HOLDS_FILES"),))
    refused, done = os.environ.get("F3_REFUSES_FILE", ""), [0]

    def words(value: object) -> list[object]:
        return [_text(one) for one in value] if isinstance(value, (list, tuple)) else [_text(value)]

    def hook(event: str, args: tuple[object, ...]) -> None:
        if event in _STARTS:
            program = _text(args[0]) if args else None
            argv = words(args[1]) if len(args) > 1 and event != "os.system" else [program]
            given = args[3] if event == "subprocess.Popen" and len(args) > 3 else args[2] if len(args) > 2 else None
            env = {str(_text(k)): _text(v) for k, v in given.items()} if isinstance(given, dict) else dict(os.environ)
            note("program", event=event, program=program, argv=argv, env=env)
            if any(KEYCHAIN in str(one) for one in (program, *argv)):
                note("real keychain", argv=argv)
                raise PermissionError("the tests of signing in never start the real keychain")
        elif event == "open" or event in _CHANGES:
            paths = [str(_text(one)) for one in args[:2] if isinstance(one, (str, bytes, os.PathLike))][: 1 if event == "open" else 2]
            for one in paths:
                if folder in one:
                    note("cloud file", event=event, path=one)
                    if event == "os.remove" and os.path.basename(one) in holds and os.path.lexists(one):
                        raise PermissionError("the tests of signing in hold this file")
                    done[0] += 1
                    if refused and (done[0] == int(refused.rstrip("+")) or refused.endswith("+") and done[0] > int(refused[:-1])):
                        raise PermissionError("the tests of signing in refuse this")

    sys.addaudithook(hook)


# --- the three names the tests set --------------------------------------------------------------


def _set_names(module) -> None:  # noqa: ANN001
    env = os.environ
    if module.__name__ == "poisson_labs._released":
        if env.get("F3_CLOUD") == "on":
            module.CLOUD = True
        return
    wanted = ("SECURITY",) if module.__name__.endswith("._keep") else ("monotonic", "now", "sleep")
    missing = [name for name in wanted if not hasattr(module, name)]
    if missing:
        raise ImportError(f"{module.__name__} has no {', '.join(missing)}, which the tests set")
    if module.__name__.endswith("._keep"):
        module.SECURITY = env.get("F3_SECURITY") or "/nowhere/security"
        return
    if not env.get("F3_CLOCK"):
        return
    from datetime import datetime, timedelta

    slept = [0]

    def passed() -> float:
        with open(env["F3_CLOCK"], encoding="utf-8") as held:
            return float(held.read() or 0)

    def sleep(seconds: float) -> None:
        slept[0] += 1
        at, _, more = env.get("F3_LATE", "").partition(":")
        now = passed() + max(0.0, float(seconds)) + (float(more) if at == str(slept[0]) else 0.0)
        with open(env["F3_CLOCK"], "w", encoding="utf-8") as held:
            held.write(repr(now))
        if env.get("F3_INTERRUPT") == str(slept[0]):
            import signal
            import time

            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(5)           # the signal is taken here, and ends it

    module.sleep = sleep
    module.monotonic = lambda: 1000.0 + passed()
    module.now = lambda: datetime.fromisoformat(env["F3_START"]) + timedelta(seconds=passed())


class _Loader:
    def __init__(self, inner: object) -> None:
        self._inner = inner

    def create_module(self, spec: object) -> object:
        return self._inner.create_module(spec)  # type: ignore[attr-defined]

    def exec_module(self, module: object) -> None:
        self._inner.exec_module(module)  # type: ignore[attr-defined]
        _set_names(module)

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


class _Finder:
    """Finds those modules as Python does, and sets their names once each has run."""

    busy = False

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name not in HOOKED or self.busy:
            return None
        from importlib.util import find_spec

        self.busy = True
        try:
            spec = find_spec(name)
        finally:
            self.busy = False
        if spec is not None and spec.loader is not None:
            spec.loader = _Loader(spec.loader)  # type: ignore[assignment]
        return spec


# --- Ctrl-C at any line --------------------------------------------------------------------------


def _strike() -> None:
    package, ran, strike = os.path.join("poisson_labs", "cloud", ""), [0], os.environ.get("F3_STRIKE") or "0"
    at, on = int(strike.rstrip("+")), strike.endswith("+")
    lines = open(os.environ["F3_LINES"], "a", encoding="utf-8") if os.environ.get("F3_LINES") else None  # noqa: SIM115

    def line(frame, event, arg):  # noqa: ANN001, ANN202
        if event == "line":
            ran[0] += 1
            if lines is not None:
                lines.write(f"{os.path.basename(frame.f_code.co_filename)}:{frame.f_lineno}\n")
                lines.flush()
            if ran[0] == at or (on and ran[0] > at):
                import signal

                if not on:
                    sys.settrace(None)
                os.kill(os.getpid(), signal.SIGINT)
        return line

    # A module's own lines, and a class's, run once, when it is imported, before the command has done
    # anything. Only a function's code has the first of these flags.
    def call(frame, event, arg):  # noqa: ANN001, ANN202
        return line if package in frame.f_code.co_filename and frame.f_code.co_flags & 1 else None

    def again(frame, event, arg):  # noqa: ANN001, ANN202
        if sys.gettrace() is None:              # a trace that raised is taken away
            sys.settrace(call)

    sys.settrace(call)
    if on:
        sys.setprofile(again)


def _start() -> None:
    env = os.environ
    if not env.get("F3_LOG"):
        return
    note = _logger(env["F3_LOG"])
    _network(note, float(env["F3_TIMEOUT"]) if env.get("F3_TIMEOUT") else None)
    sys.meta_path.insert(0, _Finder())
    _watch(note)
    if env.get("F3_STRIKE") or env.get("F3_LINES"):
        _strike()


_start()
