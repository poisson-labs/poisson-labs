"""The smoke replay when the smoke conversation itself was left out of the recording.

The smoke replay plays one base conversation of the plan's smoke scenario again. A conversation
a provider failed has no tape, so when that one conversation is the plan's (replicate 0) there
is nothing to play: Prove's replay errored on its only conversation and the job ended
`prove_failed` after both sides were paid for.

- The smoke replay plays the lowest replicate of the smoke scenario that has a base tape, and
  `demo.json`'s `smoke` names that replicate. With replicate 0 taped nothing changes.
- When the smoke scenario has no base tape at all, the job ends failed with one plain sentence
  that says so, and not as a failure of Prove's.

Every provider here is scripted on loopback and nothing is paid for.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from test_dr_paid_path import run, script, support

pytestmark = pytest.mark.server

#: The smoke scenario these recordings name. It is not the fixture's own (`baggage_claim`): that
#: one is the scenario gate 2 reads as not seen, and a recording that leaves one of its base
#: conversations out stops at gate 2, before any replay.
SMOKE_SCENARIO = "refund_request"
NO_SMOKE_TAPE = ("No conversation of the smoke scenario {scenario} was recorded on the base side, so there is none to play again. "
                 "Both sides are sealed. No demo.json was written.")


def _base_rows(rec: Any, scenario: str) -> dict[int, dict]:
    rows = rec.rows[rec.block["sides"]["base"]["run"]]
    return {row["replicate_index"]: row for row in rows if row["config"]["scenario"] == scenario}


def test_dr_a_smoke_conversation_left_out_is_played_from_the_next_replicate_with_a_tape(world: Any) -> None:
    dr = support()
    scenario = SMOKE_SCENARIO
    script(world, {(scenario, 1): "answers_500", (scenario, 2): "answers_500"})
    rec = run(world, smoke={"scenario": scenario, "replicate": 0})
    assert rec.error is None and rec.job is not None, rec.error
    rows = _base_rows(rec, scenario)
    left = sorted(k for k, row in rows.items() if row["outcome"] is None)
    assert len(left) == 2 and 0 in left, f"the script did not leave replicate 0 out: {left}"
    lowest = min(k for k, row in rows.items() if row["outcome"] is not None)
    assert lowest > 0
    # each left-out line names its conversation: the side, the replicate and the seed
    lines = [line for line in rec.log if "was left out:" in line]
    assert sorted(line.rsplit(" (", 1)[-1] for line in lines) == sorted(
        f"base side, replicate {k}, seed {rows[k]['seed']})." for k in left), lines

    rec.ended("done")
    assert rec.failed is None, rec.failed
    assert rec.demo_path.is_file(), "\n".join(rec.log)
    doc = json.loads(rec.demo_path.read_text(encoding="utf-8"))
    assert doc["smoke"] == {"scenario": scenario, "replicate": lowest}, doc["smoke"]

    # the smoke replay ran the scenario's replicates up to that one, and played it from its base tape
    smoke = rec.replay_of("replay-smoke")
    assert dr.value_of(smoke["argv"], "--replicates") == [str(lowest + 1)], smoke["argv"]
    played = [row for row in rec.rows[smoke["run_id"]] if row["outcome"] is not None]
    assert [(row["replicate_index"], row["seed"]) for row in played] == [(lowest, rows[lowest]["seed"])], played
    report = json.loads((rec.folder / "replay.json").read_text(encoding="utf-8"))
    assert report["misses"] == [] and report["unconsumed"] == [], report
    assert any(f"replicate {lowest}" in line and "smoke" in line.lower() for line in rec.log), rec.log


def test_dr_a_recording_with_replicate_0_taped_keeps_it_as_its_smoke(world: Any) -> None:
    dr = support()
    scenario = SMOKE_SCENARIO
    script(world, {(scenario, 2): "answers_500"})
    rec = run(world, smoke={"scenario": scenario, "replicate": 0})
    rec.ended("done")
    assert _base_rows(rec, scenario)[0]["outcome"] is not None
    assert rec.demo_path.is_file(), "\n".join(rec.log)
    assert json.loads(rec.demo_path.read_text(encoding="utf-8"))["smoke"] == {"scenario": scenario, "replicate": 0}


def test_dr_a_smoke_scenario_with_no_base_tape_ends_with_one_plain_sentence(world: Any) -> None:
    dr = support()
    scenario = SMOKE_SCENARIO
    script(world, {(scenario, n): "answers_500" for n in range(1, dr.REPLICATES + 1)})
    rec = run(world, smoke={"scenario": scenario, "replicate": 0})
    assert rec.error is None and rec.job is not None, rec.error
    assert all(row["outcome"] is None for row in _base_rows(rec, scenario).values()), "the script left a base conversation of the scenario in"
    rec.ended("failed")
    assert rec.failed == {"reason": "no_smoke_tape", "count": None}, rec.failed
    assert rec.log[-1] == NO_SMOKE_TAPE.format(scenario=scenario), rec.log[-3:]
    assert not rec.demo_path.exists()
    assert not any(s for s in rec.replays), "a replay was started with no smoke conversation to play"
