"""What a hunt's record says at the edges: a row Break has no answer for, a tool with no name, the
runs Break throws away, a folder a killed command left. And what a person is told there.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from importlib.metadata import version
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
import f23_made as made
import f23_rules as rules
from f23_world import read

KEYED = {"cloud": {"tool_names": "keyed", "key_env": desk.NAMES_KEY_ENV}}
#: The parts of a row that are filled from Break's record of it.
FROM_BREAK = ("config", "tools_called", "calls", "condition", "failure", "selection", "mix")
NO_VERSION = "This hunt's runs will have no agent version."
#: The first Break that holds a hunt's findings to being fixed.
HAS_FIXED = tuple(int(part) for part in version("poisson-break").split(".")[:3]) >= (0, 3, 11)


@pytest.fixture(params=["clear", "keyed"])
def form(small: Any, request: pytest.FixtureRequest) -> Any:
    """The small hunt, asked for under clear names and under keyed ones: the key, or `None`."""
    small.write_setup(**(KEYED if request.param == "keyed" else {}))
    try:
        yield desk.NAMES_KEY if request.param == "keyed" else None
    finally:
        small.write_setup()


def edited(world: Any, change: Any) -> tuple[rules.Run, dict[str, Any], dict[str, Any]]:
    """The small hunt's search with its first row changed as `change` leaves Break's record of it: the
    run as it was, that row as it was, and the run's part of the record made now."""
    before = world.run_of(desk.SMALL, "search")
    first = before.rows[0]
    at = (first["config_hash"], first["replicate_index"])
    done = []

    def in_row(index: int, row: dict[str, Any]) -> None:
        if (row["config_hash"], row["replicate_index"]) == at:
            change(made.breaks(row))
            done.append(at)

    made.edit_rows(before.hunt / "store" / before.prove_id, in_row)
    assert done == [at]
    assert all(rules.breaks_record(row) is not None for row in world.run_of(desk.SMALL, "search").rows), "Break's reader was to take the row"
    return before, first, world.record(before.name)["runs"][0]


