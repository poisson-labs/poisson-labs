"""M.1 to M.16 and M.16a to M.16d: the server's side of the map, O18.

Through the server's loader, on the contract fixture, whose map, `declared` and envelopes are the
change library's own documents (contract tests 1.1.4). A part's files are read from its node in
the map: its `repo`, its `paths` and its `versions[].files`. The fixture repo's git
history is real, and each test that needs another history, or another declaration, makes it by
hand before the lab loads it, in the shape the library prints.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

import f13_support as S
from f13_support import (FACTS, WalkByFiles, add_edge, add_node, baseline_at_head, commit, edit_manifest, edit_map, git,
                         keep_comparisons, mutations, node, set_paths, utc, write)

pytestmark = pytest.mark.server

NOW = utc("2026-11-16T12:00:00Z")          # the fixture's clock
# The fixture's four declared parts, by their node's id in the library's map.
AGENT, ORDERS, POLICY, NOTIFIER = "agent:cs-agents", "service:orders-api", "service:policy-store", "service:notifier"
IN_REPO = (AGENT, ORDERS, POLICY)          # declared in the repo this checkout is, each with one path
TOOLS = ("tool:check_policy", "tool:issue_refund", "tool:lookup_order")
NODES = 15                                 # the agent, three services, three tools, eight scenarios
#: The walk the tests' change library gives for a comparison's file, as node ids. It disagrees
#: with the map's edges on purpose: the map has no edge between the two services, and by its
#: edges a change to orders-api reaches the three tools it serves, which this walk leaves out.
WALK = {"agent/tools.py": [ORDERS, AGENT, NOTIFIER],
        "agent/app.py": [AGENT, POLICY]}
NEWEST = "2026-11-13T09:00:00Z"            # the fixture repo's newest commit


def days_ago(n: float):
    return NOW - timedelta(days=n)


def counts(facts: dict, *ids: str) -> list:
    return [facts[i]["commits"]["count"] for i in ids]


# ---------------------------------------------------------------- M.1, M.2: the document


def test_m_1_holds_ot59(shared):
    shared.holds("OT59")


def test_m_1_the_map_is_the_change_librarys_document_as_printed_with_declared_beside_it(labs):
    lab = labs()
    body = lab.map()
    printed = lab.printed()
    assert json.dumps(body["map"]) == json.dumps(printed), "the map is changed, reordered or added to"
    assert body["declared"] == json.loads((lab.fx.folder / "upstream" / "declared.json").read_text(encoding="utf-8"))
    assert set(body) - {"schema"} == {"map", "declared", "nodes", "checkout", "ran"} and body["schema"] == "poisson.api.map/1"
    assert isinstance(body["ran"], str) and body["ran"].strip() and "\n" not in body["ran"]
    # It is the library's own shape, with the keys a part's files are read from.
    assert body["map"]["schema"] == "poisson.system_map/1" and len(body["map"]["nodes"]) == NODES
    for entry in body["map"]["nodes"]:
        assert {"id", "kind", "name", "names", "repo", "paths", "versions", "origins"} <= set(entry), entry["id"]
    assert node(body["map"], ORDERS)["paths"] == ["agent/tools.py"] and node(body["map"], ORDERS)["repo"] == "cs-agents"
    # `declared` says where each declared part is cited, by its node's id, and holds no file list.
    assert set(body["declared"]) == {AGENT, ORDERS, POLICY, NOTIFIER}
    # The fixture's own setup file cites the part at line 4.
    assert body["declared"][ORDERS] == ["cs-agents:agent/tools.py:4"]


def test_m_1_a_map_with_keys_the_server_does_not_know_is_carried_whole(labs):
    def mutate(folder: Path) -> None:
        def change(doc: dict) -> None:
            doc["nodes"][0]["pct_unknown_key"] = {"kept": [1, 2, 3]}
            doc["edges"][0]["relation"] = "pct_unknown_relation"
            doc["scenarios"][0]["pct_unknown_row_key"] = None
            doc["pct_unknown_top"] = "kept"

        edit_map(folder, change)

    lab = labs(mutate=mutate)
    printed = lab.printed()
    assert printed["pct_unknown_top"] == "kept"
    assert json.dumps(lab.map()["map"]) == json.dumps(printed)


def test_m_2_nodes_has_one_entry_per_node_keyed_by_id_each_with_the_four_keys(labs):
    def mutate(folder: Path) -> None:
        edit_map(folder, lambda doc: add_node(doc, "tool", "seen-in-runs", origin="trace"))

    lab = labs(mutate=mutate)
    body = lab.map()
    ids = [n["id"] for n in body["map"]["nodes"]]
    assert len(ids) == NODES + 1 and sorted(body["nodes"]) == sorted(ids)
    # A tool and a scenario are nodes of the library's map, so each has its entry.
    assert {"tool:lookup_order", "scenario:refund-simple", "tool:seen-in-runs", ORDERS} <= set(body["nodes"])
    for node_id, entry in body["nodes"].items():
        assert set(entry) == FACTS, node_id
        assert isinstance(entry["changes"], list)
    # A node the map found only in recorded runs has no repo: both facts read from git are null.
    seen = body["nodes"]["tool:seen-in-runs"]
    assert seen["commits"] is None and seen["changed_since_baseline"] is None and seen["changes"] == []


# ---------------------------------------------------------------- M.3 to M.8: commits


def test_m_3_holds_ot83(shared):
    shared.holds("OT83")


def test_m_3_commits_equal_the_repos_git_log_over_30_days_and_a_node_of_no_repo_has_null(labs):
    lab = labs()
    facts = lab.facts()
    want = lab.expected_commits(NOW)
    assert len(facts) == NODES
    for node_id in facts:
        assert facts[node_id]["commits"] == want[node_id], node_id
    for name, part in lab.fx.manifest["system"]["parts"].items():
        assert want[part["node"]] == part["commits"], f"the tests' own count of {name} differs from the fixture's"
    # A tool and a scenario have no repo, so no file; `notifier` is declared in the other repo.
    for node_id, entry in facts.items():
        if node_id not in IN_REPO:
            assert entry["commits"] is None, node_id
    assert facts[NOTIFIER]["commits"] is None
    assert facts[AGENT]["commits"] == {"count": 2, "window_days": 30, "last_at": "2026-11-07T09:00:00Z"}
    assert facts[ORDERS]["commits"] == {"count": 3, "window_days": 30, "last_at": NEWEST}
    assert facts[POLICY]["commits"] == {"count": 1, "window_days": 30, "last_at": NEWEST}
    assert list(facts[ORDERS]["commits"]) == ["count", "window_days", "last_at"]


def test_m_4_a_commit_31_days_old_is_not_counted_and_one_29_days_old_is(labs):
    def mutate(folder: Path) -> None:
        repo = folder / "repo"
        commit(repo, {"policies/refunds.md": "thirty-one days old\n"}, days_ago(31))
        commit(repo, {"policies/refunds.md": "twenty-nine days old\n"}, days_ago(29))

    lab = labs(mutate=mutate)
    got = lab.facts()[POLICY]["commits"]
    # The fixture's own commit of 2026-11-13 and the one 29 days old; not the one 31 days old.
    assert got == {"count": 2, "window_days": 30, "last_at": NEWEST}
    assert got == lab.expected_commits(NOW)[POLICY]


def test_m_4_advancing_two_days_drops_the_commit_that_was_29_days_old(labs):
    def mutate(folder: Path) -> None:
        commit(folder / "repo", {"policies/refunds.md": "twenty-nine days old\n"}, days_ago(29))

    lab = labs(mutate=mutate)
    before = lab.facts()
    assert counts(before, AGENT, ORDERS, POLICY) == [2, 3, 2]
    lab.backend.advance(2 * 24 * 3600)
    after = lab.facts()
    assert after[POLICY]["commits"] == {"count": 1, "window_days": 30, "last_at": NEWEST}
    # The fixture's commit of 2026-10-19 09:00 was 28 days and 3 hours old; it is gone too.
    assert counts(after, AGENT, ORDERS) == [1, 2]
    want = lab.expected_commits(NOW + timedelta(days=2))
    for node_id in after:
        assert after[node_id]["commits"] == want[node_id], node_id


@pytest.mark.parametrize("field", ["window_days", "days", "window", "since"])
def test_m_4_no_query_field_changes_the_window(labs, field):
    lab = labs()
    plain = lab.map()
    asked = lab.o18(**{field: "90"})
    asked.must_be_error(400, "unknown_field")
    assert lab.map() == plain
    assert {entry["commits"]["window_days"] for entry in plain["nodes"].values() if entry["commits"]} == {30}


def test_m_5_a_commit_touching_two_files_of_one_part_counts_once(labs):
    def mutate(folder: Path) -> None:
        set_paths(folder, ORDERS, ["agent/tools.py", "agent/orders_extra.py"])
        commit(folder / "repo", {"agent/tools.py": "# both files\n", "agent/orders_extra.py": "# both files\n"}, days_ago(3))

    lab = labs(mutate=mutate)
    got = lab.facts()[ORDERS]["commits"]
    assert got == {"count": 4, "window_days": 30, "last_at": S.stamp_utc(days_ago(3))}
    assert got == lab.expected_commits(NOW)[ORDERS]


def test_m_5_a_commit_touching_two_parts_counts_once_for_each(labs):
    def mutate(folder: Path) -> None:
        commit(folder / "repo", {"agent/app.py": "# two parts\n", "policies/refunds.md": "two parts\n"}, days_ago(2))

    lab = labs(mutate=mutate)
    facts = lab.facts()
    assert facts[AGENT]["commits"] == {"count": 3, "window_days": 30, "last_at": S.stamp_utc(days_ago(2))}
    assert facts[POLICY]["commits"] == {"count": 2, "window_days": 30, "last_at": S.stamp_utc(days_ago(2))}
    assert facts[ORDERS]["commits"]["count"] == 3


def test_m_5_a_commit_to_one_file_that_is_two_parts_counts_once_for_each(labs):
    # A file can be more than one part's. Here `agent/tools.py` is the service's by its
    # path and a prompt's by the file its version is read from.
    def mutate(folder: Path) -> None:
        edit_map(folder, lambda doc: add_node(doc, "prompt", "tool-notes", repo="cs-agents", files=["agent/tools.py"]))
        commit(folder / "repo", {"agent/tools.py": "# one file, two parts\n"}, days_ago(2))

    lab = labs(mutate=mutate)
    facts = lab.facts()
    want = {"count": 4, "window_days": 30, "last_at": S.stamp_utc(days_ago(2))}
    assert facts[ORDERS]["commits"] == want and facts["prompt:tool-notes"]["commits"] == want
    assert counts(facts, AGENT, POLICY) == [2, 1]


def _merge(repo: Path, side_files: dict, main_files: dict, *, own: dict | None = None) -> None:
    """A side branch with one commit, one commit on main, and a merge of the two that is always a
    commit of its own. `own` is what the merge commit itself changes beyond both parents."""
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, side_files, days_ago(6), "on the side branch")
    git(repo, "checkout", "-q", "main")
    commit(repo, main_files, days_ago(5), "on main")
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "side", at=days_ago(4))
    if own:
        write(repo, own)
        git(repo, "add", "--", *own)
    git(repo, "commit", "-q", "-m", "merge side", at=days_ago(4))
    assert len(git(repo, "rev-list", "--parents", "-n", "1", "HEAD").split()) == 3, "the test did not make a merge commit"


def test_m_5_a_merge_commit_that_changes_none_of_the_files_counts_for_none(labs):
    lab = labs(mutate=lambda folder: _merge(folder / "repo", {"notes/side.txt": "side\n"}, {"notes/main.txt": "main\n"}))
    facts = lab.facts()
    assert counts(facts, *IN_REPO) == [2, 3, 1]
    assert facts[ORDERS]["commits"]["last_at"] == NEWEST


def test_m_5_a_clean_merge_counts_the_branchs_commit_and_not_the_merge(labs):
    # A merge counts only when its file differs from every parent's.
    lab = labs(mutate=lambda folder: _merge(folder / "repo", {"agent/app.py": "# changed on the side branch\n"},
                                            {"notes/main.txt": "main\n"}))
    got = lab.facts()[AGENT]["commits"]
    assert got == {"count": 3, "window_days": 30, "last_at": S.stamp_utc(days_ago(6))}
    assert got == lab.expected_commits(NOW)[AGENT]


def test_m_5_a_merge_that_itself_changes_a_file_counts(labs):
    lab = labs(mutate=lambda folder: _merge(folder / "repo", {"notes/side.txt": "side\n"}, {"notes/main.txt": "main\n"},
                                            own={"agent/tools.py": "# changed by the merge itself\n"}))
    facts = lab.facts()
    # The merge is the fourth; the fixture's own commit of 2026-11-13 is still the newest.
    assert facts[ORDERS]["commits"] == {"count": 4, "window_days": 30, "last_at": NEWEST}
    assert facts[ORDERS]["commits"] == lab.expected_commits(NOW)[ORDERS]
    assert facts[AGENT]["commits"]["count"] == 2


def test_m_5_a_clean_merge_is_not_counted_for_a_part_that_is_the_whole_repo(labs):
    # With no path of its own the agent has every file (M.16a). A clean merge still differs from
    # every parent in no file: the two commits it joins count, and it does not.
    def mutate(folder: Path) -> None:
        set_paths(folder, AGENT, [])
        _merge(folder / "repo", {"notes/side.txt": "side\n"}, {"notes/main.txt": "main\n"})

    lab = labs(mutate=mutate)
    got = lab.facts()[AGENT]["commits"]
    # The fixture's four commits of the window and the two the merge joins; the merge would be a seventh.
    assert got == {"count": 6, "window_days": 30, "last_at": NEWEST}
    assert got == lab.expected_commits(NOW)[AGENT]


def test_m_6_a_part_with_files_and_no_commit_in_the_window_has_a_count_of_zero_not_null(labs):
    def mutate(folder: Path) -> None:
        edit_map(folder, lambda doc: add_node(doc, "service", "archive", repo="cs-agents", paths=["archive/old.md"]))
        commit(folder / "repo", {"archive/old.md": "sixty days old\n"}, days_ago(60))

    lab = labs(mutate=mutate)
    facts = lab.facts()
    assert facts["service:archive"]["commits"] == {"count": 0, "window_days": 30, "last_at": None}
    assert facts[NOTIFIER]["commits"] is None
    # And every part of the repo, once its last commit is older than 30 days.
    lab.backend.advance(40 * 24 * 3600)
    later = lab.facts()
    for node_id in IN_REPO + ("service:archive",):
        assert later[node_id]["commits"] == {"count": 0, "window_days": 30, "last_at": None}, node_id
    assert later[NOTIFIER]["commits"] is None and later["tool:lookup_order"]["commits"] is None


def test_m_6_a_declared_path_that_was_never_committed_has_a_count_of_zero(labs):
    lab = labs(mutate=lambda folder: set_paths(folder, POLICY, ["policies/not_written_yet.md"]))
    assert lab.facts()[POLICY]["commits"] == {"count": 0, "window_days": 30, "last_at": None}


def test_m_7_not_a_git_checkout_every_commits_and_changed_is_null_and_the_map_is_still_served(labs):
    lab = labs("not_git")
    reply = lab.o18().must_be(200)
    body = json.loads(reply.raw)
    assert json.dumps(body["map"]) == json.dumps(lab.printed())
    assert len(body["nodes"]) == NODES
    for node_id, entry in body["nodes"].items():
        assert entry["commits"] is None and entry["changed_since_baseline"] is None, node_id


def test_m_7_git_not_found_is_the_same(labs, monkeypatch, tmp_path):
    lab = labs()
    empty = tmp_path / "no-git-here"
    empty.mkdir()
    import os

    kept = [p for p in os.environ["PATH"].split(os.pathsep) if not (Path(p) / "git").exists()]
    monkeypatch.setenv("PATH", os.pathsep.join([str(lab.tools.bin), str(empty)] + kept))
    body = json.loads(lab.o18().must_be(200).raw)
    assert len(body["nodes"]) == NODES
    for node_id, entry in body["nodes"].items():
        assert entry["commits"] is None and entry["changed_since_baseline"] is None, node_id


def test_m_8_a_part_in_another_repo_has_null_commits_though_that_repos_folder_is_known(labs):
    # The fixture's `notifier` is declared in `cs-policies` with no path of its own: the whole of
    # that repo is its code, and none of this one.
    def mutate(folder: Path) -> None:
        other = folder / "repos" / "cs-policies"
        S.new_repo(other, {"notify/send.py": "# the other repo\n"}, days_ago(9))
        commit(other, {"notify/send.py": "# changed in the other repo\n"}, days_ago(2))
        # The same path in this checkout, with a commit of its own: it is not the part's file.
        commit(folder / "repo", {"notify/send.py": "# not the part's\n"}, days_ago(1))

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    assert node(lab.printed(), NOTIFIER)["repo"] == "cs-policies" and node(lab.printed(), NOTIFIER)["paths"] == []
    known = lab.fx.registration["repos"]["cs-policies"]
    assert Path(known).is_dir() and (Path(known) / ".git").exists(), "the registration does not know the other repo's folder"
    write(lab.folder, {"notify/send.py": "# edited here, not committed\n"})
    entry = lab.facts()[NOTIFIER]
    assert entry["commits"] is None and entry["changed_since_baseline"] is None


def test_m_8_a_part_given_a_path_in_another_repo_is_null_too(labs):
    def mutate(folder: Path) -> None:
        set_paths(folder, NOTIFIER, ["agent/tools.py"])          # a path this checkout holds, in the other repo

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    write(lab.folder, {"agent/tools.py": "# edited, not committed\n"})
    facts = lab.facts()
    assert facts[NOTIFIER]["commits"] is None and facts[NOTIFIER]["changed_since_baseline"] is None
    assert facts[ORDERS]["changed_since_baseline"] is True and facts[ORDERS]["commits"]["count"] == 3


# ---------------------------------------------------------------- M.9, M.10: changed since the baseline


def test_m_9_with_nothing_changed_since_the_baseline_every_part_of_the_repo_reads_false(labs):
    lab = labs(mutate=baseline_at_head)
    facts = lab.facts()
    assert [facts[n]["changed_since_baseline"] for n in IN_REPO] == [False, False, False]
    # A node with no file of this checkout is not `false`: nothing was looked at.
    for node_id, entry in facts.items():
        if node_id not in IN_REPO:
            assert entry["changed_since_baseline"] is None, node_id


@pytest.mark.parametrize("staged", [False, True])
def test_m_9_an_uncommitted_edit_leaves_commits_as_it_was_and_makes_changed_true(labs, staged):
    lab = labs(mutate=baseline_at_head)
    before = lab.facts()
    write(lab.folder, {"agent/tools.py": (lab.folder / "agent" / "tools.py").read_text(encoding="utf-8") + "\n# edited, not committed\n"})
    if staged:
        git(lab.folder, "add", "--", "agent/tools.py")
    after = lab.facts()
    assert after[ORDERS]["changed_since_baseline"] is True
    assert after[ORDERS]["commits"] == before[ORDERS]["commits"]
    assert after[AGENT]["changed_since_baseline"] is False and after[POLICY]["changed_since_baseline"] is False
    assert {n: after[n]["commits"] for n in after} == {n: before[n]["commits"] for n in before}


def test_m_9_an_untracked_new_file_under_one_of_its_paths_does_the_same(labs):
    lab = labs(mutate=mutations(lambda folder: set_paths(folder, POLICY, ["policies"]), baseline_at_head))
    before = lab.facts()
    assert before[POLICY]["changed_since_baseline"] is False
    # A folder takes every commit under it: the same one as the file's.
    assert before[POLICY]["commits"] == {"count": 1, "window_days": 30, "last_at": NEWEST}
    write(lab.folder, {"policies/new_policy.md": "untracked\n"})
    after = lab.facts()
    assert after[POLICY]["changed_since_baseline"] is True
    assert after[POLICY]["commits"] == before[POLICY]["commits"]
    assert after[ORDERS]["changed_since_baseline"] is False


def test_m_9_an_untracked_file_git_ignores_is_not_a_change(labs):
    def mutate(folder: Path) -> None:
        set_paths(folder, POLICY, ["policies"])
        commit(folder / "repo", {".gitignore": "*.tmp\n"}, days_ago(1))

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    write(lab.folder, {"policies/scratch.tmp": "ignored\n"})
    assert lab.facts()[POLICY]["changed_since_baseline"] is False
    write(lab.folder, {"policies/scratch.md": "not ignored\n"})
    assert lab.facts()[POLICY]["changed_since_baseline"] is True


def test_m_9_a_change_committed_after_the_baseline_makes_changed_true_and_is_counted(labs):
    lab = labs(mutate=baseline_at_head)
    commit(lab.folder, {"agent/app.py": "# committed after the baseline\n"}, NOW - timedelta(hours=1))
    facts = lab.facts()
    assert facts[AGENT]["changed_since_baseline"] is True
    assert facts[AGENT]["commits"] == {"count": 3, "window_days": 30, "last_at": S.stamp_utc(NOW - timedelta(hours=1))}
    assert facts[ORDERS]["changed_since_baseline"] is False


def test_m_9_a_file_removed_since_the_baseline_makes_changed_true(labs):
    lab = labs(mutate=baseline_at_head)
    (lab.folder / "policies" / "refunds.md").unlink()
    facts = lab.facts()
    assert facts[POLICY]["changed_since_baseline"] is True
    assert facts[AGENT]["changed_since_baseline"] is False and facts[ORDERS]["changed_since_baseline"] is False


def test_m_10_with_no_baseline_every_changed_since_baseline_is_null(labs):
    lab = labs(file_records=False)
    lab.api.get(f"/systems/{lab.s}/baseline").must_be(404)
    body = lab.map()
    assert len(body["nodes"]) == NODES
    assert {entry["changed_since_baseline"] for entry in body["nodes"].values()} == {None}
    # Commits are read from git all the same.
    assert lab.facts(body)[ORDERS]["commits"]["count"] == 3


def test_m_10_a_baseline_with_no_commit_gives_null_too(labs):
    def mutate(folder: Path) -> None:
        def change(m: dict) -> None:
            for run in m["prove"]["runs"]:
                run["commit"] = None
            m["prove"]["baseline"]["commit"] = None

        edit_manifest(folder, change)

    lab = labs(mutate=mutate)
    write(lab.folder, {"agent/tools.py": "# edited\n"})
    assert {entry["changed_since_baseline"] for entry in lab.map()["nodes"].values()} == {None}


# ---------------------------------------------------------------- M.11: ended here


def test_m_11_ended_here_is_zero_when_steps_were_captured_and_none_ended_at_a_node(labs):
    lab = labs()
    assert lab.listed()[0]["name"] == "cs-agents-compare-12"
    # No step of the fixture is named as a node of the map is, and the changed run captured steps.
    facts = lab.facts()
    assert len(facts) == NODES and {entry["ended_here"] for entry in facts.values()} == {0}


def test_m_11_ended_here_counts_the_unresolved_rows_that_ended_at_the_nodes_name_one_of_its_names_or_a_tool_it_serves(labs):
    def mutate(folder: Path) -> None:
        def change(doc: dict) -> None:
            add_node(doc, "tool", "refund")                           # 3 rows ended at `refund`, none resolved
            add_edge(doc, "tool:refund", ORDERS)                      # ... a tool orders-api serves
            add_node(doc, "tool", "confirm")                          # 3 rows ended at `confirm`, all resolved
            add_edge(doc, "tool:confirm", POLICY)
            node(doc, AGENT)["names"] = ["greet"]                     # another name it goes by: 2 rows ended at `greet`
            add_node(doc, "tool", "find_order", origin="trace")       # a tool no part serves: 2 rows
            add_node(doc, "tool", "policy_check")                     # 2 rows; the agent calls it, and does not serve it
            add_edge(doc, AGENT, "tool:policy_check", relation="calls")
            # An edge from the tool that is not `served_by` carries no count either. (The library
            # prints no such edge; it is here so that a server reading every edge of a tool is seen.)
            add_edge(doc, "tool:policy_check", POLICY, relation="uses")

        edit_map(folder, change)

    lab = labs(mutate=mutate)
    rows = lab.rows("cs-agents-arm-12")
    unresolved = [r for r in rows if r["outcome"] != "resolved"]
    ended = lambda *steps: sum(1 for r in unresolved if r["ended_at"] in steps)  # noqa: E731
    assert (ended("refund"), ended("greet"), ended("find_order"), ended("policy_check"), ended("confirm")) == (3, 2, 2, 2, 0)
    assert sum(1 for r in rows if r["ended_at"] == "confirm") == 3
    got = {node_id: entry["ended_here"] for node_id, entry in lab.facts().items() if entry["ended_here"]}
    assert got == {AGENT: 2,                              # by one of its `names`; a `calls` edge to a tool carries no count
                   ORDERS: 3, "tool:refund": 3,           # at the tool's own node, and at the node that serves it
                   "tool:find_order": 2,                  # a tool no node serves: at its own node alone
                   "tool:policy_check": 2}                # called by the agent, served by none: at its own node alone
    assert lab.facts()[POLICY]["ended_here"] == 0 and lab.facts()["tool:confirm"]["ended_here"] == 0


def test_m_11_ended_here_is_null_when_the_latest_changed_run_captured_no_steps(labs):
    lab = labs(mutate=lambda folder: keep_comparisons(folder, 9))
    latest = lab.listed()[0]
    assert latest["name"] == "cs-agents-compare-9" and latest["verdict"] == "worse"
    assert {entry["ended_here"] for entry in lab.map()["nodes"].values()} == {None}


def test_m_11_ended_here_is_null_for_every_node_when_the_latest_comparison_is_not_read(labs):
    def mutate(folder: Path) -> None:
        keep_comparisons(folder, 11)

        def change(doc: dict) -> None:
            add_node(doc, "tool", "refund")
            add_edge(doc, "tool:refund", ORDERS)

        edit_map(folder, change)

    lab = labs(mutate=mutate)
    latest = lab.listed()[0]
    assert latest["name"] == "cs-agents-compare-11" and latest["verdict"] is None
    assert {entry["ended_here"] for entry in lab.map()["nodes"].values()} == {None}


def test_m_11_ended_here_is_null_with_no_listed_comparison(labs):
    lab = labs(file_records=False)       # the fixture's runs are in Prove's store, and no job of the lab's made a comparison
    assert lab.listed() == []
    assert {entry["ended_here"] for entry in lab.map()["nodes"].values()} == {None}


# ---------------------------------------------------------------- M.12 to M.14: changes


def test_m_12_holds_ot84_and_lt13(shared):
    shared.holds("OT84", "LT13")


def test_m_12_every_name_in_changes_is_one_of_the_ten_o32_lists_with_its_verdict(labs):
    lab = labs()
    listed = {c["name"]: c["verdict"] for c in lab.listed()}
    assert len(listed) == 10 and "cs-agents-compare-1" not in listed and "cs-agents-compare-2" not in listed
    named = []
    for node_id, entry in lab.facts().items():
        for change in entry["changes"]:
            assert set(change) == {"name", "verdict", "how"} and change["how"] in ("touched", "reached"), node_id
            assert change["name"] in listed and change["verdict"] == listed[change["name"]], (node_id, change)
            named.append(change["name"])
    assert set(named) == set(listed), "every listed comparison of the fixture touches a part"
    # The two that are not read carry `null`, never the word in Prove's document.
    by_name = {c["name"]: c["verdict"] for e in lab.facts().values() for c in e["changes"]}
    assert by_name["cs-agents-compare-10"] is None and by_name["cs-agents-compare-11"] is None


BY_TOOLS = {"3", "5", "7", "9", "11"}     # the listed comparisons whose file is agent/tools.py
BY_APP = {"4", "6", "8", "10", "12"}      # and agent/app.py


def _how(lab) -> dict[str, dict[str, str]]:
    return {node_id: {c["name"].rsplit("-", 1)[1]: c["how"] for c in entry["changes"]} for node_id, entry in lab.facts().items()}


def test_m_13_touched_reached_and_neither(labs):
    lab = labs()
    walk = WalkByFiles(lab, WALK)
    how = _how(lab)
    assert how[ORDERS] == {n: "touched" for n in BY_TOOLS}
    assert how[AGENT] == {**{n: "touched" for n in BY_APP}, **{n: "reached" for n in BY_TOOLS}}
    assert how[NOTIFIER] == {n: "reached" for n in BY_TOOLS}
    assert how[POLICY] == {n: "reached" for n in BY_APP}
    # The walk is the library's, not the map's edges: by the edges a change to orders-api would
    # reach the three tools it serves, and the library's answer here names none of them.
    for node_id in how:
        if node_id not in (AGENT, ORDERS, POLICY, NOTIFIER):
            assert how[node_id] == {}, node_id
    # It is asked with the comparison's own files, and only for listed ones.
    # (The server may also ask the library for the map itself; that ask is not a comparison's.)
    for_comparisons = [paths for paths in walk.asked if paths in (["agent/tools.py"], ["agent/app.py"])]
    assert ["agent/tools.py"] in for_comparisons and ["agent/app.py"] in for_comparisons
    assert len(for_comparisons) <= 10, "the walk was asked for more than the 10 listed comparisons"


def test_m_13_touched_is_read_by_the_nodes_paths_and_its_versions_files(labs):
    # `touched` uses the rule of a part's files: a folder above the comparison's file, the whole
    # repo, and a file a version names. A node of another repo is never touched, whatever its
    # paths say.
    def mutate(folder: Path) -> None:
        set_paths(folder, ORDERS, ["agent"])                                  # a folder above both files
        set_paths(folder, POLICY, [])                                         # the whole repo
        set_paths(folder, NOTIFIER, ["agent/tools.py"])                       # the other repo's
        edit_map(folder, lambda doc: add_node(doc, "prompt", "tool-notes", repo="cs-agents", files=["agent/tools.py"]))

    lab = labs(mutate=mutate)
    WalkByFiles(lab, {})                 # the library's walk reaches nothing: every entry below is `touched` or absent
    how = _how(lab)
    everything = {n: "touched" for n in BY_TOOLS | BY_APP}
    assert how[ORDERS] == everything and how[POLICY] == everything
    assert how["prompt:tool-notes"] == {n: "touched" for n in BY_TOOLS}
    assert how[AGENT] == {n: "touched" for n in BY_APP}
    assert how[NOTIFIER] == {}


def test_m_13_a_comparison_whose_files_are_not_known_is_in_no_nodes_changes(labs):
    def mutate(folder: Path) -> None:
        def change(m: dict) -> None:
            m["prove"]["comparisons"][-1]["files"] = None      # the latest: a comparison Prove saved, no files recorded

        edit_manifest(folder, change)

    lab = labs(mutate=mutate)
    WalkByFiles(lab, WALK)
    assert lab.listed()[0]["name"] == "cs-agents-compare-12"
    named = {c["name"] for entry in lab.map()["nodes"].values() for c in entry["changes"]}
    assert "cs-agents-compare-12" not in named and len(named) == 9


def test_m_14_changes_are_newest_first_and_name_no_comparison_twice(labs):
    lab = labs()
    WalkByFiles(lab, WALK)        # its walk reaches the touched node itself, as the real library's does
    order = [c["name"] for c in lab.listed()]
    for node_id, entry in lab.facts().items():
        names = [c["name"] for c in entry["changes"]]
        assert len(names) == len(set(names)), f"{node_id} names a comparison twice"
        assert names == [n for n in order if n in names], f"{node_id} is not newest first"
    assert [c["how"] for c in lab.facts()[ORDERS]["changes"]] == ["touched"] * 5
    assert len(lab.facts()[AGENT]["changes"]) == 10


# ---------------------------------------------------------------- M.15, M.16


def test_m_15_o18_writes_no_file_and_answers_the_same_twice(labs):
    lab = labs(mutate=baseline_at_head)
    WalkByFiles(lab, WALK)
    write(lab.folder, {"agent/tools.py": "# edited, not committed\n"})
    # A tracked file whose time moved and whose content did not: a git command that refreshes the
    # index (`status`, `diff` against the working tree) would rewrite the index for it.
    import os

    moved_time = (lab.folder / "agent" / "app.py").stat().st_mtime + 3600
    os.utime(lab.folder / "agent" / "app.py", (moved_time, moved_time))
    before, inside = S.stamp(lab.root), S.inside_git(lab.folder)
    first = lab.o18().must_be(200).raw
    second = lab.o18().must_be(200).raw
    assert S.moved(before, S.stamp(lab.root)) == [], "O18 wrote a file"
    assert S.inside_git(lab.folder) == inside, "O18 wrote inside .git (the index, a lock or a file of its own)"
    assert json.loads(first) == json.loads(second)
    assert not any(p.name.startswith(("ORIG_HEAD", "FETCH_HEAD")) for p in (lab.folder / ".git").iterdir())


def test_m_15_o18_changes_nothing_in_the_checkout_git_reads(labs):
    lab = labs(mutate=baseline_at_head)
    write(lab.folder, {"agent/tools.py": "# edited, not committed\n", "policies/untracked.md": "untracked\n"})
    status = git(lab.folder, "status", "--porcelain=v1")
    refs = git(lab.folder, "for-each-ref")
    stash = git(lab.folder, "stash", "list")
    lab.map()
    assert git(lab.folder, "status", "--porcelain=v1") == status
    assert git(lab.folder, "for-each-ref") == refs and git(lab.folder, "stash", "list") == stash == ""
    assert git(lab.folder, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_m_16_holds_ot44(shared):
    shared.holds("OT44")


def test_m_16_o18_holds_no_number_outside_the_map_but_counts_of_records_and_window_days(labs):
    def mutate(folder: Path) -> None:
        def change(doc: dict) -> None:
            add_node(doc, "tool", "refund")
            add_edge(doc, "tool:refund", ORDERS)

        edit_map(folder, change)

    lab = labs(mutate=mutate)
    WalkByFiles(lab, WALK)
    reply = lab.o18().must_be(200)
    body = reply.json
    outside = {k: v for k, v in body.items() if k not in ("map", "declared")}
    allowed = {"count", "window_days", "ended_here"}
    found = S.numbers_outside(outside)
    assert found, "the answer holds no count at all"
    assert any(path[-1] == "ended_here" and value > 0 for path, value in found), "no node has a row that ended at it"
    for path, value in found:
        assert path[-1] in allowed, f"a number at {'.'.join(map(str, path))}: {value}"
        assert isinstance(value, int) and not isinstance(value, bool) and value >= 0, (path, value)
    # No verdict of the server's own, and no word of one, beside a change's own verdict.
    for node_id, entry in body["nodes"].items():
        assert set(entry) == FACTS, node_id


# ---------------------------------------------------------------- M.16a to M.16c: which files are a part's
#
# Each declaration below is one the change library prints: the downstream sandbox's agent has
# no path of its own, and a prompt names its file under `versions[].files`.


def _ignore_the_labs_own(folder: Path) -> None:
    """The fixture repo holds `.env`, which is not committed. For a part that is the whole repo
    it would always read as a change, so the test's repo ignores it, as a real one does."""
    commit(folder / "repo", {".gitignore": ".env\n"}, days_ago(50))


