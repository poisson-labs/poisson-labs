"""A check whose Prove document this version of the lab does not read says that, and not that the
conversations were not the same. What a finished job says beside its results reaches the summary."""

from __future__ import annotations

from typing import Any

import pytest

import f10_support as s
import f10_text as t

pytestmark = pytest.mark.run

TOO_NEW = ("poisson-prove 9.0.0 prints poisson-prove.diff/2 and this version of the lab reads poisson-prove.diff/1. "
           "Run: pip install 'poisson-prove==0.7.7'")


def unread(scene: s.Scene, **fields: Any) -> s.Done:
    served = scene.backend.comparison

    def comparison(name: str) -> dict[str, Any]:
        return {**served(name), "verdict": None, "sentence": None, "prove": None, **fields}

    scene.backend.comparison = comparison  # type: ignore[method-assign]
    return scene.run()


def test_a_document_of_proves_this_lab_does_not_read_is_said_in_the_servers_words(scene: s.Scene) -> None:
    done = unread(scene, not_read={"reason": "tool_too_new", "found": "poisson-prove.diff/2", "sentence": TOO_NEW})
    status = done.last(s.CONTEXT)
    assert (status["state"], status["description"], done.code) == ("error", (t.DID_NOT_FINISH + TOO_NEW)[: t.LIMIT], 1)
    assert TOO_NEW in done.summary.split(t.PARTS[0])[0]
    assert "not the same conversations" not in done.summary


@pytest.mark.parametrize("mark", [{"reason": "tool_too_new", "found": "poisson-prove.diff/2"}, {"reason": "other", "found": None}, None])
def test_with_no_sentence_of_the_servers_it_still_does_not_blame_the_conversations(scene: s.Scene, mark: Any) -> None:
    done = unread(scene, not_read=mark)
    status = done.last(s.CONTEXT)
    assert status["state"] == "error" and status["description"].startswith(t.DID_NOT_FINISH)
    assert "not the same conversations" not in status["description"] + done.summary


@pytest.mark.parametrize("note", ["call_limit", "rule_unread", "any_answer"])
def test_the_notes_of_a_finished_job_are_kept_for_the_summary(note: str) -> None:
    from poisson_labs.github import _run

    assert _run.result_says({"result": {note: "a sentence"}}, note) == "a sentence"
    assert _run.result_says({"result": {}}, note) is None
