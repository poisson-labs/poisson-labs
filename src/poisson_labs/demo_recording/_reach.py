"""What the planted change's file reaches on the recorded baseline: the change library's own
answer, asked as the demo's first comparison will ask it, on the base side's run in the job's own
store.

The lab adds no rule about reach. The runs file is written through the downstream layer's writer
from the base run's rows, beside the base tree's setup file, in the job's own folder; the question
is the change library's files question, which starts no program and opens no connection.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from poisson_labs.runs import _store as stores
from poisson_labs.server import _files as files
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire

SCHEMA = "poisson.downstream/1"
REACHED, NOT_SEEN, UNKNOWN = "reached", "not_seen", "unknown"


def read(tree: Path, file: str, *, store: Path, run: str, ran_at: datetime, registration: dict[str, Any] | None,
         scenarios: list[str]) -> dict[str, str] | None:
    """Each of the plan's scenarios with the change library's word for it (`reached`, `not_seen`
    or `unknown`), for a change to `file` in `tree`, on the conversations of one run. A scenario
    the answer does not name is `unknown`: not known is never read as nothing. `None` when the
    change library could not be asked or answered in a document this version does not know."""
    try:
        f7 = tools.f7()
        dwn1, _ = tools.library()
        setup = tree / files.SETUP_NAME
        written = f7.write_runs(setup, core_changed_at=None, runs=stores.facts(store, [(run, ran_at)], f7.RunFact))
        if not isinstance(written, str):
            return None
        accepted = None if registration is None else wire.parse_utc(registration.get("accepted_at"))
        answer = tools.ask_downstream({
            "setup": str(setup), "map_file": None, "ask": dwn1.AskFiles(paths=(str(tree / file),), repo_paths=()),
            "environment": tools.ENVIRONMENT, "home": None if registration is None else registration.get("here"),
            "repos": {}, "layer": str(tree / ".poisson" / "upstream" / "layer.json"), "core_changed_at": None,
            "min_runs": tools.MIN_RUNS, "as_of": tools.NEVER_ACCEPTED if accepted is None else accepted})
        doc = json.loads(dwn1.to_json(answer))
    except Exception:  # noqa: BLE001 - the library refusing, missing, or a store its reader cannot read: not asked
        return None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return None
    rows = (doc.get("walk") or {}).get("scenarios") if isinstance(doc.get("walk"), dict) else None
    found = {row["scenario"]: row["outcome"] for row in rows if isinstance(row, dict) and isinstance(row.get("scenario"), str)
             and row.get("outcome") in (REACHED, NOT_SEEN, UNKNOWN)} if isinstance(rows, list) else {}
    return {scenario: found.get(scenario, UNKNOWN) for scenario in scenarios}


def gate(outcomes: dict[str, str] | None) -> tuple[bool, str]:
    """Gate 2's reading: it passes when at least one scenario reads not seen in recorded runs
    and at least one reads reached or not known. Gives whether it passed, and which of the
    words' sentences says so."""
    if outcomes is None:
        return False, "not_asked"
    if not any(word == NOT_SEEN for word in outcomes.values()):
        return False, "none_not_seen"
    if not any(word in (REACHED, UNKNOWN) for word in outcomes.values()):
        return False, "none_reached"
    return True, "passed"


def first_comparison(outcomes: dict[str, str] | None, scenarios: list[str]) -> list[str]:
    """The scenarios the demo's first comparison runs: those the change reaches, or whose reach
    is not known, in the plan's order. With no answer every scenario is not known."""
    if outcomes is None:
        return list(scenarios)
    return [scenario for scenario in scenarios if outcomes.get(scenario, UNKNOWN) != NOT_SEEN]
