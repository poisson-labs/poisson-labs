"""The name and the ids of a hunt's run, where the lab finds a hunt, and what an older Break left out.

A hunt's run is known by what its own files say of it: Prove's id for the run and the time its
manifest was made. Its name and its ids are made from that, so they stay through a hunt opened
again, a folder moved and a folder copied, and two hunts of one name made apart never share them.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
import f23_rules as rules
from f23_world import lay_ordinary_run, read
from local_server import derived_id

KEPT = Path(__file__).resolve().parent / "kept"
BEGUN = "begun-0-3-1"
NAME = re.compile(r"(?P<system>[a-z0-9-]+)-hunt-(?P<own>[0-9a-f]{12})")


def known(world: Any, hunt: str, **how: Any) -> dict[str, dict[str, Any]]:
    """Each run of a hunt as the server answers it, by Prove's id for the run: the name, the id of
    the record, the id of the run, and each row's id by its cell and repeat."""
    out = {}
    for run in world.runs_of(hunt):
        record = world.record(run.name, **how)
        (one,) = record["runs"]
        rows = {row["row"] for row in one["rows"]}
        assert len(rows) == len(run.rows)
        out[run.prove_id] = {"name": record["name"], "record": record["id"], "run": world.api.get(f"/runs/{run.name}").must_be(200).json["id"],
                             "rows": {(row["config_hash"], row["replicate_index"]): row["row"] for row in one["rows"]}, "run_name": one["name"]}
    return out


def own_part(name: str) -> str:
    found = NAME.fullmatch(name)
    assert found is not None, f"{name} is not a hunt's run's name"
    return found.group("own")


# ---- HR.19: each line of the table


def test_hr_19_the_name_and_the_ids_are_made_from_prove_s_id_and_the_manifests_time(small: Any) -> None:
    install = small.install
    for run in small.runs_of(desk.SMALL):
        own = hashlib.sha256(f"{run.prove_id}\n{run.manifest['created_at']}".encode()).hexdigest()
        said = known(small, desk.SMALL)[run.prove_id]
        assert said["name"] == said["run_name"] == f"{desk.SYSTEM}-hunt-{own[:12]}"
        run_id = derived_id(install, "run", own)
        assert said["run"] == run_id and said["record"] == derived_id(install, "res", run_id)
        assert said["rows"] == {(row["config_hash"], row["replicate_index"]): derived_id(install, "row", f"{own}/{row['config_hash']}/{row['replicate_index']}")
                                for row in run.rows}
        # Not from Prove's id alone, as an ordinary run's are.
        assert said["run"] != derived_id(install, "run", run.prove_id)


def test_hr_19_a_hunt_opened_again_keeps_its_names_and_its_ids(worlds: Any) -> None:
    world = worlds(settings={"runs": 150})
    world.hunt("again", stop_at=8)
    before = known(world, "again")
    world.write_settings(runs=150, strategy="random")
    world.go_on("again")
    after = known(world, "again")
    assert set(before) == {"again-control", "again-search"} <= set(after)
    for run, said in before.items():
        assert {key: after[run][key] for key in ("name", "record", "run")} == {key: said[key] for key in ("name", "record", "run")}
        assert said["rows"].items() <= after[run]["rows"].items()
    assert len(after["again-search"]["rows"]) > len(before["again-search"]["rows"])


def test_hr_19_a_renamed_systems_runs_follow_its_name_and_keep_their_ids(worlds: Any) -> None:
    world = worlds()
    world.hunt("renamed")
    before = known(world, "renamed")
    world.rename("desk-under-another-name")
    after = known(world, "renamed")
    for run, said in before.items():
        assert after[run]["name"] == f"desk-under-another-name-hunt-{own_part(said['name'])}" != said["name"]
        assert (after[run]["record"], after[run]["run"], after[run]["rows"]) == (said["record"], said["run"], said["rows"])
        # The old name finds nothing, with the system named or without.
        assert world.preview(said["name"]).status == 404 and world.preview(said["name"], system=None).status == 404
        assert world.api.get(f"/runs/{said['name']}").status == 404


