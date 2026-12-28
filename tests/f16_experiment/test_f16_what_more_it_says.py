"""What an experiment's result says beside Prove's verdict: that its results only tell an answer from
no answer, and that a conversation was stopped at the limit on its model calls. Each is the sentence
every other result has, on every surface that shows this one."""

from __future__ import annotations

from typing import Any

import first_rule
import pytest

from f16_support import ExLab

LIMIT = 12


def about(answer: Any) -> list[str]:
    return [line.text for line in answer.lines if line.about == "any_answer"]


def test_under_the_start_that_takes_any_answer_it_says_so(lab: ExLab) -> None:
    from poisson_labs import words
    from poisson_labs.chat import _run as run

    first_rule.lay(lab.home, lab.folder)
    _, job = lab.run()
    assert job["status"] == "done" and job["result"]["any_answer"] == words.ANY_ANSWER, job
    assert run.notes(job) == [words.ANY_ANSWER], "`poisson approve` prints these under a run that has ended"
    record = lab.experiment(job["name"]).must_be(200).json
    assert record["any_answer"] is True
    assert about(words.experiment(record)) == about(words.experiment(record, names=False)) == [words.ANY_ANSWER]
    assert about(words.experiment({**record, "stopped": "cap", "verdict": None})) == [], "it has no result"


def test_under_a_rule_for_a_good_answer_it_does_not(lab: ExLab) -> None:
    from poisson_labs import words

    first_rule.lay(lab.home, lab.folder, "sent")
    _, job = lab.run()
    record = lab.experiment(job["name"]).must_be(200).json
    assert job["status"] == "done" and "any_answer" not in job["result"] and "any_answer" not in record
    assert about(words.experiment(record)) == []


@pytest.mark.parametrize("sides", ["a", "b", "ab", ""])
def test_a_side_with_a_conversation_stopped_at_the_limit_says_so(lab: ExLab, sides: str) -> None:
    from poisson_labs import words

    lab.prove(run={side: {"outcome": "call_cap"} for side in sides})
    _, job = lab.run()
    assert job["status"] == "done", job
    assert job["result"].get("call_limit") == (words.call_limit(LIMIT) if sides else None)
