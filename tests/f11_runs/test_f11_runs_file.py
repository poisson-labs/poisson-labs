"""The runs file: the reader of Prove's store, and the stamp that says when the core last
changed. F11.18 to F11.27.

The file is read back two ways: its own entries, and what the real change library then answers
for a tool of the checkout (`World.downstream`), which is where "unknown" and "not seen" are
told apart. A scenario needs thirty conversations before the library will say "not seen", so
these scenarios call no model: each is a tool that runs as code, or nothing.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_format as fmt
import f11_support as s

T1, T2, T3, T4 = "2026-11-25T10:00:00Z", "2026-11-25T11:00:00Z", "2026-11-25T12:00:00Z", "2026-11-25T13:00:00Z"
QUIET = [
    {"id": "policy", "input": "tool check_policy; tool lookup_order; tool check_policy"},
    {"id": "orders", "input": "tool lookup_order"},
    {"id": "ordered", "input": "tool lookup_order; tool check_policy; tool lookup_order; tool issue_refund; tool check_policy"},
    {"id": "nothing", "input": "say hello"},
    {"id": "uncaptured", "input": "tool lookup_order"},
    {"id": "faulty", "input": "tool check_policy; escape"},
    {"id": "slow", "input": "sleep 1500; tool lookup_order"},
]
RULES = [{"outcome": "resolved", "when": "tool_not_called", "value": "issue_refund"}]


def quiet(worlds: Any, replicates: int = 30, **more: Any) -> Any:
    return worlds(system_options={"scenarios": QUIET, "rules": RULES, "replicates": replicates}, **more)


def at(world: Any, when: str, **how: Any) -> None:
    world.how(now=when, **how)


def total(world: Any, scenario: str) -> int:
    return sum(n for (sc, _), n in world.layer_runs().items() if sc == scenario)


# ---------------------------------------------------------------- F11.18, F11.19: the reader

@pytest.mark.server
def test_f11_18_the_file_holds_one_entry_per_conversation_of_the_two_kept_rows(worlds: Any) -> None:
    """F11.18: after a job ends, the runs file holds one entry per conversation that has a
    scenario and captured steps, its tools in the order first called and each once, a
    conversation that called no tool among them; and none for a conversation whose steps were
    not captured, one with no scenario, or one that ended for a reason that is not the system's."""
    world = quiet(worlds, replicates=2)
    world.plant_run("prove-run-imported", "2026-11-25T09:00:00Z", [
        {"config_hash": "aaaa", "config": {}, "seed": 1, "replicate_index": 0, "outcome": "resolved", "t": 1.0,
         "meta": {"trace": {"spans": [{"span_id": "a", "parent_id": None, "kind": "tool", "name": "lookup_order", "error": None}]}}}])
    at(world, T1)
    world.baseline(scenarios=["policy", "nothing", "faulty"])
    at(world, T2, no_capture=True)
    job = world.baseline(scenarios=["uncaptured"])
    assert job["status"] == "done"
    assert world.layer_runs() == {("policy", ("check_policy", "lookup_order")): 2, ("nothing", ()): 2}
    layer = world.layer()
    assert {run["at"] for run in layer["runs"]} == {T1}, "an entry's time is not its run's own start"
    assert layer["system"] == "cs-agents"


@pytest.mark.server
def test_f11_19_uncaptured_steps_are_unknown_and_never_not_seen(worlds: Any) -> None:
    """F11.19: a conversation whose steps were not captured is not in the
    file, so a scenario with only such conversations reads `unknown` in a downstream answer,
    never `not_seen`; a scenario whose thirty captured conversations called other tools reads
    `not_seen`."""
    world = quiet(worlds)
    at(world, T1)
    world.baseline(scenarios=["policy", "orders"])
    at(world, T1, no_capture=True)
    world.baseline(scenarios=["uncaptured"])
    assert total(world, "uncaptured") == 0 and total(world, "orders") == 30
    answer = world.downstream("check_policy")
    assert answer["policy"][0] == "reached"
    assert answer["orders"][0] == "not_seen", answer["orders"]
    assert answer["uncaptured"][0] == "unknown", "unknown was drawn as not seen"