def test_hr_19_a_moved_folders_runs_keep_their_names_and_their_ids(worlds: Any) -> None:
    world = worlds()
    world.hunt("moved")
    before = known(world, "moved")
    world.move(world.person / "another-place" / "the-desk")
    assert known(world, "moved") == before


def test_hr_19_a_copied_hunt_is_the_same_hunt_twice(worlds: Any, tmp_path: Path) -> None:
    """Copied inside Break's output folder under another name, and copied with its whole folder into a
    second system of the same home."""
    world = worlds()
    world.hunt("first")
    before = known(world, "first")
    shutil.copytree(world.hunt_folder("first"), world.hunt_folder("first-copied"))
    assert known(world, "first-copied") == before
    written = []
    for hunt in ("first", "first-copied"):
        done = world.write("--hunt", hunt, "--to", str(tmp_path / hunt))
        assert done.returncode == 0, done.stderr
        written.append({path.name: path.read_bytes() for path in (tmp_path / hunt).iterdir()})
    assert written[0] == written[1] and len(written[0]) == len(before)
    other = world.second("a-copy-of-the-desk", copy_of=world.folder, setup={"name": "desk-copied"})
    copied = known(other, "first")
    for run, said in before.items():
        assert copied[run]["name"] == f"desk-copied-hunt-{own_part(said['name'])}"
        assert (copied[run]["record"], copied[run]["run"], copied[run]["rows"]) == (said["record"], said["run"], said["rows"])
        # Each system answers from its own folder, by the id the two share.
        assert world.record(said["record"])["system"]["slug"] == desk.SYSTEM
        assert other.record(said["record"])["system"]["slug"] == "desk-copied"


def test_hr_19_two_hunts_of_one_name_made_apart_share_no_name_and_no_id(worlds: Any) -> None:
    """Two folders, the same desk, the same settings, the same name for the hunt: Prove's ids for the
    runs are the same, and so is each cell's hash."""
    world = worlds()
    other = world.second("the-desk-again", setup={"name": "desk-again"})
    world.hunt("same")
    other.hunt("same")
    first, second = known(world, "same"), known(other, "same")
    assert set(first) == set(second) == {"same-control", "same-search"}
    for run in first:
        assert set(first[run]["rows"]) == set(second[run]["rows"]), "the two hunts were to have the same cells"
        assert own_part(first[run]["name"]) != own_part(second[run]["name"])
        assert first[run]["run"] != second[run]["run"] and first[run]["record"] != second[run]["record"]
        assert not set(first[run]["rows"].values()) & set(second[run]["rows"].values())


# ---- HR.20: found by name and by id


def test_hr_20_each_run_is_found_by_its_name_and_by_its_ids_and_the_answer_is_its_own(small: Any) -> None:
    assert not (small.folder / "prove-runs").exists() and "POISSON_PROVE_STORE" not in small.env
    seen = set()
    for run in small.runs_of(desk.SMALL):
        by_name = small.preview(run.name)
        assert by_name.status == 200
        for key, system in ((run.name, None), (run.id, True), (run.id, None), (run.record_id, True)):
            assert small.preview(key, system=system).raw == by_name.raw, f"{run.stage} by {key}, system {system}"
        said = read(by_name.raw)
        assert (said["name"], said["id"], said["kind"]) == (run.name, run.record_id, "run")
        assert said["runs"][0]["hunt"]["stage"] == run.stage and len(said["runs"][0]["rows"]) == len(run.rows)
        assert said["runs"][0] == rules.expected_run(run)
        seen.add(run.stage)
        for key in (run.name, run.id):
            answer = small.api.get(f"/runs/{key}").must_be(200).json
            assert (answer["schema"], answer["name"], answer["id"], answer["system"]) == ("poisson.api.run/1", run.name, run.id, desk.SYSTEM)
            assert answer["episodes"] == len(run.rows) and answer["created_at"] == rules.utc_seconds(run.manifest["created_at"])
    assert seen == {"control", "search"}


