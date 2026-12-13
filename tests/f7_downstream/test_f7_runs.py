"""F7.19 to F7.22: the file of recorded runs."""

from __future__ import annotations

import os
import random
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import NOW, World, at, wide_world, write

RUNS_REFUSALS = sorted(name for name in cases.REFUSALS if name.startswith("refused_runs_"))


def fact(scenario: str | None, minute: int, *tools: str) -> Any:
    return s.lab().RunFact(scenario=scenario, at=at(minute), tools=tuple(tools))


def kept(world: World) -> list[tuple[str, Any, tuple[str, ...]]]:
    """Every run the file holds, one entry per run counted: (scenario, time, tools)."""
    layer = s.dwn().read_layer(str(world.runs_file))
    out = []
    for run in layer.runs:
        out.extend([(run.scenario, run.at, tuple(run.tools))] * run.count)
    return sorted(out)


def as_kept(facts: list[Any]) -> list[tuple[str, Any, tuple[str, ...]]]:
    return sorted((one.scenario, one.at, tuple(sorted(set(one.tools)))) for one in facts)


# --- F7.19 ------------------------------------------------------------------------------------------


def test_f7_19_the_layer_passed_is_the_file_beside_the_setup_file_when_it_exists(root: Path) -> None:
    world, _ = cases.registered(root)
    s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["layer"] is None
    cases.usual_runs(world)
    assert world.runs_file == world.setup.parent / ".poisson" / "upstream" / "layer.json"
    result = s.answered(s.ask(world, s.node("billing")))
    assert os.fspath(s.SPY.calls[-1]["layer"]) == str(world.runs_file)
    layer = s.doc_of(result)["layer"]
    assert (layer["state"], layer["runs"], layer["scenarios"]) == ("read", 65, 3)
    world.runs_file.unlink()
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["layer"] is None
    assert s.doc_of(result)["layer"]["state"] == "none"


