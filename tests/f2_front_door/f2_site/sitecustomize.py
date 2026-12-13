"""What F2's tests put round the lab's command in a child process.

Python imports a module named `sitecustomize` at start when one is on its path. The tests put
this folder first on `PYTHONPATH`, so it runs before `poisson`, `python -m poisson_labs` or
`main(argv)` does, whichever way the command is started. Each part is asked for through the
environment, and does nothing when it is not:

- `F2_SITES`: the folders the test's own Python finds its packages in, added the way Python adds
  its own, so the lab is found however it was installed.
- `F2_WORLD`: a folder of made-up installed packages (`f2_support.Box.world`). From then on
  `mcp`, `poisson_graph` and `poisson_graph.downstream`, and the distributions `mcp` and
  `poisson-graph`, are found there and nowhere else: what the folder holds is installed, what
  it does not hold is not. `poisson_labs.downstream` is `F2_F7`, a stand-in for F7, which can be
  imported exactly when `poisson_graph.downstream` can.
- `F2_LAB_VERSION`: `poisson_labs.__version__` is set to it before the command runs.
- `F2_AUDIT`: every file opened, every rename, removal and new folder, every program started and
  every network call attempted is written to that file, one JSON line each, before it happens.
- `F2_NO_NETWORK`: making a socket, and every name lookup, raises.
- `F2_ONLY_LOOPBACK`: `127.0.0.1:PORT`. A connection to that address is let through; every
  other connection, and every other name lookup, raises.
- `F2_MODULES`: the names of the loaded modules are written to that file when the process ends.
- `F2_STDOUT`: `fails` makes every write to standard output raise a `RuntimeError` whose text is
  `F2_STDOUT_TEXT`; `interrupted` makes it raise `KeyboardInterrupt`, as Ctrl-C does.

The lab's code cannot tell any of it is there.
"""

from __future__ import annotations

import os
import sys

#: Top-level packages: `poisson_graph.downstream` is found under `poisson_graph`, not as a
#: package of its own.
_MODULES = ("mcp", "poisson_graph", "poisson_labs_demo",
            "poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break")  # fmt: skip
# The four other tools, the demo and the lab's own metadata are made up too, and so is the lab's
# tested-with table. f2_one_install.py says what the folder holds.
_DISTRIBUTIONS = ("mcp", "poisson-graph", "poisson-prove", "poisson-trace", "poisson-tasks",
                  "poisson-break", "poisson-labs-demo", "poisson-labs")  # fmt: skip
_F7 = "poisson_labs.downstream"
_TESTED = "poisson_labs._tested"


def _sites(folders: str) -> None:
    import site

    for folder in folders.split(os.pathsep):
        if folder:
            site.addsitedir(folder)


def _name(distribution: object) -> str:
    try:
        name = distribution.metadata["Name"]  # type: ignore[attr-defined]
    except Exception:
        return ""
    return str(name or "").lower().replace("_", "-").replace(".", "-")


class _Gate:
    """A finder of this Python's own, with the made-up packages' names taken out of its sight."""

    def __init__(self, inner: object) -> None:
        self._inner = inner

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name.partition(".")[0] in _MODULES or name in (_F7, _TESTED):
            return None
        return self._inner.find_spec(name, path, target)  # type: ignore[attr-defined]

    def find_distributions(self, *args: object, **kwargs: object) -> object:
        find = getattr(self._inner, "find_distributions", None)
        if find is None:
            return
        for distribution in find(*args, **kwargs):
            if _name(distribution) not in _DISTRIBUTIONS:
                yield distribution

    def invalidate_caches(self) -> None:
        invalidate = getattr(self._inner, "invalidate_caches", None)
        if invalidate is not None:
            invalidate()


class _World:
    """Finds the made-up packages in the test's folder, and F7's stand-in."""

    def __init__(self, folder: str, f7: str | None) -> None:
        # Imported here, before this finder is asked for anything, so that finding a module
        # never has to import one.
        from importlib.machinery import PathFinder
        from importlib.metadata import DistributionFinder, MetadataPathFinder
        from importlib.util import spec_from_file_location

        self._folder = folder
        self._f7 = f7
        self._path_finder = PathFinder
        self._context = DistributionFinder.Context
        self._metadata = MetadataPathFinder
        self._spec_from_file = spec_from_file_location

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name.partition(".")[0] in _MODULES:
            return self._path_finder.find_spec(name, [self._folder] if path is None else path)
        if name == _F7 and self._f7:
            # The stand-in imports `poisson_graph.downstream` as the real F7 does, so it
            # cannot be imported when that package is not in the made-up folder.
            return self._spec_from_file(name, self._f7)
        if name == _TESTED and os.path.isfile(os.path.join(self._folder, "_tested.py")):
            return self._spec_from_file(name, os.path.join(self._folder, "_tested.py"))
        return None

    def find_distributions(self, context: object = None) -> object:
        name = getattr(context, "name", None)
        return self._metadata.find_distributions(self._context(name=name, path=[self._folder]))

    def invalidate_caches(self) -> None:
        pass


