"""What F8's tests put round the lab in a child process.

Python imports a module named `sitecustomize` at start when one is on its path. The tests put
this folder first on `PYTHONPATH`, so it runs before the lab does. Each part is asked for
through the environment, and does nothing when it is not:

- `F8_GUARD`: a JSON file. The watch of `f8_guard.py` is put on duty from it: no program
  starts, no call leaves this machine, the names it maps reach the local stand-ins, free space
  is what it says, and everything seen is written to its `log`.
- `F8_HIDE`: package names, comma-separated, that are not installed in this child: importing
  one fails as it does when an extra is missing, and its distribution is not found.
- `F8_MODULES`: the names of the loaded modules are written to that file when the process ends.

The lab's code cannot tell any of it is there.
"""

from __future__ import annotations

import os
import sys


def _hide(names: frozenset[str]) -> None:
    import importlib.machinery

    class Hidden:
        """Stands before every other finder and says these packages are not there."""

        @staticmethod
        def find_spec(name: str, path: object = None, target: object = None) -> None:
            if name.partition(".")[0] in names:
                raise ModuleNotFoundError(f"No module named {name.partition('.')[0]!r}", name=name.partition(".")[0])
            return None

        @staticmethod
        def invalidate_caches() -> None:
            pass

    sys.meta_path.insert(0, Hidden)

    def gate(finder: object) -> None:
        find = getattr(finder, "find_distributions", None)
        if find is None:
            return

        def find_distributions(*args: object, **named: object) -> object:
            for distribution in find(*args, **named):
                try:
                    name = str(distribution.metadata["Name"] or "")
                except Exception:  # noqa: BLE001
                    name = ""
                if name.lower().replace("_", "-").replace(".", "-") not in names:
                    yield distribution

        try:
            finder.find_distributions = find_distributions  # type: ignore[attr-defined]
        except (AttributeError, TypeError):
            pass

    for finder in list(sys.meta_path):
        if finder is not Hidden and finder is not importlib.machinery.BuiltinImporter:
            gate(finder)


def _modules(file: str) -> None:
    import atexit

    def write() -> None:
        with open(file, "w", encoding="utf-8") as out:
            out.write("\n".join(sorted(sys.modules)))

    atexit.register(write)


def _guard(file: str) -> None:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        import f8_guard
    finally:
        del sys.path[0]
    f8_guard.install(f8_guard.from_file(file))


if os.environ.get("F8_HIDE"):
    _hide(frozenset(name.strip() for name in os.environ["F8_HIDE"].split(",") if name.strip()))
if os.environ.get("F8_MODULES"):
    _modules(os.environ["F8_MODULES"])
if os.environ.get("F8_GUARD"):
    _guard(os.environ["F8_GUARD"])
