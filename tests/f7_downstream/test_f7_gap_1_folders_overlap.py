"""Gap 1: a record DWN1 would refuse as a wrong argument.

Two names for one folder, one name for two folders, or one folder inside another make DWN1
raise `ValueError`, which is none of the errors F7.35 lists. `write_registration` refuses such
a record before it writes anything, with a reason word and one sentence of its own
(`f7_gap_words.py`). A record that comes to hold such folders after it was written is refused
when a question is asked, and nothing is raised.

These tests sit beside the frozen tests. No frozen test is changed.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest

import f7_gap_words as gap
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, World, checkout, lines, wide, wide_world, write

SOLO = (
    '[system]\nname = "helpdesk"\nid = "helpdesk"\n\n[depends.helpdesk]\nkind = "agent"\n'
    'repo = "helpdesk-agent"\nversion_from = "git"\ndeploys = "branch"\ntools = ["faq_lookup"]\n'
    'cited = ["helpdesk-agent:agent/tools.py:1"]\n\n[[scenarios]]\nid = "refund_request"\n'
)


def raw_write(world: World, **given: Any) -> Any:
    fields: dict[str, Any] = {"here": None, "repos": {}, "accept": True, "now": ACCEPTED}
    fields.update(given)
    return s.lab().write_registration(str(world.setup), **fields)


def same(result: Any, expected: tuple[str, str, str, str | None]) -> Any:
    result = s.refused(result)
    assert (result.error, result.reason, result.sentence, result.next) == expected
    return result


def dwn1_refuses(world: World, here: str | None, repos: dict[str, Any]) -> bool:
    """Whether DWN1 itself refuses these folders as a wrong argument, asked by the test."""
    d = s.dwn()
    try:
        s.SPY.real_downstream(
            setup=str(world.setup), map_file=None, ask=d.AskNode(name="billing", change_kind=None),
            environment="local", repos={name: str(folder) for name, folder in repos.items()},
            home=here, layer=None, core_changed_at=None, min_runs=30, as_of=ACCEPTED,
        )  # fmt: skip
    except ValueError as wrong:
        assert not isinstance(wrong, s.dwn().DownstreamError)
        from poisson_graph.map import InvalidMap

        assert not isinstance(wrong, InvalidMap)
        return True
    return False


def overlapping(world: World, others: dict[str, Path]) -> dict[str, tuple[str | None, dict[str, Path]]]:
    """Records DWN1 refuses: `(here, repos)` by what is wrong with them."""
    link = world.machine / "a-link-to-billing"
    if not link.exists():
        link.symlink_to(others["billing-service"], target_is_directory=True)
    inner = others["platform"] / "services" / "ledger"
    return {
        "two names for one folder": ("helpdesk", {"billing-service": others["billing-service"], "orders-service": others["billing-service"]}),
        "two names for one folder, one through a link": ("helpdesk", {"billing-service": others["billing-service"], "orders-service": link}),
        "two names for one folder, with no here": (None, {"billing-service": others["billing-service"], "orders-service": others["billing-service"]}),
        "a folder inside another": ("helpdesk", {"platform": others["platform"], "billing-service": inner}),
        "a folder inside another, the other way about": ("helpdesk", {"billing-service": others["platform"], "platform": inner}),
        "another name for the checkout that has a here": ("helpdesk", {"billing-service": world.home}),
        "the here's own name given another folder": ("helpdesk", {"helpdesk": others["billing-service"]}),
        "a repo's folder inside the checkout that has a here": ("helpdesk", {"billing-service": world.home / "agent"}),
        "the checkout that has a here inside a repo's folder": ("helpdesk", {"platform": world.machine}),
    }


CASES = [
    "two names for one folder",
    "two names for one folder, one through a link",
    "two names for one folder, with no here",
    "a folder inside another",
    "a folder inside another, the other way about",
    "another name for the checkout that has a here",
    "the here's own name given another folder",
    "a repo's folder inside the checkout that has a here",
    "the checkout that has a here inside a repo's folder",
]


@pytest.mark.parametrize("name", CASES)
def test_f7_gap_1_a_record_dwn1_would_refuse_is_refused_before_anything_is_written(name: str, root: Path) -> None:
    world, others = wide_world(root)
    here, repos = overlapping(world, others)[name]
    assert dwn1_refuses(world, here, repos), "the fixture is not a record DWN1 refuses"
    before = s.tree(root)
    with s.watch() as seen:
        result = same(raw_write(world, here=here, repos=repos), gap.OVERLAP_WRITING)
    assert (result.library, result.ran) == (None, None)
    assert seen.changes() == [] and s.tree(root) == before
    assert not world.lab_folder.exists()
    assert s.SPY.calls == [], "the writer asks DWN1 nothing"


def test_f7_gap_1_the_cases_are_all_there(root: Path) -> None:
    world, others = wide_world(root)
    assert sorted(overlapping(world, others)) == sorted(CASES)


def test_f7_gap_1_a_later_write_that_overlaps_what_the_record_holds_is_refused_and_the_record_is_left(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos={"platform": others["platform"]})
    before = s.tree(root)
    for repos in (
        {"billing-service": others["platform"]},
        {"billing-service": others["platform"] / "docs"},
        {"billing-service": world.machine},
    ):
        with s.watch() as seen:
            same(raw_write(world, repos=repos, accept=False, now=NOW), gap.OVERLAP_WRITING)
        assert seen.changes() == [] and s.tree(root) == before
    for here in ("platform", "support-desk"):
        # "platform" is already another folder's name; any other name is a new name for the checkout.
        result = raw_write(world, here=here, accept=False, now=NOW)
        if here == "platform":
            same(result, gap.OVERLAP_WRITING)
            assert s.tree(root) == before
        else:
            assert result.here == "support-desk"


def test_f7_gap_1_a_name_replaced_by_the_same_write_is_judged_by_its_new_folder(root: Path) -> None:
    """`--repo` replaces one entry: the folder it had before is no longer in the record."""
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos={"billing-service": others["platform"]})
    written = raw_write(world, repos={"billing-service": others["billing-service"], "platform": others["platform"]}, accept=False)
    assert isinstance(written, s.lab().Registration)
    assert {name: os.path.realpath(folder) for name, folder in written.repos.items()} == {
        "billing-service": str(others["billing-service"]),
        "platform": str(others["platform"]),
    }


ALLOWED = {
    "the checkout's own name given its own folder": ("helpdesk", lambda world, others: {"helpdesk": world.home, "platform": others["platform"]}),
    "the checkout named only in repos": (None, lambda world, others: {"helpdesk": world.home}),
    "folders side by side": ("helpdesk", lambda world, others: dict(others)),
    "a folder beside another whose name it begins with": ("helpdesk", lambda world, others: {"platform": others["platform"], "billing-service": checkout(world.folder("platform-two"), {"a.py": lines(1)})}),
    "a repo's folder inside a checkout that has no name": (None, lambda world, others: {"billing-service": world.home / "agent"}),
}


@pytest.mark.parametrize("name", sorted(ALLOWED))
def test_f7_gap_1_a_record_dwn1_takes_is_written(name: str, root: Path) -> None:
    world, others = wide_world(root)
    here, make = ALLOWED[name]
    repos = make(world, others)
    assert not dwn1_refuses(world, here, repos), "the fixture is a record DWN1 refuses"
    written = raw_write(world, here=here, repos=repos)
    assert isinstance(written, s.lab().Registration)
    assert sorted(written.repos) == sorted(repos)
    s.SPY.reset()
    result = s.answered(s.ask(world, s.node("billing")))
    assert s.doc_of(result)["counts"]["changed"] == 1


def test_f7_gap_1_the_checkout_named_in_repos_is_named_from_repos(root: Path) -> None:
    world, others = wide_world(root)
    raw_write(world, here="helpdesk", repos={"helpdesk": world.home})
    asked = s.doc_of(s.answered(s.ask(world, s.files("agent/tools.py"))))["asked"]
    assert (asked["home"], asked["home_from"]) == ("helpdesk", "repos")


# --- a record that comes to hold such folders after it was written ----------------------------------


def linked_after(root: Path) -> tuple[World, dict[str, Path]]:
    """A good record, and then one registered folder is replaced by a link to another."""
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos=others)
    shutil.rmtree(others["orders-service"])
    others["orders-service"].symlink_to(others["billing-service"], target_is_directory=True)
    return world, others


def asks() -> dict[str, Any]:
    return {
        "node": s.node("billing"),
        "files": s.files("agent/tools.py"),
        "working_tree": s.working_tree(),
        "pull_request": s.pull_request(repo="billing-service", base="main", head="main"),
    }


@pytest.mark.parametrize("kind", ["node", "files", "working_tree", "pull_request"])
def test_f7_gap_1_a_question_on_such_a_record_is_refused_and_nothing_is_raised(kind: str, root: Path) -> None:
    world, _ = linked_after(root)
    before = s.tree(root)
    with s.watch() as seen:
        result = same(s.ask(world, asks()[kind]), gap.OVERLAP_ANSWERING)
    assert seen.changes() == [] and s.tree(root) == before
    with pytest.raises(ValueError) as raised:
        s.SPY.real_downstream(**s.SPY.calls[-1])
    assert result.library == str(raised.value), "DWN1's own line, only in `library`"
    assert str(raised.value) not in result.sentence
    assert type(s.SPY.calls[-1]["ask"]) is type(s.dwn_ask(asks()[kind], world))
    # It came from DWN1, so it carries the command, which DWN1 refuses as wrong arguments.
    assert isinstance(result.ran, str)
    assert s.run_ran(result.ran, root) == (2, "")


def test_f7_gap_1_with_a_runs_file_such_a_record_is_refused_the_same(root: Path) -> None:
    world, others = wide_world(root)
    s.register(world, here="helpdesk", repos=others)
    s.write_runs(world, s.run_facts("refund_request", 30, ["quote_refund"]))
    shutil.rmtree(others["orders-service"])
    others["orders-service"].symlink_to(others["billing-service"], target_is_directory=True)
    same(s.ask(world, s.node("billing")), gap.OVERLAP_ANSWERING)


def test_f7_gap_1_the_agents_own_repo_given_another_folder_is_refused_when_asked(root: Path) -> None:
    """DWN1's own rule names the checkout from the declaration, which the writer does not read
    for names: the record is written, and the question is refused."""
    world = World(root)
    world.make_home(SOLO)
    elsewhere = checkout(world.folder("elsewhere"), {"a.py": lines(1)})
    written = raw_write(world, repos={"helpdesk-agent": elsewhere})
    assert isinstance(written, s.lab().Registration)
    result = same(s.ask(world, s.node("helpdesk")), gap.OVERLAP_ANSWERING)
    assert result.library is not None and result.ran is not None


def test_f7_gap_1_once_the_folder_is_named_again_the_question_is_answered(root: Path) -> None:
    world, others = linked_after(root)
    same(s.ask(world, s.node("billing")), gap.OVERLAP_ANSWERING)
    fresh = checkout(world.folder("orders-again"), {"app/routes.py": lines(8)})
    written = raw_write(world, repos={"orders-service": fresh}, accept=False, now=NOW)
    assert isinstance(written, s.lab().Registration)
    s.answered(s.ask(world, s.node("billing")))


# --- the word and the sentence ----------------------------------------------------------------------


def test_f7_gap_1_the_sentence_is_one_plain_sentence_and_the_word_is_the_labs_own() -> None:
    lab = s.lab()
    assert gap.OVERLAP_SENTENCE.isascii() and "\n" not in gap.OVERLAP_SENTENCE
    assert gap.OVERLAP_SENTENCE.endswith(".") and gap.OVERLAP_SENTENCE.count(". ") == 0
    assert gap.OVERLAP_SENTENCE == gap.OVERLAP_SENTENCE.strip() and "  " not in gap.OVERLAP_SENTENCE
    assert gap.OVERLAP_REASON not in lab.LAB_REASONS, "the frozen tests hold LAB_REASONS at four words"
    assert tuple(lab.RECORD_REASONS) == gap.RECORD_REASONS
    assert gap.OVERLAP_REASON not in words.BAD_REQUEST
    assert gap.OVERLAP_REASON not in {why for _, why in words.REFUSALS}
    assert not any(pattern.fullmatch(gap.OVERLAP_SENTENCE) for pattern in map(words.pattern, words.every_template().values()))
    for phrase in words.NEVER_NOTHING:
        assert phrase not in gap.OVERLAP_SENTENCE


def test_f7_gap_1_no_name_and_no_folder_is_in_the_sentence(root: Path) -> None:
    marker = s.MARKER
    world = World(root / f"{marker} place")
    world.make_home(wide())
    one = checkout(world.folder(f"{marker}-one"), {"a.py": lines(1)})
    result = s.refused(raw_write(world, here=f"{marker}-desk", repos={f"{marker}-a": one, f"{marker}-b": one}))
    for sentence in s.sentences(result):
        assert not s.marked(sentence)
    assert result.reason == gap.OVERLAP_REASON
    raw_write(world, here=f"{marker}-desk", repos={f"{marker}-a": one})
    record = json.loads(world.record.read_text(encoding="utf-8"))
    record["repos"][f"{marker}-b"] = record["repos"][f"{marker}-a"]
    write(world.record, json.dumps(record, indent=2) + "\n")
    asked = s.refused(s.ask(world, s.node("billing")))
    assert asked.reason == gap.OVERLAP_REASON
    assert s.marked(asked.library or ""), "DWN1's line names the repos, as data"
    for sentence in s.sentences(asked):
        assert not s.marked(sentence)
