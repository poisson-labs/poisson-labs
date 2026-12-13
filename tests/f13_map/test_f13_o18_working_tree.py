"""More tests of O18's `changed_since_baseline`, beside those of `test_f13_o18.py`.

`changed_since_baseline` compares the baseline's commit with the working tree as it stands.
The tests of M.9 in `test_f13_o18.py` hold a change that is there. These hold the other side: a
file committed since the baseline whose working copy is back as the baseline had it differs in
nothing, so it is not a change. And reading that writes nothing inside `.git` (M.15).
"""

from __future__ import annotations

from datetime import timedelta

import pytest

import f13_support as S
from f13_support import baseline_at_head, commit, utc, write

pytestmark = pytest.mark.server

NOW = utc("2026-11-16T12:00:00Z")          # the fixture's clock
AGENT, ORDERS, POLICY = "agent:cs-agents", "service:orders-api", "service:policy-store"


def changed(lab) -> list:
    facts = lab.facts()
    return [facts[n]["changed_since_baseline"] for n in (AGENT, ORDERS, POLICY)]


def test_m_9_a_file_committed_since_the_baseline_and_put_back_by_hand_is_not_a_change(labs):
    lab = labs(mutate=baseline_at_head)
    as_at_the_baseline = (lab.folder / "agent" / "tools.py").read_text(encoding="utf-8")
    commit(lab.folder, {"agent/tools.py": "# committed after the baseline\n"}, NOW - timedelta(hours=2))
    assert changed(lab) == [False, True, False]
    # Put back by hand, not committed: the working tree holds what the baseline's commit holds.
    write(lab.folder, {"agent/tools.py": as_at_the_baseline})
    inside = S.inside_git(lab.folder)
    assert changed(lab) == [False, False, False]
    assert S.inside_git(lab.folder) == inside, "O18 wrote inside .git"
    # The commit is still counted: `commits` is the log's, not the working tree's.
    assert lab.facts()[ORDERS]["commits"]["count"] == 4
    # Edited to something else again, it is a change.
    write(lab.folder, {"agent/tools.py": "# a third wording\n"})
    assert changed(lab) == [False, True, False]


def test_m_9_a_file_added_since_the_baseline_and_removed_by_hand_is_not_a_change(labs):
    lab = labs(mutate=S.mutations(lambda folder: S.set_paths(folder, POLICY, ["policies"]), baseline_at_head))
    commit(lab.folder, {"policies/returns.md": "added after the baseline\n"}, NOW - timedelta(hours=2))
    assert changed(lab) == [False, False, True]
    # Removed by hand, not committed: the baseline's commit holds no such file, and nor does the tree.
    (lab.folder / "policies" / "returns.md").unlink()
    assert changed(lab) == [False, False, False]
    # A file the baseline holds, removed in a commit and still gone, is a change.
    S.git(lab.folder, "rm", "-q", "--", "policies/refunds.md")
    S.git(lab.folder, "commit", "-q", "-m", "remove the policy", at=NOW - timedelta(hours=1))
    assert changed(lab) == [False, False, True]
