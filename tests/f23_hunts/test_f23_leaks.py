"""Nothing of a hunt leaves in its record that the record's format does not name.

A hunt that varied one of the agent's settings gives no record at all. A word the team wrote for
Break is written `own`. Under keyed tool names no tool's name, and no digest made from one, is there
in the clear. What Break keeps beside a row's facts is not read into the record, and a name is
cleaned as every name is.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

import f23_desk as desk
import f23_made as made
import f23_rules as rules
from f23_world import read

KEYED = {"cloud": {"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV}}


# ---- HR.15: a hunt that varied a setting


#: The setting a hunt varies, and its two values. Each is a plant: none may be in any answer.
SETTING = "ZQ_DESK_TONE"
VALUES = ("zq-setting-value-brisk", "zq-setting-value-warm")
PLANTS = (SETTING, *VALUES, "zq-setting")


def varied_from_the_start(world: Any) -> str:
    world.write_settings(env={SETTING: VALUES})
    world.hunt("varied")
    return "varied"


def varied_only_once_opened_again(world: Any) -> str:
    """A hunt cut in its search under settings that vary no setting, and gone on under ones that do.
    Its control was made before any setting was varied."""
    world.write_settings(runs=150)
    world.hunt("varied", stop_at=10)
    world.write_settings(runs=150, env={SETTING: VALUES})
    world.go_on("varied")
    held = json.loads((world.hunt_folder("varied") / "hunt.json").read_text(encoding="utf-8"))
    assert not held["settings"]["vary"].get("env"), "the hunt was to begin with no setting varied"
    assert any(one["settings"]["vary"].get("env") for one in held["later_settings"]), "the hunt was to vary a setting once opened again"
    return "varied"


@pytest.fixture(scope="module", params=[varied_from_the_start, varied_only_once_opened_again], ids=["from-the-start", "only-once-opened-again"])
def varied(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Any:
    from f23_world import World

    world = World(tmp_path_factory.mktemp("varied"))
    try:
        world.hunt_name = request.param(world)
        yield world
    finally:
        world.close()


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_15_a_hunt_that_varied_a_setting_gives_no_record_of_any_of_its_runs(varied: Any, form: str) -> None:
    world = varied
    world.write_setup(**(KEYED if form == "keyed" else {}))
    runs = world.runs_of(world.hunt_name)
    assert {run.stage for run in runs} >= {"control", "search"}
    for run in runs:
        for key in (run.name, run.id):
            reply = world.preview(key)
            assert reply.status == 409, f"{run.stage} by {key}: {reply.status}"
            assert (reply.json["error"], reply.json["reason"], reply.json["sentence"]) == ("refused", *rules.HUNT_SETTING)
            assert not [plant for plant in PLANTS if plant.encode() in reply.raw]


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_15_the_command_writes_nothing_of_a_hunt_that_varied_a_setting(varied: Any, tmp_path: Any, form: str) -> None:
    world = varied
    world.write_setup(**(KEYED if form == "keyed" else {}))
    to = tmp_path / "records"

    def files() -> set[str]:
        """Every file there is where the command could write: the system's folder, the lab's home, and beside the folder it was given."""
        return {str(path) for top in (world.folder, world.home, tmp_path) for path in top.rglob("*") if path.is_file()}

    before = files()
    done = world.write("--hunt", world.hunt_name, "--to", str(to))
    assert done.returncode == 1 and done.stdout == ""
    assert rules.HUNT_SETTING[1] in done.stderr and done.stderr.startswith("poisson results: ")
    assert not to.exists() and files() == before
    assert not [plant for plant in PLANTS if plant in done.stdout + done.stderr]


def test_hr_15_the_hunts_were_to_hold_the_setting_in_more_than_the_condition(varied: Any) -> None:
    """Why the whole hunt gives no record: the value is in Break's files of every run, the control's too."""
    held = (varied.hunt_folder(varied.hunt_name) / "hunt.json").read_text(encoding="utf-8")
    assert all(value in held for value in VALUES)
    search = varied.run_of(varied.hunt_name, "search")
    assert any(VALUES[0] in json.dumps(row["meta"]) or VALUES[1] in json.dumps(row["meta"]) for row in search.rows)


# ---- HR.16: keyed names


@pytest.fixture(scope="module")
def keyed(journey: Any) -> Any:
    """The whole hunt and its rate, their records asked for under keyed tool names."""
    world = journey.world
    world.write_setup(**KEYED)
    try:
        yield world
    finally:
        world.write_setup()


def plain_of(run: rules.Run) -> set[str]:
    """What a hunt's run names in the clear and a keyed record must not: its tools, its cells'
    hashes, its rows' ids, the mix's id and each condition's name."""
    from poisson_break.distribution import distribution_of

    plain = {"lookup_order", "check_policy", distribution_of(run.hunt)["id"]}
    for row in run.rows:
        record = rules.breaks_record(row)
        plain |= {row["config_hash"], run.row_id(row)}
        if record.condition.name:
            plain.add(record.condition.name)
    return plain


