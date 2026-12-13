"""Gap 2: a damaged `registration.json`, or one of a newer schema.

Neither is ever rewritten unasked. Reading one refuses with one sentence and the next step:
`poisson mcp install --accept` for a damaged file, upgrading poisson-labs for a newer one
(`f7_gap_words.py`). A question asked beside such a record is refused the same way and DWN1 is
not called: a record that cannot be read is never taken to be "no record".

These tests sit beside the frozen tests. No frozen test is changed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_gap_words as gap
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, World, wide_world

F1_RECORD = Path(__file__).resolve().parent.parent / "f1_distribution" / "records" / "0.1.0a1" / "registration.json"


def good(world: World) -> dict[str, Any]:
    return json.loads(world.record.read_text(encoding="utf-8"))


def text(document: Any) -> bytes:
    return (json.dumps(document, indent=2) + "\n").encode("utf-8")


def changed(world: World, **changes: Any) -> bytes:
    return text({**good(world), **changes})


def without(world: World, key: str) -> bytes:
    return text({name: value for name, value in good(world).items() if name != key})


#: What is in the file, by what is wrong with it. Each is built from the good record.
DAMAGED = {
    "cut short": lambda world: world.record.read_bytes()[:-25],
    "empty": lambda world: b"",
    "not JSON": lambda world: b"here = helpdesk\n",
    "not UTF-8": lambda world: b'{"schema": "poisson.lab.registration/1", "here": "\xff\xfe"}',
    "a list": lambda world: text([good(world)]),
    "no schema": lambda world: without(world, "schema"),
    "a schema that is not a text": lambda world: changed(world, schema=1),
    "another document's schema": lambda world: changed(world, schema="poisson.run_layer/1"),
    "a schema with no number": lambda world: changed(world, schema="poisson.lab.registration"),
    "schema 0": lambda world: changed(world, schema="poisson.lab.registration/0"),
    "no here": lambda world: without(world, "here"),
    "no repos": lambda world: without(world, "repos"),
    "no digest": lambda world: without(world, "setup_sha256"),
    "no time": lambda world: without(world, "accepted_at"),
    "a here that is not a text": lambda world: changed(world, here=7),
    "a here that breaks the name rule": lambda world: changed(world, here="Help Desk"),
    "repos that is a list": lambda world: changed(world, repos=["billing-service"]),
    "a repo's name that breaks the name rule": lambda world: changed(world, repos={"Billing": "/srv/billing"}),
    "a repo's folder that is not a text": lambda world: changed(world, repos={"billing-service": None}),
    "a repo's folder that is not absolute": lambda world: changed(world, repos={"billing-service": "../billing-service"}),
    "a digest that is not a digest": lambda world: changed(world, setup_sha256="abc"),
    "a time that is not a time": lambda world: changed(world, accepted_at="yesterday"),
    "a time with no zone": lambda world: changed(world, accepted_at="2026-11-20T09:30:00"),
    "a time that is a number": lambda world: changed(world, accepted_at=1763631000),
}


def damaged_world(root: Path, name: str) -> World:
    world, _ = cases.registered(root)
    world.record.write_bytes(DAMAGED[name](world))
    return world


def same(result: Any, expected: tuple[str, str, str, str | None]) -> Any:
    result = s.refused(result)
    assert (result.error, result.reason, result.sentence, result.next) == expected
    assert (result.library, result.ran) == (None, None)
    return result


def asks() -> list[Any]:
    return [s.node("billing"), s.files("agent/tools.py"), s.working_tree(), s.pull_request(base="main", head="main")]


# --- a damaged record -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_f7_gap_2_reading_a_damaged_record_refuses_and_leaves_it(name: str, root: Path) -> None:
    world = damaged_world(root, name)
    before = s.tree(root)
    with s.watch() as seen:
        same(s.lab().read_registration(str(world.setup)), gap.DAMAGED)
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_f7_gap_2_a_question_beside_a_damaged_record_is_refused_and_dwn1_is_not_called(name: str, root: Path) -> None:
    world = damaged_world(root, name)
    before = s.tree(root)
    with s.watch() as seen:
        for asked in asks():
            same(s.ask(world, asked), gap.DAMAGED)
    assert s.SPY.calls == [], "a record that cannot be read was taken to be no record"
    assert seen.changes() == [] and s.tree(root) == before


def test_f7_gap_2_a_folder_where_the_record_should_be_is_a_damaged_record(root: Path) -> None:
    world, _ = cases.registered(root)
    world.record.unlink()
    world.record.mkdir()
    same(s.lab().read_registration(str(world.setup)), gap.DAMAGED)
    same(s.ask(world, s.node("billing")), gap.DAMAGED)
    assert s.SPY.calls == []


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_f7_gap_2_a_write_without_accept_never_rewrites_a_damaged_record(name: str, root: Path) -> None:
    world = damaged_world(root, name)
    others = {"platform": world.folder("platform")}
    before = s.tree(root)
    with s.watch() as seen:
        same(
            s.lab().write_registration(str(world.setup), here="helpdesk", repos=others, accept=False, now=NOW),
            gap.DAMAGED,
        )
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_f7_gap_2_the_next_step_an_accept_writes_a_fresh_record(name: str, root: Path) -> None:
    """`poisson mcp install --accept` is the next step the refusal gives, so it must end it. The
    fresh record holds what this write was given and nothing read from the damaged file."""
    world = damaged_world(root, name)
    lab = s.lab()
    written = lab.write_registration(
        str(world.setup), here="helpdesk", repos={"platform": world.folder("platform")}, accept=True, now=NOW
    )
    assert isinstance(written, lab.Registration)
    assert written.here == "helpdesk" and sorted(written.repos) == ["platform"]
    assert (written.setup_sha256, written.accepted_at) == (s.sha256(world.setup), NOW)
    read = lab.read_registration(str(world.setup))
    assert isinstance(read, lab.Registration)
    assert (read.here, dict(read.repos), read.setup_sha256, read.accepted_at) == (
        written.here, dict(written.repos), written.setup_sha256, written.accepted_at,
    )  # fmt: skip
    assert tuple(good(world)) == ("schema", "here", "repos", "setup_sha256", "accepted_at", "written_by")
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.SPY.calls[-1]["home"] == "helpdesk" and s.SPY.calls[-1]["as_of"] == NOW
    assert "setup_not_accepted" not in s.abouts(result)


def test_f7_gap_2_an_accept_alone_over_a_damaged_record_keeps_nothing_of_it(root: Path) -> None:
    world = damaged_world(root, "a time that is not a time")
    written = s.lab().write_registration(str(world.setup), here=None, repos={}, accept=True, now=NOW)
    assert (written.here, dict(written.repos)) == (None, {})
    assert good(world)["here"] is None and good(world)["repos"] == {}


# --- a record of a newer schema ---------------------------------------------------------------------

NEWER = ["poisson.lab.registration/2", "poisson.lab.registration/10", "poisson.lab.registration/999999999"]


def newer_world(root: Path, schema: str) -> World:
    world, _ = cases.registered(root)
    document = {**good(world), "schema": schema, "accepted": {"by": "a later version", "at": "2027-01-01T00:00:00Z"}}
    del document["accepted_at"]
    world.record.write_bytes(text(document))
    return world


@pytest.mark.parametrize("schema", NEWER)
def test_f7_gap_2_reading_a_newer_record_refuses_with_the_labs_newer_format(schema: str, root: Path) -> None:
    world = newer_world(root, schema)
    before = s.tree(root)
    with s.watch() as seen:
        result = same(s.lab().read_registration(str(world.setup)), gap.NEWER)
        for asked in asks():
            same(s.ask(world, asked), gap.NEWER)
    assert result.sentence == "A file here was written by a newer version of Poisson. Upgrade poisson-labs."
    assert result.next is None, "no one command upgrades every install: the step is in the sentence"
    assert s.SPY.calls == []
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("accept", [False, True])
def test_f7_gap_2_no_write_ever_rewrites_a_newer_record(accept: bool, root: Path) -> None:
    world = newer_world(root, NEWER[0])
    before = s.tree(root)
    with s.watch() as seen:
        same(
            s.lab().write_registration(
                str(world.setup), here="helpdesk", repos={"platform": world.folder("platform")}, accept=accept, now=NOW
            ),
            gap.NEWER,
        )
    assert seen.changes() == [] and s.tree(root) == before


# --- what is not damage -----------------------------------------------------------------------------


def test_f7_gap_2_a_key_this_version_does_not_know_is_ignored(root: Path) -> None:
    world, others = cases.registered(root)
    world.record.write_bytes(changed(world, skipped=["a later minor version's key"], written_by="another tool 9"))
    lab = s.lab()
    read = lab.read_registration(str(world.setup))
    assert isinstance(read, lab.Registration)
    assert read.here == "helpdesk" and sorted(read.repos) == sorted(others)
    assert read.accepted_at == ACCEPTED
    s.answered(s.ask(world, s.node("billing")))


def test_f7_gap_2_a_folder_that_is_not_on_this_machine_is_not_damage(root: Path) -> None:
    """F1's frozen record names a folder that is on no machine, and is read back on another."""
    world, _ = wide_world(root)
    world.lab_folder.mkdir(parents=True)
    (world.lab_folder / ".gitignore").write_bytes(b"*\n")
    world.record.write_bytes(F1_RECORD.read_bytes())
    lab = s.lab()
    read = lab.read_registration(str(world.setup))
    assert isinstance(read, lab.Registration)
    assert read.here == "helpdesk"
    assert dict(read.repos) == {"helpdesk-tools": "/srv/poisson-f1-fixture/helpdesk-tools"}
    result = s.answered(s.ask(world, s.node("billing")))
    assert "setup_changed" in s.abouts(result), "the frozen record accepted another setup file"


