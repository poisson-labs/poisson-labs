"""Documents the tools printed themselves, for the tests of what a person is told of a change.

    documents/prove/<version>/<case>.json   `poisson-prove diff --json` and `check --json` of that
                                            version, on outcomes chosen for the case
    documents/rent_desk/<name>.json         the local server's own comparison, check and edit for a
                                            change of a four-scenario agent, measured against a
                                            model on this machine; `<name>.fix.json` is its fix check

None was written or edited by hand, but for a folder's address and an install's id, which are not
the ones of the machine they were made on. `planted` puts one of the first in the server's
comparison document, which holds what a run records beside it.
"""

from __future__ import annotations

import copy
import functools
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent / "documents"
#: The four versions of Prove whose documents hold the cases below. Those of 0.7.6, 0.7.7 and 0.8.0
#: are of a check that fails for more than a change (test_f5_check_reasons.py).
VERSIONS = ("0.6.0", "0.7.1", "0.7.4", "0.7.5")
#: The cases that each of the four was asked.
IN_EACH = ("errors_contradict", "one_counted", "one_counted_three_flagged", "worse_elsewhere")


@functools.cache
def _held(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def planted(version: str, case: str, **more: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """The comparison with Prove's document in it, and its check. `more` is put over the
    comparison's own fields."""
    held = json.loads(_held(HERE / "prove" / version / f"{case}.json"))
    prove, check = held["diff"], held["check"]
    rows = [(one["rows_a"], one["rows_b"]) for one in prove["coverage"]]
    ran = [one for one in rows if one[1]]
    commit = {"sha": "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d", "branch": "main", "dirty": False}
    comparison = {
        "schema": "poisson.api.comparison/1", "id": "cmp_01hx3q8m2nabcdefghjkmnpqrs", "name": "desk-compare-3", "tenant": "local",
        "install": "ins_0123456789abcdefghjkmnpqrs", "by": {"id": "local", "name": None}, "created_at": "2026-12-24T05:30:00Z",
        "runs": {"before": {"name": "desk-base-1", "episodes": sum(a for a, _ in rows), "commit": commit},
                 "after": {"name": "desk-arm-3", "episodes": sum(b for _, b in rows), "commit": {**commit, "dirty": True}}},
        "arm": {"kind": "working_tree", "ref": None, "model": None},
        "started": {"by": {"id": "local", "name": None}, "client": "cli", "trigger": "manual", "plan": "desk-compare-3", "at": "2026-12-24T05:28:00Z"},
        "label": None, "files": ["prompts/desk.md"], "verdict": prove["verdict"], "sentence": prove["sentence"], "prove": prove,
        "tested": {"scenarios": len(ran), "conversations": sum(b for _, b in rows), "cost_usd": "0.00", "not_run": None,
                   "planned": sum(b for _, b in rows), "cap_usd": "5.00"},
        "setup_behind": 0, "stopped": None, "ran": "poisson-prove diff before after --json --store prove-runs", "not_read": None,
    }
    comparison.update(more)
    listed = check["fail_on"] if check else None
    return comparison, {"schema": "poisson.api.check/1", "check": check, "fail_on": listed}


def rent_desk(name: str) -> dict[str, Any]:
    """`{comparison, check, diff}` of one change of the rent desk, as the server gave them."""
    return copy.deepcopy(json.loads(_held(HERE / "rent_desk" / f"{name}.json")))


def rent_desk_fix(name: str) -> dict[str, Any]:
    """The fix check's own record, as the server gave it."""
    held: dict[str, Any] = json.loads(_held(HERE / "rent_desk" / f"{name}.fix.json"))
    return held
