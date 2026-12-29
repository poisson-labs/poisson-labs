"""Whose records `poisson results write --hunt NAME` writes, when a hunt's folder was copied and one of
the two went on. Both hold runs of the same names, so the command says which hunt it means and the
preview call takes that hunt's name. And what the command takes for a value.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

import f23_desk as desk
import f23_made as made
import f23_rules as rules
from f23_world import World, lay_ordinary_run, read

WRONG_LINE = "poisson results: preview NAME, format, or write --hunt NAME --to FOLDER."


def asked(world: World, key: str, **query: str) -> Any:
    return world.api.get(f"/results/{key}/preview", query=query)


def written(folder: Path) -> dict[str, dict[str, Any]]:
    """The one run each written file holds, by the file's name."""
    return {path.name: read(path.read_bytes())["runs"][0] for path in folder.iterdir()}


@pytest.fixture(scope="module")
def copied(tmp_path_factory: pytest.TempPathFactory) -> Any:
    """A hunt cut in its search, its folder copied to a name that sorts before it, and then finished."""
    world = World(tmp_path_factory.mktemp("copied"))
    try:
        world.hunt("first", stop_at=8)
        shutil.copytree(world.hunt_folder("first"), world.hunt_folder("a-backup"))
        world.go_on("first")
        yield world
    finally:
        world.close()


# ---- the copy and the one that went on


@pytest.mark.parametrize("name", ["first", "a-backup"])
def test_the_records_written_are_of_the_hunt_that_was_named(copied: World, tmp_path: Path, name: str) -> None:
    mine, other = (copied.run_of(one, "search") for one in (name, "a-backup" if name == "first" else "first"))
    assert mine.name == other.name and len(mine.rows) != len(other.rows), "the two were to share a name and differ in rows"
    done = copied.write("--hunt", name, "--to", str(tmp_path / "records"))
    assert done.returncode == 0, done.stderr
    held = written(tmp_path / "records")
    assert set(held) == {f"{run.name}.json" for run in copied.runs_of(name)}
    assert len(held[f"{mine.name}.json"]["rows"]) == len(mine.rows)
    assert f"  {mine.name}.json   search, {len(mine.rows)} runs\n" in done.stdout


@pytest.mark.parametrize("store_of", [None, "a-backup"], ids=["no-store-named", "the-copys-store-named"])
def test_the_preview_call_answers_for_the_hunt_it_is_given(copied: World, store_of: str | None) -> None:
    """Also where the server lists the copy's store as the system's own."""
    if store_of is not None:
        copied.restart({"POISSON_PROVE_STORE": str((copied.hunt_folder(store_of) / "store").relative_to(copied.folder))})
    try:
        for name in ("first", "a-backup"):
            run = copied.run_of(name, "search")
            for key in (run.name, run.id, run.record_id):
                reply = asked(copied, key, system=copied.sys, hunt=name)
                assert reply.status == 200, reply.raw
                assert len(read(reply.raw)["runs"][0]["rows"]) == len(run.rows), f"{name} by {key}"
    finally:
        if store_of is not None:
            copied.restart()


def test_a_name_that_is_no_hunt_of_the_system_is_not_found(copied: World) -> None:
    run = copied.run_of("first", "search")
    for name in ("nowhere", "", "FIRST ", "../break-runs/first", "break-runs/first", "first/../first"):
        assert asked(copied, run.name, system=copied.sys, hunt=name).status == 404, name


def test_a_hunt_that_varied_a_setting_is_refused_though_its_copy_did_not(copied: World, tmp_path: Path) -> None:
    with made.kept(copied.hunt_folder("first"), copied.aside) as hunt:
        made.edit_hunt(hunt, lambda held: held["settings"].setdefault("vary", {}).update(env={"DESK_TONE": ["warm", "brisk"]}))
        done = copied.write("--hunt", "first", "--to", str(tmp_path / "records"))
        assert (done.returncode, done.stdout, done.stderr) == (1, "", f"poisson results: first-control: {rules.HUNT_SETTING[1]}\n")
        assert not (tmp_path / "records").exists()


