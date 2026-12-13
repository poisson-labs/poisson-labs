"""The file of recorded runs: the lab's writer over poisson-graph's `write_layer`.

The file is `.poisson/upstream/layer.json` beside the setup file, the place poisson-graph's own
command looks. That folder is the run layer's own: the lab keeps nothing else there, and writes
nothing under it except through `write_layer`.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Iterable
from datetime import datetime

import poisson_graph.downstream as dwn1

from . import _sentences as text
from ._objects import ENVIRONMENT, Refused, RunFact
from ._record import absolute_setup, lab_refusal, refusal, utc

LAYER_PLACE = (".poisson", "upstream", "layer.json")


def layer_path(setup: str) -> str:
    return os.path.join(os.path.dirname(setup), *LAYER_PLACE)


def _dwn1_refusal(who: str, reason: str, *, library: str | None = None) -> Refused:
    sentence, then = text.REFUSALS[(who, reason)]
    return refusal("refused", reason, sentence, next=then, library=library)


def _system_name(setup: str) -> str | Refused:
    """`[system].name` of the setup file, which is all the writer reads of it."""
    try:
        with open(setup, "rb") as handle:
            data = handle.read()
    except OSError:
        return lab_refusal("no_setup", error="not_here")
    try:
        parsed = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return _dwn1_refusal("SetupError", "not_toml")
    system = parsed.get("system")
    name = system.get("name") if isinstance(system, dict) else None
    if not isinstance(name, str) or not name:
        return _dwn1_refusal("SetupError", "no_system_name")
    return name


def write_runs(
    setup: str | os.PathLike[str],
    *,
    core_changed_at: datetime | None,
    runs: Iterable[RunFact],
) -> str | Refused:
    """Write the file of recorded runs beside this setup file, whole, and return its id.

    The caller hands over every run it wants counted. A run with no scenario is left out.
    Given `core_changed_at`, each scenario that has a run at or after that time loses its runs
    from before it; a scenario with no run since keeps its old runs, which poisson-graph then
    treats as too old to prove "not seen". All a run can say is which tools it called.

    A refusal is returned, never raised, and then nothing was written: more than 1,000,000
    runs (`too_many_runs`), or a folder `.poisson/upstream/` that holds other things
    (`folder_not_own`). The setup file is never written."""
    path = absolute_setup(setup)
    changed_at = None if core_changed_at is None else utc(core_changed_at, "core_changed_at")
    system = _system_name(path)
    if isinstance(system, Refused):
        return system

    facts: list[tuple[str, datetime, tuple[str, ...]]] = []
    since: set[str] = set()
    for fact in runs:
        if not isinstance(fact, RunFact):
            raise TypeError("runs holds something that is not a RunFact")
        if fact.scenario is None:
            continue
        at = utc(fact.at, "a run's time")
        facts.append((fact.scenario, at, tuple(fact.tools)))
        if changed_at is not None and at >= changed_at:
            since.add(fact.scenario)
    if changed_at is not None:
        facts = [fact for fact in facts if fact[0] not in since or fact[1] >= changed_at]
    if len(facts) > dwn1.MAX_LAYER_RUNS:
        return _dwn1_refusal("LayerError", "too_many_runs")
    try:
        return dwn1.write_layer(
            layer_path(path),
            system=system,
            environment=ENVIRONMENT,
            core_changed_at=changed_at,
            runs=[
                dwn1.LayerRun(scenario=scenario, at=at, tools=tools, count=1)
                for scenario, at, tools in facts
            ],
        )
    except dwn1.LayerError as refused:
        if (type(refused).__name__, refused.reason) not in text.REFUSALS:
            return refusal("refused", refused.reason, text.NEWER_FORMAT, library=str(refused))
        return _dwn1_refusal("LayerError", refused.reason, library=str(refused))
