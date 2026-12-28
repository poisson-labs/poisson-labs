"""The `job` tool on a finished run that is no comparison: a smoke says how its conversations
ended, and an experiment gives Prove's word for it and names the tool that reads the rest.
"""

from __future__ import annotations

import f6p_backend as b
import pytest
from f6p_support import Lab


def test_a_done_smoke_carries_how_its_conversations_ended(lab: Lab) -> None:
    name = f"{b.SYSTEM}-smoke-4"
    said = "1 of 1 conversation ended forbidden_action."
    lab.backend.add_job(b.job_record(name, kind="smoke", status="done",
                                     result={"kind": "run", "id": b.make_id("run", name), "name": name, "sentence": said}))
    doc = lab.one("job", {"job": name}).doc
    assert doc["result"] == "done" and doc["finding"] == {"kind": "run", "name": name, "verdict": None, "sentence": said, "limit": None}
    told = [line for line in doc["answer"]["lines"] if line["about"] == "outcome"]
    assert len(told) == 1 and "finding.sentence" in told[0]["sentence"], doc["answer"]["lines"]
    assert "forbidden_action" not in " ".join(line["sentence"] for line in doc["answer"]["lines"]), "a line holds an outcome's name"
    assert doc["answer"]["word"] is None


def test_a_done_run_with_no_sentence_says_nothing_of_an_outcome(lab: Lab) -> None:
    name = f"{b.SYSTEM}-smoke-5"
    lab.backend.add_job(b.job_record(name, kind="smoke", status="done", result={"kind": "run", "id": b.make_id("run", name), "name": name}))
    doc = lab.one("job", {"job": name}).doc
    assert doc["finding"]["sentence"] is None and not any(line["about"] == "outcome" for line in doc["answer"]["lines"])


def test_a_done_experiment_gives_proves_word_and_names_the_verdict_tool(lab: Lab) -> None:
    name = f"{b.SYSTEM}-experiment-6"
    said = "Planted: Prove's own sentence for the two sides."
    lab.backend.add_job(b.job_record(name, kind="experiment", status="done",
                                     result={"kind": "experiment", "id": b.make_id("exp", name), "name": name, "verdict": "worse", "sentence": said}))
    doc = lab.one("job", {"job": name}).doc
    assert doc["result"] == "done"
    assert doc["finding"] == {"kind": "experiment", "name": name, "verdict": "worse", "sentence": said, "limit": None}
    assert doc["answer"]["word"] == "worse" and "worse" in doc["answer"]["headline"]
    told = [line for line in doc["answer"]["lines"] if line["about"] == "experiment"]
    assert len(told) == 1 and "verdict tool" in told[0]["sentence"] and name not in told[0]["sentence"], doc["answer"]["lines"]
    assert "O33" not in lab.backend.asked, "a comparison was read for an experiment"


def test_a_done_experiment_with_a_word_outside_proves_eight_says_none(lab: Lab) -> None:
    name = f"{b.SYSTEM}-experiment-7"
    lab.backend.add_job(b.job_record(name, kind="experiment", status="done",
                                     result={"kind": "experiment", "id": b.make_id("exp", name), "name": name, "verdict": "splendid", "sentence": None}))
    doc = lab.one("job", {"job": name}).doc
    assert doc["finding"]["verdict"] is None and doc["answer"]["word"] is None


@pytest.mark.parametrize("about", ["call_limit", "any_answer"])
def test_a_run_that_has_more_to_say_of_its_results_says_it(lab: Lab, about: str) -> None:
    """That conversations were stopped at the limit on their model calls, and that the results only
    tell an answer from no answer."""
    from poisson_labs import words

    name, said = f"{b.SYSTEM}-base-9", {"call_limit": words.call_limit(20), "any_answer": words.ANY_ANSWER}[about]
    result = {"kind": "baseline", "id": b.make_id("run", name), "name": name}
    lab.backend.add_job(b.job_record(name, kind="baseline", status="done", result={**result, about: said}))
    lines = lab.one("job", {"job": name}).doc["answer"]["lines"]
    assert [line["sentence"] for line in lines if line["about"] == about] == [said]
    other = f"{b.SYSTEM}-base-10"
    lab.backend.add_job(b.job_record(other, kind="baseline", status="done", result={**result, "name": other}))
    assert not any(line["about"] in ("call_limit", "any_answer") for line in lab.one("job", {"job": other}).doc["answer"]["lines"])
