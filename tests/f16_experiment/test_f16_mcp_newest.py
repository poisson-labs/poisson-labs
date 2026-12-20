"""The `verdict` tool asked for nothing by name, on a system with no change measured against a
baseline and a finished experiment: it reads the newest experiment and says that it did, in
place of answering that nothing is measured.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import f16_documents as documents
from f16_support import mcp_calls

NEWEST = "this answer reads the newest finished experiment"


def bare_verdict(tmp_path: Path, backend: Any) -> dict[str, Any]:
    result = mcp_calls(tmp_path, backend, ("verdict", {}))[0]
    assert "raised" not in result, result
    return result["structured"]


def test_bare_verdict_reads_the_newest_finished_experiment_when_no_change_is_measured(tmp_path: Path, backends: Any) -> None:
    older = documents.record("safer", n=4)
    newer = {**documents.record("worse", n=5), "created_at": "2026-11-17T09:00:00Z"}
    backend = backends(records=[older, newer])
    backend.comparisons = False
    doc = bare_verdict(tmp_path, backend)
    assert doc["result"] == "answered" and doc["refusal"] is None, doc
    assert doc["lists"]["experiment"]["name"] == newer["name"], doc["lists"]["experiment"]
    assert doc["answer"]["word"] == "worse"
    which = [line for line in doc["answer"]["lines"] if line["about"] == "which_experiment"]
    assert len(which) == 1 and NEWEST in which[0]["sentence"] and "experiment" in which[0]["sentence"], doc["answer"]["lines"]
    assert newer["name"] not in which[0]["sentence"], "the line holds the experiment's name"
    asked = backend.asked()
    assert all(method == "GET" for method, _ in asked), asked
    assert ("GET", f"/experiments/{newer['name']}") in asked and ("GET", f"/experiments/{older['name']}") not in asked, asked


def test_bare_verdict_with_no_experiment_still_says_nothing_is_measured(tmp_path: Path, backends: Any) -> None:
    backend = backends(records=[])
    backend.comparisons = False
    doc = bare_verdict(tmp_path, backend)
    assert doc["result"] == "none_yet", doc
    assert not any(line["about"] == "which_experiment" for line in doc["answer"]["lines"])


def test_bare_verdict_reads_a_measured_change_before_any_experiment(tmp_path: Path, backends: Any) -> None:
    backend = backends(records=[documents.record("worse", n=4)])
    doc = bare_verdict(tmp_path, backend)
    assert doc["result"] == "answered" and doc["lists"].get("change") is not None, doc["lists"]
    assert not any(line["about"] == "which_experiment" for line in doc["answer"]["lines"])
    assert not any(path.startswith("/experiments/") for _, path in backend.asked()), backend.asked()


def test_an_experiment_asked_for_by_name_has_no_line_about_the_newest(tmp_path: Path, backends: Any) -> None:
    record = documents.record("worse", n=4)
    backend = backends(records=[record])
    backend.comparisons = False
    result = mcp_calls(tmp_path, backend, ("verdict", {"experiment": record["name"]}))[0]
    assert not any(line["about"] == "which_experiment" for line in result["structured"]["answer"]["lines"])
