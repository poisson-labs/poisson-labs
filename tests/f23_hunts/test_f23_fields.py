"""What the record of a hunt's run holds, field by field, read from real hunts.

Each fact of a row is held against Break's own record of that row, read by Break's own reader, and
against Break's own function for the row's share of the mix (`f23_rules`). The hunt is the one of
`f23_journey`: a run of each of Break's seven stages, a rate, and the old agent beside the new.
"""

from __future__ import annotations

from typing import Any

import pytest

import f23_desk as desk
import f23_journey
import f23_made as made
import f23_rules as rules
from f23_world import lay_ordinary_run, read


def every(journey: Any) -> list[tuple[rules.Run, dict[str, Any]]]:
    """Each run of the whole hunt and of its rate, with the one run its record holds."""
    world = journey.world
    out = []
    for hunt in (f23_journey.HUNT, journey.rate):
        for run in world.runs_of(hunt):
            record = world.record(run.name)
            assert len(record["runs"]) == 1, f"the record of {run.prove_id} holds {len(record['runs'])} runs"
            out.append((run, record["runs"][0]))
    return out


@pytest.fixture(scope="module")
def runs(journey: Any) -> list[tuple[rules.Run, dict[str, Any]]]:
    return every(journey)


def rows(runs: list[tuple[rules.Run, dict[str, Any]]], *stages: str) -> list[tuple[rules.Run, dict[str, Any], dict[str, Any], Any]]:
    """Each row of these stages' runs: its run, the row as the record has it, the row as stored, and
    Break's record of it."""
    out = []
    for run, said in runs:
        if stages and run.stage not in stages:
            continue
        by_id = {row["row"]: row for row in said["rows"]}
        assert len(by_id) == len(run.rows) == len(said["rows"]), f"{run.prove_id}: {len(said['rows'])} rows in the record, {len(run.rows)} stored"
        for stored in run.rows:
            out.append((run, by_id[run.row_id(stored)], stored, rules.breaks_record(stored)))
    return out


# ---- HR.1: the stage


def test_hr_1_each_run_has_its_own_stage_for_all_seven_words(runs: Any) -> None:
    seen = {}
    for run, said in runs:
        assert said["hunt"]["stage"] == run.stage, f"{run.prove_id} is of the stage {run.stage}, and its record says {said['hunt']['stage']}"
        seen[run.stage] = said["hunt"]["stage"]
    assert set(seen) == set(rules.STAGES), f"the hunt was to have a run of each stage, and has {sorted(seen)}"


@pytest.mark.parametrize("word", ["warmup", "", "Control", "search ", None, 7, ["control"]],
                         ids=["another-word", "empty", "other-case", "a-space-after", "null", "a-number", "a-list"])
def test_hr_1_any_other_word_for_the_stage_gives_null(journey: Any, word: Any) -> None:
    world = journey.world
    hunt = world.hunt_folder(f23_journey.HUNT)
    run = world.run_of(f23_journey.HUNT, "search")
    with made.kept(hunt, world.aside):
        made.edit_manifest(hunt / "store" / run.prove_id, lambda manifest: manifest["environment"].update(stage=word))
        said = world.record(run.name)["runs"][0]
        assert said["hunt"]["stage"] is None
        # The rows are the run's own still: only the word on the run was not one of the seven.
        assert [row["config_hash"] for row in said["rows"]] == [row["config_hash"] for row in run.rows]


# ---- HR.2: the condition


def test_hr_2_a_condition_is_breaks_change_for_change(runs: Any) -> None:
    changed = 0
    for run, said, stored, record in rows(runs):
        expected, _ = rules.condition_of(record)
        assert said["condition"] == expected, f"{run.prove_id}: {said['condition']} is not Break's {expected}"
        assert [set(change) for change in said["condition"]["changes"]] == [rules.CHANGE_KEYS] * len(record.condition.changes)
        changed += bool(record.condition.changes)
    assert changed, "the hunt was to have runs under a change"


def test_hr_2_a_controls_condition_is_an_object_with_no_change(runs: Any) -> None:
    controls = [said for run, said, _, record in rows(runs) if not record.condition.changes]
    assert len(controls) >= 2 * len(f23_journey.CASES)
    for said in controls:
        assert said["condition"] == {"name": "", "changes": []}


# ---- HR.3: a change that never landed


def test_hr_3_on_a_rate_a_change_that_never_landed_says_so(runs: Any) -> None:
    landed, never = 0, 0
    for run, said, _, record in rows(runs, "rate"):
        for written, change in zip(said["condition"]["changes"], record.condition.changes, strict=True):
            assert (written["applied"], written["applied_call"]) == (change.applied, change.applied_call)
            if not change.applied:
                assert written["applied"] is False and written["applied_call"] is None
                never += 1
            else:
                landed += 1
    assert never and landed, f"the rate was to have changes that landed and changes that never did: {landed} and {never}"