def test_hr_16_under_keyed_names_no_tool_hash_or_mix_id_is_there_in_the_clear(journey: Any, keyed: Any) -> None:
    import f23_journey

    for hunt in (f23_journey.HUNT, journey.rate):
        for run in keyed.runs_of(hunt):
            reply = keyed.preview(run.name)
            assert reply.status == 200
            text = reply.raw.decode("utf-8")
            there = sorted(one for one in plain_of(run) if re.search(rf"(?<![0-9a-z_]){re.escape(one)}(?![0-9a-z_])", text))
            assert not there, f"{run.prove_id}: in the clear under keyed names: {there[:5]}"
            said = read(reply.raw)
            assert said["tool_names"] == "keyed"
            assert all(row["condition"]["name"] is None and row["seed"] is None for row in said["runs"][0]["rows"])


def test_hr_16_a_keyed_record_is_the_clear_one_with_each_name_and_digest_keyed(journey: Any, keyed: Any) -> None:
    import f23_journey

    key = desk.NAMES_KEY
    for hunt in (f23_journey.HUNT, journey.rate):
        for run in keyed.runs_of(hunt):
            said = keyed.record(run.name)["runs"][0]
            assert said == rules.expected_run(run, key=key), run.prove_id
            assert said["hunt"]["mix"]["id"] == rules.keyed(rules.expected_mix(run)["id"], key)
            assert [row["row"] for row in said["rows"]] == sorted(row["row"] for row in said["rows"])


def test_hr_16_another_key_gives_other_names(journey: Any, keyed: Any) -> None:
    import f23_journey

    run = keyed.run_of(f23_journey.HUNT, "search")
    first = keyed.record(run.name)["runs"][0]
    keyed.env[desk.NAMES_KEY_ENV] = "another-key"
    keyed.restart()
    try:
        second = keyed.record(run.name)["runs"][0]
    finally:
        keyed.env[desk.NAMES_KEY_ENV] = desk.NAMES_KEY
        keyed.restart()
    assert second == rules.expected_run(run, key="another-key")
    assert second["hunt"]["mix"]["id"] != first["hunt"]["mix"]["id"]
    assert not {row["row"] for row in first["rows"]} & {row["row"] for row in second["rows"]}


# ---- HR.17: what is never in it