def test_m_16a_a_part_with_no_path_of_its_own_has_every_commit_of_the_repo(labs):
    lab = labs(mutate=lambda folder: set_paths(folder, AGENT, []))
    facts = lab.facts()
    # Four commits of the fixture repo are in the window, whatever file each touched.
    assert facts[AGENT]["commits"] == {"count": 4, "window_days": 30, "last_at": NEWEST}
    assert facts[AGENT]["commits"] == lab.expected_commits(NOW)[AGENT]
    # The other parts keep their own paths: a file can be more than one part's.
    assert counts(facts, ORDERS, POLICY) == [3, 1]
    # A commit to a file no path names counts for it, and for no other part.
    commit(lab.folder, {"docs/notes.md": "no part names this path\n"}, NOW - timedelta(hours=2))
    after = lab.facts()
    assert after[AGENT]["commits"] == {"count": 5, "window_days": 30, "last_at": S.stamp_utc(NOW - timedelta(hours=2))}
    assert counts(after, ORDERS, POLICY) == [3, 1]


def test_m_16a_any_changed_file_makes_such_a_part_changed_since_the_baseline(labs):
    lab = labs(mutate=mutations(lambda folder: set_paths(folder, AGENT, []), _ignore_the_labs_own, baseline_at_head))
    before = lab.facts()
    assert [before[n]["changed_since_baseline"] for n in IN_REPO] == [False, False, False]
    write(lab.folder, {"docs/notes.md": "untracked, and under no declared path\n"})
    after = lab.facts()
    assert after[AGENT]["changed_since_baseline"] is True
    assert after[ORDERS]["changed_since_baseline"] is False and after[POLICY]["changed_since_baseline"] is False
    assert after[AGENT]["commits"] == before[AGENT]["commits"]


