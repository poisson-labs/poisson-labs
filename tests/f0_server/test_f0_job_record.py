"""An ended job names the result record it made (contract 1.3): its `record` is `null`, or exactly
`{id, send, system_id}`.

`id` is the `id` the preview call answers for that record when it is asked with the job's system.
`send` and `system_id` are the system's `poisson.toml` as it stood when the job's end was written,
and they never move. Every kind of job is run to each of its ends here; the kinds this folder's
own fixture does not run are run in the worlds of the folders that test them (`f0_worlds.py`).
"""

from __future__ import annotations

import importlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f0_worlds as worlds
from f0_cap import reach_cap
from f0_support import ID, Lab, plan, q, shared_support, start, wait
from test_f0_jobs import plant_running_job, slower, start_slow

KEYS = {"id", "send", "system_id"}
ENDED = ("done", "stopped", "failed")


# ---- what the tests share


def edited(file: Path, table: str, key: str, value: str | None) -> None:
    """One key of one table of the setup file given another value, or taken out, as a person's
    editor writes it."""
    text = file.read_text(encoding="utf-8")
    head, mark, rest = text.partition(f"[{table}]\n")
    assert mark, f"the setup file has no [{table}]"
    body, end, after = rest.partition("\n[")
    line = "" if value is None else f"{key} = {value}\n"
    body, n = re.subn(rf"(?m)^{key} = .*\n?", lambda _: line, body + "\n")
    assert n == 1, f"[{table}] holds {n} lines of {key}"
    file.write_text(head + mark + body[:-1] + end + after, encoding="utf-8")


def set_send(api: Any, system: str, on: bool) -> None:
    """The send setting, as `PUT /systems/{system}/send` sets it."""
    api.put(f"/systems/{system}/send", {"send": on, "tool_names": "clear", "key_env": None, "by": "A. Tester"}).must_be(200)


def record_of(api: Any, name: str) -> Any:
    """An ended job's `record`, the same in the job's own answer and in the list of jobs."""
    job = api.get(f"/jobs/{q(name)}").must_be(200).json
    assert job["status"] in ENDED, (name, job["status"])
    assert "record" in job, f"{name} ended {job['status']}, and the job has no `record`"
    (listed,) = [one for one in api.items("/jobs") if one["name"] == name]
    assert listed.get("record") == job["record"], f"{name}: the list of jobs says another `record`"
    return job["record"]


def names_the_record_of(api: Any, job: str, made: str, *, send: bool, system_id: str | None) -> dict:
    """The job's `record` is that of the comparison or run named `made`, with these two facts."""
    record = record_of(api, job)
    assert record is not None, f"{job} made {made}, and its `record` is null"
    assert set(record) == KEYS, sorted(record)
    asked = {"system": api.get(f"/jobs/{q(job)}").must_be(200).json["system"]}
    served = api.get(f"/results/{q(made)}/preview", query=asked).must_be(200).json
    assert ID.match(record["id"]) and served["id"] == record["id"], f"{made}: the preview says {served['id']}, the job {record['id']}"
    assert (record["send"], record["system_id"]) == (send, system_id), record
    return record


@pytest.fixture
def slow(labs: Any) -> Lab:
    """A lab whose `slow` comparison runs for some seconds, long enough to change the file under it."""
    return labs(script=slower(None, 1500))


def under_way(lab: Lab, name: str) -> None:
    job = wait(lab.api, name, until=lambda j: j["status"] in ENDED or (j["progress"]["episodes_done"] or 0) >= 1)
    assert job["status"] == "running", f"{name} is {job['status']} before anything was changed under it"
    assert job.get("record") is None, "a job that runs names a record"


# ---------------------------------------------------------------- the file at the end, not at the start


@pytest.mark.parametrize("way", ["by the call", "by an edit"])
@pytest.mark.parametrize("end", [False, True], ids=["turned off", "turned on"])
def test_f3_49_send_is_the_setting_at_the_jobs_end(slow: Lab, way: str, end: bool) -> None:
    """F3.49: with the setting changed while a comparison runs, by the send call or by an edit of the
    file, `record.send` is what it was changed to, not what the job started under."""
    file, system = slow.folder / "poisson.toml", slow.fx.system
    set_send(slow.api, slow.s, not end)
    job = start_slow(slow)
    under_way(slow, job)
    if way == "by the call":
        set_send(slow.api, slow.s, end)
    else:
        edited(file, "cloud", "send", "true" if end else "false")
    assert wait(slow.api, job)["status"] == "done"
    names_the_record_of(slow.api, job, job, send=end, system_id=system)


