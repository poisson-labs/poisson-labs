"""Measured, trial and hands-on (F9.38, F9.39, F9.40).

F9.38 is a measurement. One test is held here, on the demo repo that the keyless demo's wheel
(`poisson_labs_demo`) carries; the two reference apps are measured at the measured run, not
asserted here. F9.39 is a counted trial with a real coding agent and F9.40 a person's own
hands-on setup: neither is a test here (README.md).
"""

from __future__ import annotations

import importlib.resources
import shutil
from pathlib import Path

import f9_support as s


def test_f9_38_on_the_demo_repo_the_read_finds_the_first_three_decisions(tmp_path: Path) -> None:
    """F9.38 (journey B step 1): the mechanical read of the demo repo, with its setup file
    removed, finds how the system is called, the scenarios and what counts as not resolved,
    each with a citation that is a line of the repo, and the same entry, model and scenarios as
    the demo's own `poisson.toml`.

    The demo repo is a conversation entry, and neither file holds `[entry] target`, so comparing
    it alone says nothing. How the system is called is compared as `[entry] kind`, `[entry]
    pythonpath` and `[conversation] turn_target`, with `[entry] target` and `[model] requested`;
    the scenarios by their ids in order; what counts as not resolved by a cited finding in its
    block. The outcome rules are not compared: the proposal's ending rules are provisional."""
    s.lab()
    source = importlib.resources.files("poisson_labs_demo") / "repo"
    repo = tmp_path / "airline"
    shutil.copytree(str(source), repo)
    declared = s.toml((repo / "poisson.toml").read_text(encoding="utf-8"))
    (repo / "poisson.toml").unlink()
    proposal = s.propose(repo)
    for name in ("system", "scenarios", "outcomes"):
        one = s.block(proposal, name)
        assert one["findings"], f"{name}: nothing found"
        assert all(s.cite_exists(repo, c) for f in one["findings"] for c in f["cited"]), name
    first = s.block(proposal, "system")
    assert not {"entry", "model"} & {i["what"] for i in first["not_found"]}, first["not_found"]
    found = s.toml(s.accepted_text(proposal))
    for table, key in (("entry", "kind"), ("entry", "pythonpath"), ("entry", "target"), ("conversation", "turn_target"),
                       ("model", "requested")):
        assert found.get(table, {}).get(key) == declared.get(table, {}).get(key), f"[{table}] {key}"
    assert [x["id"] for x in found["scenarios"]] == [x["id"] for x in declared["scenarios"]]
