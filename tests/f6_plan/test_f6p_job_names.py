"""A finished comparison's lines in the `job` tool say "scenario 1" where a sentence may hold no
name from a file. The result gives, as data, the name each such reference stands for, as the
`verdict` tool does, so a coding agent can name the scenario the way the chat does."""

from __future__ import annotations

import re
from typing import Any

import pytest

import f6p_backend as b
import f6p_support as s

pytestmark = pytest.mark.unit

NAME = f"{b.SYSTEM}-compare-3"
REF = re.compile(r"\b(?:scenario|outcome|part|name|change|system) \d+\b")


def test_every_reference_in_a_finished_comparisons_lines_is_named_in_the_lists(labs: Any) -> None:
    lab = labs()
    held = lab.backend.add_comparison(b.comparison(NAME, prove=b.diff()))
    lab.backend.add_job(b.job_record(NAME, status="done", result=b.result_of(held)))
    doc = lab.one("job", {"job": NAME}).doc
    assert doc["result"] == "done"
    said = "\n".join(s.sentences(doc["answer"]))
    written = set(REF.findall(said))
    assert written, f"the lines hold no reference to check:\n{said}"
    names = doc["lists"].get("names")
    assert isinstance(names, list) and names, "the result does not say what its references stand for"
    assert all(set(one) == {"ref", "kind", "name"} for one in names), names
    assert written <= {one["ref"] for one in names}, (sorted(written), names)
    scenarios = {cell["scenario"] for cell in held["prove"]["scenarios"]} if isinstance(held["prove"].get("scenarios"), list) else None
    for one in names:
        if one["kind"] == "scenario" and scenarios is not None:
            assert one["name"] in scenarios, one
        assert one["name"] not in said, "a name from a file is inside a sentence"


@pytest.mark.parametrize("status", ["queued", "running", "failed"])
def test_a_job_with_no_finding_names_nothing(labs: Any, status: str) -> None:
    lab = labs()
    lab.backend.add_job(b.job_record(NAME, status=status))
    doc = lab.one("job", {"job": NAME}).doc
    assert doc["lists"] == {"name": NAME, "kind": "compare"}
