"""What a pin plan may spend: a plan priced at nothing stays at nothing when it is revised, and a
plan nothing could price is not ready."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

pytestmark = [pytest.mark.server, pytest.mark.recorder, pytest.mark.wire]


def test_a_revised_replay_pin_plan_still_runs_on_its_recording(world: Any) -> None:
    """A pin plan that names a `recording` runs on that job's recorded replies, at $0 and with
    no key. Revised (here only its cap), it still names the recording and is still priced at
    nothing; started, it calls no model and no tool."""
    plan, first = world.recorded()
    assert first["status"] == "done", world.log(first["name"])
    plan = world.planned(recording=first["name"])
    assert plan["ready"] is True and plan["recording"] == first["name"] and Decimal(plan["estimate_usd"]) == 0, plan
    calls = len(world.hosts.received())
    revised = world.api.post(f"/plans/{plan['name']}/revise", {"cap_usd": "2.00"}).must_be(201).json
    said = {key: revised.get(key) for key in ("recording", "estimate_usd", "estimate_source", "says", "ready")}
    job = world.wait(world.start(revised["name"]).must_be(202).json["name"]) if revised["ready"] else None
    live = len(world.hosts.received()) - calls
    assert revised.get("recording") == first["name"], f"the revised plan no longer runs on the recording: {said}; its job made {live} live calls"
    assert live == 0, (said, job and job["status"])


def test_a_pin_plan_whose_dry_run_failed_is_not_ready(world: Any) -> None:
    """Prove's dry run of a pin plan's one conversation exits with an error: the plan has no
    estimate, and it is not ready, so nothing can be started on it."""
    shim = world.tools.bin / "poisson-prove"
    text = shim.read_text(encoding="utf-8")
    head, _, tail = text.partition("\n")
    shim.write_text(f'{head}\ncase " $* " in *" --dry-run "*) echo "the entry could not be imported" >&2; exit 2;; esac\n{tail}',
                    encoding="utf-8")
    plan = world.planned()
    assert plan["estimate_usd"] is None, plan["estimate_usd"]
    started = world.start(plan["name"]) if plan["ready"] else None
    assert plan["ready"] is False, (
        f"a plan with no estimate is ready (not_ready {plan['not_ready']}); starting it answered "
        f"{started.status if started is not None else None}")