@pytest.mark.server
def test_f11_20_only_runs_of_the_folders_own_code_and_model_are_in_the_file(worlds: Any) -> None:
    """F11.20: rows of `ref` and `model` arm runs are not in the file; a
    working-tree run's and a replayed run's are."""
    world = quiet(worlds, replicates=2)
    world.baseline(scenarios=["policy"])
    assert total(world, "policy") == 2
    _, other_model = world.compare(scenarios=["policy"], arm={"kind": "model", "model": "gpt-4.1"})
    _, ref = world.compare(scenarios=["policy"], arm={"kind": "ref", "ref": "HEAD"})
    assert (other_model["status"], ref["status"]) == ("done", "done"), (world.log(other_model["name"]), world.log(ref["name"]))
    assert total(world, "policy") == 2, "a run of other code or another model is in the file"
    _, recorded = world.compare(scenarios=["policy"], record=True)
    assert total(world, "policy") == 4
    _, replayed = world.compare(scenarios=["policy"], arm={"kind": "replay"}, recording=recorded["name"])
    assert replayed["status"] == "done", world.log(replayed["name"])
    assert total(world, "policy") == 6, "a replayed run's rows are the folder's own and are kept"


# ---------------------------------------------------------------- F11.21 to F11.25: the core stamp

def digest_of(world: Any, job: dict) -> str:
    return world.job_file(job["name"])["runs"][-1]["core_sha256"]


@pytest.mark.server
def test_f11_21_every_run_the_lab_makes_records_the_core_digest(worlds: Any) -> None:
    """F11.21, F11.24: every lab-made run's job entry carries `core_sha256`, worked out from the
    tree the run uses: it moves with a core file, does not move with a file that is not core,
    and a core file changed and changed back gives the digest it gave before."""
    world = quiet(worlds, replicates=1)
    core = world.folder / "agent" / "tools.py"
    was = core.read_bytes()
    first = digest_of(world, world.baseline(scenarios=["orders"]))
    assert fmt.HEX64.fullmatch(first)
    (world.folder / "notes.md").write_text("Other notes.\n", encoding="utf-8")
    assert digest_of(world, world.baseline(scenarios=["orders"])) == first, "a file that is not core moved the digest"
    core.write_bytes(was + b"\n# a change to a core part\n")
    changed = digest_of(world, world.baseline(scenarios=["orders"]))
    assert changed != first
    (world.folder / "agent" / "app.py").write_text((world.folder / "agent" / "app.py").read_text(encoding="utf-8") + "\n# the agent's own file\n", encoding="utf-8")
    assert digest_of(world, world.baseline(scenarios=["orders"])) not in (first, changed), "the agent's own paths are core"
    world.git("checkout", "--", "agent/app.py")
    core.write_bytes(was)
    assert digest_of(world, world.baseline(scenarios=["orders"])) == first


@pytest.mark.git
def test_f11_21_a_ref_runs_digest_is_of_the_export(worlds: Any) -> None:
    """F11.21: a `ref` run's digest is of the exported tree, not the working tree."""
    world = quiet(worlds, replicates=1)
    at_commit = digest_of(world, world.baseline(scenarios=["orders"]))
    core = world.folder / "agent" / "tools.py"
    core.write_bytes(core.read_bytes() + b"\n# not committed\n")
    _, tree = world.compare(scenarios=["orders"])
    _, ref = world.compare(scenarios=["orders"], arm={"kind": "ref", "ref": "HEAD"})
    assert digest_of(world, tree) != at_commit and digest_of(world, ref) == at_commit


@pytest.mark.git
@pytest.mark.parametrize("committed", (True, False))
def test_f11_22_a_core_change_stamps_the_file_and_old_runs_stop_proving_not_seen(worlds: Any, committed: bool) -> None:
    """F11.22, F11.23: with runs recorded, then a core file
    changed (and committed, or not), then one more job: the file's time is the newest run's
    start, each scenario with a newer run has lost its older runs, and a scenario with none
    reads `unknown`, `stale`, where it read `not_seen` before."""
    world = quiet(worlds)
    at(world, T1)
    world.baseline(scenarios=["policy", "orders"])
    assert world.downstream("check_policy")["orders"][0] == "not_seen"
    core = world.folder / "agent" / "tools.py"
    core.write_bytes(core.read_bytes() + b"\n# the tool changed\n")
    if committed:
        world.commit("change a core part")
        assert world.git("status", "--porcelain", "--", "agent") == ""
    at(world, T2)
    world.baseline(scenarios=["policy"])
    assert world.layer()["core_changed_at"] == T2
    assert total(world, "policy") == 30, "a scenario with a newer run kept its older runs"
    assert total(world, "orders") == 30
    answer = world.downstream("check_policy")
    assert answer["orders"][:2] == ("unknown", "stale"), answer["orders"]
    assert answer["policy"][0] == "reached"