def test_f3_49_system_id_is_the_files_at_the_jobs_end(slow: Lab) -> None:
    """F3.49: with `[system] id` changed while a comparison runs, `record.system_id` is the new text."""
    set_send(slow.api, slow.s, True)
    job = start_slow(slow)
    under_way(slow, job)
    edited(slow.folder / "poisson.toml", "system", "id", '"cs-agents-renamed"')
    assert wait(slow.api, job)["status"] == "done"
    names_the_record_of(slow.api, job, job, send=True, system_id="cs-agents-renamed")


def test_f3_49_a_record_never_moves(slow: Lab) -> None:
    """F3.49: once the job has ended, neither the setting nor the id changed in the file changes its
    `record`: not in the job, not in the list, not in the job's own file, and not when the server is
    started again."""
    set_send(slow.api, slow.s, True)
    p = plan(slow.api, slow.fx, "baseline")
    job = start(slow.api, p["name"]).must_be(202).json["name"]
    ended = wait(slow.api, job)
    assert ended["status"] == "done"
    first = names_the_record_of(slow.api, job, ended["result"]["name"], send=True, system_id=slow.fx.system)
    set_send(slow.api, slow.s, False)
    edited(slow.folder / "poisson.toml", "system", "id", '"cs-agents-renamed"')
    assert record_of(slow.api, job) == first
    slow.backend.restart()
    assert record_of(slow.api, job) == first
    kept = json.loads((slow.home / "jobs" / job / "job.json").read_text(encoding="utf-8"))
    assert kept["job"]["record"] == first


@pytest.mark.parametrize("how", ["taken away", "not to be read"])
def test_f3_49_a_job_whose_setup_file_is_gone_at_its_end_names_none(slow: Lab, how: str) -> None:
    """F3.49: a comparison that ran to its end while its system's `poisson.toml` was taken away, or was
    made a file that is no TOML, has `record: null`."""
    file = slow.folder / "poisson.toml"
    set_send(slow.api, slow.s, True)
    job = start_slow(slow)
    under_way(slow, job)
    if how == "taken away":
        file.unlink()
    else:
        file.write_text("[system\nid = ", encoding="utf-8")
    assert wait(slow.api, job)["status"] in ENDED
    assert record_of(slow.api, job) is None


# ---------------------------------------------------------------- which jobs have one


def test_f3_49_a_smoke_and_a_baseline_name_their_runs_record(lab: Lab) -> None:
    """F3.49: a `smoke` and a `baseline` that ended `done` name their run's record."""
    set_send(lab.api, lab.s, True)
    for which in ("smoke", "baseline"):
        job = start(lab.api, plan(lab.api, lab.fx, which)["name"]).must_be(202).json["name"]
        ended = wait(lab.api, job)
        assert ended["status"] == "done", which
        names_the_record_of(lab.api, job, ended["result"]["name"], send=True, system_id=lab.fx.system)


@pytest.mark.parametrize("which", ["smoke", "baseline", "compare"])
def test_f3_49_a_job_that_failed_with_part_of_a_run_kept_names_none(lab: Lab, which: str) -> None:
    """F3.49: a `smoke`, a `baseline` and a `compare` that Prove broke off after one conversation ended
    `failed`, with that part of a run kept, and have `record: null`."""
    set_send(lab.api, lab.s, True)
    lab.backend.fail_after(1)
    job = start(lab.api, plan(lab.api, lab.fx, which)["name"]).must_be(202).json["name"]
    ended = wait(lab.api, job)
    assert (ended["status"], ended["progress"]["episodes_done"]) == ("failed", 1), ended
    assert record_of(lab.api, job) is None