#: One plant for each place Break keeps something the record never holds. The hunt's own name is
#: one, and each of its arms is named from it; the mix's name and its file's are the team's own.
NEVER = {
    "calls[].change": "zq-never-call-change",
    "target_outcome": "zq-never-target-outcome",
    "proposals.jsonl": "zq-never-proposal",
    "a proposal's reason, as Break words one": "every tool and every fault once",
    "rate.json": "zq-never-rate-file",
    "the mix's name": "zq-never-mix-name",
    "the mix's file": "zq-never-mix-file",
    "the mix's source": "zq-never-mix-source",
    "the mix's entries": "zq-never-mix-entry",
    "the hunt's name, and its arms'": "zq-never-hunt-name",
    "Break's sentence about a run": "zq-never-sentence",
    "hunt.json's settings": "zq-never-settings",
}
NEVER_HUNT = NEVER["the hunt's name, and its arms'"]
NEVER_MIX = f'''schema = "poisson_break.distribution/1"
name = "{NEVER["the mix's name"]}"

[weights]
"no change" = 9
"input:typos" = 1
'''
#: Break's keys that no part of the record is named by.
NEVER_KEYS = ("change", "real_ran", "target_outcome", "judged_by", "arm", "entries", "sources", "source", "file", "proposals", "settings")


def keys_of(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for inner in value.values() for key in keys_of(inner)}
    if isinstance(value, list):
        return {key for inner in value for key in keys_of(inner)}
    return set()


