"""The open calls contract 1.2 adds, brought together.

Each family of calls has a module of its own. A family module offers three things, and the rest
of the server reaches a new call through nothing else:

    ROUTES     {(id, path pattern): (function, scope, creating, query fields)}, the shape of
               `_calls.ROUTES`. `function(lab, req, *taken)` answers `(status, document)`.
    served()   the ids of its calls this server serves as it stands now. A call whose whole answer
               is another module's engine (`poisson_labs.server.engines`) is served once that
               engine has landed, and not before: until then it is
               listed `served: false` and its path answers `not_in_this_version`.
    JOBS       {job kind: function(worker, name, held)}, for the kinds of job its calls start. The
               function runs in the worker's thread and ends the job itself.
    CHANGES    the ids of its calls that change something and make no record, answered one at a
               time under the lab's lock, as `_calls.CHANGES`.

    family            records
    _fixes            fix plans and experiments, read from their jobs' files
    _pins             pinned tests: made, listed, read and verified
    _production       production reads, and the cases made from them
    _versions         agent versions, tags and boards
    _demo_recordings  no call: the internal `demo_recording` job kind
"""

from __future__ import annotations

from typing import Any

from . import _demo_recordings, _fixes, _pins, _production, _versions

FAMILIES = (_fixes, _pins, _production, _versions, _demo_recordings)


def routes() -> dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]]:
    found: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {}
    for family in FAMILIES:
        found.update(family.ROUTES)
    return found


def served() -> frozenset[str]:
    """The ids of the 1.2 open calls served now. Read at each call, as the engines are."""
    return frozenset(id for family in FAMILIES for id in family.served())


def not_yet(method: str, parts: list[str]) -> str | None:
    """The sentence of a call that is held back from this version by name, if this is one. Such a
    path answers `not_in_this_version` like any other unserved call, with this sentence."""
    return _production.not_yet(method, parts)


def job_kinds() -> dict[str, Any]:
    found: dict[str, Any] = {}
    for family in FAMILIES:
        found.update(family.JOBS)
    return found


def changes() -> tuple[str, ...]:
    return tuple(id for family in FAMILIES for id in family.CHANGES)