def the_rest_stands(run: rules.Run, first: dict[str, Any], said: dict[str, Any], key: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Every row but the changed one is as it was. The changed one as it was, and as it is."""
    was, now = {row["row"]: row for row in rules.expected_rows(run, key=key)}, {row["row"]: row for row in said["rows"]}
    mine = rules.expected_row(run, first, key=key)["row"]
    assert set(now) == set(was) and len(now) == 16
    assert {row: now[row] for row in now if row != mine} == {row: was[row] for row in was if row != mine}
    assert {name: said[name] for name in ("agent_version", "hunt", "tally")} == {
        name: rules.expected_run(run, key=key)[name] for name in ("agent_version", "hunt", "tally")}
    return was[mine], now[mine]


# ---- a row Break's reader takes and Break's function has no answer for


def test_a_row_break_has_no_answer_for_keeps_all_but_its_share_of_the_mix(small: Any, form: str | None) -> None:
    from poisson_break.distribution import base_probability

    def of_a_case_the_hunt_has_not(held: dict[str, Any]) -> None:
        held["case"] = "a-case-the-hunt-has-not"

    with made.kept(small.hunt_folder(desk.SMALL), small.aside):
        run, first, said = edited(small, of_a_case_the_hunt_has_not)
        with pytest.raises(ValueError):
            base_probability({**first["meta"]["poisson_break"], "case": "a-case-the-hunt-has-not"}, run.hunt)
        was, now = the_rest_stands(run, first, said, form)
    assert was["mix"] is not None and was["selection"]["probability_kind"] == "fixed_order"
    assert now == {**was, "config": {"scenario": "a-case-the-hunt-has-not"}, "mix": None, "selection": {**was["selection"], "probability_kind": None}}


# ---- a tool with no name


def a_call(name: str) -> Any:
    def change(held: dict[str, Any]) -> None:
        held["calls"][-1]["tool"] = name

    return change


def a_change(name: str) -> Any:
    def change(held: dict[str, Any]) -> None:
        (one,) = held["condition"]["changes"]
        one.update(surface="tool", tool=name, fault="error", call="#1")

    return change


@pytest.mark.parametrize("name", ["", " ", "\t\n"], ids=["empty", "a-space", "a-tab-and-a-break"])
@pytest.mark.parametrize("where", [a_call, a_change])
def test_a_row_with_a_nameless_tool_is_read_as_one_break_does_not_take(small: Any, form: str | None, where: Any, name: str) -> None:
    with made.kept(small.hunt_folder(desk.SMALL), small.aside):
        run, first, said = edited(small, where(name))
        was, now = the_rest_stands(run, first, said, form)
    assert all(was[part] is not None for part in FROM_BREAK)
    assert now == {**was, **dict.fromkeys(FROM_BREAK)}
    if form is not None:
        assert rules.keyed(name, form) not in json.dumps(said), "a name of nothing was keyed and written"


# ---- the function Break called, under keyed names


def test_the_function_break_called_is_cleaned_and_never_keyed(small: Any, form: str | None) -> None:
    """Also where a tool has the name of a part of it."""
    with made.kept(small.hunt_folder(desk.SMALL), small.aside):
        run = small.run_of(desk.SMALL, "search")

        def in_row(index: int, row: dict[str, Any]) -> None:
            held = made.breaks(row)
            held["target"] = "lookup_order.agent:check_policy"
            held["calls"][0]["tool"] = "agent"

        made.edit_rows(run.hunt / "store" / run.prove_id, in_row)
        assert small.record(run.name)["runs"][0]["hunt"]["target"] == "lookup_order.agent:check_policy"
        assert small.answer(run.name)["hunt_target"] == "lookup_order.agent:check_policy"


# ---- the runs that hold a hunt's findings to being fixed


def no_record_of_the_fixed(world: Any, name: str, hunt: str, tmp_path: Path) -> None:
    """The runs in `fixed/` are found by no name and no id, and the command writes the hunt's own alone.
    With the store pointed at them they are listed, and still give no record."""
    fixed = world.hunt_folder(hunt) / "fixed"
    runs = rules.runs_of(fixed, world.sys, world.install)
    assert runs and all(run.rows and run.manifest["environment"]["hunt"] == hunt for run in runs)
    mine = world.runs_of(hunt)
    assert not {run.id for run in runs} & {run.id for run in mine}

    def not_there(run: rules.Run) -> None:
        for key, system in ((run.name, True), (run.name, None), (run.id, True), (run.id, None), (run.record_id, True)):
            assert world.preview(key, system=system).status == 404, f"{name}: {run.prove_id} by {key}"

    for run in runs:
        not_there(run)
        assert world.api.get(f"/runs/{run.name}").status == 404
    done = world.write("--hunt", hunt, "--to", str(tmp_path / "records"))
    assert done.returncode == 0, done.stderr
    assert {path.name for path in (tmp_path / "records").iterdir()} == {f"{run.name}.json" for run in mine}
    world.restart({"POISSON_PROVE_STORE": str((fixed / "store").relative_to(world.folder))})
    assert {one["name"] for one in world.listed()} == {run.name for run in runs}
    for run in runs:
        not_there(run)


def test_the_runs_break_throws_away_give_no_record(worlds: Any, tmp_path: Path) -> None:
    """A folder as Break makes it, laid out here, so that the oldest Break the lab takes is held to it too."""
    world = worlds()
    world.hunt("held")
    hunt = world.hunt_folder("held")
    shutil.copytree(hunt / "store", hunt / "fixed" / "store")
    shutil.copy(hunt / "hunt.json", hunt / "fixed" / "hunt.json")
    made.edit_hunt(hunt / "fixed", lambda held: held.update(kind="fixed", distribution=None))
    for run in (hunt / "fixed" / "store").iterdir():
        made.edit_manifest(run, lambda held: held.update(created_at="2026-12-29T01:02:03.000004+00:00"))
    no_record_of_the_fixed(world, "made up", "held", tmp_path)


@pytest.mark.skipif(not HAS_FIXED, reason="this Break has no recheck --fixed")
def test_the_runs_of_a_real_recheck_fixed_give_no_record(worlds: Any, tmp_path: Path) -> None:
    world = worlds(settings={"repeats": 6, "candidates": 1})
    world.hunt("held")
    world.confirm("held")
    done = world.recheck("held", "--fixed", check=False)
    assert done.returncode in (0, 4), f"{done.stdout}\n{done.stderr}"
    assert json.loads((world.hunt_folder("held") / "fixed" / "hunt.json").read_text(encoding="utf-8"))["kind"] == "fixed"
    no_record_of_the_fixed(world, "real", "held", tmp_path)


# ---- the folder a killed command leaves


def test_a_folder_a_kill_left_before_its_run_was_made_is_no_run(small: Any, tmp_path: Path) -> None:
    """Prove makes a run's folder, and in it an empty one, before the manifest. Break clears it away."""
    with made.kept(small.hunt_folder(desk.SMALL), small.aside):
        left = small.hunt_folder(desk.SMALL) / "store" / f"{desk.SMALL}-shrink-1"
        (left / "episodes").mkdir(parents=True)
        done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / "records"))
        assert done.returncode == 0, done.stderr
        assert len(list((tmp_path / "records").iterdir())) == len(small.runs_of(desk.SMALL)) == 2
        # With a row in it, it is a run with no manifest.
        shutil.copy(made.parts(small.hunt_folder(desk.SMALL) / "store" / f"{desk.SMALL}-search")[0], left / "episodes")
        done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / "none"))
        assert (done.returncode, done.stderr) == (1, f"poisson results: {left.name}: {rules.HUNT_DAMAGED[1]}\n") and not (tmp_path / "none").exists()


