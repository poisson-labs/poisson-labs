"""F22.111: every run's record says exactly what code it measured.

Its tree, the digest of the setup file it loaded, its role, the date its conversations ran on,
where the other repositories the system declares stood, and how many repeats of each conversation
finished, counted in every cell. The runs are made by a sweep, a fix check and an experiment; what
a record says is held to what its own conversations wrote down as they ran.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pytest

import f22_repos as repos
from f22_world import BOTH, ONE, said

#: A job with one side on a commit: the role of that side's run, and of the other side's.
ON_A_COMMIT = {"compare": ("arm", None), "fix": ("old", "new"), "experiment a": ("a", "b"), "experiment b": ("b", "a")}
DIGEST = re.compile(r"[0-9a-f]{64}")
SAME_CODE = "The baseline ran this same code: "


def edit_agent(world: Any, line: str = "# a change nobody committed") -> None:
    world.edit(world.path("agent/app.py"), line)


@pytest.mark.parametrize("kind, repeats", [("baseline", {"order-status": 2, "refund-simple": 2}), ("smoke", {"order-status": 1})],
                         ids=["a_full_run", "a_first_conversation"])
def test_f22_111_a_sweeps_run_says_what_it_measured(worlds: Any, kind: str, repeats: dict) -> None:
    world = worlds(conversations=BOTH)
    _, job = world.run(kind=kind)
    assert job["status"] == "done", world.log(job["name"])
    record = world.records(job["name"])[-1]
    tree, setup, date, counts = said(record, "tree", "setup_sha256", "pinned_date", "repeats")
    assert record["role"] == kind and record["commit"]["sha"] == repos.head(world.top)
    assert DIGEST.fullmatch(tree), "the record holds no digest of the tree"
    assert setup == repos.sha256((world.folder / "poisson.toml").read_bytes()) == world.ran_as(record, "setup_sha256")
    assert date == world.today() == world.ran_as(record, "pinned_date")
    assert {name: count for name, count in counts.items() if count} == repeats
    assert not record.get("repos"), "a system that declares no other repository has some on its record"


@pytest.mark.parametrize("kind", ON_A_COMMIT)
def test_f22_111_a_run_of_an_exported_commit_says_the_clean_tree_and_the_commits_own_file(worlds: Any, kind: str) -> None:
    """The folder has moved on: a later commit, and an edit nobody committed. The run of the
    earlier commit says the tree of a commit with nothing beyond it, as a run of the clean folder
    does; the job's other run says the folder's own, which is not that."""
    world = worlds(conversations=BOTH)
    clean = world.full_run()
    old = repos.head(world.top)
    edit_agent(world, "# a later commit")
    repos.commit(world.top, "later")
    edit_agent(world)
    job, side = world.on_commit(kind, old)
    assert job["status"] == "done", world.log(job["name"])
    records = world.records(job["name"])
    role, other_role = ON_A_COMMIT[kind]
    exported = records[side]
    assert exported["role"] == role and exported["commit"]["sha"] == old
    tree, setup, date, counts = said(exported, "tree", "setup_sha256", "pinned_date", "repeats")
    assert tree is not None, "an export's tree is not known"
    assert tree == said(clean, "tree"), "an export of a commit reads as holding something beyond it"
    assert setup == repos.held_at(world.top, old)[world.path("poisson.toml")] == world.ran_as(exported, "setup_sha256")
    assert date == world.today() == world.ran_as(exported, "pinned_date")
    assert counts == ({"refund-simple": 2} if kind == "fix" else {"order-status": 2})
    if other_role is None:
        assert len(records) == 1
        return
    folders = records[1 - side]
    assert len(records) == 2 and folders["role"] == other_role and folders["commit"]["sha"] == repos.head(world.top)
    tree, setup, date, counts = said(folders, "tree", "setup_sha256", "pinned_date", "repeats")
    assert DIGEST.fullmatch(tree) and tree != said(clean, "tree"), "a folder with an edit in it reads as its commit"
    assert setup == world.ran_as(folders, "setup_sha256") and date == world.today()
    assert counts == ({"order-status": 2, "refund-simple": 2} if kind == "fix" else {"order-status": 2})


@pytest.mark.parametrize("kind", ["compare", "experiment a"])
def test_f22_111_the_setup_digest_is_the_file_the_run_loaded(worlds: Any, kind: str) -> None:
    """A comparison or an experiment on a commit runs that commit's code under the person's setup
    file as it stands. When that file holds an edit nobody committed, the record says the digest
    of the file the conversations loaded, and never that of the commit's own, which none of them
    read."""
    world = worlds()
    clean = world.full_run()
    old = repos.head(world.top)
    world.edit(world.path("poisson.toml"), "# a line nobody committed")
    world.accept()
    job, side = world.on_commit(kind, old)
    assert job["status"] == "done", world.log(job["name"])
    record = world.records(job["name"])[side]
    setup, tree = said(record, "setup_sha256", "tree")
    assert setup == world.ran_as(record, "setup_sha256") == repos.sha256((world.folder / "poisson.toml").read_bytes())
    assert setup != repos.held_at(world.top, old)["poisson.toml"]
    assert tree == said(clean, "tree")


def test_f22_111_the_record_is_of_the_code_as_the_run_started(worlds: Any) -> None:
    """The agent, the setup file and the day all change while the conversations are running. The
    record says what the run started on."""
    world = worlds()
    before = world.full_run()
    started = world.today()
    world.hold("order-status", after=1)
    job = world.started(kind="baseline")
    world.until_held()
    edit_agent(world)
    world.edit("poisson.toml", "# changed while it ran")
    world.backend.advance(24 * 3600)
    assert world.today() != started
    world.release()
    assert world.ended(job)["status"] == "done", world.log(job)
    record = world.records(job)[-1]
    tree, setup, date = said(record, "tree", "setup_sha256", "pinned_date")
    assert tree == said(before, "tree"), "the record says the tree as the run ended"
    assert setup == said(before, "setup_sha256") == world.ran_as(record, "setup_sha256"), "the record says the setup file as the run ended"
    assert date == started == world.ran_as(record, "pinned_date"), "the record says the day the run ended"


@pytest.mark.parametrize("kind", ["baseline", "compare", "fix", "experiment a"])
def test_f22_111_a_date_the_setup_file_pins_is_the_runs_date(worlds: Any, kind: str) -> None:
    pinned = "2026-10-01"
    world = worlds(conversations=BOTH, pin={"date": pinned})
    records = [world.full_run()]
    if kind != "baseline":
        old = repos.head(world.top)
        edit_agent(world)
        job, _ = world.on_commit(kind, old)
        assert job["status"] == "done", world.log(job["name"])
        records = world.records(job["name"])
    for record in records:
        assert said(record, "pinned_date") == pinned == world.ran_as(record, "pinned_date"), record["name"]


def test_f22_111_a_replayed_runs_date_is_its_recordings(worlds: Any) -> None:
    """A replay answers from recorded replies, on the day they were recorded."""
    world = worlds()
    _, recorded = world.run(kind="baseline", scenarios=ONE, record=True)
    assert recorded["status"] == "done", world.log(recorded["name"])
    day = world.today()
    world.backend.advance(3 * 24 * 3600)
    _, job = world.run(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=ONE)
    assert job["status"] == "done", world.log(job["name"])
    record = world.records(job["name"])[-1]
    assert said(record, "pinned_date") == day == world.ran_as(record, "pinned_date")
    assert day != world.today()


# ---------------------------------------------------------------- the other repositories

RULES = "policy-service"


@pytest.mark.parametrize("kind", ["baseline", "compare", "fix", "experiment b"])
def test_f22_111_a_record_says_where_each_other_declared_repository_stood(worlds: Any, kind: str) -> None:
    """A system that declares another repository reads it as it stands on this machine, an export
    of a commit among its runs. Every run's record says that repository's commit and tree."""
    world = worlds(conversations=BOTH, others=(RULES,))
    first = world.full_run()
    held = said(first, "repos")
    assert set(held) == {RULES}, "the record names other repositories than those declared beside the system's own"
    assert held[RULES]["commit"]["sha"] == repos.head(world.others[RULES])
    assert DIGEST.fullmatch(held[RULES]["tree"])
    assert held[RULES]["tree"] == said(first, "tree"), "a repository with nothing beyond its commit does not read as its commit"
    repos.add_line(world.others[RULES], "rules.py", "# a later commit")
    later = repos.commit(world.others[RULES], "later")
    repos.add_line(world.others[RULES], "rules.py", "# an edit nobody committed")
    if kind == "baseline":
        records = [world.full_run()]
    else:
        old = repos.head(world.top)
        edit_agent(world)
        job, _ = world.on_commit(kind, old)
        assert job["status"] == "done", world.log(job["name"])
        records = world.records(job["name"])
    trees = set()
    for record in records:
        now = said(record, "repos")
        assert set(now) == {RULES} and now[RULES]["commit"]["sha"] == later, record["name"]
        assert now[RULES]["tree"] != held[RULES]["tree"], "an edit in the other repository is not on the record"
        trees.add(now[RULES]["tree"])
    assert len(trees) == 1, "one job's runs say two trees of a repository nobody changed"


def test_f22_111_a_declared_repository_that_is_not_on_this_machine_is_not_guessed(worlds: Any) -> None:
    """One declared repository is a checkout here; one's folder is gone. The record says the first
    and claims nothing of the second."""
    world = worlds(others=(RULES, "price-service"))
    world.others["price-service"].rename(world.person / "moved-away")
    held = said(world.full_run(), "repos")
    assert held[RULES]["commit"]["sha"] == repos.head(world.others[RULES]) and DIGEST.fullmatch(held[RULES]["tree"])
    gone = held.get("price-service")
    assert gone is None or (gone.get("commit") is None and gone.get("tree") is None), gone


# ---------------------------------------------------------------- finished repeats, in every cell


def test_f22_111_repeats_are_counted_for_each_cell_and_not_for_the_name(worlds: Any) -> None:
    """Two conversations, each at two values of a second axis, two repeats a cell: a conversation
    with four rows has finished two repeats."""
    world = worlds(conversations=BOTH, axes=repos.TONE)
    record = world.full_run()
    assert record["episodes"] == 8
    assert said(record, "repeats") == {"order-status": 2, "refund-simple": 2}


@pytest.mark.parametrize("finished", [0, 1], ids=["second_cell_empty", "second_cell_half_done"])
def test_f22_111_a_stopped_runs_conversation_counts_its_emptiest_cell(worlds: Any, finished: int) -> None:
    """The run is stopped inside the last conversation's second cell. Its first cell holds two
    finished repeats and its second none, or one: that is the conversation's count."""
    world = worlds(conversations=BOTH, axes=repos.TONE)
    calm, angry = repos.TONES
    world.hold("refund-simple", tone=angry, after=finished)
    job = world.started(kind="baseline")
    world.until_held()
    world.stop(job)
    assert world.ended(job)["status"] == "stopped", world.log(job)
    record = world.records(job)[-1]
    cells = [(row["config"]["scenario"], row["config"]["tone"]) for row in world.stored(record["prove"]["run_id"])]
    assert cells.count(("refund-simple", calm)) == 2 and cells.count(("refund-simple", angry)) == finished
    counts = said(record, "repeats")
    assert counts.get("order-status") == 2
    assert counts.get("refund-simple", 0) == finished, "a conversation is counted by its name, or by its fullest cell"


