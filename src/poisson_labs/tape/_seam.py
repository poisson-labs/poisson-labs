"""The recorder the local server's jobs reach.

    can_record(folder)                                      -> (True, None) | (False, "cannot_record")
    unrecordable(folder)                                    -> {why, cite, variable} | None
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


#: The most Python files the recorder's own look takes.
LOOK_LIMIT = 2_000
_SKIPPED = frozenset({"__pycache__", "node_modules", "site-packages"})
#: The names an environment's folder often has, and what tells one that lacks Python's own mark
#: (`pyvenv.cfg`): conda's folder, or the files that turn an environment on.
_ENVIRONMENTS = frozenset({"env", "venv"})
_MARKS = ("conda-meta", "bin/activate", "bin/python", "Scripts/activate", "Scripts/python.exe")


def _skipped(top: str, name: str) -> bool:
    """Whether a folder is left out of the look: hidden, a cache, packages or an environment."""
    at = os.path.join(top, name)
    return name.startswith(".") or name in _SKIPPED or os.path.exists(os.path.join(at, "pyvenv.cfg")) \
        or name in _ENVIRONMENTS and any(os.path.lexists(os.path.join(at, mark)) for mark in _MARKS)


def _read(folder: str | os.PathLike[str]) -> dict[str, Any]:
    """The setup read's answer to whether a system can be recorded, `{value, which, cited}`
    and, when `value` is `False`, `why`: `value` is `True`, `False`, or `None` where it found no
    model client it can tell about. The folder is walked and its Python parsed; no program is
    started."""
    return _read_with_variable(folder)[0]


def _read_with_variable(folder: str | os.PathLike[str]) -> tuple[dict[str, Any], str | None]:
    """The setup read's answer, and the variable its first cited client should read."""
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
    return dict(found.recordable), found.address_variable


def _looked(folder: str | os.PathLike[str]) -> list[tuple[str, str, str]]:
    """The recorder's own look over the whole folder, for every client the setup read does not
    follow (one built inside a function, passed straight to another call, or given to the Agents
    SDK as its default client or provider): every OpenAI and Anthropic client and every
    `OpenAIProvider`, under any name the code reaches it by, whose address is not the one a run
    gives it, as it is built or after (`poisson_labs.tape._clients`), as `(<path from the
    folder>:<line>, why, variable)`, the line its address is read at, in the order met. The
    Python files that can reach a client are parsed with `ast` and nothing is run; hidden folders,
    caches, environments and packages are skipped, a file that does not parse is skipped, and at
    most `LOOK_LIMIT` files are looked at."""
    import ast

    from ._clients import Clients, near

    root = Path(os.path.abspath(folder))
    texts: dict[str, str] = {}
    met = 0
    for top, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not _skipped(top, d))
        for name in sorted(files):
            if not name.endswith(".py") or met >= LOOK_LIMIT:
                continue
            met += 1
            path = Path(top) / name
            try:
                texts[path.relative_to(root).as_posix()] = path.read_text(encoding="utf-8")
            except (OSError, ValueError):
                continue
    trees: dict[str, ast.Module] = {}
    for rel in near(texts):
        try:
            trees[rel] = ast.parse(texts[rel])
        except (ValueError, SyntaxError, RecursionError):
            continue
    clients = Clients(trees)
    return list(dict.fromkeys((f"{one.rel}:{one.line}", one.why, one.variable) for rel in trees for one in clients.found(rel)))


def _fixed_clients(folder: str | os.PathLike[str]) -> list[str]:
    """The citations of the recorder's own look (`_looked`), in the order met."""
    return [cited for cited, _, _ in _looked(folder)]


def unrecordable(folder: str | os.PathLike[str]) -> dict[str, str | None] | None:
    """Why a system's model calls would not pass the lab's gateway, read from its folder alone,
    `{why, cite, variable}`, or `None` when every model client it uses takes its address from
    the variable a run sets. `why` is `fixed_address` for an address written in the code and
    `unset_address` for one the run does not set; `cite` is the line it is read at
    (`<path from the folder>:<line>`, or `None` when the read gives none); `variable` is the one
    the client should read. The setup read answers first; when it finds no such client, the
    recorder's own look over the whole folder answers, whether or not the read found clients
    that read their variable, since a client the read does not follow may sit beside them. A
    file the agent never runs (a test, a script) is looked at too. This is the lab's own read,
    whatever recorder stands at the seam."""
    found, variable = _read_with_variable(folder)
    if found.get("value") is False:
        cited = [str(one) for one in found.get("cited") or []]
        return {"why": str(found.get("why") or "fixed_address"), "cite": cited[0] if cited else None, "variable": variable}
    looked = _looked(folder)
    if not looked:
        return None
    from poisson_labs.setup._python import ADDRESS_WORDS

    first = min(looked, key=lambda one: ADDRESS_WORDS.index(one[1]))
    return {"why": first[1], "cite": first[0], "variable": first[2]}


def _fixed(folder: str | os.PathLike[str]) -> list[str] | None:
    """The citations of the model clients whose address a run does not give them; an empty
    list when every client reads the variable a run sets. The setup read answers first; when it
    finds no such client, the recorder's own look over the whole folder does (`unrecordable`)."""
    found = _read(folder)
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
        it uses, the simulated customer's included, takes its address from the variable a run
        sets to the gateway; otherwise `(False, "cannot_record")`. The setup read answers; where
        it finds no such client, the recorder looks over the whole folder for a client whose
        `base_url` is anything else. It reads the folder and starts nothing."""
        return (False, "cannot_record") if _fixed(folder) else (True, None)

    def cited(self, folder: str | os.PathLike[str]) -> str | None:
        """The citation of the first model client whose address a run does not give it,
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