@pytest.mark.parametrize("which", ["slow", "baseline"])
def test_f3_49_a_job_a_person_stopped_partway_names_none(slow: Lab, which: str) -> None:
    """F3.49: a `compare` and a `baseline` a person stopped after a conversation was kept have
    `record: null`."""
    set_send(slow.api, slow.s, True)
    if which == "slow":
        job = start_slow(slow)
    else:
        job = start(slow.api, plan(slow.api, slow.fx, "baseline", scenarios=["sc-slow"])["name"]).must_be(202).json["name"]
    under_way(slow, job)
    slow.api.post(f"/jobs/{q(job)}/stop").must_be(200)
    assert wait(slow.api, job)["stop_reason"] == "person"
    assert record_of(slow.api, job) is None


def test_f3_49_a_job_stopped_before_it_started_names_none(slow: Lab) -> None:
    """F3.49: a job stopped while it waited behind another never ran, and has `record: null`."""
    set_send(slow.api, slow.s, True)
    first = start_slow(slow)
    second = start(slow.api, plan(slow.api, slow.fx, "smoke")["name"]).must_be(202).json["name"]
    under_way(slow, first)
    assert slow.api.get(f"/jobs/{q(second)}").must_be(200).json["status"] == "queued"
    slow.api.post(f"/jobs/{q(second)}/stop").must_be(200)
    ended = wait(slow.api, second)
    assert (ended["status"], ended["started_at"]) == ("stopped", None), ended
    assert record_of(slow.api, second) is None


def test_f3_49_a_job_found_running_at_the_next_start_names_none(lab: Lab) -> None:
    """F3.49: a job the server marks failed when it starts, with no process behind it, has
    `record: null`; and a job an older server ended, whose file has no `record`, is given none."""
    set_send(lab.api, lab.s, True)
    name = plant_running_job(lab)
    older = f"{lab.fx.system}-compare-12"
    assert "record" not in json.loads((lab.home / "jobs" / older / "job.json").read_text(encoding="utf-8"))["job"]
    lab.backend.restart()
    assert lab.api.get(f"/jobs/{q(name)}").must_be(200).json["status"] == "failed"
    assert record_of(lab.api, name) is None
    assert lab.api.get(f"/jobs/{q(older)}").must_be(200).json.get("record") is None


def test_f3_49_a_proposal_and_an_import_name_none(labs: Any) -> None:
    """F3.49: a `propose` job and an `import` job end `done` with `record: null`."""
    from engines import Proposer, ResultReader

    lab = labs(engines={"propose": Proposer().propose, "read_result": ResultReader().read_result})
    set_send(lab.api, lab.s, True)
    for made in (lab.api.post(f"/systems/{lab.s}/setup/proposals"),
                 lab.api.post("/imports", {"path": str(lab.root / shared_support.RESULT_FILE)})):
        job = wait(lab.api, made.must_be(202).json["name"])
        assert job["status"] == "done", job
        assert record_of(lab.api, job["name"]) is None, job["kind"]


def test_f3_49_a_comparison_the_cap_stopped_names_its_record(tmp_path: Path) -> None:
    """F3.49: a `compare` the cap stopped, its run made, names the comparison's record; the baseline
    before it names its run's."""
    world, job, _ = reach_cap(tmp_path)
    try:
        assert (job["status"], job["stop_reason"]) == ("stopped", "cap")
        file = (world.folder / "poisson.toml").read_text(encoding="utf-8")
        id = re.search(r'(?ms)^\[system\]\n.*?^id = "([^"]+)"', file)
        assert id, "the world's setup file names no system id"
        names_the_record_of(world.api, job["name"], job["name"], send=False, system_id=id.group(1))
    finally:
        world.close()


# ---- a fix

def comparison_of(world: Any, job: str) -> str | None:
    """The name of the comparison a fix job made, if the server lists one."""
    for listed in world.comparisons():
        one = world.api.get(f"/comparisons/{q(listed['name'])}").must_be(200).json
        if (one["started"] or {}).get("plan") == job:
            return one["name"]
    return None


