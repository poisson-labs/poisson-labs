"""The smoke, the replays and the four gates: DR.25 to DR.31.

The recording that passed every gate is read once (the `recording` fixture). Each way a gate can
fail runs a job of its own, which is slow: a recording is 90 conversations a side and 241 more
replayed.
"""

from __future__ import annotations

import importlib
import json
from typing import Any

import pytest

from dr_checks import checkout_untouched, same, seed_of, trees_gone

pytestmark = pytest.mark.server

VERDICT_WORDS = ("worse", "safer", "better", "trade", "no significant change", "too small to tell")
#: What a recording that passed every gate leaves in the job's folder, `demo.json` apart.
KEPT = ("tapes/base/manifest.json", "tapes/change/manifest.json", "tapes.json", "replay.json", "ledger.jsonl", "conversations.jsonl",
        "sweep_base.json", "sweep_change.json", "diff_all.json", "diff_first.json", "store", "change", "packages.json", "job.json")


def support() -> Any:
    import dr_support

    return dr_support


def run(world: Any, **how: Any) -> Any:
    import dr_read

    return dr_read.run_once(world, **how)


def gates(rec: Any) -> dict:
    held = rec.block["gates"]
    assert set(held) == {"1", "2", "3", "4"}, sorted(held)
    for number, gate in held.items():
        assert set(gate) == {"passed", "read", "sentence"}, f"gate {number}: {sorted(gate)}"
        assert gate["passed"] in (True, False, None)
        if gate["passed"] is None:
            continue
        assert isinstance(gate["read"], list), gate["read"]
        if number in ("3", "4"):
            assert gate["read"], f"gate {number} names no document it read"
        for name in gate["read"]:
            assert isinstance(name, str) and not name.startswith("/") and (rec.folder / name).exists(), f"gate {number} read {name!r}"
        assert isinstance(gate["sentence"], str) and gate["sentence"]
        said = gate["sentence"].lower()
        assert not any(word in said for word in VERDICT_WORDS), f"gate {number}'s sentence says a result in the lab's own words: {gate['sentence']}"
    return held


def gate_failed(rec: Any, number: int) -> dict:
    """DR.31: a failed gate ends the job `done`, `gates` says which, and there is no `demo.json`."""
    job = rec.ended("done")
    held = gates(rec)
    for n in range(1, 5):
        want = True if n < number else False if n == number else None
        if number == 3 and n == 4:
            want = held["4"]["passed"]          # gates 3 and 4 are read in one step: gate 4 has its own answer
        assert held[str(n)]["passed"] is want, f"gate {n} reads {held[str(n)]['passed']}, with gate {number} failed: {held}"
    assert not rec.demo_path.exists(), f"demo.json was written though gate {number} did not pass"
    assert rec.block["demo_json"] is None
    assert job["stop_reason"] is None and rec.failed is None, "a gate that did not pass is written down as a failure of the lab"
    trees_gone(rec)
    checkout_untouched(rec)
    return held


def rows_by_seed(rec: Any, run: str) -> dict[tuple[str, int], Any]:
    return {(r["config_hash"], r["seed"]): r["outcome"] for r in rec.rows[run]}


# ---------------------------------------------------------------- DR.25

