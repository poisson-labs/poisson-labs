"""An experiment's printed commands name the store they read.

The experiment record's `ran` is Prove's `diff` of the two sides, the read the job made for its
answer: it runs as printed, naming with `--store` the store the job read, as the system's folder
sees it. The plan's dry-run lines pair with no stored run (the second side pairs with the first,
which has not run when the plan is made), so they read no store and name none; they stay the
record of the plan's own dry runs and spend nothing (`--dry-run`).
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path

from f16_support import ExLab

QUESTION = "would the smaller model be worse on refunds by 10 points or more?"


def _store_of(printed: str) -> str:
    words = shlex.split(printed)
    assert words.count("--store") == 1, printed
    return words[words.index("--store") + 1]


def _resolves_to(printed: str, folder: Path, store: Path) -> bool:
    named = Path(_store_of(printed))
    return os.path.realpath(named if named.is_absolute() else folder / named) == os.path.realpath(store)


def test_the_experiment_records_diff_line_names_the_store_it_read(lab: ExLab) -> None:
    plan, job = lab.run(question=QUESTION)
    record = lab.experiment(job["name"]).must_be(200).json
    words = shlex.split(record["ran"])
    assert words[:2] == ["poisson-prove", "diff"] and "--json" in words, record["ran"]
    a, b = lab.made()
    assert words[2:4] == [a["run_id"], b["run_id"]], record["ran"]
    assert _resolves_to(record["ran"], lab.folder, lab.tools.store)
    diffs = [c for c in lab.ran("poisson-prove") if c[:1] == ["diff"]]
    assert diffs and sorted(words[1:]) == sorted(_store_free(diffs[-1]) + ["--store", _store_of(record["ran"])])


def test_an_experiment_plans_dry_run_lines_name_no_store(lab: ExLab) -> None:
    plan = lab.plan(question=QUESTION)
    lines = plan["ran"] if isinstance(plan["ran"], list) else [plan["ran"]]
    for line in lines:
        assert "--dry-run" in line and "--store" not in line, line


def _store_free(argv: list[str]) -> list[str]:
    words = list(argv)
    at = words.index("--store")
    return words[:at] + words[at + 2:]