def test_hr_20_the_preview_command_prints_the_same_record(small: Any) -> None:
    for run in small.runs_of(desk.SMALL):
        done = small.poisson("results", "preview", run.name)
        assert done.returncode == 0, done.stderr
        assert done.stdout.encode("utf-8") == small.preview(run.name).raw + b"\n"


def test_hr_20_a_record_of_another_systems_is_not_given_for_this_one(worlds: Any) -> None:
    """Two systems under one server, a hunt in each: a run is given for its own system and for no other."""
    world = worlds()
    other = world.second("the-desk-again", setup={"name": "desk-again"})
    world.hunt("mine")
    other.hunt("theirs")
    for here, there, hunt in ((world, other, "mine"), (other, world, "theirs")):
        runs = here.runs_of(hunt)
        assert len(runs) == 2
        for run in runs:
            assert here.preview(run.name).status == 200, f"{run.name} was to be found in its own system"
            for key in (run.name, run.id, run.record_id):
                assert here.preview(key, system=there.sys).status == 404, f"{key} was given for {there.sys}"
                assert here.preview(key, system="no-such-system").status == 404


def test_hr_20_with_the_store_pointed_at_a_hunts_its_runs_are_listed_under_the_new_names(worlds: Any) -> None:
    world = worlds()
    world.hunt("pointed")
    runs = world.runs_of("pointed")
    asked = {run.prove_id: world.preview(run.name).raw for run in runs}
    assert world.listed() == []
    world.restart({"POISSON_PROVE_STORE": "break-runs/pointed/store"})
    listed = {one["name"]: one for one in world.listed()}
    assert set(listed) == {run.name for run in runs}
    for run in runs:
        assert listed[run.name]["id"] == run.id
        assert world.preview(run.name).raw == asked[run.prove_id]


# ---- HR.21: a hunt joins no list


#: The answers a dashboard is drawn from, and the lists a hunt's runs could have joined.
LISTS = ("/systems", "/systems/{s}", "/systems/{s}/runs", "/systems/{s}/baseline", "/systems/{s}/comparisons", "/systems/{s}/plans", "/jobs",
         "/systems/{s}/fixes", "/systems/{s}/experiments", "/systems/{s}/pins", "/systems/{s}/agent-versions", "/systems/{s}/tags",
         "/systems/{s}/boards", "/systems/{s}/production")
MUST_BE_AMONG = ("/systems/{s}/runs", "/systems/{s}/baseline", "/systems/{s}/comparisons", "/systems/{s}", "/systems/{s}/agent-versions")


def answers(world: Any) -> dict[str, tuple[int, bytes]]:
    out = {}
    for path in LISTS:
        reply = world.api.get(path.format(s=world.sys))
        out[path] = (reply.status, reply.raw)
    for run in world.listed():
        for path in (f"/runs/{run['name']}", f"/runs/{run['name']}/rows"):
            reply = world.api.get(path)
            out[path] = (reply.status, reply.raw)
    return out


def test_hr_21_after_a_hunt_every_list_is_what_it_was(worlds: Any) -> None:
    world = worlds()
    kept = KEPT / "begun_0_3_1" / BEGUN / "store" / f"{BEGUN}-control"
    lay_ordinary_run(world, kept, "an-ordinary-sweep")
    lay_ordinary_run(world, kept, "a-later-sweep")
    first, again = answers(world), answers(world)
    steady = {path: answer for path, answer in first.items() if again[path] == answer}
    assert not [path for path in MUST_BE_AMONG if path.format(s=world.sys) not in {one.format(s=world.sys) for one in steady}]
    # Every answer asked for is one that stands still between two asks, so each is compared below.
    assert sorted(set(first) - set(steady)) == []
    assert len(world.listed()) == 2
    world.hunt("joins-no-list")
    world.confirm("joins-no-list")
    assert len(world.runs_of("joins-no-list")) > 3
    after = answers(world)
    changed = sorted(path for path, answer in steady.items() if after.get(path) != answer)
    assert not changed, f"changed by a hunt: {changed}"
    assert set(after) == set(first)


# ---- HR.22: Break's output folder


