"""Whether a comparison would be scored the way its baseline was.

A comparison pairs new conversations with a baseline's. Where `poisson.toml` scores them in another
way than it did then, a difference could come from the scoring and not from the agent, so the plan is
held back before anything runs, and says so.

Its outcomes are held against the baseline's, which are the ones the baseline's job declared in its
sweep file: Prove compares no two runs that declare other outcomes.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from poisson_labs import _scored as said
from poisson_labs.runs import _identity as identities
from poisson_labs.runs import _spec as specs

from . import _runs as runs

REASON, NEXT = "baseline_differs", "/plan baseline"


def _declared(doc: Mapping[str, Any] | None) -> list[str]:
    declare = (doc or {}).get("declare")
    held = declare.get("outcomes") if isinstance(declare, Mapping) else None
    return [one for one in held if isinstance(one, str)] if isinstance(held, list) else []


def _named(outcomes: list[str], word: str) -> str:
    """"paid_out is new", "paid_out and refused are new"."""
    return f"{said.listed(outcomes)} {'is' if len(outcomes) == 1 else 'are'} {word}"


def held_back(lab: Any, folder: Path, baseline: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """What holds a comparison with this baseline back for its scoring, as a plan's `not_ready`, or
    `None`."""
    doc = specs.read(folder / identities.SETUP_NAME)
    if baseline is None or doc is None:
        return None

    then = _declared(specs.read(runs.spec_folder(lab, baseline["job"]["name"]) / specs.SPEC_NAME))
    now = _declared(specs.build(doc, scenarios=None, replicates_=1, cost=None))
    if not then or set(then) == set(now):
        return None
    new, gone = [one for one in now if one not in then], [one for one in then if one not in now]
    what = ", and ".join(_named(some, word) for some, word in ((new, "new"), (gone, "gone")) if some)
    return {"reason": REASON, "sentence": said.OUTCOMES.format(what=what), "next": NEXT, "names": [*new, *gone]}


__all__ = ["held_back"]
