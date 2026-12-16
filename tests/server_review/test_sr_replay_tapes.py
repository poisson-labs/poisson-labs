"""A replay plan is ready only when every conversation it runs has its own tape."""

from __future__ import annotations

import shutil
from typing import Any

ONE = ["order-status"]


def test_a_replay_plan_missing_one_conversations_tape_is_not_ready_and_calls_no_model(world: Any) -> None:
    """A recording of one scenario at two replicates, one of whose tapes is gone while another
    file of the same scenario stands beside the one left: the folder still holds two tapes that
    name the scenario, and one of the plan's two conversations has none of its own. The replay
    plan is not ready, `no_recording`. Whatever the plan says, nothing is sent to the provider."""
    world.baseline(scenarios=ONE)
    _, recorded = world.compare(scenarios=ONE, record=True)
    tapes = sorted(world.tapes(recorded["name"])["new"])
    assert recorded["status"] == "done" and len(tapes) == 2, (recorded["status"], tapes)
    kept, gone = tapes
    stray = kept.with_name("0000000000000000-0.jsonl.gz")
    shutil.copyfile(kept, stray)
    gone.unlink()
    since = world.provider.count()
    plan = world.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE)
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"]) if plan["ready"] else None
    sent = world.provider.count() - since
    assert sent == 0, f"a replay with a tape missing sent {sent} request(s) to the provider"
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "no_recording", (
        f"the plan is ready with one conversation's tape missing; its job ended {job and job['status']} "
        f"({job and job.get('result')}), progress {job and job.get('progress')}, replay report "
        f"{job and world.file(job['name'], 'replay.json')}, log {job and world.log(job['name'])}")
