"""F7.10 to F7.14: what the lab keeps about a checkout."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, STAND_IN, World, git, today, today_world, wide, wide_world, write

KEYS = ("schema", "here", "repos", "setup_sha256", "accepted_at", "written_by")
IGNORE = (b"*", b"*\n")


def moment(text: str) -> datetime:
    read = datetime.fromisoformat(text.replace("Z", "+00:00"))
    assert read.utcoffset() == timedelta(0), "the time is not in UTC"
    return read


def record_of(world: World) -> dict[str, Any]:
    return json.loads(world.record.read_text(encoding="utf-8"))


def raw_write(world: World, **given: Any) -> Any:
    fields: dict[str, Any] = {"here": None, "repos": {}, "accept": False, "now": ACCEPTED}
    fields.update(given)
    return s.lab().write_registration(str(world.setup), **fields)


# --- F7.10 ------------------------------------------------------------------------------------------


def test_f7_10_the_ignore_file_is_written_before_the_record_and_the_record_through_one_rename(root: Path) -> None:
    world, others = wide_world(root)
    with s.watch() as seen:
        s.register(world, here="helpdesk", repos=others)
    ignore, record = str(world.lab_folder / ".gitignore"), str(world.record)
    assert ignore in seen.writes
    assert record not in seen.writes, "the record was written in place"
    assert seen.renames and seen.renames[-1][1] == record
    assert [target for _, target in seen.renames].count(record) == 1
    source = seen.renames[-1][0]
    assert os.path.dirname(source) == str(world.lab_folder)
    assert seen.writes.index(ignore) < seen.writes.index(source)
    assert (world.lab_folder / ".gitignore").read_bytes() in IGNORE
    assert sorted(os.listdir(world.lab_folder)) == [".gitignore", "registration.json"]
    assert all(path.startswith(str(world.setup.parent / ".poisson")) for path in seen.writes + seen.made)


def test_f7_10_the_record_holds_the_six_keys_of_section_4(root: Path) -> None:
    import poisson_labs

    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos=others)
    doc = record_of(world)
    assert tuple(doc) == KEYS
    assert doc["schema"] == "poisson.lab.registration/1" == s.lab().REGISTRATION_FORMAT
    assert doc["here"] == "helpdesk"
    assert sorted(doc["repos"]) == sorted(others)
    assert doc["setup_sha256"] == s.sha256(world.setup)
    assert moment(doc["accepted_at"]) == ACCEPTED
    assert doc["written_by"] == f"poisson-labs {poisson_labs.__version__}"


def test_f7_10_a_record_with_nothing_known_holds_nulls(root: Path) -> None:
    world, _ = wide_world(root)
    written = raw_write(world)
    doc = record_of(world)
    assert tuple(doc) == KEYS
    assert (doc["here"], doc["repos"], doc["setup_sha256"], doc["accepted_at"]) == (None, {}, None, None)
    assert (written.here, dict(written.repos), written.setup_sha256, written.accepted_at) == (None, {}, None, None)


def test_f7_10_what_was_written_is_what_is_read_back(root: Path) -> None:
    world, others = wide_world(root)
    lab = s.lab()
    assert lab.read_registration(str(world.setup)) is None
    written = s.register(world, here="helpdesk", repos=others)
    read = lab.read_registration(str(world.setup))
    assert isinstance(read, lab.Registration)
    for one in (written, read):
        assert one.here == "helpdesk"
        assert {name: os.path.realpath(folder) for name, folder in one.repos.items()} == {
            name: str(folder) for name, folder in others.items()
        }
        assert one.setup_sha256 == s.sha256(world.setup)
        assert one.accepted_at == ACCEPTED and one.accepted_at.utcoffset() == timedelta(0)


def test_f7_10_after_it_a_working_tree_question_lists_no_path_under_dot_poisson(root: Path) -> None:
    world, others = cases.registered(root)
    cases.usual_runs(world)
    assert git(world.home, "status", "--porcelain") == ""
    result = s.answered(s.ask(world, s.working_tree()))
    doc = s.doc_of(result)
    assert doc["counts"]["changed"] == 0 and doc["counts"]["unmatched_paths"] == 0
    assert ".poisson" not in json.dumps(doc["walk"])
    assert result.words.headline == words.HEADLINES["H4_working_tree"]
    assert result.words.whole is True


# --- F7.11 ------------------------------------------------------------------------------------------


def test_f7_11_an_empty_folder_is_taken(root: Path) -> None:
    world, _ = wide_world(root)
    world.lab_folder.mkdir(parents=True)
    raw_write(world, here="helpdesk")
    assert record_of(world)["here"] == "helpdesk"
    assert (world.lab_folder / ".gitignore").read_bytes() in IGNORE


@pytest.mark.parametrize("ignore", [b"*", b"*\n"])
def test_f7_11_a_folder_that_holds_the_ignore_file_is_taken(ignore: bytes, root: Path) -> None:
    world, _ = wide_world(root)
    world.lab_folder.mkdir(parents=True)
    (world.lab_folder / ".gitignore").write_bytes(ignore)
    write(world.lab_folder / "kept-out-of-git.txt", "the ignore file hides this too\n")
    raw_write(world, here="helpdesk")
    assert record_of(world)["here"] == "helpdesk"
    assert (world.lab_folder / "kept-out-of-git.txt").is_file()
    raw_write(world, here="helpdesk", accept=True)
    assert record_of(world)["setup_sha256"] == s.sha256(world.setup)


@pytest.mark.parametrize(
    "held",
    [
        {"notes.txt": "someone else's\n"},
        {"registration.json": "{}"},
        {".gitignore": "*.log\n"},
        {".gitignore": "*\n!keep\n", "keep": "x"},
        {"sub/thing.txt": "x"},
    ],
)
def test_f7_11_a_folder_that_holds_anything_else_is_refused_and_left_as_it_was(held: dict[str, str], root: Path) -> None:
    world, others = wide_world(root)
    for name, text in held.items():
        write(world.lab_folder / name, text)
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(raw_write(world, here="helpdesk", repos={k: str(v) for k, v in others.items()}, accept=True))
    assert (result.error, result.reason) == ("refused", "lab_folder_not_own")
    assert (result.sentence, result.next) == words.REFUSALS[("lab", "lab_folder_not_own")]
    assert result.ran is None
    assert seen.changes() == []
    assert s.tree(root) == before


# --- F7.12 ------------------------------------------------------------------------------------------

BAD_NAMES = ["Helpdesk", "help desk", "", "-helpdesk", ".helpdesk", "a" * 65, "help:desk", "help/desk", "helpdésk"]
GOOD_NAMES = ["a", "0", "a" * 64, "0.x_y-z", "helpdesk"]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_f7_12_a_here_that_breaks_the_name_rule_is_refused_before_anything_is_written(name: str, root: Path) -> None:
    world, _ = wide_world(root)
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(raw_write(world, here=name, accept=True))
    assert (result.error, result.reason) == ("bad_request", "bad_value")
    assert result.sentence == words.fill(words.BAD_REQUEST["bad_value"], key="here")
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("name", BAD_NAMES)
def test_f7_12_a_repos_name_that_breaks_the_name_rule_is_refused_before_anything_is_written(name: str, root: Path) -> None:
    world, others = wide_world(root)
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(
            raw_write(world, here="helpdesk", repos={"billing-service": str(others["billing-service"]), name: str(others["platform"])})
        )
    assert (result.error, result.reason) == ("bad_request", "bad_value")
    assert result.sentence == words.fill(words.BAD_REQUEST["bad_value"], key="repos")
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("what", ["missing", "a file"])
def test_f7_12_a_repos_folder_that_does_not_exist_is_refused_before_anything_is_written(what: str, root: Path) -> None:
    world, others = wide_world(root)
    folder = root / "machine" / "not-there" if what == "missing" else others["platform"] / "docs" / "notes.md"
    before = s.tree(root)
    with s.watch() as seen:
        result = s.refused(raw_write(world, here="helpdesk", repos={"billing-service": str(folder)}, accept=True))
    assert (result.error, result.reason) == ("bad_request", "bad_value")
    assert result.sentence == words.fill(words.BAD_REQUEST["bad_value"], key="repos")
    assert seen.changes() == [] and s.tree(root) == before


@pytest.mark.parametrize("name", GOOD_NAMES)
def test_f7_12_a_name_that_meets_the_rule_is_taken(name: str, root: Path) -> None:
    world, others = wide_world(root)
    written = raw_write(world, here=name, repos={name + "x" if len(name) < 64 else "b" * 64: others["platform"]})
    assert written.here == name
    assert record_of(world)["here"] == name


def test_f7_12_folders_are_stored_absolute(root: Path) -> None:
    world, others = wide_world(root)
    link = root / "machine" / "a-link"
    link.symlink_to(others["orders-service"], target_is_directory=True)
    roundabout = others["platform"] / "docs" / ".." / ".." / "billing-service"
    raw_write(world, repos={"billing-service": roundabout, "orders-service": str(link), "platform": others["platform"]})
    held = record_of(world)["repos"]
    assert sorted(held) == ["billing-service", "orders-service", "platform"]
    for name, folder in held.items():
        assert isinstance(folder, str) and os.path.isabs(folder)
        assert os.path.realpath(folder) == str(others[name])
    assert ".." not in held["billing-service"].split(os.sep)


def test_f7_12_a_later_write_adds_or_replaces_one_repo_and_keeps_the_rest(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos={"billing-service": others["billing-service"]})
    raw_write(world, repos={"orders-service": others["orders-service"]})
    doc = record_of(world)
    assert doc["here"] == "helpdesk"
    assert sorted(doc["repos"]) == ["billing-service", "orders-service"]
    raw_write(world, repos={"billing-service": others["platform"]})
    doc = record_of(world)
    assert os.path.realpath(doc["repos"]["billing-service"]) == str(others["platform"])
    assert os.path.realpath(doc["repos"]["orders-service"]) == str(others["orders-service"])
    raw_write(world, here="support-desk")
    assert record_of(world)["here"] == "support-desk"
    assert sorted(record_of(world)["repos"]) == ["billing-service", "orders-service"]


# --- F7.13 ------------------------------------------------------------------------------------------


def named_after_a_declared_repo(root: Path, declaration: str, name: str) -> World:
    """A checkout whose folder and whose remote are both named after a repo the file declares."""
    world = World(root)
    world.home = world.machine / name
    world.make_home(declaration)
    git(world.home, "remote", "add", "origin", f"https://example.invalid/made-up/{name}.git")
    return world


def test_f7_13_a_checkout_named_like_the_one_repo_a_table_names_is_not_taken_to_be_it(root: Path) -> None:
    world = named_after_a_declared_repo(root, today(), "billing-service")
    result = s.answered(s.ask(world, s.files("app/routes.py", "agent/tools.py")))
    (call,) = s.SPY.calls
    assert call["home"] is None and dict(call["repos"]) == {}
    asked = s.doc_of(result)["asked"]
    assert asked["home"] is None and asked["home_from"] is None
    assert s.doc_of(result)["counts"]["changed"] == 0
    assert result.words.headline == words.fill(words.HEADLINES["H1"], one=False)
    assert s.abouts(result)[0] == "unplaced"


def test_f7_13_nor_is_its_working_tree_read_as_that_repos(root: Path) -> None:
    world = named_after_a_declared_repo(root, today(), "billing-service")
    write(world.home / "app" / "routes.py", "edited\n")
    result = s.refused(s.ask(world, s.working_tree()))
    assert (result.error, result.reason) == ("refused", "repo_unknown")
    assert (result.sentence, result.next) == words.REFUSALS[("RepoError", "repo_unknown")]
    assert all(call["home"] is None and dict(call["repos"]) == {} for call in s.SPY.calls)


def test_f7_13_with_several_repos_declared_a_folder_named_after_the_agents_names_nothing(root: Path) -> None:
    world, _ = wide_world(root)
    assert world.home.name == "helpdesk"
    git(world.home, "remote", "add", "origin", "https://example.invalid/made-up/helpdesk.git")
    result = s.answered(s.ask(world, s.files("agent/tools.py")))
    assert s.SPY.calls[0]["home"] is None
    asked = s.doc_of(result)["asked"]
    assert (asked["home"], asked["home_from"]) == (None, None)
    assert s.doc_of(result)["counts"]["files"]["repo_unknown"] == 1


def test_f7_13_dwn1s_own_rule_may_name_it_and_the_lab_supplies_nothing(root: Path) -> None:
    solo = (
        '[system]\nname = "helpdesk"\nid = "helpdesk"\n\n[depends.helpdesk]\nkind = "agent"\n'
        'repo = "helpdesk-agent"\nversion_from = "git"\ndeploys = "branch"\ntools = ["faq_lookup"]\n'
        'cited = ["helpdesk-agent:agent/tools.py:1"]\n\n[[scenarios]]\nid = "refund_request"\n'
    )
    world = named_after_a_declared_repo(root, solo, "some-folder")
    result = s.answered(s.ask(world, s.working_tree()))
    assert all(call["home"] is None for call in s.SPY.calls)
    asked = s.doc_of(result)["asked"]
    assert (asked["home"], asked["home_from"]) == ("helpdesk-agent", "agent_repo")


def test_f7_13_with_a_here_the_name_is_the_records_and_comes_from_home(root: Path) -> None:
    world, others = today_world(root)
    s.register(world, here="helpdesk")
    result = s.answered(s.ask(world, s.files("agent/tools.py")))
    asked = s.doc_of(result)["asked"]
    assert (asked["home"], asked["home_from"]) == ("helpdesk", "home")


# --- F7.14 ------------------------------------------------------------------------------------------


def test_f7_14_the_first_write_with_accept_records_the_digest_and_the_time(root: Path) -> None:
    world, _ = wide_world(root)
    written = raw_write(world, here="helpdesk", accept=True, now=ACCEPTED)
    assert written.setup_sha256 == s.sha256(world.setup)
    assert written.accepted_at == ACCEPTED


def test_f7_14_a_write_without_accept_changes_neither(root: Path) -> None:
    world, others = wide_world(root)
    raw_write(world, here="helpdesk", accept=True, now=ACCEPTED)
    digest = s.sha256(world.setup)
    world.setup.write_text(world.setup.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    written = raw_write(world, repos={"platform": others["platform"]}, accept=False, now=NOW)
    assert (written.setup_sha256, written.accepted_at) == (digest, ACCEPTED)
    doc = record_of(world)
    assert doc["setup_sha256"] == digest and moment(doc["accepted_at"]) == ACCEPTED


def test_f7_14_accept_records_them_again_from_the_file_as_it_stands(root: Path) -> None:
    world, _ = wide_world(root)
    raw_write(world, here="helpdesk", accept=True, now=ACCEPTED)
    world.setup.write_text(world.setup.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    written = raw_write(world, accept=True, now=NOW)
    assert written.setup_sha256 == s.sha256(world.setup)
    assert written.accepted_at == NOW
    assert written.here == "helpdesk"


def questions(world: World) -> list[Any]:
    return [s.node("billing"), s.files("agent/tools.py"), s.working_tree(), s.pull_request(base="main", head="main")]


def test_f7_14_once_the_file_changes_every_answer_says_so_until_an_accept(root: Path) -> None:
    world, others = cases.registered(root)
    for asked in questions(world):
        assert "setup_changed" not in s.abouts(s.answered(s.ask(world, asked)))
    world.setup.write_bytes(world.setup.read_bytes() + b"\n")
    for asked in questions(world):
        result = s.answered(s.ask(world, asked))
        changed = s.line(result, "setup_changed")
        assert (changed.sentence, changed.next) == words.LINES["setup_changed"]
        assert "setup_not_accepted" not in s.abouts(result)
        assert s.SPY.calls[-1]["as_of"] == ACCEPTED
    s.register(world, accept=True, now=NOW)
    for asked in questions(world):
        result = s.answered(s.ask(world, asked))
        assert "setup_changed" not in s.abouts(result)
        assert s.SPY.calls[-1]["as_of"] == NOW


def test_f7_14_with_no_record_every_answer_says_the_file_has_not_been_accepted(root: Path) -> None:
    world, _ = wide_world(root)
    for asked in (s.node("billing"), s.node("billng"), s.files(("billing-service", "app/core.py")), s.files("agent/tools.py")):
        result = s.answered(s.ask(world, asked))
        line = s.line(result, "setup_not_accepted")
        assert (line.sentence, line.next) == words.LINES["setup_not_accepted"]
        assert s.abouts(result)[-1] == "setup_not_accepted"
        assert "setup_changed" not in s.abouts(result)
        assert s.doc_of(result)["asked"]["as_of"] == "1970-01-01T00:00:00Z"
        assert s.SPY.calls[-1]["as_of"] == STAND_IN


def test_f7_14_a_record_never_accepted_reads_the_same_as_none(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos=others, accept=False)
    for asked in questions(world):
        result = s.answered(s.ask(world, asked))
        assert "setup_not_accepted" in s.abouts(result)
        assert "setup_changed" not in s.abouts(result)
        assert s.doc_of(result)["asked"]["as_of"] == "1970-01-01T00:00:00Z"


def test_f7_14_with_no_record_a_part_answers_a_file_is_unplaced_and_the_working_tree_is_refused(root: Path) -> None:
    """A teammate's fresh clone, or a developer who deleted `.poisson/lab/`."""
    import shutil

    world, others = cases.registered(root)
    shutil.rmtree(world.lab_folder)
    assert s.lab().read_registration(str(world.setup)) is None
    part = s.answered(s.ask(world, s.node("billing")))
    assert s.doc_of(part)["counts"]["changed"] == 1
    assert "setup_not_accepted" in s.abouts(part)
    file = s.answered(s.ask(world, s.files("agent/tools.py")))
    assert s.abouts(file)[0] == "unplaced" and file.words.whole is False
    assert s.line(file, "unplaced").next == "poisson mcp install --here NAME"
    assert "setup_not_accepted" in s.abouts(file)
    tree = s.refused(s.ask(world, s.working_tree()))
    assert (tree.reason, tree.next) == ("repo_unknown", "poisson mcp install --here NAME")