def test_a_hunt_is_written_though_its_copy_is_damaged(copied: World, tmp_path: Path) -> None:
    with made.kept(copied.hunt_folder("a-backup"), copied.aside) as backup:
        (backup / "hunt.json").write_text("{", encoding="utf-8")
        done = copied.write("--hunt", "first", "--to", str(tmp_path / "records"))
        assert done.returncode == 0, done.stderr
        assert len(written(tmp_path / "records")) == len(copied.runs_of("first"))


# ---- what a hunt's name finds, and what it does not


def test_a_hunts_name_finds_that_hunts_runs_and_nothing_else(worlds: Any) -> None:
    world = worlds()
    world.hunt("one")
    world.hunt("two")
    other = world.second("other-desk", setup={"name": "other-desk"})
    other.hunt("theirs")
    one, two, theirs = world.run_of("one", "search"), world.run_of("two", "search"), other.run_of("theirs", "search")
    lay_ordinary_run(world, one.hunt / "store" / one.prove_id)
    (ordinary,) = world.listed()
    assert asked(world, one.name, system=world.sys, hunt="one").status == 200
    # Without the hunt's name each is found as before.
    assert asked(world, ordinary["name"], system=world.sys).status == asked(world, two.name, system=world.sys).status == 200
    for key, name in ((one.name, "two"), (two.id, "one"), (ordinary["name"], "one"), (ordinary["id"], "one"), (one.name, "theirs"), (theirs.name, "theirs")):
        assert asked(world, key, system=world.sys, hunt=name).status == 404, f"{key} of the hunt {name}"
    assert asked(world, theirs.name, system=other.sys, hunt="theirs").status == 200


def test_a_hunts_name_finds_no_comparison_and_no_downstream_answer(labs: Any) -> None:
    lab = labs()
    answer = lab.api.post(f"/systems/{lab.s}/downstream", lab.fx.downstream("node")["request"]).must_be(200).json["id"]
    for key, query in ((lab.swap["name"], {"system": lab.s}), (lab.swap["before"], {"system": lab.s}), (answer, {})):
        assert lab.api.get(f"/results/{key}/preview", query=query).status == 200, key
        assert lab.api.get(f"/results/{key}/preview", query={**query, "hunt": "first"}).status == 404, key


# ---- what the command takes for a value


@pytest.mark.parametrize("words", [
    ["--hunt", desk.SMALL, "--to", "--json"], ["--hunt", desk.SMALL, "--to", "-"], ["--hunt", desk.SMALL, "--to", "-x"],
    ["--to", "records", "--hunt", "--json"], ["--hunt", "--to", "--to", "records"], ["--hunt", "-h1", "--to", "records"],
], ids=" ".join)
def test_a_word_that_begins_with_a_dash_is_no_value(small: Any, words: list[str]) -> None:
    before = sorted(path.name for path in small.folder.iterdir())
    done = small.write(*words)
    assert (done.returncode, done.stdout) == (2, ""), done.stderr
    assert done.stderr.startswith(WRONG_LINE)
    assert sorted(path.name for path in small.folder.iterdir()) == before


def test_a_value_after_an_equals_sign_is_taken_as_written(small: Any) -> None:
    there = small.folder / "-x"
    try:
        done = small.write(f"--hunt={desk.SMALL}", "--to=-x")
        assert done.returncode == 0, done.stderr
        assert done.stdout.startswith("wrote 2 records to -x\n") and len(written(there)) == 2
    finally:
        shutil.rmtree(there, ignore_errors=True)
    done = small.write("--hunt=-h1", "--to=records")
    assert (done.returncode, done.stderr) == (1, "poisson results: there is no hunt named -h1 in break-runs.\n")
    assert json.loads((small.hunt_folder(desk.SMALL) / "hunt.json").read_text(encoding="utf-8")), "the small hunt is as it was"
