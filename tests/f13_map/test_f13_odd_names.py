"""A part's commits are counted whatever its files are called.

Git prints a name that holds a quote mark, a backslash, a tab or a line break inside quote marks,
with its letters escaped, unless it is asked to end each name with a NUL. A file named so is a
part's file like any other.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

import f13_support as S
from f13_support import commit, edit_map, git, node, set_paths, utc, write

pytestmark = pytest.mark.server

NOW = utc("2026-11-16T12:00:00Z")
AGENT, ORDERS, POLICY = "agent:cs-agents", "service:orders-api", "service:policy-store"
ODD = {"a quote mark": 'policies/the "late" one.md', "a line break": "policies/two\nlines.md", "a line break first": "\npolicies.md",
       "a backslash": "policies/back\\slash.md", "a tab": "policies/a\ttab.md", "a letter with a mark": "policies/r\u00e9sum\u00e9.md",
       "what parts one commit from the next": "policies/\x01one.md"}


def days_ago(n: float):
    return NOW - timedelta(days=n)


@pytest.mark.parametrize("name", ODD.values(), ids=list(ODD))
def test_a_commit_to_a_file_with_an_odd_name_is_counted(labs, name: str) -> None:
    def mutate(folder: Path) -> None:
        set_paths(folder, POLICY, ["policies", "\npolicies.md"])
        commit(folder / "repo", {name: "odd\n"}, days_ago(2))

    facts = labs(mutate=mutate).facts()
    # The fixture's own commit of the policies, and this one.
    assert facts[POLICY]["commits"] == {"count": 2, "window_days": 30, "last_at": S.stamp_utc(days_ago(2))}
    assert [facts[one]["commits"]["count"] for one in (AGENT, ORDERS)] == [2, 3]


def test_a_part_that_is_one_file_with_an_odd_name_counts_its_commits(labs) -> None:
    name = ODD["a quote mark"]

    def mutate(folder: Path) -> None:
        set_paths(folder, POLICY, [name])
        for n in (3, 2):
            commit(folder / "repo", {name: f"{n}\n", "notes/beside.txt": f"{n}\n"}, days_ago(n))

    assert labs(mutate=mutate).facts()[POLICY]["commits"] == {"count": 2, "window_days": 30, "last_at": S.stamp_utc(days_ago(2))}


def test_a_merge_that_itself_changes_a_file_with_an_odd_name_counts(labs) -> None:
    name = ODD["a line break"]

    def mutate(folder: Path) -> None:
        set_paths(folder, POLICY, ["policies"])
        repo = folder / "repo"
        git(repo, "checkout", "-q", "-b", "side")
        commit(repo, {"notes/side.txt": "side\n"}, days_ago(6))
        git(repo, "checkout", "-q", "main")
        commit(repo, {"notes/main.txt": "main\n"}, days_ago(5))
        git(repo, "merge", "-q", "--no-ff", "--no-commit", "side", at=days_ago(4))
        write(repo, {name: "the merge's own\n"})
        git(repo, "add", "--", name)
        git(repo, "commit", "-q", "-m", "merge side", at=days_ago(4))

    assert labs(mutate=mutate).facts()[POLICY]["commits"] == {"count": 2, "window_days": 30, "last_at": "2026-11-13T09:00:00Z"}


def test_a_commit_of_no_file_is_no_parts(labs) -> None:
    def mutate(folder: Path) -> None:
        git(folder / "repo", "commit", "-q", "--allow-empty", "-m", "nothing", at=days_ago(1))
        edit_map(folder, lambda doc: node(doc, AGENT).update(paths=[]))    # the whole repo: git is asked about every file

    facts = labs(mutate=mutate).facts()
    assert facts[ORDERS]["commits"]["count"] == 3 and facts[AGENT]["commits"]["last_at"] == "2026-11-13T09:00:00Z"
