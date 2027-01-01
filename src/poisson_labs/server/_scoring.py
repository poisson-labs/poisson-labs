"""Whether a comparison would be scored the way its baseline was.

A comparison pairs new conversations with a baseline's. Where `poisson.toml` scores them in another
way than it did then, a difference could come from the scoring and not from the agent, so the plan is
held back before anything runs, and says so.

Two things are held against the baseline. Its outcomes are the ones its job's sweep file declared,
which every baseline has. Its rules are a digest its run kept (`digest`): the outcomes and the rules,
what a conversation is held to, and the code a rule calls. A comment, a cap, a price, the date a run is
pinned to or the order of the keys is no part of it. A baseline that kept no digest is compared, since nothing says that it was
scored another way.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from poisson_labs import _scored as said
from poisson_labs.runs import _identity as identities
from poisson_labs.runs import _spec as specs

from . import _runs as runs

REASON, NEXT = "baseline_differs", "/plan baseline"


def digest(folder: Path, setup_file: Path | None = None, *, commit: str | None = None, export: Path | None = None, pin: bool = False,
           without: Collection[str] = ()) -> str | None:
    """The digest of the rules a run of this folder is scored with, or `None` when they cannot be
    read. `setup_file` is the file the run is given, the folder's own when left out; `commit` the one
    whose code it runs, exported to `export` where a job has done so; `pin` puts the pinned date in,
    as an agent version's has it; `without` leaves out what is said of these scenarios alone."""
    source = None if commit is None else identities.Commit(commit) if export is None else identities.Export(commit, export)
    return identities.rules(folder, source=source, setup_file=setup_file, pin=pin, without=without)


def of_run(entry: Mapping[str, Any]) -> tuple[str | None, bool]:
    """The digest of the rules a run was scored with, by its `runs[]` entry, and whether the pinned
    date is in it: its own, or the one its agent version was measured with, which has the date.
    `None` for a run that kept neither."""
    version = entry.get("agent_version")
    measured = version.get("measured_with") if isinstance(version, Mapping) else None
    own, other = entry.get("rules"), measured.get("rules") if isinstance(measured, Mapping) else None
    return (own, False) if isinstance(own, str) else (other if isinstance(other, str) else None, True)


def _declared(doc: Mapping[str, Any] | None) -> list[str]:
    declare = (doc or {}).get("declare")
    held = declare.get("outcomes") if isinstance(declare, Mapping) else None
    return [one for one in held if isinstance(one, str)] if isinstance(held, list) else []


def _named(outcomes: list[str], word: str) -> str:
    """"paid_out is new", "paid_out and refused are new"."""
    return f"{said.listed(outcomes)} {'is' if len(outcomes) == 1 else 'are'} {word}"


def held_back(lab: Any, folder: Path, baseline: Mapping[str, Any] | None, *, arm: Mapping[str, Any] | None = None,
              left_out: Collection[str] = ()) -> dict[str, Any] | None:
    """What holds a comparison with this baseline back for its scoring, as a plan's `not_ready`, or
    `None`. `arm` is the change's side, with the commit it runs where it runs one. `left_out` is the
    scenarios that the baseline never ran and the comparison does not cover, whatever the plan says of
    why: a rule that names only those scores nothing that is compared, so one that came with them holds
    nothing back."""
    doc = specs.read(folder / identities.SETUP_NAME)
    entry = next(iter((baseline or {}).get("runs") or []), None)
    if baseline is None or doc is None or not isinstance(entry, Mapping):
        return None

    def told(sentence: str, step: str | None = NEXT, names: list[str] | None = None) -> dict[str, Any]:
        return {"reason": REASON, "sentence": sentence, "next": step, "names": names}

    then = _declared(specs.read(runs.spec_folder(lab, baseline["job"]["name"]) / specs.SPEC_NAME))
    now = _declared(specs.build(doc, scenarios=None, replicates_=1, cost=None))
    if then and set(then) != set(now):
        new, gone = [one for one in now if one not in then], [one for one in then if one not in now]
        what = ", and ".join(_named(some, word) for some, word in ((new, "new"), (gone, "gone")) if some)
        return told(said.OUTCOMES.format(what=what), names=[*new, *gone])
    held, pin = of_run(entry)
    if held is None:
        return None
    commit = (arm or {}).get("commit") if (arm or {}).get("kind") == "ref" else None
    # A baseline of some of its file's scenarios kept the rules of the others too: a rule that was there
    # then for one it did not run is in its digest, so what came since is also looked for alone.
    there = ((lab.plans.get(baseline.get("plan")) or {}).get("plan") or {}).get("leaves_out") or []
    since = set(left_out) - {one.get("scenario") for one in there if isinstance(one, Mapping)}
    apart = [some for some in (set(left_out), since) if some]

    def as_then(at: str | None) -> bool:
        return any(digest(folder, commit=at, pin=pin, without=some) == held for some in ((), *apart))

    if as_then(commit) or digest(folder, commit=commit, pin=pin) is None:
        return None
    return told(said.JUDGE_AT_COMMIT, None) if commit is not None and as_then(None) else told(said.RULES)


__all__ = ["digest", "held_back", "of_run"]