def test_hr_22_hunts_are_found_in_the_folder_break_toml_names(worlds: Any, tmp_path: Path) -> None:
    world = worlds(settings={"output": None})
    assert "[output]" not in (world.folder / "break.toml").read_text(encoding="utf-8")
    world.hunt("in-the-default")
    default = world.runs_of("in-the-default")
    assert world.hunt_folder("in-the-default").parent.name == "break-runs"
    assert [world.preview(run.name).status for run in default] == [200] * len(default), "a hunt in the default folder was to be found"
    world.write_settings(output="hunts-elsewhere")
    world.hunt("in-the-named")
    named = world.runs_of("in-the-named")
    assert world.hunt_folder("in-the-named").parent.name == "hunts-elsewhere" and len(named) == 2
    for run in named:
        assert world.record(run.name)["runs"][0] == rules.expected_run(run)
    # What lies in `break-runs` is no hunt of this system now.
    assert (world.folder / "break-runs" / "in-the-default" / "hunt.json").is_file()
    for run in default:
        assert world.preview(run.name).status == 404 and world.api.get(f"/runs/{run.name}").status == 404
    done = world.write("--hunt", "in-the-default", "--to", str(tmp_path / "none"))
    assert (done.returncode, done.stdout) == (1, "") and not (tmp_path / "none").exists()
    # One line that says there is no such hunt. Which folder it names when `break.toml` names one is not held here.
    assert re.fullmatch(r"poisson results: there is no hunt named in-the-default in [^\n]+\.\n", done.stderr), done.stderr
    done = world.write("--hunt", "in-the-named", "--to", str(tmp_path / "named"))
    assert done.returncode == 0 and sorted(path.name for path in (tmp_path / "named").iterdir()) == sorted(f"{run.name}.json" for run in named)


# ---- HR.23: a hunt begun with an older Break


def test_hr_23_the_kept_hunt_holds_nothing_of_the_machine_that_made_it() -> None:
    import getpass
    import socket

    folder = KEPT / "begun_0_3_1" / BEGUN
    files = [path for path in folder.rglob("*") if path.is_file()]
    assert len(files) > 10
    marks = [b"/Users/", b"/home/", b"/private/", b"/tmp/", b"/var/folders"]
    marks += [word.encode() for word in (getpass.getuser(), socket.gethostname().split(".")[0]) if len(word) > 3]
    for path in files:
        data = path.read_bytes()
        assert not [mark for mark in marks if mark in data], path.name


def test_hr_23_a_hunt_begun_with_break_0_3_1_and_confirmed_now(worlds: Any) -> None:
    """What the older Break did not write is null on the rows it made, and on no other."""
    world = worlds()
    shutil.copytree(KEPT / "begun_0_3_1" / BEGUN, world.hunt_folder(BEGUN))
    here = world.here_now()["digest"]
    assert re.fullmatch(r"[0-9a-f]{64}", here or "")
    world.confirm(BEGUN)
    runs = world.runs_of(BEGUN)
    old = [run for run in runs if run.manifest["environment"]["poisson_break_version"] == "0.3.1"]
    new = [run for run in runs if run not in old]
    assert {run.stage for run in old} == {"control", "search"} and {run.stage for run in new} == {"confirm", "reference"}
    for run in runs:
        said = world.record(run.name)["runs"][0]
        assert said == rules.expected_run(run), run.prove_id
        rows = said["rows"]
        # Filled on every run, whichever Break made it.
        assert said["hunt"]["stage"] == run.stage and said["hunt"]["mix"] is None
        assert all(row["mix"] == {"answer": "no_mix", "weight": None, "total": None} for row in rows)
        assert all(row["condition"] is not None and row["selection"]["strategy"] == "screen" and row["calls"] and row["failure"] is not None for row in rows)
        if run in old:
            assert said["agent_version"] is None and said["hunt"]["target"] is None
            assert {row["selection"]["probability_kind"] for row in rows} == {None}
        else:
            assert said["agent_version"] == here and said["hunt"]["target"] == desk.TARGET
            assert {row["selection"]["probability_kind"] for row in rows} == {"not_drawn"}
