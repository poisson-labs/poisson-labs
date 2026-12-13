"""Import one package and say what the import did (F1.10).

    python -I -S -B f1_probe.py FOLDER MODULE STAND_INS

FOLDER holds the package (an unpacked wheel). STAND_INS holds empty packages under the names of
the lab's requirements and what they bring, so an import of one succeeds and is seen. Python is
started with no site folder, so nothing else outside the standard library can be found.

Prints one JSON object: the package's `__version__`, every module the import loaded from
outside the standard library, every environment variable it read, every file it opened that is
not a source file of the package or of the standard library, and every connection it tried.
"""

from __future__ import annotations

import json
import os
import sys
import sysconfig
from collections.abc import Iterator, MutableMapping


def main() -> None:
    folder, module, stand_ins = (os.path.realpath(one) for one in sys.argv[1:4])
    module = sys.argv[2]
    sys.dont_write_bytecode = True
    library = {os.path.realpath(os.path.dirname(os.__file__))}
    for name in ("stdlib", "platstdlib"):
        path = sysconfig.get_path(name)
        if path:
            library.add(os.path.realpath(path))
    package = os.path.join(folder, module)

    seen: dict[str, list[str]] = {"opened": [], "connections": [], "environment": []}
    watching = False

    class Watched(MutableMapping):  # type: ignore[type-arg]
        def __init__(self, real: MutableMapping) -> None:  # type: ignore[type-arg]
            self._real = real

        def _note(self, key: object) -> None:
            if watching:
                seen["environment"].append(os.fsdecode(key) if isinstance(key, (str, bytes)) else repr(key))

        def __getitem__(self, key):  # type: ignore[no-untyped-def]
            self._note(key)
            return self._real[key]

        def __contains__(self, key: object) -> bool:
            self._note(key)
            return key in self._real

        def __iter__(self) -> Iterator:  # type: ignore[type-arg]
            self._note("(every variable)")
            return iter(self._real)

        def __len__(self) -> int:
            return len(self._real)

        def __setitem__(self, key, value) -> None:  # type: ignore[no-untyped-def]
            self._real[key] = value

        def __delitem__(self, key) -> None:  # type: ignore[no-untyped-def]
            del self._real[key]

        def copy(self) -> dict:  # type: ignore[type-arg]
            self._note("(every variable)")
            return dict(self._real)

    os.environ = Watched(os.environ)  # type: ignore[assignment]
    if hasattr(os, "environb"):
        os.environb = Watched(os.environb)  # type: ignore[assignment]

    def inside(path: str, top: str) -> bool:
        return path == top or path.startswith(top + os.sep)

    def hook(event: str, args: tuple) -> None:  # type: ignore[type-arg]
        if not watching:
            return
        if event == "open":
            path = args[0]
            if isinstance(path, int):
                return
            real = os.path.realpath(os.fsdecode(path))
            if any(inside(real, top) for top in library) or inside(real, stand_ins):
                return
            if inside(real, package) and real.endswith((".py", ".pyc")):
                return
            seen["opened"].append(real)
        elif event in {
            "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname",
            "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
        }:  # fmt: skip
            seen["connections"].append(event)

    sys.addaudithook(hook)
    sys.path[:0] = [folder, stand_ins]
    before = set(sys.modules)
    watching = True
    loaded = __import__(module)
    watching = False
    new = sorted(set(sys.modules) - before)
    outside = [name for name in new if name.split(".")[0] not in sys.stdlib_module_names
               and name.split(".")[0] != module]
    print(json.dumps({
        "version": getattr(loaded, "__version__", None),
        "file": os.path.realpath(getattr(loaded, "__file__", "") or ""),
        "outside": outside,
        "loaded": [name for name in new if name.split(".")[0] != module],
        **seen,
    }))  # fmt: skip


main()