def test_f7_gap_2_a_record_with_nothing_known_is_not_damage(root: Path) -> None:
    world, _ = wide_world(root)
    lab = s.lab()
    lab.write_registration(str(world.setup), here=None, repos={}, accept=False, now=ACCEPTED)
    read = lab.read_registration(str(world.setup))
    assert isinstance(read, lab.Registration)
    assert (read.here, dict(read.repos), read.setup_sha256, read.accepted_at) == (None, {}, None, None)


def test_f7_gap_2_no_record_is_still_none_and_never_a_refusal(root: Path) -> None:
    world, _ = wide_world(root)
    assert s.lab().read_registration(str(world.setup)) is None
    world.lab_folder.mkdir(parents=True)
    assert s.lab().read_registration(str(world.setup)) is None
    s.answered(s.ask(world, s.node("billing")))


# --- the word and the sentence ----------------------------------------------------------------------


def test_f7_gap_2_the_sentence_is_one_plain_sentence_and_the_word_is_the_labs_own() -> None:
    lab = s.lab()
    assert gap.DAMAGED_SENTENCE.isascii() and "\n" not in gap.DAMAGED_SENTENCE
    assert gap.DAMAGED_SENTENCE.endswith(".") and gap.DAMAGED_SENTENCE.count(". ") == 0
    assert gap.DAMAGED_SENTENCE == gap.DAMAGED_SENTENCE.strip() and "  " not in gap.DAMAGED_SENTENCE
    assert gap.DAMAGED_REASON not in lab.LAB_REASONS, "the frozen tests hold LAB_REASONS at four words"
    assert tuple(lab.RECORD_REASONS) == gap.RECORD_REASONS
    assert gap.DAMAGED_REASON not in {why for _, why in words.REFUSALS}, "DWN1's `damaged` is the runs file's"
    assert gap.DAMAGED[3] == "poisson mcp install --accept"
    assert gap.NEWER[1] in lab.LAB_REASONS
    for phrase in words.NEVER_NOTHING:
        assert phrase not in gap.DAMAGED_SENTENCE


def test_f7_gap_2_nothing_read_from_the_damaged_file_is_in_the_sentence(root: Path) -> None:
    world, _ = cases.registered(root)
    world.record.write_bytes(changed(world, here=f"{s.MARKER} Desk", repos={f"{s.MARKER}": f"/{s.MARKER}"}))
    for result in (s.lab().read_registration(str(world.setup)), s.ask(world, s.node("billing"))):
        result = same(result, gap.DAMAGED)
        for sentence in s.sentences(result):
            assert not s.marked(sentence)