def test_m_16a_a_part_of_another_repo_with_no_path_is_still_null(labs):
    # `notifier` is exactly that in the fixture: it must not be given this checkout's commits.
    lab = labs(mutate=baseline_at_head)
    assert node(lab.printed(), NOTIFIER)["paths"] == []
    assert lab.facts()[NOTIFIER]["commits"] is None and lab.facts()[NOTIFIER]["changed_since_baseline"] is None


def test_m_16b_a_declared_file_takes_that_file_and_no_other(labs):
    lab = labs(mutate=baseline_at_head)
    # `agent/tools.py.bak` and `agent/tools/` are not `agent/tools.py`, and nothing is the "nearest" part's.
    write(lab.folder, {"agent/tools.py.bak": "not the part's\n", "agent/tools/extra.py": "not the part's\n", "policies/other.md": "not declared\n"})
    facts = lab.facts()
    assert [facts[n]["changed_since_baseline"] for n in IN_REPO] == [False, False, False]
    commit(lab.folder, {"agent/tools.py.bak": "committed\n", "policies/other.md": "committed\n"}, NOW - timedelta(hours=1))
    assert counts(lab.facts(), *IN_REPO) == [2, 3, 1]


@pytest.mark.parametrize("declared", ["agent/tools", "agent/tools/"])
def test_m_16b_a_declared_folder_takes_every_file_under_it_and_no_file_that_only_starts_with_it(labs, declared):
    def mutate(folder: Path) -> None:
        set_paths(folder, ORDERS, [declared])
        repo = folder / "repo"
        commit(repo, {"agent/tools/refunds/rules.py": "# under the folder, two levels down\n"}, days_ago(4))
        commit(repo, {"agent/toolsmith.py": "# only starts with it\n"}, days_ago(2))

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    facts = lab.facts()
    # `agent/tools.py` is not under `agent/tools`: the fixture's three commits to it are not the part's now.
    assert facts[ORDERS]["commits"] == {"count": 1, "window_days": 30, "last_at": S.stamp_utc(days_ago(4))}
    assert facts[ORDERS]["commits"] == lab.expected_commits(NOW)[ORDERS]
    write(lab.folder, {"agent/tools.py": "# edited, and not under the folder\n", "agent/toolsmith.py": "# edited\n"})
    assert lab.facts()[ORDERS]["changed_since_baseline"] is False
    write(lab.folder, {"agent/tools/new.py": "# untracked, under the folder\n"})
    assert lab.facts()[ORDERS]["changed_since_baseline"] is True


