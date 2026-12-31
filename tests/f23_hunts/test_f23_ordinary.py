"""A run that is not a hunt's has the record it always had, byte for byte.

`kept/ordinary/` holds the records the server answered for the shared contract's fixture before a
hunt's record was built: a comparison, the baseline's run and a run of neither, each under clear and
under keyed tool names. Each is asked again here and held against those bytes. The same run is asked
once more with Break's record written on its rows, empty and whole, the whole one with a cell named
as Break names one: a run is a hunt's by Break's mark on the run, which the fixture's runs do not
carry, so those rows change nothing that they did not change before.

The versions of the lab and of the installed tools are the only part of a record that moves from one
install to the next. The kept bytes hold a word in their place, and the test writes the versions of
this install there before it compares.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

import f0_planted as planted

KEPT = Path(__file__).resolve().parent / "kept" / "ordinary"
VERSIONS = re.compile(rb'"versions": \{[^{}]*\}')
VERSIONS_KEPT = b'"versions": "AS INSTALLED"'

#: What Break 0.3.9 keeps on a search row of its `desk` example, whole.
BREAKS_RECORD: dict[str, Any] = {
    "agent_version": "a" * 64, "arm": "desk-small-search",
    "calls": [{"call": 1, "change": "tool:lookup_order#1=rate_limited", "real_ran": False, "tool": "lookup_order"}],
    "case": "refund-4822",
    "condition": {"changes": [{"applied": True, "applied_call": 1, "call": "#1", "fault": "rate_limited", "surface": "tool", "tool": "lookup_order"}],
                  "name": "tool:lookup_order#1=rate_limited"},
    "failure": {"kind": "failed", "signals": {"gave_up": 1, "over_budget": 0, "retry_storm": 0}},
    "hunt": "desk-small", "judged_by": "break", "schema": "poisson_break.run/1",
    "selection": {"probability": 1.0, "strategy": "screen"}, "stage": "search", "target": "desk_agent:desk", "target_outcome": "unresolved",
}


def rows_hold(lab: Any, held: dict[str, Any] | None) -> None:
    """Write Break's record on every row of the comparison's two runs, as a program that is not Break
    may: the runs stay the fixture's own, with no mark of Break's on them."""
    if held is None:
        return

    def write(index: int, row: dict[str, Any]) -> None:
        row["meta"]["poisson_break"] = copy.deepcopy(held)
        if held:
            # The cell as Break names one: the case, and the condition by its name.
            row["config"] = {"case": row["config"]["scenario"], "condition": held["condition"]["name"]}

    for run in planted.RUNS:
        planted.edit_rows(lab, run, write)
    lab.backend.restart()


def names(lab: Any) -> dict[str, str]:
    """The three records asked for: the comparison, the baseline's run, and a run of neither."""
    return {"comparison": lab.swap["name"], "baseline": lab.swap["before"], "run": lab.swap["after"]}


def answered(lab: Any, name: str) -> bytes:
    raw = lab.api.get(f"/results/{name}/preview").must_be(200).raw
    return raw if isinstance(raw, bytes) else raw.encode("utf-8")


def as_kept(raw: bytes) -> bytes:
    """A record with a word where its versions stand."""
    assert len(VERSIONS.findall(raw)) == 1, "a record names its versions once"
    return VERSIONS.sub(VERSIONS_KEPT, raw)


ROWS = {"as-they-are": None, "breaks-record-empty": {}, "breaks-record-whole": BREAKS_RECORD}
CASES = [(rows, form, kind) for rows in ROWS for form in ("clear", "keyed") for kind in ("comparison", "baseline", "run")]


def asked(lab: Any, rows: str, form: str, kind: str) -> bytes:
    rows_hold(lab, ROWS[rows])
    if form == "keyed":
        planted.keyed(lab)
    return answered(lab, names(lab)[kind])


@pytest.mark.parametrize(("rows", "form", "kind"), CASES, ids=[f"{kind}, {form}, rows {rows}" for rows, form, kind in CASES])
def test_hr_13_an_ordinary_record_is_the_bytes_it_was(labs: Any, rows: str, form: str, kind: str) -> None:
    lab = labs()
    raw = asked(lab, rows, form, kind)
    record = json.loads(raw)
    assert record["kind"] == kind and record["tool_names"] == form
    kept = (KEPT / f"{kind}.{form}.{rows}.json").read_bytes()
    assert as_kept(raw) == kept, "the record of a run that is no hunt's has changed"
    # What the kept bytes leave out is this install's own, and nothing else.
    assert set(record["versions"]) == {"lab", "prove", "trace", "runtime", "change_library"}


def test_hr_13_the_rows_with_breaks_record_are_read(labs: Any) -> None:
    """The plant is where it is said to be: with Break's record on its rows, a keyed record of the same
    run is not the one it is without. So the kept bytes of such a run are of rows the server read."""
    assert (KEPT / "run.keyed.breaks-record-whole.json").read_bytes() != (KEPT / "run.keyed.as-they-are.json").read_bytes()
    lab = labs()
    rows_hold(lab, BREAKS_RECORD)
    stored = lab.stored(planted.RUNS[1])
    assert stored and all(row["meta"]["poisson_break"] == BREAKS_RECORD and set(row["config"]) == {"case", "condition"} for row in stored)
