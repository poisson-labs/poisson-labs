"""What a live plan knows of the calls its run makes beside the agent's to its own model.

A run's gateway holds each call's worst case against the cap before it sends it, whoever makes
the call. A plan looks at one call to the agent's model (`_calls.cap_under_hold`); the other
models its run is known to call are found here: the simulated customer's and the judges', which
the setup names and the harness calls at an output limit of its own, and any other model the
agent's finished conversations called.
"""

from __future__ import annotations

import importlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import _files as files
from . import _runs as runs

#: Whose model a plan names, by who calls it.
WHOSE = {"user": "the simulated customer's model", "judge": "a judge's model"}
#: What a live plan says when its cap is below what is held for one call of the harness's own.
HOLD_HARNESS = ("The cap ${cap} cannot hold one call to {model}, {whose}: such a call is held at {hold} before it is sent, the cost "
                "of its request and of its output limit ({tokens:,} tokens). A cap of ${fits} would fit this plan. Nothing was started.")


@dataclass(frozen=True)
class Call:
    """One call a run is known to make: who makes it (`agent`, `user` or `judge`), its model, the
    output limit it names (`None` where it may name none) and the most input such a call is known
    to have been held at (with none known, what a customer's is counted at, and `None` for the
    others)."""

    namespace: str
    model: str
    limit: int | None
    request: int | None


def talks(folder: Path) -> bool:
    """Whether a conversation of the setup asks the simulated customer's model for anything: the
    first message is the scenario's own, so with a horizon of one turn it is never called."""
    from poisson_labs.runs import _spec as specs

    table = (specs.read(folder / files.SETUP_NAME) or {}).get("conversation")
    horizon = table.get("horizon") if isinstance(table, dict) else None
    return isinstance(table, dict) and not (isinstance(horizon, int) and horizon <= 1)


def others(lab: Any, slug: str, sides: Iterable[tuple[Path, dict[str, Any] | None]], made_at: str,
           scenarios: Iterable[str] | None = None, *, customer: bool = True) -> list[Call]:
    """The calls a plan's live sides are known to make beside the agent's to its own model, each
    once. A side is the folder its setup is read from and its arm. `scenarios` are the plan's own
    (`None` for every one): the agent's other models are those its finished conversations of them
    called. `customer` is false where the customer's turns are played and no model is asked.

    A side whose arm runs the agent on one model calls no other for it, and a side on a local
    model holds nothing for the agent; the customer and the judges are called on either."""
    prices = importlib.import_module("poisson_labs.tape._prices")
    jobs = [(str(one["job"]["name"]), lab.job_folder(one["job"]["name"])) for one in lab.jobs_of(slug)]

    def known(namespace: str, **of: Any) -> dict[str, tuple[int | None, int | None]]:
        try:
            return prices.known_calls(jobs, namespace=namespace, made_at=made_at, **of)  # type: ignore[no-any-return]
        except Exception:  # noqa: BLE001 - a job folder that cannot be read shows no call
            return {}

    found: list[Call] = []
    for folder, arm in sides:
        agent, user, judges = runs.side_models(folder, arm)
        if not (isinstance(arm, dict) and arm.get("kind") in ("model", "local")):
            asked = known("agent", agent_model=agent, scenarios=None if scenarios is None else set(scenarios))
            found += [Call("agent", model, *held) for model, held in asked.items() if model != agent]
        named = [("user", user)] if customer and user is not None and talks(folder) else []
        for namespace, model in [*named, *(("judge", judge) for judge in judges)]:
            limit = prices.harness_limit(namespace, runs.provider_of(model))
            request = known(namespace).get(model, (None, None))[1]
            if request is None and namespace == "user":
                request = prices.CUSTOMER_REQUEST_BYTES
            found.append(Call(namespace, model, limit, request))
    return list(dict.fromkeys(found))
