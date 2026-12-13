"""The recorder the local server's jobs reach.

    can_record(folder)                                      -> (True, None) | (False, "cannot_record")
    cited(folder)                                           -> "<path>:<line>" of a client on a fixed address, or None
    record(*, tapes, scenarios, environ, cap_usd=None, script=None, …)    -> a session
    seal(*, tapes, rows, run, salt=None)                    -> {"tapes": [entries], "removed": <count>}
    replay(tape)                                            -> a one-tape replay session
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

NAME = "poisson-labs"


#: The most Python files the recorder's own look parses.
LOOK_LIMIT = 2_000
_SKIPPED = frozenset({"__pycache__", "node_modules", "site-packages", "venv", "env"})
_CLIENTS = frozenset({"OpenAI", "AsyncOpenAI", "Anthropic", "AsyncAnthropic"})


def _read(folder: str | os.PathLike[str]) -> dict[str, Any]:
    """The setup read's answer to whether a system can be recorded, `{value, which, cited}`:
    `value` is `True`, `False`, or `None` where it found no model client it can tell about. The
    folder is walked and its Python parsed; no program is started."""
    from poisson_labs.setup import _data, _listing, _python, _read

    root = Path(os.path.abspath(folder))
    names = [name for name in _listing._walked(root) if os.path.lexists(root / name)][: _listing.LIMIT]
    found = _read.Read(root, _read.named(root), True, None)
    texts: dict[str, str] = {}
    scenario_files: list[tuple[str, str]] = []
    for rel in names:
        if _listing.env_like(rel.rsplit("/", 1)[-1]):
            continue
        if rel.endswith(".py"):
            text = _listing.read_text(root, rel)
            if text is not None:
                texts[rel] = text
        elif _data.folder_of(rel) is not None and _listing.wanted(rel):
            text = _listing.read_text(root, rel)
            if text is not None:
                scenario_files.append((rel, text))
    reader = _python.read(texts)
    _read._scenarios(found, scenario_files)
    _read._entry(found, reader)
    _read._recordable(found, reader)
    return dict(found.recordable)


def _fixed_clients(folder: str | os.PathLike[str]) -> list[str]:
    """The recorder's own look, for a folder the setup read cannot tell about: every call to
    `OpenAI`, `AsyncOpenAI`, `Anthropic` or `AsyncAnthropic` (a bare name or an attribute) whose
    `base_url` keyword is a string literal, as `<path from the folder>:<line>` in the order
    met. Python files are parsed with `ast` and nothing is run; hidden folders, caches, virtual
    environments and packages are skipped, a file that does not parse is skipped, and at most
    `LOOK_LIMIT` files are parsed."""
    import ast

    root = Path(os.path.abspath(folder))
    cited: list[str] = []
    parsed = 0
    for top, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _SKIPPED
                         and not os.path.exists(os.path.join(top, d, "pyvenv.cfg")))
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            if parsed >= LOOK_LIMIT:
                return cited
            parsed += 1
            path = Path(top) / name
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, SyntaxError, RecursionError):
                continue
            rel = path.relative_to(root).as_posix()
            lines: list[int] = []
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
                if called in _CLIENTS and any(k.arg == "base_url" and isinstance(k.value, ast.Constant) and isinstance(k.value.value, str)
                                              for k in node.keywords):
                    lines.append(node.lineno)
            cited.extend(f"{rel}:{line}" for line in sorted(lines))
    return cited


def _fixed(folder: str | os.PathLike[str]) -> list[str] | None:
    """The citations of the model clients built on a fixed address; an empty list when every
    client reads its address from the environment. The setup read answers when it can tell;
    where it cannot, the recorder's own look does."""
    found = _read(folder)
    if found.get("value") is True:
        return []
    if found.get("value") is False:
        return [str(cite) for cite in found.get("cited") or []] or _fixed_clients(folder) or [""]
    return _fixed_clients(folder)


class Recorder:
    """The open recorder: the gateway's record mode, the entry that seals a side, and the
    one-tape replayer."""

    name = NAME

    @property
    def version(self) -> str:
        """The recorder's version: the lab package's."""
        import poisson_labs

        return str(poisson_labs.__version__)

    def can_record(self, folder: str | os.PathLike[str]) -> tuple[bool, str | None]:
        """Whether a system can be recorded and replayed: `(True, None)` when every model client
        it uses, the simulated customer's included, reads its address from the environment;
        otherwise `(False, "cannot_record")`. The setup read answers; where it finds no client
        it can tell about, the recorder looks itself for a client built with a literal
        `base_url`. It reads the folder and starts nothing."""
        return (False, "cannot_record") if _fixed(folder) else (True, None)

    def cited(self, folder: str | os.PathLike[str]) -> str | None:
        """The citation of the first model client built on a fixed address,
        `<path from the folder>:<line>` with forward slashes, or `None` when there is none."""
        found = _fixed(folder)
        return (found[0] or None) if found else None

    def record(self, *, tapes: str | os.PathLike[str], scenarios: Any, environ: Mapping[str, str], cap_usd: Any = None,
               script: Mapping[str, Any] | None = None, **more: Any) -> Any:
        """Start a side's gateway in record mode: `gateway(mode="record",
        folder=tapes.parent.parent, side=tapes.name, …)`, every other keyword passed on."""
        from ._gateway import gateway

        side = Path(tapes)
        return gateway(mode="record", folder=side.parent.parent, side=side.name, scenarios=scenarios, environ=environ,
                       cap_usd=cap_usd, script=script, **more)

    def seal(self, *, tapes: str | os.PathLike[str], rows: Iterable[Mapping[str, Any]] | None, run: str | None,
             salt: str | None = None) -> dict[str, Any]:
        """Seal a closed side from its Prove rows: `seal(folder=tapes.parent.parent,
        side=tapes.name, …)`."""
        from ._seal import seal

        side = Path(tapes)
        return seal(folder=side.parent.parent, side=side.name, rows=rows, run=run, salt=salt)

    def replay(self, tape: str | os.PathLike[str]) -> Any:
        """A replay session over one tape, matched by the tape's header."""
        from ._gateway import replay

        return replay(tape)


recorder = Recorder()