# ---- HR.4 and HR.5: the calls


def test_hr_4_each_call_is_there_in_order_with_three_keys(runs: Any) -> None:
    several = 0
    for run, said, _, record in rows(runs):
        assert said["calls"] == [{"tool": call.tool, "status": "unknown", "duration_bucket": "unknown"} for call in record.calls]
        assert all(list(call) == ["tool", "status", "duration_bucket"] for call in said["calls"])
        several += len(record.calls) > 1
    assert several, "the hunt was to have runs of more than one call"


def test_hr_4_a_calls_status_is_not_taken_from_whether_the_real_tool_ran(runs: Any) -> None:
    """Break keeps whether the real tool ran, which is not whether the call went well."""
    ran = set()
    for _, said, _, record in rows(runs):
        for written, call in zip(said["calls"], record.calls, strict=True):
            ran.add(call.real_ran)
            assert written["status"] == "unknown" and written["duration_bucket"] == "unknown"
    assert ran == {True, False}, "the hunt was to have calls whose real tool ran and calls whose did not"


def test_hr_4_a_run_that_called_nothing_has_an_empty_list_in_both(runs: Any) -> None:
    quiet = [said for _, said, _, record in rows(runs) if not record.calls]
    assert quiet, "the hunt was to have runs that called no tool"
    for said in quiet:
        assert said["calls"] == [] and said["tools_called"] == []


def test_hr_5_the_tools_called_are_the_calls_tools_repeats_kept(runs: Any) -> None:
    repeated = 0
    for _, said, _, record in rows(runs):
        assert said["tools_called"] == [call.tool for call in record.calls] == [call["tool"] for call in said["calls"]]
        repeated += len(said["tools_called"]) != len(set(said["tools_called"]))
    assert repeated, "the hunt was to have runs that called one tool twice"


# ---- HR.6: the selection


def test_hr_6_a_rows_selection_is_its_own(runs: Any) -> None:
    from poisson_break.distribution import base_probability

    kinds = set()
    for run, said, _, record in rows(runs):
        answer = base_probability(record, run.hunt)
        assert said["selection"] == {"strategy": record.selection.strategy, "probability": record.selection.probability,
                                     "probability_kind": answer.probability_kind}, run.prove_id
        assert list(said["selection"]) == ["strategy", "probability", "probability_kind"]
        assert type(said["selection"]["probability"]) is type(record.selection.probability)
        kinds.add(answer.probability_kind)
    assert {"not_drawn", "each_draw", "first_draw_no_repeats"} <= kinds


def test_hr_6_a_rates_strategy_is_base(runs: Any) -> None:
    said = [row["selection"] for _, row, _, _ in rows(runs, "rate")]
    assert said and all(one["strategy"] == "base" and one["probability_kind"] == "each_draw" for one in said)


def test_hr_6_a_search_of_two_strategies_has_each_rows_own_kind(worlds: Any) -> None:
    """A search begun under `screen`, cut, and gone on under `random`. Break's line for the arm in
    `hunt.json` still says the first kind; each row says its own."""
    import json

    world = worlds(settings={"runs": 150})
    # Two control runs, then the search: the cut is its last run under `screen`.
    world.hunt("two-kinds", stop_at=18)
    world.write_settings(runs=150, strategy="random")
    world.go_on("two-kinds")
    run = world.run_of("two-kinds", "search")
    said = {row["row"]: row["selection"] for row in world.record(run.name)["runs"][0]["rows"]}
    expected = {run.row_id(row): rules.expected_row(run, row)["selection"] for row in run.rows}
    assert said == expected
    held = {(one["strategy"], one["probability_kind"]) for one in said.values()}
    assert held == {("screen", "fixed_order"), ("random", "first_draw_no_repeats")}
    arm = json.loads((world.hunt_folder("two-kinds") / "hunt.json").read_text(encoding="utf-8"))["arms"][run.prove_id]
    assert arm["probability_kind"] == "fixed_order", "Break's line for the arm was to keep the kind the search began with"


# ---- HR.7: the failure


def test_hr_7_a_failure_keeps_its_object_when_the_run_passed(runs: Any) -> None:
    passed = failed = 0
    for _, said, _, record in rows(runs):
        assert said["failure"] == {"kind": record.failure.kind, "signals": {name: getattr(record.failure.signals, name) for name in rules.SIGNALS}}
        assert list(said["failure"]) == ["kind", "signals"] and set(said["failure"]["signals"]) == set(rules.SIGNALS)
        assert all(type(count) is int for count in said["failure"]["signals"].values())
        passed += record.failure.kind is None
        failed += record.failure.kind is not None
    assert passed and failed