def test_m_16c_a_file_a_version_names_is_that_parts_whatever_its_kind(labs):
    def mutate(folder: Path) -> None:
        edit_map(folder, lambda doc: add_node(doc, "prompt", "refund-wording", repo="cs-agents", files=["policies/refunds.md"]))

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    prompt = "prompt:refund-wording"
    assert node(lab.printed(), prompt)["paths"] == [] and node(lab.printed(), prompt)["versions"][0]["files"] == ["policies/refunds.md"]
    facts = lab.facts()
    assert facts[prompt]["commits"] == {"count": 1, "window_days": 30, "last_at": NEWEST}
    assert facts[prompt]["commits"] == lab.expected_commits(NOW)[prompt]
    assert facts[prompt]["changed_since_baseline"] is False
    # The file is matched exactly: a prompt's `paths` is empty, and that is not "the whole repo".
    write(lab.folder, {"policies/refunds.md.draft": "not the file\n", "agent/app.py": "# edited: not the prompt's\n"})
    assert lab.facts()[prompt]["changed_since_baseline"] is False
    write(lab.folder, {"policies/refunds.md": "edited, not committed\n"})
    after = lab.facts()
    assert after[prompt]["changed_since_baseline"] is True and after[POLICY]["changed_since_baseline"] is True


def test_m_16c_a_node_of_this_repo_with_no_file_has_null(labs):
    def mutate(folder: Path) -> None:
        def change(doc: dict) -> None:
            add_node(doc, "prompt", "tone", repo="cs-agents")            # its version is not read from a file
            add_node(doc, "model", "chat-model", names=["gpt-4.1"])      # no repo at all

        edit_map(folder, change)

    lab = labs(mutate=mutations(mutate, baseline_at_head))
    write(lab.folder, {"agent/tools.py": "# edited, not committed\n"})
    facts = lab.facts()
    for node_id in ("prompt:tone", "model:chat-model"):
        assert facts[node_id]["commits"] is None and facts[node_id]["changed_since_baseline"] is None, node_id
        assert facts[node_id]["changes"] == []