def test_f22_111_a_conversation_the_run_never_reached_has_no_finished_repeat(worlds: Any) -> None:
    world = worlds(conversations=BOTH)
    world.hold("refund-simple")
    job = world.started(kind="baseline")
    world.until_held()
    world.stop(job)
    assert world.ended(job)["status"] == "stopped", world.log(job)
    counts = said(world.records(job)[-1], "repeats")
    assert counts.get("order-status") == 2 and counts.get("refund-simple", 0) == 0


@pytest.mark.parametrize("kind", ["fix", "experiment a"])
def test_f22_111_a_fix_checks_and_an_experiments_sides_count_every_cell(worlds: Any, kind: str) -> None:
    world = worlds(conversations=BOTH, axes=repos.TONE)
    world.full_run()
    old = repos.head(world.top)
    edit_agent(world)
    job, _ = world.on_commit(kind, old)
    records = world.records(job["name"])
    assert len(records) == 2, world.log(job["name"])
    for record in records:
        rows = world.stored(record["prove"]["run_id"])
        ran = {row["config"]["scenario"] for row in rows}
        least = {name: min(sum(1 for row in rows if (row["config"]["scenario"], row["config"]["tone"]) == (name, tone))
                           for tone in repos.TONES) for name in ran}
        assert said(record, "repeats") == least, record["name"]


