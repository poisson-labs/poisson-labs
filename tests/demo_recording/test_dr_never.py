"""What a demo recording never does: DR.39 to DR.42.

The two shared jobs (the `recording` and `pilot` fixtures) were run with the network made to
raise for every address but loopback, in the server's process and in every child it started, and
with key-shaped markers planted in the server's environment, in an ignored `.env` of the checkout
and in a file beside the lab's home.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.server


def support() -> Any:
    import dr_support

    return dr_support


# ---------------------------------------------------------------- DR.39

def test_dr_39_the_job_runs_to_done_with_the_network_made_to_raise(recording: Any, pilot: Any) -> None:
    for rec in (recording, pilot):
        rec.ended("done")
        assert rec.left_network == [], f"the server's process tried to leave this machine: {rec.left_network[:5]}"
        assert rec.left_children == [], f"a child of the job tried to leave this machine: {rec.left_children[:5]}"


def test_dr_39_no_model_request_leaves_but_through_a_gateway_in_record_mode(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    got = recording.provider_got[recording.provider_at_start:]
    assert got, "the provider got nothing: the job called no model"
    assert len(got) == len(recording.ledger), "the provider got a request that the gateway did not price"
    assert {s["mode"] for s in recording.sessions if s["side"] in dr.SIDES} == {"record"}
    assert {s["mode"] for s in recording.sessions if s["side"] not in dr.SIDES} == {"replay"}
    taped = sum(1 for side in dr.SIDES for tape in recording.tapes(side) for e in dr.fmt.read_tape(tape)[1] if e["namespace"] in ("agent", "user"))
    assert taped == len(got), f"{len(got)} model requests reached the provider and {taped} are on tape"


# ---------------------------------------------------------------- DR.40

def test_dr_40_the_job_writes_nothing_outside_its_own_folder(recording: Any, pilot: Any) -> None:
    dr = support()
    for rec in (recording, pilot):
        rec.ended("done")
        assert dr.kd.moved(rec.home_before_job, rec.home_after_job) == [], \
            f"the job wrote in the lab's home outside jobs/ and plans/: {dr.kd.moved(rec.home_before_job, rec.home_after_job)[:5]}"
        assert sorted(set(rec.jobs_after) - set(rec.jobs_before)) == [rec.name], "the job made a folder under jobs/ that is not its own"
        assert dr.kd.moved(rec.work_before, rec.work_after) == [], \
            f"the job wrote beside or in the checkout: {dr.kd.moved(rec.work_before, rec.work_after)[:5]}"
        for root, before in rec.outside_before.items():
            assert dr.kd.moved(before, rec.outside_after[root]) == [], "the job wrote in the system's own Prove store"
        assert dr.kd.moved(rec.before_job, rec.after_job) == []


# ---------------------------------------------------------------- DR.41

def test_dr_41_no_planted_key_marker_is_in_any_request_tape_log_or_document(recording: Any, pilot: Any) -> None:
    dr = support()
    for rec in (recording, pilot):
        rec.ended("done")
        assert rec.markers_found == [], f"a key's value is kept: {rec.markers_found[:5]}"
        for request in rec.provider_got:
            for marker in dr.ALL_MARKERS:
                assert marker.encode() not in request, "a planted key marker was sent to the provider"
        said = "\n".join(rec.log) + str(rec.served)
        assert not [m for m in (*dr.ALL_MARKERS, dr.kd_world.PLAIN_KEY) if m in said], "a key's value is in the job's log or its served record"


# ---------------------------------------------------------------- DR.42

def test_dr_42_no_sweep_after_the_change_side_is_sealed_but_the_four_replays(recording: Any) -> None:
    from dr_checks import same

    recording.ended("done")
    sealed = max(s["at_ns"] for s in recording.seals if same(s["tapes"], recording.folder / "tapes" / "change"))
    after = [s for s in recording.mine if s["began_ns"] > sealed]
    assert len(after) == 4 and all(s["mode"] == "replay" for s in after), [(s["mode"], s["scenarios"]) for s in after]
    assert len(recording.mine) == 6 and len(recording.sides) == 2
    assert len([s for s in recording.sweeps if not s["dry_run"]]) == 6, "a sweep ran that is not the job's"


def test_dr_42_a_pilot_never_writes_demo_json_and_records_each_side_once(pilot: Any) -> None:
    pilot.ended("done")
    assert not pilot.demo_path.exists()
    assert len(pilot.sides) == 2, f"a pilot ran {len(pilot.sides)} sweeps through a forwarding gateway"
    for name in ("demo.json",):
        assert not list(pilot.home.rglob(name))
