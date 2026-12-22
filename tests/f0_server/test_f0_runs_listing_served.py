"""The server's answers follow the store, with Prove's list kept between them.

`test_f0_runs_listing.py` holds the keeping itself to each way a store can change. These tests
hold the served answers to the same: the runs list is asked through the API, on the contract
fixture's store, and the store is changed as a job of this server changes it and as something
outside the server would.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from f0_support import Lab, run_to_end, verbs


def names(lab: Lab) -> list[str]:
    return [run["name"] for run in lab.api.items(f"/systems/{lab.s}/runs")]


def listings(lab: Lab) -> int:
    return verbs(lab.ran("poisson-prove")).count("runs")


def test_answers_on_an_unchanged_store_start_prove_for_its_list_once_or_twice(lab: Lab) -> None:
    """Six answers that each need the list of runs: Prove lists the store once, and once more
    if the store's files were fresh at the first."""
    first = names(lab)
    for _ in range(5):
        assert names(lab) == first
    assert 1 <= listings(lab) <= 2, f"Prove listed an unchanged store {listings(lab)} times"


def test_a_run_this_server_finishes_is_in_the_next_answer(lab: Lab) -> None:
    before = names(lab)
    _, job = run_to_end(lab.api, lab.fx, "baseline")
    made = job["result"]["name"]
    assert made not in before
    assert made in names(lab), "the run a job of this server just finished is not listed"


def test_a_run_written_from_outside_then_deleted_is_followed(lab: Lab) -> None:
    """A run folder another process writes into the store is listed at the next answer, and
    gone at the answer after it is deleted."""
    store = Path(lab.tools.store)
    before = names(lab)
    _, job = run_to_end(lab.api, lab.fx, "baseline")
    assert len(names(lab)) == len(before) + 1
    made = next(folder for folder in store.iterdir() if (folder / "entry.json").is_file())
    copy = store / "prove-run-from-outside"
    shutil.copytree(made, copy)
    entry = json.loads((copy / "entry.json").read_text(encoding="utf-8"))
    entry["run_id"] = copy.name
    (copy / "entry.json").write_text(json.dumps(entry), encoding="utf-8")
    assert len(names(lab)) == len(before) + 2, "a run written by another process is not listed"
    shutil.rmtree(copy)
    assert len(names(lab)) == len(before) + 1, "a deleted run is still listed"


def test_a_listing_that_fails_is_refused_and_the_next_answer_is_the_stores(lab: Lab) -> None:
    head = Path(lab.tools.store) / "runs.head.json"
    first = names(lab)
    text = head.read_text(encoding="utf-8")
    head.write_text("{ not a document", encoding="utf-8")
    refused = lab.api.get(f"/systems/{lab.s}/runs")
    assert refused.status == 503 and refused.json["reason"] == "tool_failed", (refused.status, refused.json)
    head.write_text(text, encoding="utf-8")
    assert names(lab) == first


def test_a_list_changed_in_place_is_served_changed(lab: Lab) -> None:
    """The store's list rewritten in place, one run's status changed, with the same number of
    bytes: the next answer has the new status."""
    head = Path(lab.tools.store) / "runs.head.json"
    name = names(lab)[0]
    run: Any = lab.api.get(f"/runs/{name}").must_be(200).json
    assert run["prove"]["status"] == "complete"
    text = head.read_text(encoding="utf-8")
    changed = text.replace('"complete"', '"complexe"', 1)
    assert changed != text and len(changed) == len(text)
    head.write_text(changed, encoding="utf-8")
    statuses = {one["prove"]["status"] for one in lab.api.items(f"/systems/{lab.s}/runs")}
    assert "complexe" in statuses, "the list is the store's as it was before the file changed"