# ---- a write that fails


def test_a_write_that_fails_part_way_leaves_no_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The second file cannot be moved into place: the first, which was, is taken away again."""
    from poisson_labs import result_cli

    move, moved = os.replace, []

    def once(part: Any, file: Any) -> None:
        if moved:
            raise OSError("no room")
        move(part, file)
        moved.append(file)

    monkeypatch.setattr(result_cli.os, "replace", once)
    with pytest.raises(OSError):
        result_cli._put(tmp_path / "records", {"one.json": b"1", "two.json": b"2"})
    assert moved and list((tmp_path / "records").iterdir()) == []


@pytest.mark.parametrize("to", ["a-file", "a-file/records"])
def test_a_folder_that_cannot_be_written_to_is_said(small: Any, tmp_path: Path, to: str) -> None:
    (tmp_path / "a-file").write_text("held", encoding="utf-8")
    done = small.write("--hunt", desk.SMALL, "--to", str(tmp_path / to))
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr == f"poisson results: {tmp_path / to} is not a folder that can be written to. Nothing was written. Give another folder.\n"
    assert (tmp_path / "a-file").read_text(encoding="utf-8") == "held"


# ---- what a person is told


@pytest.mark.parametrize("absolute", [False, True], ids=["from-the-systems-folder", "whole"])
def test_the_line_for_a_hunt_that_is_not_there_names_the_folder_as_the_settings_write_it(worlds: Any, tmp_path: Path, absolute: bool) -> None:
    named = str(tmp_path / "kept hunts") if absolute else "./hunts/of-the-desk/"
    world = worlds(settings={"output": named}, up=False)
    done = world.write("--hunt", "nowhere", "--to", str(tmp_path / "none"))
    assert (done.returncode, done.stdout, done.stderr) == (1, "", f"poisson results: there is no hunt named nowhere in {named}.\n")


def git_fails(tmp: Path, world: Any) -> dict[str, str]:
    folder = tmp / "a-git-that-fails"
    folder.mkdir()
    (folder / "git").write_text("#!/bin/sh\nexit 128\n", encoding="utf-8")
    (folder / "git").chmod(0o755)
    return {"PATH": f"{folder}:{world.env['PATH']}"}


def the_home_is_a_file(tmp: Path, world: Any) -> dict[str, str]:
    (tmp / "a-file").write_text("held", encoding="utf-8")
    return {"POISSON_LAB_HOME": str(tmp / "a-file")}


@pytest.mark.parametrize("trouble", [git_fails, the_home_is_a_file])
def test_where_the_labs_own_part_fails_one_sentence_stands_alone(worlds: Any, tmp_path: Path, trouble: Any) -> None:
    world = worlds(up=False)
    done = world.hunt("troubled", environ=trouble(tmp_path, world))
    assert [line for line in done.stderr.splitlines() if "agent version" in line] == [NO_VERSION]


@pytest.mark.parametrize("words", [["hunt", "--help"], ["rate", "-h"]], ids=" ".join)
def test_a_commands_help_is_breaks_own(worlds: Any, words: list[str]) -> None:
    """In a folder with no version, where a hunt is told so."""
    world = worlds(up=False)
    shutil.rmtree(world.folder / ".git")
    done, alone = world.poisson("break", *words), world.breaks(*words)
    assert (done.returncode, done.stdout, done.stderr) == (alone.returncode, alone.stdout, alone.stderr) and done.returncode == 0


# ---- the format's own page


ADDED = ("runs[].hunt.mix", "runs[].hunt.target", "runs[].rows[].selection.probability_kind", "runs[].rows[].mix")


def test_the_formats_page_names_the_four_fields_and_whose_they_are(small: Any) -> None:
    page = small.api.get("/results/format").raw.decode("utf-8")
    web = small.api.get("/results/format.html").raw.decode("utf-8")
    for field in ADDED:
        (line,) = [line for line in page.splitlines() if line.startswith(f"| `{field}` |")]
        assert "in a Break hunt's run only" in line, line
        assert re.search(rf"<code>{re.escape(field)}</code></td><td>[^<]*(?:<code>[^<]*</code>[^<]*)*</td><td>in a Break hunt's run only", web), field
    # And a hunt's run has them.
    one = read(small.preview(small.run_of(desk.SMALL, "search").name).raw)["runs"][0]
    assert {"stage", "mix", "target"} == set(one["hunt"])
    assert all("mix" in row and "probability_kind" in row["selection"] for row in one["rows"])