@pytest.mark.git
def test_f11_23_a_change_to_a_file_that_is_not_core_does_not_move_the_time(worlds: Any) -> None:
    """F11.23: for a change to a file that is not core, committed or not,
    the time does not move: it stays the start of the oldest run of the unbroken block."""
    world = quiet(worlds, replicates=2)
    at(world, T1)
    world.baseline(scenarios=["policy", "orders"])
    assert world.layer()["core_changed_at"] == T1
    (world.folder / "notes.md").write_text("Notes changed.\n", encoding="utf-8")
    at(world, T2)
    world.baseline(scenarios=["policy"])
    assert world.layer()["core_changed_at"] == T1
    (world.folder / "policies" / "refunds.md").write_text("A part that is not core changed.\n", encoding="utf-8")
    world.commit("change a part that is not core")
    at(world, T3)
    world.baseline(scenarios=["policy"])
    assert world.layer()["core_changed_at"] == T1
    assert total(world, "policy") == 6 and total(world, "orders") == 2


@pytest.mark.git
def test_f11_24_changed_and_changed_back_reaches_across_no_break(worlds: Any) -> None:
    """F11.24: a core file changed and changed back gives the earlier digest, but the block
    reaches back only as far as the digests match without a break."""
    world = quiet(worlds, replicates=2)
    core = world.folder / "agent" / "tools.py"
    was = core.read_bytes()
    at(world, T1)
    first = world.baseline(scenarios=["policy"])
    core.write_bytes(was + b"\n# changed\n")
    at(world, T2)
    world.baseline(scenarios=["policy"])
    core.write_bytes(was)
    at(world, T3)
    third = world.baseline(scenarios=["policy"])
    assert digest_of(world, third) == digest_of(world, first)
    assert world.layer()["core_changed_at"] == T3, "the block reached back across a break"
    at(world, T4)
    world.baseline(scenarios=["policy"])
    assert world.layer()["core_changed_at"] == T3, "an unbroken block's time is its oldest run's start"


@pytest.mark.git
def test_f11_24_a_run_with_no_digest_ends_the_block(worlds: Any) -> None:
    """F11.24: a run made outside a job has no digest, so it ends the block: it is
    older than every change the lab can see."""
    world = quiet(worlds, replicates=2)
    at(world, T1)
    world.baseline(scenarios=["policy"])
    world.plant_run("prove-run-by-hand", T2, [
        {"config_hash": "bbbb", "config": {"scenario": "policy"}, "seed": 1, "replicate_index": 0, "outcome": "resolved", "t": 1.0,
         "meta": {"trace": {"spans": [{"span_id": "a", "parent_id": None, "kind": "tool", "name": "check_policy", "error": None}]}}}])
    at(world, T3)
    world.baseline(scenarios=["policy"])
    assert world.layer()["core_changed_at"] == T3


@pytest.mark.git
def test_f11_25_a_core_change_during_the_job_stamps_the_jobs_end(worlds: Any) -> None:
    """F11.25: with the core changed while the job runs, the newest run's digest differs from
    the tree as it is when the job ends, and `core_changed_at` is the time the job ended."""
    world = quiet(worlds, replicates=2)
    at(world, T1)
    world.baseline(scenarios=["policy"])
    plan = world.planned(kind="baseline", scenarios=["slow"])
    name = world.start(plan["name"]).must_be(202).json["name"]
    s.until(lambda: world.job(name)["status"] == "running" and (world.home / "jobs" / name / "spec" / "prove.toml").is_file())
    core = world.folder / "agent" / "tools.py"
    core.write_bytes(core.read_bytes() + b"\n# changed while the job ran\n")
    job = world.wait(name)
    assert job["status"] == "done", world.log(name)
    assert world.layer()["core_changed_at"] == job["ended_at"]


# ---------------------------------------------------------------- F11.26, F11.27: when and how it is written

