"""The `verdict` tool gives the check for a `fail_on` the repo wrote, and for no other.

O35 serves the word of Prove's `check/1` (`worse`, `any`, `higher`, `lower`) when the repo sets
no list of its own. That word is Prove's default and no rule anyone wrote: `lists.check` is then
null and no check line is said. A list in poisson.toml gives both.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f5_documents as d
import f6r_support as s
from f6r_backend import worse_world
from f6r_support import Lab

FAILS = "Prove's check against this repo's fail_on fails on this change."
HOLDS = "Prove's check against this repo's fail_on does not fail on this change."


def o35(document: Any, fail_on: Any) -> dict[str, Any]:
    return {"schema": "poisson.api.check/1", "check": document, "fail_on": fail_on}


def test_the_check_is_given_for_a_list_the_repo_wrote_and_not_for_proves_one_word(tmp_path: Path) -> None:
    world = worse_world()
    cases = [(o35(d.check(False), "worse"), None, None), (o35(d.check(True, fail_on="higher"), "higher"), None, None),
             (o35(d.check(False), ["worse"]), FAILS, {"fail_on": ["worse"], "fails": True}),
             (o35(d.check(True, fail_on="higher"), ["higher"]), HOLDS, {"fail_on": ["higher"], "fails": False}),
             (o35(d.check(False), ""), None, None)]
    for n, (check, _, _) in enumerate(cases):
        world.add_comparison(d.SYSTEM, d.comparison(d.worse_diff(), name=f"cs-agents-compare-{30 + n}"), check=check)
    lab = Lab(tmp_path, world)
    try:
        made = lab.ask(*[("verdict", {"change": str(30 + n)}) for n in range(len(cases))])
        for call, (_, line, listed) in zip(made, cases, strict=True):
            assert [one for one in s.sentences(call.doc["answer"]) if "check" in one] == ([line] if line else [])
            assert call.doc["lists"]["check"] == listed
    finally:
        lab.close()
