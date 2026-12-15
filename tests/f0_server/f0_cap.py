"""The cap stop: a job that reaches its plan's cost cap.

OT31 and F0.59 once held a cap stop that only the stand-in for Prove could produce: a sweep
that stops itself for cost and prints `stopped_by: "max_cost"`. Real Prove never stops a running
sweep for cost on this machine. The cap is held by F11's gateway: it prices each call as it
passes, and when the job's tally reaches the plan's cap it answers no further request and the
lab interrupts Prove, which exits 130 and prints no document.

So these tests run on F11's own fixture system (`tests/f11_runs`), whose `poisson.toml` is a
full `poisson.setup/2` file: the contract fixture's is not one the open harness's loader
accepts. Without F11's modules they fail, and say so by importing those modules first.
"""

from __future__ import annotations

import importlib
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

F11 = Path(__file__).resolve().parents[1] / "f11_runs"
SCENARIOS = ["order-status", "sc-costly"]            # one call a conversation, then three


def reach_cap(tmp: Path) -> tuple[Any, dict, int]:
    """F11's world, a baseline, and a compare job whose cap its second call reaches. Returns the
    world (the caller closes it), the job as it ended, and how many requests the stand-in
    provider had received when the job was started."""
    for module in ("poisson_labs.runs", "poisson_labs.tape", "poisson_labs.harness"):
        importlib.import_module(module)
    if str(F11) not in sys.path:
        sys.path.insert(0, str(F11))
    import f11_format as fmt
    import f11_support
    import f11_system
    import f11_world
    from f11_hosts import OPENAI_USAGE

    world = f11_world.World(tmp / "f11")
    # The fixture agent names no output limit and the cap is twelve calls' real cost: its model is
    # one with no known maximum output, so its calls leave under that cap.
    world._undo.append(f11_support.no_known_maximum())
    try:
        world.baseline(scenarios=SCENARIOS)
        once = fmt.cost(f11_support.price_row(f11_system.MODEL), OPENAI_USAGE)
        cap = once * 12                    # the plan's estimate, from the baseline's conversations: not over the cap
        world.provider.usage = lambda got: {"prompt_tokens": 10000, "completion_tokens": 2000, "total_tokens": 12000}
        since = world.provider.count()     # from here each conversation costs far more than its estimate (OT31)
        plan = world.planned(kind="compare", scenarios=SCENARIOS, cap_usd=str(cap))
        job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
        assert Decimal(job["progress"]["spent_usd"]) == once * 20 >= cap, "the job's spend is not the gateway's tally"
    except BaseException:
        world.close()
        raise
    return world, job, since