def plant_what_is_never_in_it(world: Any, hunt: str) -> None:
    """Write a plant in each place a real hunt of the desk leaves none. The files stay ones Break's
    reader and Break's function read."""
    folder = world.hunt_folder(hunt)

    def in_hunt(held: dict[str, Any]) -> None:
        mix = held["distribution"]
        mix["sources"] = [{"kind": NEVER["the mix's source"]}]
        for entry in mix["entries"]:
            entry["source"] = NEVER["the mix's entries"]
        held["settings"]["zq_added"] = NEVER["hunt.json's settings"]

    made.edit_hunt(folder, in_hunt)
    with open(folder / "proposals.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps({"reason": NEVER["proposals.jsonl"], "condition": NEVER["proposals.jsonl"]}) + "\n")
    (folder / "rate.json").write_text(json.dumps({"note": NEVER["rate.json"]}), encoding="utf-8")

    def in_row(index: int, row: dict[str, Any]) -> None:
        held = made.breaks(row)
        held["target_outcome"] = NEVER["target_outcome"]
        for call in held["calls"]:
            call["change"] = NEVER["calls[].change"]
        row["error"] = "ZqError: " + NEVER["Break's sentence about a run"]

    for run in world.runs_of(hunt):
        made.edit_rows(folder / "store" / run.prove_id, in_row)


@pytest.fixture(scope="module")
def never(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A hunt under a mix of the team's own, with a plant in each place of Break's that no record reads."""
    from f23_world import World

    file = NEVER["the mix's file"] + ".toml"
    world = World(tmp_path_factory.mktemp("never"), settings={"rate": {"mix": file}}, files={file: NEVER_MIX})
    try:
        world.hunt(NEVER_HUNT)
        plant_what_is_never_in_it(world, NEVER_HUNT)
        yield world
    finally:
        world.close()


def test_hr_17_each_plant_is_in_breaks_own_files(never: Any) -> None:
    """So that its absence from a record says something."""
    folder = never.hunt_folder(NEVER_HUNT)
    held = "".join(path.read_text(encoding="utf-8") for path in (folder / "hunt.json", folder / "proposals.jsonl", folder / "rate.json"))
    rows = json.dumps([[row["meta"], row["error"], row["run_id"]] for run in never.runs_of(NEVER_HUNT) for row in run.rows])
    assert not [place for place, plant in NEVER.items() if plant not in held + rows]


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_17_a_plant_in_each_place_the_record_never_reads_is_in_no_record(never: Any, form: str) -> None:
    world = never
    world.write_setup(**(KEYED if form == "keyed" else {}))
    for run in world.runs_of(NEVER_HUNT):
        assert all(rules.breaks_record(row) is not None for row in run.rows), "Break's reader was to take the rows as planted"
        reply = world.preview(run.name)
        assert reply.status == 200, reply.raw[:300]
        there = sorted(place for place, plant in NEVER.items() if plant.encode() in reply.raw)
        assert not there, f"in the {form} record of the {run.stage}: {there}"
        said = read(reply.raw)
        assert not keys_of(said["runs"]) & set(NEVER_KEYS)
        assert said["runs"][0] == rules.expected_run(run, key=desk.NAMES_KEY if form == "keyed" else None)
        assert all(set(row) == rules.ROW_KEYS and row["error_type"] is None for row in said["runs"][0]["rows"])


# ---- HR.18: names are cleaned, and a long selector is left out whole


#: Three names no real hunt of the desk has, each with something a name must not carry out: a path of
#: a machine, a control character, and an address with a password.
DIRTY = {
    "a-path": "/Users/zq-someone/work/zq-private-folder/order_tool",
    "a-control-character": "order\x1b[31mzq-red\x07tool",
    "an-address": "https://zq-user:zq-password@tools.example.com/orders?token=zq-token#zq-fragment",
}
#: What of each must not be in a record, and what of it stays.
SECRET = {"a-path": ("zq-someone", "zq-private-folder", "/Users/"), "a-control-character": ("\x1b", "\x07", "\\u001b", "\\u0007"),
          "an-address": ("zq-user", "zq-password", "zq-token", "zq-fragment")}
STAYS = {"a-path": "[path]", "a-control-character": "zq-red", "an-address": "tools.example.com/orders"}


def rename_everywhere(world: Any, hunt: str, tool: str, case: str) -> None:
    """Write the hunt again with one tool and one case renamed, in every file Break reads them from, so
    that Break's reader and Break's function take the rows as they take a real hunt's."""
    folder = world.hunt_folder(hunt)

    def renamed(value: Any) -> Any:
        if isinstance(value, dict):
            return {renamed(key): renamed(inner) for key, inner in value.items()}
        if isinstance(value, list):
            return [renamed(inner) for inner in value]
        if isinstance(value, str):
            return value.replace("lookup_order", tool).replace(desk.STATUS, case)
        return value

    def in_hunt(held: dict[str, Any]) -> None:
        again = renamed(held)
        held.clear()
        held.update(again)

    made.edit_hunt(folder, in_hunt)

    def in_row(index: int, row: dict[str, Any]) -> None:
        row["meta"] = renamed(row["meta"])
        row["config"] = renamed(row["config"])

    for run in world.runs_of(hunt):
        made.edit_rows(folder / "store" / run.prove_id, in_row)


@pytest.mark.parametrize("form", ["clear", "keyed"])
@pytest.mark.parametrize("dirt", list(DIRTY))
def test_hr_18_a_name_is_cleaned_wherever_a_hunts_record_writes_one(small: Any, dirt: str, form: str) -> None:
    """The tool's name is in a change, in a condition's name, in the calls and in the tools called;
    the case's is in the config."""
    
    world = small
    world.write_setup(**(KEYED if form == "keyed" else {}))
    try:
        with made.kept(world.hunt_folder(desk.SMALL), world.aside):
            rename_everywhere(world, desk.SMALL, DIRTY[dirt], DIRTY[dirt] + "-case")
            run = world.run_of(desk.SMALL, "search")
            records = [rules.breaks_record(row) for row in run.rows]
            assert all(record is not None for record in records), "Break's reader was to take the renamed rows"
            assert any(DIRTY[dirt] in (change.tool or "") for record in records for change in record.condition.changes)
            assert any(DIRTY[dirt] in record.condition.name for record in records) and any(record.case.startswith(DIRTY[dirt]) for record in records)
            assert any(call.tool == DIRTY[dirt] for record in records for call in record.calls)
            reply = world.preview(run.name)
            assert reply.status == 200, reply.raw[:300]
            text = reply.raw.decode("utf-8")
            assert not [part for part in SECRET[dirt] if part in text], f"{dirt}, {form}"
            assert DIRTY[dirt] not in rules.texts(read(reply.raw))
            if form == "clear":
                said = read(reply.raw)["runs"][0]["rows"]
                tools = {change["tool"] for row in said for change in row["condition"]["changes"] if change["tool"]} | {
                    tool for row in said for tool in row["tools_called"]} | {call["tool"] for row in said for call in row["calls"]}
                cleaned = [tool for tool in tools if STAYS[dirt] in tool]
                assert cleaned, f"the cleaned name was to be there still: {sorted(tools)}"
                # Each place that held the name holds the cleaned one, row by row.
                stored = {run.row_id(row): rules.breaks_record(row) for row in run.rows}
                assert set(stored) == {row["row"] for row in said}
                for row in said:
                    record = stored[row["row"]]
                    assert [STAYS[dirt] in (change["tool"] or "") for change in row["condition"]["changes"]] == [
                        DIRTY[dirt] in (change.tool or "") for change in record.condition.changes]
                    assert (STAYS[dirt] in (row["condition"]["name"] or "")) == (DIRTY[dirt] in record.condition.name)
                    assert [STAYS[dirt] in call["tool"] for call in row["calls"]] == [call.tool == DIRTY[dirt] for call in record.calls]
                    assert [STAYS[dirt] in tool for tool in row["tools_called"]] == [call.tool == DIRTY[dirt] for call in record.calls]
                    assert (STAYS[dirt] in row["config"]["scenario"]) == record.case.startswith(DIRTY[dirt])
    finally:
        world.write_setup()


def with_a_selector_of(world: Any, hunt: str, length: int) -> tuple[rules.Run, str]:
    """Give one change of the search a position of this many characters: a rate as Break writes one,
    `~0.000…1`. The row that holds it."""
    selector = "~0." + "0" * (length - 4) + "1"
    assert len(selector) == length
    run = world.run_of(hunt, "search")
    target = next(row for row in run.rows if rules.breaks_record(row).condition.changes and rules.breaks_record(row).condition.changes[0].surface == "tool")

    def lengthen(index: int, row: dict[str, Any]) -> None:
        if row["config_hash"] != target["config_hash"]:
            return
        held = made.breaks(row)
        change = held["condition"]["changes"][0]
        held["condition"]["name"] = held["condition"]["name"].replace(change["call"], selector)
        change.update(call=selector, applied=False, applied_call=None)

    made.edit_rows(run.hunt / "store" / run.prove_id, lengthen)
    return world.run_of(hunt, "search"), target["config_hash"]


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_18_a_position_of_128_characters_is_whole_and_one_of_129_is_left_out(small: Any, form: str) -> None:
    
    world = small
    world.write_setup(**(KEYED if form == "keyed" else {}))
    key = desk.NAMES_KEY if form == "keyed" else None
    try:
        for length in (128, 129):
            with made.kept(world.hunt_folder(desk.SMALL), world.aside):
                run, cell = with_a_selector_of(world, desk.SMALL, length)
                stored = next(row for row in run.rows if row["config_hash"] == cell)
                record = rules.breaks_record(stored)
                assert record is not None and len(record.condition.changes[0].call) == length
                reply = world.preview(run.name)
                assert reply.status == 200, reply.raw[:300]
                said = {row["row"]: row for row in read(reply.raw)["runs"][0]["rows"]}
                expected = rules.expected_row(run, stored, key=key)
                row = said[expected["row"]]
                assert row == expected
                change = row["condition"]["changes"][0]
                if length == 128:
                    assert change["call"] == record.condition.changes[0].call and row["mix"] is not None
                    assert row["condition"]["name"] == (None if form == "keyed" else record.condition.name)
                else:
                    assert change["call"] is None and row["condition"]["name"] is None and row["mix"] is None
                    # Left out whole, never cut: no run of its characters is anywhere in the record.
                    assert b"0" * 100 not in reply.raw
                    # The row beside it is whole.
                    assert all(other["mix"] is not None for other in said.values() if other is not row)
    finally:
        world.write_setup()


# ---- HR.34: the team's own words


@pytest.fixture(scope="module")
def own_words(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A hunt with two faults of the team's own on one tool, a strategy of its own and a check of its own."""
    from f23_world import World

    world = World(tmp_path_factory.mktemp("own"), agent=desk.OWN_WORDS + desk.OWN_CHECK,
                  settings={"tools": ["error", "empty", *desk.OWN_FAULTS], "strategy": desk.OWN_STRATEGY, "own_check": "desk_agent:check"})
    try:
        world.hunt("own-words")
        yield world
    finally:
        world.close()


OWN_PLANTS = (*desk.OWN_FAULTS, desk.OWN_STRATEGY, desk.OWN_STRATEGY.partition(":")[2], desk.OWN_VERDICT, "own:")


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_34_none_of_the_teams_own_words_is_in_a_record(own_words: Any, form: str) -> None:
    world = own_words
    world.write_setup(**(KEYED if form == "keyed" else {}))
    key = desk.NAMES_KEY if form == "keyed" else None
    try:
        search = world.run_of("own-words", "search")
        records = [rules.breaks_record(row) for row in search.rows]
        # Break's own files hold each of the words, so their absence below says something.
        assert {change.fault for record in records for change in record.condition.changes} >= set(desk.OWN_FAULTS)
        on: dict[str, set[str]] = {}
        for record in records:
            for change in record.condition.changes:
                if change.fault in desk.OWN_FAULTS:
                    on.setdefault(change.tool, set()).add(change.fault)
        assert len(desk.OWN_FAULTS) == 2 and set(desk.OWN_FAULTS) in on.values(), f"two faults of the team's own were to be on one tool: {on}"
        assert {record.selection.strategy for record in records} == {desk.OWN_STRATEGY}
        assert f"own:{desk.OWN_VERDICT}" in {record.failure.kind for record in records}
        for run in world.runs_of("own-words"):
            reply = world.preview(run.name)
            assert reply.status == 200
            text = reply.raw.decode("utf-8")
            assert not [plant for plant in OWN_PLANTS if plant in text], f"{run.stage}, {form}"
            assert read(reply.raw)["runs"][0] == rules.expected_run(run, key=key)
    finally:
        world.write_setup()


@pytest.mark.parametrize("form", ["clear", "keyed"])
def test_hr_34_own_stands_in_each_place_and_breaks_own_words_stand_beside_it(own_words: Any, form: str) -> None:
    world = own_words
    world.write_setup(**(KEYED if form == "keyed" else {}))
    try:
        search = world.run_of("own-words", "search")
        said = {row["row"]: row for row in world.record(search.name)["runs"][0]["rows"]}
        own_fault = breaks_fault = own_kind = breaks_kind = 0
        for stored in search.rows:
            record = rules.breaks_record(stored)
            row = said[rules.expected_row(search, stored, key=desk.NAMES_KEY if form == "keyed" else None)["row"]]
            assert row["selection"]["strategy"] == "own"
            assert row["failure"]["signals"] == {name: getattr(record.failure.signals, name) for name in rules.SIGNALS}
            faults = [change["fault"] for change in row["condition"]["changes"]]
            if record.condition.changes[0].fault in desk.OWN_FAULTS:
                assert faults == ["own"] and row["condition"]["name"] is None and row["mix"] is None
                # What is left of the change is Break's own to say.
                assert row["condition"]["changes"][0]["surface"] == "tool" and row["condition"]["changes"][0]["call"] == "#1"
                own_fault += 1
            else:
                assert faults == [record.condition.changes[0].fault] and row["mix"] is not None
                assert row["condition"]["name"] == (None if form == "keyed" else record.condition.name)
                breaks_fault += 1
            if (record.failure.kind or "").startswith("own:"):
                assert row["failure"]["kind"] == "own"
                own_kind += 1
            else:
                assert row["failure"]["kind"] == record.failure.kind
                breaks_kind += record.failure.kind is not None
        assert own_fault >= 4 and breaks_fault and own_kind and breaks_kind
    finally:
        world.write_setup()
