"""A plan's dry-run line names the store where its dry run reads one.

A compare plan's dry run pairs with the baseline's stored run (`--pair-with`), so Prove reads the
system's store for it: the line names that store with `--store`, as the system's folder sees it.
The line stays the record of the plan's own dry run: the spec it read is the plan's and is not
kept, so the line names none, and it spends nothing (`--dry-run`).
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path

from f0_support import Lab


def test_a_compare_plans_dry_run_line_names_the_store_its_pairing_reads(lab: Lab) -> None:
    plan = lab.api.post(f"/systems/{lab.s}/plans", lab.fx.plans["compare"]).must_be(201).json
    words = shlex.split(plan["ran"])
    assert words[:3] == ["poisson-prove", "sweep", "--dry-run"] and "--pair-with" in words, plan["ran"]
    assert words.count("--store") == 1, plan["ran"]
    named = Path(words[words.index("--store") + 1])
    assert os.path.realpath(named if named.is_absolute() else lab.folder / named) == os.path.realpath(lab.tools.store)
    assert not [word for word in words if word.endswith(".toml")], "the plan's own spec is not named"
