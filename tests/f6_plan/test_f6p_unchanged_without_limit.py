"""The MCP plan tool's finding when an unchanged scenario has no detection limit.

From poisson-prove 0.7.2 a `diff/1` panel's `max_mde_unchanged` is also null when a scenario that
showed no significant change has no detection limit in either direction; `n_unchanged_without_limit`
counts them and `max_mde_unchanged_cell` names the first. A done comparison's finding and answer
say so, never that every scenario moved. With a count of 0, or no count (0.7.1 and older), every
scenario moved, and there is no limit to state.
"""

from __future__ import annotations

from typing import Any

import pytest

import f6p_backend as b
import f6p_support as s
from f6p_support import Lab

NAME = f"{b.SYSTEM}-compare-3"
NO_LIMIT = "Every scenario moved significantly, so there is no scenario left to state a limit from."


def done(lab: Lab, k: Any, *, first: int = 2) -> dict[str, Any]:
    prove = b.diff(limit=None)
    panel = prove["by_event"]["resolved"]
    panel["max_mde_unchanged_cell"] = panel["cells"][first]["config_hash"]
    if k != "absent":
        panel["n_unchanged_without_limit"] = k
    held = lab.backend.add_comparison(b.comparison(NAME, prove=prove))
    lab.backend.add_job(b.job_record(NAME, status="done", result=b.result_of(held), by_name="Pct Planted-Person",
                                     progress_=b.progress(72, 72, "1.54", "5.00", 0, None)), log=["Queued.", "Done."])
    return held


def strings(doc: dict[str, Any]) -> list[str]:
    return [held for held in doc["finding"].values() if isinstance(held, str)]


def test_the_finding_says_an_unchanged_scenario_has_no_limit(lab: Lab) -> None:
    done(lab, 1)
    doc = lab.one("job", {"job": NAME}).doc
    limit = doc["finding"]["limit"]
    assert isinstance(limit, str) and "has no detection limit, so there is no limit to state for this run." in limit, limit
    assert NO_LIMIT not in strings(doc)
    said = s.sentences(doc["answer"])
    assert said.count(limit) == 1, said
    assert NO_LIMIT not in said


def test_the_finding_names_the_scenario_as_the_answer_refers_to_it(lab: Lab) -> None:
    """The answer's lines refer to names; the limit refers to the same scenario by the same
    reference, and the reference is listed with its name."""
    done(lab, 1, first=2)
    doc = lab.one("job", {"job": NAME}).doc
    limit = doc["finding"]["limit"]
    scenario = b.SCENARIOS[2]
    named = [one for one in doc["lists"]["names"] if one["kind"] == "scenario" and one["name"] == scenario]
    assert len(named) == 1, doc["lists"]
    assert limit == f"{named[0]['ref']} showed no significant change but has no detection limit, so there is no limit to state for this run."
    assert scenario not in limit


@pytest.mark.parametrize("k", (0, "absent"))
def test_the_finding_states_no_limit_with_a_count_of_0_or_no_count(lab: Lab, k: Any) -> None:
    done(lab, k)
    doc = lab.one("job", {"job": NAME}).doc
    assert doc["finding"]["limit"] is None
    assert not [line for line in s.sentences(doc["answer"]) if "limit" in line or "catches a change of" in line]
