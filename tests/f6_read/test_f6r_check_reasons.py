"""The `verdict` tool hands on why Prove's check fails, where it is for more than a change."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f5_documents as d
import f6r_support as s
import prove_documents as docs
from f6r_backend import worse_world
from f6r_support import Lab

CASES: list[tuple[str, Any, list[str], Any]] = [
    ("three_lost", None, ["gave no result."], {"fail_on": None, "fails": True, "failed_for": ["no_outcome"]}),
    ("three_lost", ["worse"], ["gave no result."], {"fail_on": ["worse"], "fails": True, "failed_for": ["no_outcome"]}),
    ("no_answers", ["worse"], ["ended in an outcome poisson.toml declares. That run holds how each one ended."],
     {"fail_on": ["worse"], "fails": True, "failed_for": ["change", "no_answers"]}),
    ("no_pairs", None, ["had nothing to compare."], {"fail_on": None, "fails": True, "failed_for": ["no_pairs"]}),
    ("success_falls_failures_split", ["worse"], ["fails on this change."], {"fail_on": ["worse"], "fails": True, "failed_for": ["change"]}),
    ("success_falls_failures_split", None, [], None),
    ("one_failure_not_counted", None, [], None),
]


def test_the_reasons_are_given_beside_the_answer_that_says_them(tmp_path: Path) -> None:
    world = worse_world(comparisons=False)
    world.systems[0]["state"] = "measured"
    for n, (case, fail_on, _, _) in enumerate(CASES):
        comparison, check = docs.planted("0.7.7", case, name=f"cs-agents-compare-{30 + n}")
        world.add_comparison(d.SYSTEM, comparison, check={**check, "fail_on": fail_on or check["fail_on"]})
    lab = Lab(tmp_path, world)
    try:
        made = lab.ask(*[("verdict", {"change": str(30 + n)}) for n in range(len(CASES))])
        for call, (case, _, ends, listed) in zip(made, CASES, strict=True):
            said = [one for one in s.sentences(call.doc["answer"]) if "Prove's check" in one]
            assert len(said) == len(ends) and all(one.endswith(end) for one, end in zip(said, ends, strict=True)), (case, said)
            assert call.doc["lists"]["check"] == listed, case
    finally:
        lab.close()
