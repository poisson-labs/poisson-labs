"""Call a project's build backend by hand, with the network barred (F1.5, F1.6).

    python -I f1_build.py requires|wheel|sdist SOURCE OUT RECORD

Run by the Python of an environment that already holds the build's requirements. Every attempt
to reach the network is written to RECORD before it is refused. Prints one JSON value: the
further requirements the backend asks for, or the name of the file it built.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tomllib

BARRED = {
    "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname",
    "socket.gethostbyaddr", "socket.sendto", "socket.sendmsg",
}  # fmt: skip


def main() -> None:
    mode, source, out, record = sys.argv[1:5]

    def bar(event: str, args: tuple) -> None:  # type: ignore[type-arg]
        if event in BARRED:
            with open(record, "a", encoding="utf-8") as note:
                note.write(f"{event} {args[1:]!r}\n")
            raise OSError("the network is barred during a build")

    sys.addaudithook(bar)
    os.chdir(source)
    with open("pyproject.toml", "rb") as file:
        system = tomllib.load(file).get("build-system", {})
    for path in reversed(system.get("backend-path", [])):
        sys.path.insert(0, os.path.join(source, path))
    name, _, inner = system.get("build-backend", "setuptools.build_meta:__legacy__").partition(":")
    backend = importlib.import_module(name)
    for part in filter(None, inner.split(".")):
        backend = getattr(backend, part)

    if mode == "requires":
        more = []
        for hook in ("get_requires_for_build_wheel", "get_requires_for_build_sdist"):
            if hasattr(backend, hook):
                more += list(getattr(backend, hook)())
        print(json.dumps(sorted(set(more))))
    elif mode == "wheel":
        print(json.dumps(backend.build_wheel(out)))
    elif mode == "sdist":
        print(json.dumps(backend.build_sdist(out)))
    else:
        raise SystemExit(f"unknown mode {mode}")


main()