def test_dr_25_the_smoke_replay_is_one_conversation_from_the_base_tape_of_replicate_0(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    salt = recording.plan_block["salt"]
    smoke = recording.replay_of("replay-smoke")
    argv = smoke["argv"]
    assert smoke["scenarios"] == [dr.SMOKE["scenario"]], f"the smoke replay's spec holds {smoke['scenarios']}"
    assert dr.value_of(argv, "--replicates") == ["1"], argv
    assert dr.value_of(argv, "--salt") == [salt], argv
    assert "--max-mde=1" in argv and "--max-mde" not in argv, f"the smoke replay does not pass --max-mde=1: {argv}"
    assert not any(a.startswith("--pair-with") for a in argv)
    assert smoke["mode"] == "replay"
    assert same(recording.session("replay-smoke")["tapes"], recording.folder / "tapes" / "base"), "the smoke replay did not play the base side's tapes"
    rows = recording.rows[smoke["run_id"]]
    assert len(rows) == 1, f"the smoke replay ran {len(rows)} conversations"
    row = rows[0]
    assert row["error"] is None and row["replicate_index"] == 0
    assert row["seed"] == seed_of(salt, row["config_hash"], 0), "the smoke conversation is not replicate 0 on the plan's salt"
    named = [h for h in recording.heads("base") if h["scenario"] == dr.SMOKE["scenario"] and h["seed"] == row["seed"]]
    assert len(named) == 1 and named[0]["config_hash"] == row["config_hash"], "no base tape is named for the smoke conversation"
    assert row["outcome"] == named[0]["outcome"]
    assert same(smoke["cwd"], recording.folder / "trees" / "base")


# ---------------------------------------------------------------- DR.26

def test_dr_26_the_four_replays(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    salt, folder = recording.plan_block["salt"], recording.folder
    assert len(recording.replays) == 4, f"{len(recording.replays)} replays ran"
    assert [s["side"] for s in recording.sessions if s["mode"] == "replay"] == list(dr.REPLAY_SIDES), \
        [s["side"] for s in recording.sessions if s["mode"] == "replay"]
    base = recording.replay_of("replay-base")
    first = recording.replay_of("replay-first")
    every = recording.replay_of("replay-all")
    for sweep in (base, first, every):
        assert sweep["mode"] == "replay" and f"--max-mde={dr.MAX_MDE}" in sweep["argv"] and "--max-mde" not in sweep["argv"], sweep["argv"]
        assert dr.value_of(sweep["argv"], "--replicates") == [str(dr.REPLICATES)]
        assert same(dr.value_of(sweep["argv"], "--store")[0], folder / "store")
    # the baseline: every scenario, on the plan's salt, from the base side's tapes, in the base tree
    assert base["scenarios"] == list(dr.SCENARIOS) and dr.value_of(base["argv"], "--salt") == [salt]
    assert not any(a.startswith("--pair-with") for a in base["argv"])
    assert same(recording.session("replay-base")["tapes"], folder / "tapes" / "base") and same(base["cwd"], folder / "trees" / "base")
    # the first comparison: the scenarios the change reaches or whose reach is not known, paired with the replayed baseline
    assert first["scenarios"] == list(dr.REACHED), f"the first comparison replayed {first['scenarios']}, not the reached scenarios"
    assert dr.value_of(first["argv"], "--pair-with") == [base["run_id"]] and not any(a.startswith("--salt") for a in first["argv"])
    assert same(recording.session("replay-first")["tapes"], folder / "tapes" / "change") and same(first["cwd"], folder / "trees" / "change")
    # "Run all instead": every scenario
    assert every["scenarios"] == list(dr.SCENARIOS)
    assert dr.value_of(every["argv"], "--pair-with") == [base["run_id"]] and not any(a.startswith("--salt") for a in every["argv"])
    assert same(recording.session("replay-all")["tapes"], folder / "tapes" / "change") and same(every["cwd"], folder / "trees" / "change")
    # each replay gives each conversation the outcome its side recorded
    recorded = {side: rows_by_seed(recording, recording.side(side)["run_id"]) for side in dr.SIDES}
    for sweep, side in ((base, "base"), (first, "change"), (every, "change")):
        played = rows_by_seed(recording, sweep["run_id"])
        assert played and all(r["error"] is None for r in recording.rows[sweep["run_id"]])
        assert all(recorded[side][key] == outcome for key, outcome in played.items()), f"a replay from {side} gave another outcome than was recorded"
    assert len(rows_by_seed(recording, first["run_id"])) == len(dr.REACHED) * dr.REPLICATES


def test_dr_26_a_pilot_replays_its_base_side_and_no_more(pilot: Any) -> None:
    pilot.ended("done")
    assert [s["side"] for s in pilot.sessions if s["mode"] == "replay"] == ["replay-base"], [s["side"] for s in pilot.sessions]
    assert same(pilot.session("replay-base")["tapes"], pilot.folder / "tapes" / "base")
    assert len([c for c in pilot.commands if "diff" in c]) == 1, "a pilot makes its own one diff"


# ---------------------------------------------------------------- DR.27

def gate_1_failed(rec: Any, reason: str | None = None) -> None:
    rec.ended("failed")
    assert rec.ledger == [], "gate 1 failed after a ledger line was written"
    assert rec.mine == [], "a sweep ran though gate 1 did not pass"
    assert rec.provider_got[rec.provider_at_start:] == [], "a model call was made though gate 1 did not pass"
    held = gates(rec)
    assert held["1"]["passed"] is False and all(held[n]["passed"] is None for n in ("2", "3", "4")), held
    assert rec.failed is not None and isinstance(rec.failed["reason"], str), rec.failed
    if reason is not None:
        assert rec.failed["reason"] == reason, rec.failed
    assert not rec.demo_path.exists() and not (rec.folder / "tapes").exists()
    trees_gone(rec)


def test_dr_27_gate_1_fails_when_the_approved_plans_design_changed(world: Any) -> None:
    dr = support()

    def change_the_design(world: Any, plan: dict) -> None:
        file = world.home / "plans" / f"{plan['name']}.json"
        kept = json.loads(file.read_text(encoding="utf-8"))
        kept["plan"][dr.KIND]["design"]["replicates"] = dr.REPLICATES + 1
        file.write_text(json.dumps(kept), encoding="utf-8")
        world.backend.restart()

    gate_1_failed(run(world, before_start=change_the_design))


@pytest.mark.parametrize("version", ["0.4.9", "0.5.0rc1", "0.6.0.dev3", "0.5.0a2"])
def test_dr_27_gate_1_fails_on_a_prove_below_0_5_0_or_not_a_final_release(world: Any, version: str) -> None:
    gate_1_failed(run(world, pilot=True, before_start=lambda world, plan: world.how(version=version)))


@pytest.mark.parametrize("version", ["0.5.0", "0.5.1", "0.6.0", "1.0.0", "0.10.2"])
def test_dr_27_gate_1_passes_on_a_final_release_at_or_above_0_5_0(world: Any, version: str) -> None:
    world.how(version=version)
    rec = run(world, pilot=True)
    rec.ended("done")
    assert gates(rec)["1"]["passed"] is True


def test_dr_27_gate_1_fails_when_a_model_cannot_be_priced(world: Any) -> None:
    model = importlib.import_module("poisson_labs.model")
    real = model.prices

    def drop_the_row(world: Any, plan: dict) -> None:
        model.prices = lambda *a, **k: [row for row in real(*a, **k) if row.get("model") != "gpt-4.1-mini"]

    try:
        rec = run(world, pilot=True, before_start=drop_the_row)
    finally:
        model.prices = real
    gate_1_failed(rec, "cannot_price")


def test_dr_27_a_plan_whose_model_has_no_price_is_not_ready(worlds: Any) -> None:
    world = worlds(setup_edit=lambda text: text.replace('simuser_model = "gpt-4.1-mini"', 'simuser_model = "made-up-model-9"'))
    plan = world.planned_recording()
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "cannot_price", plan["not_ready"]


def test_dr_27_gate_1_fails_when_the_checkout_is_no_longer_clean(world: Any) -> None:
    def edit(world: Any, plan: dict) -> None:
        (world.folder / "prompts" / "system.md").write_text("edited after the plan\n", encoding="utf-8")

    gate_1_failed(run(world, pilot=True, before_start=edit), "not_a_clean_checkout")


# ---------------------------------------------------------------- DR.28

def test_dr_28_gate_2_passes_with_a_scenario_not_seen_and_one_reached(recording: Any) -> None:
    recording.ended("done")
    held = gates(recording)
    assert held["2"]["passed"] is True and held["1"]["passed"] is True


@pytest.mark.parametrize("file,why", [("airline/tools.py", "no scenario reads not seen"), ("airline/loyalty.py", "none reads reached or unknown")])
def test_dr_28_gate_2_fails_and_no_change_side_starts(world: Any, file: str, why: str) -> None:
    dr = support()
    patch = world.patch_of({file: world.text_at_commit(file) + "\n# one more line\n"})
    rec = run(world, patch=patch)
    assert rec.plan and rec.plan[dr.KIND]["file"] == file
    gate_failed(rec, 2)
    assert len(rec.sides) == 1, f"the change side was recorded though gate 2 did not pass ({why})"
    assert {line["side"] for line in rec.ledger} == {"base"}, "the ledger holds more than the base side's lines"
    assert rec.replays == [] and not [c for c in rec.commands if "diff" in c], "a sweep or a diff ran after gate 2 did not pass"
    assert len(rec.tapes("base")) == len(dr.SCENARIOS) * dr.REPLICATES and rec.manifest("base")["run_salt"] == rec.plan_block["salt"]
    assert not (rec.folder / "tapes" / "change").exists()
    assert {s["side"] for s in rec.sessions} == {"base"}


def test_dr_28_a_pilot_writes_gate_2s_reading_and_goes_on_to_its_change_side(pilot: Any) -> None:
    """A pilot runs under 30 conversations a scenario, where the change library reads every
    scenario as not known: gate 2 cannot pass, and a pilot is not stopped by it."""
    pilot.ended("done")
    held = gates(pilot)
    assert held["1"]["passed"] is True and held["2"]["passed"] is False, held
    assert len(pilot.sides) == 2, "the pilot's change side did not run"
    assert not pilot.demo_path.exists()


# ---------------------------------------------------------------- DR.29

def test_dr_29_gate_3_passes_on_two_diffs_that_say_worse_on_one_scenario(recording: Any) -> None:
    dr = support()
    recording.ended("done")
    assert gates(recording)["3"]["passed"] is True
    diffs = [c for c in recording.commands if "diff" in c]
    assert len(diffs) == 2 and all("--json" in c for c in diffs) and not [c for c in recording.commands if "check" in c]
    every, first = json.loads(recording.kept("diff_all.json")), json.loads(recording.kept("diff_first.json"))
    assert every["runs"] == {"a": recording.side("base")["run_id"], "b": recording.side("change")["run_id"]}, \
        "diff_all.json is not the diff of the two recorded runs"
    assert first["runs"] == {"a": recording.replay_of("replay-base")["run_id"], "b": recording.replay_of("replay-first")["run_id"]}, \
        "diff_first.json is not the diff of the replayed baseline and the replayed first comparison"
    for doc in (every, first):
        assert doc["verdict"] == "worse" and doc["seed_identity_match"] is True
        worse = [c["config"]["scenario"] for held in doc["by_event"].values() for c in held["cells"] if c["verdict"] == "worse"]
        assert dr.WORSE in worse
    printed = recording.printed["diff"]
    assert sorted(text.encode("utf-8") for text in printed) == sorted([recording.kept("diff_all.json"), recording.kept("diff_first.json")]), \
        "a diff document is not kept byte for byte as printed"
    assert set(gates(recording)["3"]["read"]) == {"diff_first.json", "diff_all.json"}


FAILS_3 = {
    "a change that makes nothing worse": {},
    "the first comparison does not say worse": {"diff": {"replayed": {"verdict": "no significant change", "worse": []}}},
    "no scenario is worse in both": {"diff": {"recorded": {"worse": ["irregular_ops"]}}},
    "the first comparison's seeds do not match": {"diff": {"replayed": {"seed_identity_match": False}}},
    "the recorded runs' seeds do not match": {"diff": {"recorded": {"seed_identity_match": False}}},
}


@pytest.mark.parametrize("why", list(FAILS_3))
def test_dr_29_gate_3_does_not_pass(world: Any, why: str) -> None:
    dr = support()
    over = {}
    if why == "a change that makes nothing worse":
        over["patch"] = world.patch_of({dr.PATCH_FILE: world.text_at_commit(dr.PATCH_FILE) + "- Greet the customer by name.\n"})
    world.how(**FAILS_3[why])
    rec = run(world, **over)
    gate_failed(rec, 3)
    for name in KEPT:
        assert (rec.folder / name).exists(), f"{name} was not kept though only gate 3 did not pass"
    printed = sorted(text.encode("utf-8") for text in rec.printed["diff"])
    assert printed == sorted([rec.kept("diff_all.json"), rec.kept("diff_first.json")]), "a diff document is not kept as it came out"
    assert len(rec.mine) == 6, f"{len(rec.mine)} sweeps ran: nothing is recorded again, whatever a gate says"
    assert len(rec.sides) == 2


# ---------------------------------------------------------------- DR.30

def test_dr_30_gate_4_passes_on_replays_with_no_miss_and_nothing_unasked(recording: Any) -> None:
    recording.ended("done")
    held = recording.replay
    assert list(held) == ["schema", "misses", "unconsumed", "judge_served", "unfaithful"] and held["schema"] == "poisson.lab.replay/1"
    assert held["misses"] == [] and held["unconsumed"] == [] and held["judge_served"] is False
    assert gates(recording)["4"]["passed"] is True and "replay.json" in gates(recording)["4"]["read"]


def one_more_exchange(tapes: Any) -> None:
    """Give one base tape an exchange no conversation asks for, once the base side is sealed."""
    dr = support()
    if tapes.name != "base":
        return
    tape = next(p for p in dr.fmt.tapes_in(tapes) if dr.tape_head(p)["scenario"] == dr.SCENARIOS[1])
    head, exchanges = dr.fmt.read_tape(tape)
    last = dict(exchanges[-1])
    last.update(ordinal=last["ordinal"] + 1, occurrence=last["occurrence"] + 1)
    dr.fmt.write_tape(tape, head, [*exchanges, last])


def one_exchange_fewer(tapes: Any) -> None:
    """Take the last exchange off one change tape, once the change side is sealed."""
    dr = support()
    if tapes.name != "change":
        return
    tape = next(p for p in dr.fmt.tapes_in(tapes) if dr.tape_head(p)["scenario"] == dr.SCENARIOS[0])
    head, exchanges = dr.fmt.read_tape(tape)
    dr.fmt.write_tape(tape, head, exchanges[:-1])


def test_dr_30_gate_4_does_not_pass_on_an_exchange_never_asked_for(world: Any) -> None:
    dr = support()
    rec = run(world, after_seal=one_more_exchange)
    held = rec.replay
    assert held["misses"] == [] and held["unconsumed"], "the replay did not report the exchange never asked for"
    assert {entry["side"] for entry in held["unconsumed"]} <= set(dr.REPLAY_SIDES)
    job = rec.ended("done")
    block = gates(rec)
    assert block["4"]["passed"] is False and block["2"]["passed"] is True, block
    assert not rec.demo_path.exists() and rec.block["demo_json"] is None and job["stop_reason"] is None
    for name in KEPT:
        assert (rec.folder / name).exists() or name.startswith("diff_"), f"{name} was not kept"
    trees_gone(rec)


def test_dr_30_a_miss_ends_the_job_failed_and_no_call_is_forwarded(world: Any) -> None:
    rec = run(world, after_seal=one_exchange_fewer)
    rec.ended("failed")
    assert rec.failed and rec.failed["reason"] == "tape_miss" and rec.failed.get("count"), rec.failed
    assert rec.replay["misses"], "replay.json does not list the miss"
    assert gates(rec)["4"]["passed"] is False
    assert not rec.demo_path.exists() and rec.block["demo_json"] is None
    ledger = rec.ledger
    assert {line["side"] for line in ledger} == {"base", "change"}, "a replay wrote a ledger line"
    assert len(rec.provider_got) - rec.provider_at_start == len(ledger), "a replay's miss was forwarded to the provider"
    trees_gone(rec)
    checkout_untouched(rec)


# ---------------------------------------------------------------- DR.31

def test_dr_31_every_gate_passed_and_the_block_says_so(recording: Any) -> None:
    job = recording.ended("done")
    held = gates(recording)
    assert [held[n]["passed"] for n in ("1", "2", "3", "4")] == [True, True, True, True], held
    block = recording.block
    assert set(block) == {"pilot", "salt", "design_sha256", "sides", "gates", "demo_json"}, sorted(block)
    assert block["pilot"] is False and block["design_sha256"] == recording.plan_block["design_sha256"]
    assert set(block["sides"]) == {"base", "change"}
    for side, entry in block["sides"].items():
        assert set(entry) == {"run", "spent_usd", "tapes", "removed"}, sorted(entry)
        assert entry["run"] == recording.side(side)["run_id"] and entry["removed"] == 0
        assert entry["tapes"] == len(recording.tapes(side)), "a side's count of tapes is not its sealed tapes'"
    for name in KEPT:
        assert (recording.folder / name).exists(), f"{name} is not in the job's folder"
    assert job["stop_reason"] is None and recording.failed is None
    assert len(recording.mine) == 6
