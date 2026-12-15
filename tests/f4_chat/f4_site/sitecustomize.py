"""What F4's tests put round the lab's command in a child process.

Python imports a module named `sitecustomize` at start when one is on its path. The tests put
this folder first on `PYTHONPATH`, so it runs before `poisson` does, however the command is
started. Each part is asked for through the environment, and does nothing when it is not:

- `F4_SITES`: the folders the test's own Python finds its packages in, added the way Python adds
  its own, so the lab is found however it was installed.
- `F4_WORDS`, `F4_MODEL`: a file each. From then on `import poisson_labs.words` gives the first
  and `import poisson_labs.model` the second: the stand-ins for F5 and F8.
- `F4_F7`: a file with an `install(module)` function. When `poisson_labs.downstream` is first
  imported, the real one is loaded and then handed to it, so its `answer` can be recorded.
- `F4_TOOLS`: a folder of made-up installed packages. The five tools' distributions
  (`poisson-prove`, `poisson-trace`, `poisson-tasks`, `poisson-break`, `poisson-graph`) are then
  found there and nowhere else: what the folder holds is installed, what it does not hold is not.
  Graph's own module stays this Python's: the downstream layer imports it.
- `F4_AUDIT`: every file opened, every rename, removal and new folder, every program started and
  every network call attempted is written to that file, one JSON line each, before it happens.
  A network call is written with the address or the name it was for.
- `F4_MODULES`: the names of the loaded modules are written to that file when the process ends.

One part is always on: a connection to an address that is not this machine's is refused, and
so is looking a name up, after being recorded. No test of F4's reaches the network.

The lab's code cannot tell any of it is there.
"""

from __future__ import annotations

import os
import sys

_TOOL_DISTRIBUTIONS = ("poisson-prove", "poisson-trace", "poisson-tasks", "poisson-break", "poisson-graph")
_TOOL_MODULES = ("poisson_prove", "poisson_trace", "poisson_tasks", "poisson_break")
_F7 = "poisson_labs.downstream"


def _sites(folders: str) -> None:
    import site

    for folder in folders.split(os.pathsep):
        if folder:
            site.addsitedir(folder)


# --- the stand-ins for F5 and F8, and the recorder round F7 ---------------------------------------


class _StandIns:
    """Finds the stand-ins by the names of the modules they stand in for."""

    def __init__(self, files: dict[str, str], f7_hook: str | None) -> None:
        from importlib.util import spec_from_file_location

        self._files = files
        self._f7_hook = f7_hook
        self._spec_from_file = spec_from_file_location
        self._busy = False

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name in self._files:
            return self._spec_from_file(name, self._files[name])
        if name == _F7 and self._f7_hook and not self._busy:
            self._busy = True
            try:
                from importlib.util import find_spec

                spec = find_spec(name)
            finally:
                self._busy = False
            if spec is None or spec.loader is None:
                return None
            spec.loader = _Hooked(spec.loader, self._f7_hook, self._spec_from_file)
            return spec
        return None

    def invalidate_caches(self) -> None:
        pass


class _Hooked:
    """A loader that loads the real module and then hands it to a hook."""

    def __init__(self, inner: object, hook: str, spec_from_file: object) -> None:
        self._inner = inner
        self._hook = hook
        self._spec_from_file = spec_from_file

    def create_module(self, spec: object) -> object:
        return self._inner.create_module(spec)  # type: ignore[attr-defined]

    def exec_module(self, module: object) -> None:
        from importlib.util import module_from_spec

        self._inner.exec_module(module)  # type: ignore[attr-defined]
        spec = self._spec_from_file("f4_downstream_hook", self._hook)  # type: ignore[operator]
        hook = module_from_spec(spec)
        spec.loader.exec_module(hook)
        hook.install(module)

    def __getattr__(self, name: str) -> object:
        return getattr(self._inner, name)


def _stand_ins(words: str | None, model: str | None, f7_hook: str | None) -> None:
    files = {}
    if words:
        files["poisson_labs.words"] = words
    if model:
        files["poisson_labs.model"] = model
    sys.meta_path.insert(0, _StandIns(files, f7_hook))


# --- the five tools, installed or not -------------------------------------------------------------


def _name(distribution: object) -> str:
    try:
        name = distribution.metadata["Name"]  # type: ignore[attr-defined]
    except Exception:
        return ""
    return str(name or "").lower().replace("_", "-").replace(".", "-")


class _Gate:
    """A finder of this Python's own, with the five tools taken out of its sight."""

    def __init__(self, inner: object) -> None:
        self._inner = inner

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name.partition(".")[0] in _TOOL_MODULES:
            return None
        return self._inner.find_spec(name, path, target)  # type: ignore[attr-defined]

    def find_distributions(self, *args: object, **kwargs: object) -> object:
        find = getattr(self._inner, "find_distributions", None)
        if find is None:
            return
        for distribution in find(*args, **kwargs):
            if _name(distribution) not in _TOOL_DISTRIBUTIONS:
                yield distribution

    def invalidate_caches(self) -> None:
        invalidate = getattr(self._inner, "invalidate_caches", None)
        if invalidate is not None:
            invalidate()