# ---------------------------------------------------------------- M.16d: the checkout
#
# O18 says what it read git from, so the page can tell "not a git checkout" from "no part
# has files" (M.7, M.35) and say why a part's facts are not known.


def test_m_16d_checkout_says_a_git_checkout_and_which_declared_repo_it_is(labs):
    body = labs().map()
    assert body["checkout"] == {"git": True, "shallow": False, "here": "cs-agents"}
    assert set(body) - {"schema"} == {"map", "declared", "nodes", "checkout", "ran"}


def test_m_16d_checkout_says_not_a_git_checkout(labs):
    assert labs("not_git").map()["checkout"] == {"git": False, "shallow": False, "here": "cs-agents"}


def test_m_16d_checkout_says_the_checkout_is_not_known(labs):
    body = labs("unknown_checkout").map()
    assert body["checkout"] == {"git": True, "shallow": False, "here": None}
    # No node is "in the repo this checkout is", so nothing is read from git for any.
    assert len(body["nodes"]) == NODES
    for node_id, entry in body["nodes"].items():
        assert entry["commits"] is None and entry["changed_since_baseline"] is None, node_id


def test_m_16d_a_shallow_clone_is_counted_as_far_as_it_goes_and_said(labs):
    def mutate(folder: Path) -> None:
        repo = folder / "repo"
        # Cut the history at the commit of 2026-10-02, which is older than the window: a shallow
        # clone holds it and the four after it, and every commit of the window is whole.
        cut = git(repo, "rev-list", "-n", "1", "--before=2026-10-03T00:00:00Z", "HEAD")
        (repo / ".git" / "shallow").write_text(cut + "\n", encoding="utf-8")
        assert git(repo, "rev-parse", "--is-shallow-repository") == "true"
        assert len(git(repo, "rev-list", "HEAD").split()) == 5

    lab = labs(mutate=mutate)
    body = lab.map()
    assert body["checkout"] == {"git": True, "shallow": True, "here": "cs-agents"}
    facts = lab.facts(body)
    want = lab.expected_commits(NOW)
    for node_id in facts:
        assert facts[node_id]["commits"] == want[node_id], node_id
    assert counts(facts, *IN_REPO) == [2, 3, 1]