def _world(folder: str, f7: str | None) -> None:
    import importlib

    kept = []
    for finder in sys.meta_path:
        own = getattr(finder, "__module__", "") == "_frozen_importlib"  # built-in and frozen
        kept.append(finder if own else _Gate(finder))
    sys.meta_path[:] = [_World(folder, f7), *kept]
    importlib.invalidate_caches()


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
    "os.chown",
    "os.utime",
    "shutil.copyfile",
    "shutil.copytree",
    "shutil.move",
    "shutil.rmtree",
    "tempfile.mkstemp",
    "tempfile.mkdtemp",
)
_PROGRAM_EVENTS = (
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "os.fork",
    "os.forkpty",
    "os.startfile",
    "pty.spawn",
)
_NETWORK_EVENTS = (
    "socket.__new__",
    "socket.connect",
    "socket.bind",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.getnameinfo",
    "socket.sendto",
    "socket.sendmsg",
    "urllib.Request",
    "http.client.connect",
    "f2.refused",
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


def _watch(log: str) -> None:
    import json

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
            note("write" if flags & _WRITES else "read", event, args[:1])
        elif event in _FILE_EVENTS:
            note("file", event, args[:2])
        elif event in _PROGRAM_EVENTS:
            note("program", event, args[:2])
        elif event in _NETWORK_EVENTS:
            note("network", event, ())

    sys.addaudithook(hook)


def _no_network() -> None:
    import socket

    def refuse(*args: object, **kwargs: object) -> None:
        sys.audit("f2.refused")  # so an attempt shows in the record even when it is caught
        raise OSError("F2's tests allow no network")

    class NoSocket(socket.socket):
        def __init__(self, *args: object, **kwargs: object) -> None:
            refuse()

    socket.socket = NoSocket  # type: ignore[misc]
    for name in (
        "socketpair",
        "create_connection",
        "create_server",
        "fromfd",
        "getaddrinfo",
        "gethostbyname",
        "gethostbyname_ex",
        "gethostbyaddr",
        "getnameinfo",
    ):
        setattr(socket, name, refuse)


def _only_loopback(allowed: str) -> None:
    import socket

    host, _, port = allowed.rpartition(":")
    one = (host, int(port))
    real_lookup = socket.getaddrinfo

    def refuse(*args: object, **kwargs: object) -> None:
        sys.audit("f2.refused")
        raise OSError("F2's tests allow no network")

    def lookup(name: object, service: object, *args: object, **kwargs: object) -> object:
        if (name, int(service) if isinstance(service, (int, str)) and str(service).isdigit() else None) != one:
            refuse()
        return real_lookup(name, service, *args, **kwargs)  # type: ignore[arg-type]

    class OneAddress(socket.socket):
        def connect(self, address: object) -> None:
            if not (isinstance(address, tuple) and tuple(address[:2]) == one):
                refuse()
            super().connect(address)  # type: ignore[arg-type]

        def connect_ex(self, address: object) -> int:
            if not (isinstance(address, tuple) and tuple(address[:2]) == one):
                refuse()
            return super().connect_ex(address)  # type: ignore[arg-type]

        def bind(self, address: object) -> None:
            refuse()

        def sendto(self, *args: object) -> int:  # type: ignore[override]
            refuse()
            return 0

    socket.socket = OneAddress  # type: ignore[misc]
    socket.getaddrinfo = lookup  # type: ignore[assignment]
    for name in ("socketpair", "create_server", "fromfd", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        setattr(socket, name, refuse)


def _modules(file: str) -> None:
    import atexit

    def write() -> None:
        try:
            with open(file, "w", encoding="utf-8") as out:
                out.write("\n".join(sorted(sys.modules)))
        except Exception:
            pass

    atexit.register(write)

    def at_exec(event: str, args: tuple[object, ...]) -> None:
        # A process that is replaced never reaches its exit, so what was loaded is
        # written when the replacing starts.
        if event == "os.exec":
            write()

    sys.addaudithook(at_exec)


class _Broken:
    """Standard output whose every write raises."""

    def __init__(self, inner: object, error: BaseException) -> None:
        self._inner = inner
        self._error = error

    def write(self, *args: object, **kwargs: object) -> int:
        raise self._error

    def writelines(self, *args: object, **kwargs: object) -> None:
        raise self._error

    @property
    def buffer(self) -> object:
        return _Broken(getattr(self._inner, "buffer", self._inner), self._error)

    @property
    def raw(self) -> object:
        return _Broken(getattr(self._inner, "raw", self._inner), self._error)

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


def _stdout(how: str, text: str) -> None:
    error: BaseException = KeyboardInterrupt() if how == "interrupted" else RuntimeError(text)
    sys.stdout = _Broken(sys.stdout, error)  # type: ignore[assignment]


def _start() -> None:
    env = os.environ
    if env.get("F2_SITES"):
        _sites(env["F2_SITES"])
    if env.get("F2_WORLD"):
        _world(env["F2_WORLD"], env.get("F2_F7"))
    if env.get("F2_LAB_VERSION"):
        # The lab's own version, set before the command reads it (F2.28's `--pre`).
        import poisson_labs

        poisson_labs.__version__ = env["F2_LAB_VERSION"]
    if env.get("F2_NO_NETWORK"):
        _no_network()
    if env.get("F2_ONLY_LOOPBACK"):
        _only_loopback(env["F2_ONLY_LOOPBACK"])
    if env.get("F2_MODULES"):
        _modules(env["F2_MODULES"])
    if env.get("F2_STDOUT"):
        _stdout(env["F2_STDOUT"], env.get("F2_STDOUT_TEXT", "F2's tests broke standard output"))
    if env.get("F2_AUDIT"):
        _watch(env["F2_AUDIT"])  # last, so the harness's own steps above are not in the record


_start()