class _Tools:
    """Finds the made-up tools in the test's folder."""

    def __init__(self, folder: str) -> None:
        from importlib.machinery import PathFinder
        from importlib.metadata import DistributionFinder, MetadataPathFinder

        self._folder = folder
        self._path_finder = PathFinder
        self._context = DistributionFinder.Context
        self._metadata = MetadataPathFinder

    def find_spec(self, name: str, path: object = None, target: object = None) -> object:
        if name.partition(".")[0] in _TOOL_MODULES:
            return self._path_finder.find_spec(name, [self._folder] if path is None else path)
        return None

    def find_distributions(self, context: object = None) -> object:
        name = getattr(context, "name", None)
        return self._metadata.find_distributions(self._context(name=name, path=[self._folder]))

    def invalidate_caches(self) -> None:
        pass


def _tools(folder: str) -> None:
    import importlib

    kept = []
    for finder in sys.meta_path:
        own = getattr(finder, "__module__", "") == "_frozen_importlib" or isinstance(finder, _StandIns)
        kept.append(finder if own else _Gate(finder))
    sys.meta_path[:] = [_Tools(folder), *kept]
    importlib.invalidate_caches()


# --- the watch ------------------------------------------------------------------------------------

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
#: The events that are a call out: each is written with whom it was for.
_NETWORK_EVENTS = (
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
    "f4.refused",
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


def _whom(event: str, args: tuple[object, ...]) -> object:
    """The address or the name a network call was for."""
    if event in ("socket.connect", "socket.bind", "socket.sendto"):
        return _text(args[1]) if len(args) > 1 else None
    if event in ("socket.getaddrinfo", "http.client.connect"):
        return _text(args[0] if event == "socket.getaddrinfo" else args[1]) if len(args) > 1 else None
    if event in ("socket.gethostbyname", "socket.gethostbyaddr", "urllib.Request", "f4.refused"):
        return _text(args[0]) if args else None
    return None


def _watch(log: str) -> None:
    import json

    out = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)

    def note(kind: str, event: str, args: tuple[object, ...], whom: object = None) -> None:
        try:
            line = json.dumps(
                {"kind": kind, "event": event, "args": [_text(a) for a in args], "whom": whom, "cwd": os.getcwd()}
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
            note("network", event, (), _whom(event, args))

    sys.addaudithook(hook)


# --- no call leaves this machine ------------------------------------------------------------------


def _here(host: object) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return host is None
    host = host.strip("[]").lower()
    return host in ("localhost", "::1", "") or host.startswith("127.")


def _stay_here() -> None:
    import socket

    def refuse(whom: object) -> None:
        sys.audit("f4.refused", repr(whom))  # so an attempt shows in the record even when caught
        raise OSError("F4's tests let no call leave this machine")

    real = socket.socket

    class Guarded(real):  # type: ignore[misc, valid-type]
        def _checked(self, address: object) -> None:
            if self.family in (socket.AF_INET, socket.AF_INET6):
                host = address[0] if isinstance(address, tuple) and address else address
                if not _here(host):
                    refuse(address)

        def connect(self, address: object) -> None:  # type: ignore[override]
            self._checked(address)
            return super().connect(address)

        def connect_ex(self, address: object) -> int:  # type: ignore[override]
            self._checked(address)
            return super().connect_ex(address)

        def sendto(self, *args: object) -> int:  # type: ignore[override]
            self._checked(args[-1])
            return super().sendto(*args)

    socket.socket = Guarded  # type: ignore[misc]

    def looked_up(inner: object) -> object:
        def look(host: object, *args: object, **kwargs: object) -> object:
            if not _here(host):
                refuse(host)
            return inner(host, *args, **kwargs)  # type: ignore[operator]

        return look

    for name in ("getaddrinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr"):
        setattr(socket, name, looked_up(getattr(socket, name)))


def _modules(file: str) -> None:
    import atexit

    def write() -> None:
        try:
            with open(file, "w", encoding="utf-8") as out:
                out.write("\n".join(sorted(sys.modules)))
        except Exception:
            pass

    atexit.register(write)


def _start() -> None:
    env = os.environ
    if env.get("F4_SITES"):
        _sites(env["F4_SITES"])
    if env.get("F4_WORDS") or env.get("F4_MODEL") or env.get("F4_F7"):
        _stand_ins(env.get("F4_WORDS"), env.get("F4_MODEL"), env.get("F4_F7"))
    if env.get("F4_TOOLS"):
        _tools(env["F4_TOOLS"])
    if env.get("F4_HARNESS"):
        _stay_here()
    if env.get("F4_MODULES"):
        _modules(env["F4_MODULES"])
    if env.get("F4_AUDIT"):
        _watch(env["F4_AUDIT"])  # last, so the harness's own steps above are not in the record


_start()