def test_f22_111_a_repeat_is_finished_when_its_row_is_in_the_store(worlds: Any) -> None:
    """A conversation that ended in the agent's own error left its row, and is a finished
    repeat."""
    world = worlds(conversations=("order-status", "address-change"))
    record = world.full_run()
    rows = world.stored(record["prove"]["run_id"])
    assert sum(1 for row in rows if row["config"]["scenario"] == "address-change") == 2
    assert said(record, "repeats") == {"order-status": 2, "address-change": 2}


# ---------------------------------------------------------------- a record that lacks one of them


def same_code_lines(plan: dict) -> list[str]:
    return [line for line in plan.get("says") or [] if line.startswith(SAME_CODE)]


@pytest.mark.parametrize("key", ["tree", "setup_sha256", "pinned_date", "repos", "repeats"])
def test_f22_111_a_record_without_one_of_them_says_it_is_not_known(worlds: Any, key: str) -> None:
    """The key is taken out of the kept record. The lab says it does not know, though the folder,
    the setup file, the job's date and the store are all there to guess it from; and says the rest
    as before."""
    world = worlds(others=(RULES,))
    before = world.full_run()
    said(before, "tree", "setup_sha256", "pinned_date", "repos", "repeats")
    assert before[key], f"the run's record says nothing under {key} to begin with"
    world.rewrite(before["name"], lambda run: run.pop(key))
    after = world.record(before["name"])
    assert said(after, key) is None, f"{key} is guessed"
    for other in ("role", "commit", "tree", "setup_sha256", "pinned_date", "repos", "repeats"):
        assert other == key or after[other] == before[other], other