@pytest.mark.parametrize("end", ["done", "the cap on the new side", "failed after its comparison"])
def test_f3_49_a_fix_that_made_its_comparison_names_its_record(tmp_path: Path, end: str) -> None:
    """F3.49: a `fix` that ended `done`, one the cap stopped on its new side, and one that failed because
    Trace refused once its comparison was made, each name the comparison's record."""
    options = {"done": {}, "the cap on the new side": worlds.CAP_ON_THE_NEW_SIDE, "failed after its comparison": worlds.TRACE_REFUSES}[end]
    with worlds.fix(tmp_path, **options) as world:
        _, job = world.run()
        assert (job["status"], job["stop_reason"]) == {"done": ("done", None), "the cap on the new side": ("stopped", "cap"),
                                                       "failed after its comparison": ("failed", None)}[end]
        made = comparison_of(world, job["name"])
        assert made is not None, "the job made no comparison"
        names_the_record_of(world.api, job["name"], made, send=False, system_id=world.fx.system)


@pytest.mark.parametrize("end", ["the cap on the old side", "a person's stop on the new side", "failed on the new side"])
def test_f3_49_a_fix_that_made_no_comparison_names_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, end: str) -> None:
    """F3.49: a `fix` that ended before its comparison was made has `record: null`, though it kept its old
    side's run: stopped by the cap on that side, stopped by a person on the new one, or failed there."""
    options = {"the cap on the old side": worlds.CAP_ON_THE_OLD_SIDE, "a person's stop on the new side": worlds.A_SLOW_NEW_SIDE,
               "failed on the new side": {}}[end]
    with worlds.fix(tmp_path, **options) as world:
        if end == "a person's stop on the new side":
            job = worlds.stopped_on_the_new_side(world)
        else:
            if end == "failed on the new side":
                module = importlib.import_module("poisson_labs.fix._job")
                close, closed = module.session_close, []

                def closing(session: Any) -> None:
                    close(session)
                    closed.append(session)
                    if len(closed) == 2:
                        raise RuntimeError("the new side failed")

                monkeypatch.setattr(module, "session_close", closing)
            _, job = world.run()
        assert job["status"] == ("failed" if end == "failed on the new side" else "stopped"), job
        assert world.runs_made(), "no side ran"
        assert comparison_of(world, job["name"]) is None, "the job made a comparison"
        assert record_of(world.api, job["name"]) is None


# ---- the kinds that never have one

@pytest.mark.parametrize("end", ["done", "stopped"])
def test_f3_49_an_experiment_names_none(tmp_path: Path, end: str) -> None:
    """F3.49: an `experiment` has `record: null`, ended `done` or stopped by the cap with both sides run."""
    with worlds.experiment(tmp_path) as lab:
        if end == "stopped":
            lab.prove(run={"b": {"cost_each": "0.50"}})
        _, job = lab.run(cap_usd="1.00")
        assert job["status"] == end, job
        assert len(lab.sweeps()) == 2, "both sides did not run"
        assert record_of(lab.api, job["name"]) is None


def test_f3_49_a_pin_names_none(tmp_path: Path) -> None:
    """F3.49: a `pin` job that recorded its conversation has `record: null`."""
    with worlds.pin(tmp_path) as world:
        _, job = world.recorded()
        assert (job["kind"], job["status"]) == ("pin", "done"), job
        assert record_of(world.api, job["name"]) is None


def test_f3_49_a_demo_recording_names_none(tmp_path: Path) -> None:
    """F3.49: a `demo_recording` job, run to its end as a pilot, has `record: null`."""
    with worlds.recording(tmp_path) as world:
        _, job = world.pilot()
        assert (job["kind"], job["status"]) == ("demo_recording", "done"), job
        assert record_of(world.api, job["name"]) is None


def test_f3_49_no_job_of_the_demos_system_names_one(tmp_path: Path) -> None:
    """F3.49: on the demo's system a `smoke`, a `baseline` and a `compare` that ended `done`, with the
    setting on, each have `record: null`."""
    with worlds.demo(tmp_path) as world:
        set_send(world.api, world.sys, True)
        world.accept((world.folder / "poisson.toml").read_text(encoding="utf-8"))
        for kind in ("smoke", "baseline", "compare"):
            _, job = world.done(kind)
            assert record_of(world.api, job["name"]) is None, f"the demo's {kind} names a record"
