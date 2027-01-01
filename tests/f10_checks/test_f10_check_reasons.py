"""The commit status's colour, its line and the summary's reason agree, on documents Prove printed.

`f5_words/documents/prove/<version>/<case>.json` holds Prove's own `diff` and `check` for each case.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

import f10_support as s

pytestmark = pytest.mark.run

DOCUMENTS = Path(__file__).resolve().parent.parent / "f5_words" / "documents" / "prove"
ALL = ("0.7.5", "0.7.6", "0.7.7")
#: The scene's plan leaves five of its eight scenarios out.
NOT_RUN = "; 5 not run"


def laid(scene: s.Scene, version: str, case: str, fail_on: Any = None) -> s.Done:
    held = json.loads((DOCUMENTS / version / f"{case}.json").read_text(encoding="utf-8"))
    scene.backend.prove, scene.backend.check = held["diff"], held["check"]
    scene.backend.fail_on = held["check"]["fail_on"] if fail_on is None else fail_on
    return scene.run()


def told(done: s.Done) -> tuple[str, str]:
    status = done.last(s.CONTEXT)
    assert len(status["description"]) <= 140 and done.code == 0
    return status["state"], status["description"]


def first_block(done: s.Done) -> str:
    return done.summary.split("### 1. What changed")[0]


@pytest.mark.parametrize("version", ALL)
@pytest.mark.parametrize("case, state, starts", [
    ("success_falls_failures_split", "failure", "worse: 1 of 4 scenarios (refund 140 → 119 of 200)"),
    ("one_failure_not_counted", "success", "no significant change: 4 scenarios; "),
    ("three_lost", "failure", "no significant change: 1 of 4 scenarios; 3 gave no result; "),
    ("lost_and_too_small", "failure", "too small to tell: 3 of 4 scenarios; 1 gave no result; "),
])
def test_the_state_is_red_only_where_the_line_says_why(scene: s.Scene, version: str, case: str, state: str, starts: str) -> None:
    said, line = told(laid(scene, version, case))
    assert said == state and line.startswith(starts), line


@pytest.mark.parametrize("fail_on", [None, ["worse"]], ids=["no fail_on listed", "one listed"])
def test_the_summary_names_the_scenarios_that_gave_no_result(scene: s.Scene, fail_on: Any) -> None:
    done = laid(scene, "0.7.7", "lost_and_too_small", fail_on)
    assert "Prove's check fails because `baggage` gave no result. · Prove" in first_block(done)
    assert "fail_on" not in first_block(done)


def test_a_provider_that_refused_every_call_is_not_read_as_a_change_that_failed_the_rule(scene: s.Scene) -> None:
    done = laid(scene, "0.7.7", "no_answers", ["worse"])
    assert told(done) == ("failure", f"trade: no conversation after the change ended in an outcome poisson.toml declares; 4 scenarios{NOT_RUN}")
    block = first_block(done)
    assert "Prove's check fails because no conversation after the edit ended in an outcome poisson.toml declares." in block
    assert "holds how each one ended." in block and "fail_on" not in block


def test_a_run_too_small_to_tell_is_red_where_a_side_has_no_answers(scene: s.Scene) -> None:
    state, line = told(laid(scene, "0.7.7", "no_answers_and_too_small"))
    assert state == "failure" and line.startswith("too small to tell: 4 scenarios; 1 had no declared outcome"), line


@pytest.mark.parametrize("version", ["0.7.5", "0.7.6"])
def test_beside_a_prove_that_does_not_say_it_the_line_is_proves_word(scene: s.Scene, version: str) -> None:
    assert told(laid(scene, version, "no_answers")) == ("failure", f"trade: 4 worse and 4 safer on unresolved of 4 scenarios{NOT_RUN}")


@pytest.mark.parametrize("fail_on", [[], ["worse"]], ids=["no fail_on listed", "one listed"])
def test_a_small_run_whose_agent_always_stopped_says_so_on_a_status_that_stays_pending(scene: s.Scene, fail_on: Any) -> None:
    done = laid(scene, "0.7.7", "all_stopped_and_too_small", fail_on)
    assert told(done) == ("pending", f"too small to tell: every conversation after the change ended in app_error; 4 scenarios{NOT_RUN}")
    block = first_block(done)
    assert "Every conversation after the edit ended in `app_error`, which is the agent stopping with an error." in block
    assert "holds how each one ended." in block and "check fails" not in block


@pytest.mark.parametrize("fail_on", [[], ["any"]], ids=["no fail_on listed", "one listed"])
def test_a_scenario_left_out_does_not_hide_that_the_agent_always_stopped(scene: s.Scene, fail_on: Any) -> None:
    done = laid(scene, "0.7.7", "all_stopped_beside_one_left_out", fail_on)
    assert told(done) == ("pending", f"too small to tell: every conversation after the change ended in app_error; 2 scenarios{NOT_RUN}")
    block = first_block(done)
    assert "Every conversation after the edit ended in `app_error`, which is the agent stopping with an error. Run " in block
    assert " holds how each one ended." in block and "5 scenarios were not run." in block and "check fails" not in block
    assert ("does not fail on the scenarios that were run." in block) == bool(fail_on)