@pytest.mark.parametrize("name", RUNS_REFUSALS)
@pytest.mark.parametrize("kind", ["node", "files", "working_tree"])
def test_f7_19_a_runs_file_dwn1_refuses_is_a_refusal_and_never_no_runs(
    name: str, kind: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    builder, who, reason, _ = cases.REFUSALS[name]
    case = builder(root, monkeypatch)
    asked = {"node": case.question, "files": s.files("agent/tools.py"), "working_tree": s.working_tree()}[kind]
    result = s.refused(s.ask(case.world, asked))
    assert (result.error, result.reason) == ("refused", reason)
    assert (result.sentence, result.next) == words.REFUSALS[(who, reason)]
    assert os.fspath(s.SPY.calls[-1]["layer"]) == str(case.world.runs_file)


def test_f7_19_a_runs_file_that_is_a_folder_is_refused_too(root: Path) -> None:
    world, _ = cases.registered(root)
    world.runs_file.mkdir(parents=True)
    result = s.refused(s.ask(world, s.node("billing")))
    assert (result.error, result.reason) == ("refused", "damaged")
    assert result.sentence == words.REFUSALS[("LayerError", "damaged")][0]


# --- F7.20 ------------------------------------------------------------------------------------------


def test_f7_20_a_run_with_no_scenario_is_left_out(root: Path) -> None:
    world, _ = wide_world(root)
    facts = [
        fact("refund_request", 0, "quote_refund"),
        fact(None, 1, "quote_refund"),
        fact(None, 2),
        fact("order_lookup", 3, "get_order"),
    ]
    s.write_runs(world, facts)
    assert kept(world) == as_kept([facts[0], facts[3]])
    assert len(s.SPY.writes[-1]["runs"]) == 2


def test_f7_20_after_a_core_change_a_scenarios_old_runs_go_once_it_has_a_run_since(root: Path) -> None:
    world, _ = wide_world(root)
    change = at(10)
    old_a = [fact("refund_request", n, "quote_refund") for n in range(0, 10)]
    new_a = [fact("refund_request", n, "quote_refund") for n in (10, 11, 12)]
    old_b = [fact("order_lookup", n, "get_order") for n in range(0, 10)]
    exactly = [fact("small_talk", 9, "faq_lookup"), fact("small_talk", 10, "faq_lookup")]
    s.write_runs(world, old_a + new_a + old_b + exactly, core_changed_at=change)
    # refund_request has runs since: its old ones are left out. A run at the very time of the
    # change counts as since. order_lookup has none since: its old runs stay.
    assert kept(world) == as_kept(new_a + old_b + [exactly[1]])


def test_f7_20_a_scenario_with_no_run_since_keeps_every_old_run(root: Path) -> None:
    world, _ = wide_world(root)
    old = [fact("order_lookup", n, "get_order") for n in range(0, 40)]
    s.write_runs(world, old, core_changed_at=at(1000))
    assert kept(world) == as_kept(old)
    assert s.dwn().read_layer(str(world.runs_file)).core_changed_at == at(1000)


def test_f7_20_with_no_time_given_nothing_is_left_out_for_being_old(root: Path) -> None:
    world, _ = wide_world(root)
    facts = [fact("refund_request", n, "quote_refund") for n in range(0, 50)]
    s.write_runs(world, facts)
    assert kept(world) == as_kept(facts)


def test_f7_20_kept_old_runs_read_as_too_old_to_prove_not_seen(root: Path) -> None:
    """What the leave-out rule is for: the scenario with a run since reads `not_seen` again,
    and the one without stays `unknown`, `stale`."""
    world, _ = cases.registered(root)
    change = at(100)
    facts = (
        [fact("refund_request", n, "get_order") for n in range(0, 30)]
        + [fact("refund_request", n, "get_order") for n in range(100, 130)]
        + [fact("order_lookup", n, "get_order") for n in range(0, 30)]
        + [fact("small_talk", n, "faq_lookup") for n in range(0, 30)]
    )
    s.write_runs(world, facts, core_changed_at=change)
    result = s.answered(s.ask(world, s.node("billing")))
    rows = {one["scenario"]: (one["outcome"], one["reason"], one["runs"]) for one in s.doc_of(result)["walk"]["scenarios"]}
    assert rows["refund_request"] == ("not_seen", None, 30)
    assert rows["small_talk"] == ("unknown", "stale", 30)


# --- F7.21 ------------------------------------------------------------------------------------------


def test_f7_21_write_layer_is_given_the_system_local_the_time_and_one_entry_per_run_kept(root: Path) -> None:
    world, _ = wide_world(root, system="helpdesk")
    facts = (
        [fact("refund_request", n, "quote_refund", "get_order") for n in range(3)]
        + [fact("refund_request", 0, "quote_refund", "get_order")]
        + [fact(None, 5, "quote_refund")]
        + [fact("order_lookup", 7)]
    )
    written = s.write_runs(world, facts, core_changed_at=at(-30))
    (call,) = s.SPY.writes
    assert os.fspath(call["path"]) == str(world.runs_file)
    assert sorted(call) == ["core_changed_at", "environment", "path", "runs", "system"]
    assert call["system"] == "helpdesk"
    assert call["environment"] == "local"
    assert call["core_changed_at"] == at(-30)
    runs = call["runs"]
    assert len(runs) == 5 and all(isinstance(run, s.dwn().LayerRun) and run.count == 1 for run in runs)
    assert sorted((run.scenario, run.at, tuple(sorted(run.tools))) for run in runs) == sorted(
        (one.scenario, one.at, tuple(sorted(one.tools))) for one in facts if one.scenario is not None
    )
    layer = s.dwn().read_layer(str(world.runs_file))
    assert written == layer.id
    assert (layer.system, layer.environment, layer.core_changed_at) == ("helpdesk", "local", at(-30))
    assert sum(run.count for run in layer.runs) == 5


def test_f7_21_the_system_is_the_setup_files_own_name(root: Path) -> None:
    world, _ = wide_world(root, system="front-desk", agent_repo="helpdesk")
    s.write_runs(world, [fact("refund_request", 0, "quote_refund")])
    assert s.SPY.writes[-1]["system"] == "front-desk"
    s.register(world, here="helpdesk")
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.doc_of(result)["layer"]["state"] == "read"


def test_f7_21_the_same_runs_in_any_order_give_the_same_file_bytes(root: Path) -> None:
    world, _ = wide_world(root)
    facts = (
        s.run_facts("refund_request", 30, ["quote_refund"])
        + s.run_facts("refund_request", 30, ["get_order", "quote_refund"])
        + s.run_facts("order_lookup", 12, ["get_order"], start=5)
        + s.run_facts(None, 4, ["faq_lookup"])
        + s.run_facts("small_talk", 3, [])
    )
    first_id = s.write_runs(world, facts, core_changed_at=at(2))
    first = world.runs_file.read_bytes()
    shuffled = list(facts)
    for seed in (1, 2, 3):
        random.Random(seed).shuffle(shuffled)
        assert s.write_runs(world, iter(shuffled), core_changed_at=at(2)) == first_id
        assert world.runs_file.read_bytes() == first
    assert s.write_runs(world, reversed(facts), core_changed_at=at(2)) == first_id
    assert world.runs_file.read_bytes() == first


def test_f7_21_the_file_is_written_whole_each_time(root: Path) -> None:
    world, _ = wide_world(root)
    s.write_runs(world, s.run_facts("refund_request", 30, ["quote_refund"]))
    s.write_runs(world, s.run_facts("order_lookup", 2, ["get_order"]))
    assert [scenario for scenario, _, _ in kept(world)] == ["order_lookup", "order_lookup"]


# --- F7.22 ------------------------------------------------------------------------------------------


def test_f7_22_nothing_is_written_under_the_runs_folder_except_through_write_layer(root: Path) -> None:
    world, others = wide_world(root)
    with s.watch() as seen:
        s.register(world, here="helpdesk", repos=others)
        cases.usual_runs(world)
        s.register(world, accept=True, now=NOW)
        cases.usual_runs(world, core_changed_at=at(-1))
        for asked in (s.node("billing"), s.files("agent/tools.py"), s.working_tree()):
            s.answered(s.ask(world, asked))
    assert len(s.SPY.writes) == 2
    assert seen.layer_writes_outside == []
    assert sorted(os.listdir(world.runs_folder)) == [".gitignore", "layer.json"]
    assert sorted(os.listdir(world.lab_folder)) == [".gitignore", "registration.json"]
    under = str(world.runs_folder) + os.sep
    assert all(not target.startswith(under) or os.path.basename(target) == "layer.json" for _, target in seen.renames)


def test_f7_22_the_labs_own_record_is_never_in_the_runs_folder(root: Path) -> None:
    world, others = wide_world(root)
    with s.watch() as seen:
        s.register(world, here="helpdesk", repos=others)
    assert not world.runs_folder.exists()
    assert world.record.is_file()
    assert seen.layer_writes_outside == []
    cases.usual_runs(world)
    s.register(world, accept=True, now=NOW)
    assert sorted(os.listdir(world.runs_folder)) == [".gitignore", "layer.json"]


@pytest.mark.parametrize("held", [{"notes.txt": "x"}, {".gitignore": "*.log\n"}, {"registration.json": "{}"}])
def test_f7_22_a_runs_folder_that_holds_other_files_is_refused_and_nothing_is_written(held: dict[str, str], root: Path) -> None:
    world, _ = wide_world(root)
    for name, text in held.items():
        write(world.runs_folder / name, text)
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(
            s.lab().write_runs(str(world.setup), core_changed_at=None, runs=s.run_facts("refund_request", 3, ["quote_refund"]))
        )
    assert (result.error, result.reason) == ("refused", "folder_not_own")
    assert (result.sentence, result.next) == words.REFUSALS[("LayerError", "folder_not_own")]
    assert result.ran is None
    assert seen.changes() == [] and s.tree(root) == before


def test_f7_22_more_than_a_million_runs_is_refused_and_nothing_is_written(root: Path) -> None:
    world, _ = wide_world(root)
    one = fact("refund_request", 0, "quote_refund")
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(
            s.lab().write_runs(str(world.setup), core_changed_at=None, runs=(one for _ in range(1_000_001)))
        )
    assert (result.error, result.reason) == ("refused", "too_many_runs")
    assert (result.sentence, result.next) == words.REFUSALS[("LayerError", "too_many_runs")]
    assert seen.changes() == [] and s.tree(root) == before


def test_f7_22_exactly_a_million_runs_is_written(root: Path) -> None:
    world, _ = wide_world(root)
    one = fact("refund_request", 0, "quote_refund")
    s.write_runs(world, (one for _ in range(1_000_000)))
    layer = s.dwn().read_layer(str(world.runs_file))
    assert sum(run.count for run in layer.runs) == 1_000_000