@pytest.mark.parametrize("key", ["tree", "setup_sha256", "repeats"])
def test_f22_111_a_record_without_one_of_them_stands_for_nothing(worlds: Any, key: str) -> None:
    """The one place the lab matches a run's record with the folder today: a comparison is told
    that its baseline ran this same code. A record that lacks its tree, its setup file's digest or
    its counts is matched with nothing."""
    world = worlds()
    edit_agent(world)
    before = world.full_run()
    assert len(same_code_lines(world.planned(kind="compare", scenarios=ONE))) == 1
    said(before, key)
    world.rewrite(before["name"], lambda run: run.pop(key))
    assert same_code_lines(world.planned(kind="compare", scenarios=ONE)) == [], f"a record with no {key} is read as a match"


def test_f22_111_a_run_the_lab_did_not_make_says_nothing_of_its_code(worlds: Any) -> None:
    world = worlds()
    mine = world.full_run()
    rows = world.stored(mine["prove"]["run_id"])
    at = dt.datetime.fromisoformat(mine["created_at"]) + dt.timedelta(hours=1)
    world.plant_run("prove-run-by-hand", at.strftime("%Y-%m-%dT%H:%M:%SZ"), [{k: v for k, v in row.items() if k != "run_id"} for row in rows])
    world.how()
    theirs = next(one for one in world.api.items(f"/systems/{world.sys}/runs") if one["prove"]["run_id"] == "prove-run-by-hand")
    assert said(theirs, "tree", "setup_sha256", "pinned_date", "repos", "repeats") == (None,) * 5
    assert theirs["role"] is None and theirs["commit"] is None