@pytest.mark.server
def test_f11_26_the_file_is_written_only_through_write_runs(worlds: Any) -> None:
    """F11.26: the file is written through `poisson_labs.downstream.write_runs` and by nothing
    else: with that function made to write nothing, no runs file appears."""
    world = quiet(worlds, replicates=1)
    downstream = s.lab("poisson_labs.downstream")
    real, calls = downstream.write_runs, []

    def write_nothing(setup: Any, **named: Any) -> str:
        calls.append((str(setup), named))
        return "0" * 16

    downstream.write_runs = write_nothing
    try:
        job = world.baseline(scenarios=["policy"])
    finally:
        downstream.write_runs = real
    assert job["status"] == "done"
    assert len(calls) == 1 and not world.layer_file.exists(), "the lab wrote the runs file itself"
    assert [fact.scenario for fact in calls[0][1]["runs"]] == ["policy"]


@pytest.mark.server
def test_f11_18_a_facts_tools_are_in_the_order_first_called_each_once(worlds: Any) -> None:
    """F11.18: a `RunFact`'s tools are the names of the tools the conversation called, in
    the order first called, each once, as the lab hands them to `write_runs`."""
    world = quiet(worlds, replicates=1)
    downstream = s.lab("poisson_labs.downstream")
    real, facts = downstream.write_runs, []

    def keep(setup: Any, **named: Any) -> Any:
        named["runs"] = list(named["runs"])
        facts.extend(named["runs"])
        return real(setup, **named)

    downstream.write_runs = keep
    try:
        world.baseline(scenarios=["ordered"])
    finally:
        downstream.write_runs = real
    assert [(fact.scenario, fact.tools) for fact in facts] == [("ordered", ("lookup_order", "check_policy", "issue_refund"))]


@pytest.mark.server
def test_f11_26_with_prove_not_importable_the_file_is_left_as_it_was(worlds: Any) -> None:
    """F11.26: reading needs Prove importable. When it is not, the job ends as it
    would have, the file is left as it was, and the log's last line says it was not updated.
    The job is planned while Prove can still be read: a live plan is ready only when its
    scenarios are measured, and measuring reads Prove's rows."""
    world = quiet(worlds, replicates=1)
    world.baseline(scenarios=["policy"])
    before = world.layer_file.read_bytes()
    plan = world.planned(kind="baseline", scenarios=["orders"])
    assert plan["ready"] is True, plan["not_ready"]
    world.hide_prove()
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert (job["status"], job["result"]["kind"]) == ("done", "baseline")
    assert world.layer_file.read_bytes() == before
    last = world.log(job["name"])[-1].lower()
    assert "not" in last and ("written" in last or "updated" in last), last


@pytest.mark.server
def test_f11_27_the_file_is_written_when_a_job_ends_and_never_on_a_read(worlds: Any) -> None:
    """F11.27: the file is written when a job ends, done or stopped, and never on a question or
    a read."""
    world = quiet(worlds, replicates=1)
    assert not world.layer_file.exists()
    world.planned(kind="baseline", scenarios=["policy"])
    assert not world.layer_file.exists(), "a plan wrote the runs file"
    job = world.baseline(scenarios=["policy"])
    stamp = (world.layer_file.read_bytes(), world.layer_file.stat().st_mtime_ns, world.layer_file.stat().st_ino)
    world.api.get(f"/systems/{world.sys}/runs").must_be(200)
    world.api.get(f"/jobs/{job['name']}").must_be(200)
    world.api.items(f"/jobs/{job['name']}/log")
    world.api.get(f"/systems/{world.sys}").must_be(200)
    world.planned(kind="compare", scenarios=["policy"])
    world.downstream("check_policy")
    assert (world.layer_file.read_bytes(), world.layer_file.stat().st_mtime_ns, world.layer_file.stat().st_ino) == stamp
    plan = world.planned(kind="baseline", scenarios=["slow", "orders"])
    name = world.start(plan["name"]).must_be(202).json["name"]
    s.until(lambda: world.job(name)["status"] == "running" and (world.home / "jobs" / name / "spec" / "prove.toml").is_file())
    assert world.layer_file.stat().st_mtime_ns == stamp[1], "the file was written while the job ran"
    world.stop(name)
    assert world.wait(name)["status"] == "stopped"
    assert world.layer_file.stat().st_mtime_ns != stamp[1], "a stopped job did not write the file"