def test_hr_7_a_signal_break_does_not_name_is_not_written(journey: Any) -> None:
    world = journey.world
    hunt = world.hunt_folder(f23_journey.HUNT)
    run = world.run_of(f23_journey.HUNT, "search")
    with made.kept(hunt, world.aside):
        made.edit_rows(hunt / "store" / run.prove_id, lambda _, row: made.breaks(row)["failure"]["signals"].update(zq_fourth_signal=3))
        again = world.run_of(f23_journey.HUNT, "search")
        assert all(rules.breaks_record(row) is not None for row in again.rows), "Break's reader was to take these rows"
        reply = world.preview(run.name)
        assert reply.status == 200, f"no record for {run.name}: {reply.status} {reply.raw!r}"
        said = read(reply.raw)["runs"][0]
        assert b"zq_fourth_signal" not in reply.raw
        assert all(set(row["failure"]["signals"]) == set(rules.SIGNALS) for row in said["rows"])
        assert said["rows"] == rules.expected_rows(again)


# ---- HR.8 and HR.9: the mix


#: A mix of the team's own, which holds a run with no change. Its name and its file's are plants.
MIX_FILE = "zq-mix-file.toml"
MIX = '''schema = "poisson_break.distribution/1"
name = "zq-mix-name"

[weights]
"no change" = 9
"input:typos" = 1
'''


@pytest.fixture(scope="module")
def declared(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A hunt under a mix of the team's own."""
    from f23_world import World

    world = World(tmp_path_factory.mktemp("declared"), settings={"rate": {"mix": MIX_FILE}}, files={MIX_FILE: MIX})
    try:
        world.hunt("declared")
        yield world
    finally:
        world.close()


def test_hr_8_a_rows_mix_is_what_breaks_function_answers(runs: Any) -> None:
    from poisson_break.distribution import base_probability

    answers = set()
    for run, said, _, record in rows(runs):
        answer = base_probability(record, run.hunt)
        assert said["mix"] == {"answer": answer.state, "weight": None if answer.weight is None else str(answer.weight),
                               "total": None if answer.total is None else str(answer.total)}, run.prove_id
        assert list(said["mix"]) == ["answer", "weight", "total"]
        answers.add((run.stage, answer.state))
    # One stage has rows inside the mix and rows outside it: the answer is the row's, not the stage's.
    assert {("shrink", "in_mix"), ("shrink", "not_in_mix")} <= answers or {("search", "in_mix"), ("search", "not_in_mix")} <= answers


def test_hr_8_weight_and_total_are_text_inside_the_mix_and_null_outside(runs: Any) -> None:
    inside = outside = 0
    for _, said, _, _ in rows(runs):
        mix = said["mix"]
        if mix["answer"] == "in_mix":
            assert type(mix["weight"]) is str and type(mix["total"]) is str and mix["weight"].isdigit() and mix["total"].isdigit()
            inside += 1
        else:
            assert mix["weight"] is None and mix["total"] is None
            outside += 1
    assert inside and outside


def test_hr_8_under_a_mix_that_holds_no_change_a_control_is_in_it(declared: Any) -> None:
    control = declared.run_of("declared", "control")
    said = declared.record(control.name)["runs"][0]
    assert [row["mix"] for row in said["rows"]] == [{"answer": "in_mix", "weight": "9", "total": "10"}] * len(control.rows)
    search = declared.run_of("declared", "search")
    answers = {row["condition"]["name"]: row["mix"] for row in declared.record(search.name)["runs"][0]["rows"]}
    assert answers["input:typos"] == {"answer": "in_mix", "weight": "1", "total": "10"}
    outside = [mix for name, mix in answers.items() if name != "input:typos"]
    assert outside and all(mix == {"answer": "not_in_mix", "weight": None, "total": None} for mix in outside)


def test_hr_9_the_runs_mix_is_its_id_and_its_kind_and_no_other_key(runs: Any, declared: Any, journey: Any) -> None:
    from poisson_break.distribution import distribution_of

    for run, said in runs:
        held = distribution_of(run.hunt)
        assert said["hunt"]["mix"] == {"id": held["id"], "kind": "default"}
        assert list(said["hunt"]) == ["stage", "target", "mix"] and list(said["hunt"]["mix"]) == ["id", "kind"]
    for run in declared.runs_of("declared"):
        held = distribution_of(run.hunt)
        reply = declared.preview(run.name)
        assert read(reply.raw)["runs"][0]["hunt"]["mix"] == {"id": held["id"], "kind": "declared"}
        assert held["name"] == "zq-mix-name" and MIX_FILE in str(held["file"]), "the mix was to carry the planted name and file"
        assert b"zq-mix" not in reply.raw


# ---- HR.10: the target


def test_hr_10_the_old_side_of_a_recheck_names_the_old_function(runs: Any) -> None:
    sides = {run.prove_id: said["hunt"]["target"] for run, said in runs if run.stage == "recheck"}
    old = {name: target for name, target in sides.items() if name.endswith("-old")}
    new = {name: target for name, target in sides.items() if not name.endswith("-old")}
    assert old and new
    assert set(old.values()) == {desk.OLD_TARGET} and set(new.values()) == {desk.TARGET}
    for run, said in runs:
        assert said["hunt"]["target"] == rules.agreed(run, "target")
        # Both sides ran in one folder, so they have one version: the target tells them apart.
        assert said["agent_version"] == rules.agreed(run, "agent_version") and len(said["agent_version"]) == 64


def test_hr_10_a_run_of_two_targets_has_none_and_keeps_its_version(journey: Any) -> None:
    world = journey.world
    hunt = world.hunt_folder(f23_journey.HUNT)
    run = world.runs_at(f23_journey.HUNT, "confirm")[0]
    version = rules.agreed(run, "agent_version")

    def other(index: int, row: dict[str, Any]) -> None:
        if index % 2:
            made.breaks(row)["target"] = desk.OLD_TARGET

    with made.kept(hunt, world.aside):
        made.edit_rows(hunt / "store" / run.prove_id, other)
        said = world.record(run.name)["runs"][0]
        assert said["hunt"]["target"] is None
        assert said["agent_version"] == version and version is not None


# ---- HR.11: the outcomes' words


WORDS = {"success": "resolved", "failure": ["wrong_refund"], "default": "unresolved"}


def test_hr_11_a_hunts_record_names_breaks_two_words_and_an_ordinary_runs_names_the_setups(worlds: Any) -> None:
    world = worlds(setup={"outcomes": WORDS})
    world.hunt("words")
    for run in world.runs_of("words"):
        record = world.record(run.name)
        assert record["setup"]["outcomes"] == rules.OUTCOMES
        assert record["runs"][0]["manifest"]["declared"]["outcomes"] == rules.DECLARED
        assert {row["outcome"] for row in record["runs"][0]["rows"]} <= {"ok", "failed"}
    search = world.run_of("words", "search")
    lay_ordinary_run(world, search.hunt / "store" / search.prove_id)
    (listed,) = world.listed()
    ordinary = world.record(listed["name"])
    assert ordinary["setup"]["outcomes"] == WORDS
    declared = ordinary["runs"][0]["manifest"]["declared"]["outcomes"]
    # Every word it declares is one of the setup's, and none is Break's.
    assert declared and "resolved" in declared and set(declared) <= {"resolved", "wrong_refund", "unresolved"}
    assert {row["outcome"] for row in ordinary["runs"][0]["rows"]} <= {"ok", "failed", None}
    assert ordinary["runs"][0]["hunt"] == {"stage": None}


# ---- HR.12: the config


@pytest.fixture(scope="module")
def with_axes(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A hunt and a rate, in a world whose setup a test may write again."""
    from f23_world import World

    world = World(tmp_path_factory.mktemp("axes"), settings={"rate": {"draws": 50}})
    try:
        world.hunt("axes")
        world.rate_name = world.rate()
        yield world
    finally:
        world.close()


@pytest.mark.parametrize("axes", [("case",), ("condition",), ("draw",), ("rate",), ("draw", "rate"), ("case", "condition", "draw", "rate")], ids="-".join)
def test_hr_12_a_hunt_rows_config_is_its_case_whatever_axes_the_setup_declares(with_axes: Any, axes: tuple[str, ...]) -> None:
    world = with_axes
    world.write_setup(axes=axes)
    for hunt in ("axes", world.rate_name):
        for run in world.runs_of(hunt):
            said = {row["row"]: row["config"] for row in world.record(run.name)["runs"][0]["rows"]}
            assert said == {run.row_id(row): {"scenario": rules.breaks_record(row).case} for row in run.rows}


def test_hr_12_an_axis_value_written_on_a_hunts_row_is_not_let_through(with_axes: Any) -> None:
    """The stored rows name a draw and a rate in their cells, and the setup declares each as an axis."""
    world = with_axes
    world.write_setup(axes=("case", "condition", "draw", "rate"))
    run = world.run_of("axes", "search")
    with made.kept(run.hunt, world.aside):
        made.edit_rows(run.hunt / "store" / run.prove_id, lambda index, row: row["config"].update(draw=f"zq-draw-{index}", rate="zq-rate"))
        reply = world.preview(run.name)
        assert reply.status == 200 and b"zq-draw" not in reply.raw and b"zq-rate" not in reply.raw
        assert all(row["config"] == {"scenario": stored_case} for row, stored_case in zip(
            sorted(read(reply.raw)["runs"][0]["rows"], key=lambda row: row["row"]),
            [rules.breaks_record(row).case for row in sorted(run.rows, key=run.row_id)], strict=True))


# ---- HR.14: a row Break's reader does not take


NOT_TAKEN = {
    "no-record": lambda row: row["meta"].pop("poisson_break"),
    "an-empty-record": lambda row: row["meta"].update(poisson_break={}),
    "another-schema": lambda row: made.breaks(row).update(schema="poisson_break.run/9"),
    "a-word-break-has-not": lambda row: made.breaks(row)["failure"].update(kind="zq_not_a_kind"),
    "a-wrong-type": lambda row: made.breaks(row)["selection"].update(probability="often"),
    "no-condition": lambda row: made.breaks(row).pop("condition"),
}
NULL_WHEN_NOT_TAKEN = ("config", "tools_called", "calls", "condition", "failure", "selection", "mix")


@pytest.mark.parametrize("how", list(NOT_TAKEN))
def test_hr_14_a_row_breaks_reader_does_not_take_is_null_and_the_others_are_filled(journey: Any, how: str) -> None:
    world = journey.world
    hunt = world.hunt_folder(f23_journey.HUNT)
    run = world.run_of(f23_journey.HUNT, "search")
    with made.kept(hunt, world.aside):
        made.edit_rows(hunt / "store" / run.prove_id, lambda index, row: NOT_TAKEN[how](row) if index == 1 else None)
        again = world.run_of(f23_journey.HUNT, "search")
        bad = [row for row in again.rows if rules.breaks_record(row) is None]
        assert len(bad) == 1, "Break's reader was to refuse one row"
        reply = world.preview(run.name)
        assert reply.status == 200, reply.raw[:300]
        said = {row["row"]: row for row in read(reply.raw)["runs"][0]["rows"]}
        assert len(said) == len(again.rows)
        for stored in again.rows:
            row = said[again.row_id(stored)]
            assert set(row) == rules.ROW_KEYS
            if stored is bad[0]:
                assert {key: row[key] for key in NULL_WHEN_NOT_TAKEN} == dict.fromkeys(NULL_WHEN_NOT_TAKEN)
                # What Prove's own columns hold of the row is there still.
                assert (row["config_hash"], row["replicate_index"], row["seed"], row["outcome"]) == (
                    stored["config_hash"], stored["replicate_index"], stored["seed"], stored["outcome"])
            else:
                assert row == rules.expected_row(again, stored)


# ---- HR.35: where


def test_hr_35_where_says_not_captured_whatever_the_rows_hold(runs: Any) -> None:
    all_passed = with_failures = 0
    for run, said in runs:
        assert said["where"] is None and said["where_not_read"] == rules.NOT_CAPTURED, run.prove_id
        outcomes = {row["outcome"] for row in said["rows"]}
        all_passed += outcomes == {"ok"}
        with_failures += "failed" in outcomes
    assert all_passed and with_failures


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_35_trace_is_not_started_for_a_hunts_record(worlds: Any, form: str) -> None:
    """A control whose runs all passed and a search with failures, under a setup that calls a failure
    `wrong_refund`. Every program the server starts leaves its command line behind (`f23_world.WATCH`)."""
    world = worlds(setup={"outcomes": WORDS, **({"cloud": {"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV}} if form == "keyed" else {})})
    world.hunt("where")
    for stage in ("control", "search"):
        said = world.record(world.run_of("where", stage).name)
        assert said["tool_names"] == form
        assert said["runs"][0]["where"] is None and said["runs"][0]["where_not_read"] == rules.NOT_CAPTURED
    assert {row["outcome"] for row in world.record(world.run_of("where", "control").name)["runs"][0]["rows"]} == {"ok"}
    assert "failed" in {row["outcome"] for row in world.record(world.run_of("where", "search").name)["runs"][0]["rows"]}
    started = [" ".join(line) for line in world.started()]
    assert any("poisson_labs" in line for line in started) and any("poisson_break" in line or "poisson-break" in line for line in started)
    assert not [line for line in started if "poisson-trace" in line or "poisson_trace" in line], "Trace was started for a hunt's record"
