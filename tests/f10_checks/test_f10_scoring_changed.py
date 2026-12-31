"""A pull request's check whose scoring rules are not its baseline's gives no verdict and says why."""

from __future__ import annotations

from typing import Any

import pytest

import f10_support as s
import f10_text as t

pytestmark = pytest.mark.run

RULES = ("The rules in poisson.toml are not the ones the baseline was scored with, so a difference could come from the rules and not "
         "from your agent. Measure a new baseline first.")
OUTCOMES = "The outcomes in poisson.toml are not the ones the baseline was scored with: paid_out is new. Measure a new baseline first."
LINE = "not run: the scoring rules are not the ones the baseline was scored with. Measure a new baseline. Nothing was spent."


@pytest.mark.parametrize("sentence", [RULES, OUTCOMES], ids=["the rules", "the outcomes"])
def test_other_scoring_rules_than_the_baselines_end_pending_and_start_nothing(scene: s.Scene, sentence: str) -> None:
    scene.backend.not_ready = {"reason": "baseline_differs", "sentence": sentence, "next": "/plan baseline"}
    done = scene.run()
    status = done.last(s.CONTEXT)
    assert (status["state"], status["description"], done.code) == ("pending", LINE, 0) and len(LINE) <= t.LIMIT
    assert scene.started == []
    first = done.summary.split(t.PARTS[0])[0]
    assert LINE in first and sentence in first
    assert f"Measure it on the default branch, once these rules are there: `{t.BASELINE_COMMAND}`." in first
    assert "A baseline measured on this pull request's own branch costs as much and does not end this check" in first
    assert t.verdict_words_in(status["description"]) == [] and "There is no verdict." in done.summary


def test_a_baseline_that_ran_other_scenarios_is_still_an_error_with_the_plans_sentence(scene: s.Scene) -> None:
    sentence = "The baseline did not run every scenario this plan covers, so the two sides would not be the same scenarios."
    scene.backend.not_ready = {"reason": "baseline_differs", "sentence": sentence, "next": "/plan baseline"}
    done = scene.run()
    status = done.last(s.CONTEXT)
    assert (status["state"], status["description"], done.code) == ("error", (t.DID_NOT_FINISH + sentence)[: t.LIMIT], 1)


@pytest.mark.server
def test_a_rule_added_on_the_default_branch_since_the_baseline_holds_the_check_back(worlds: Any) -> None:
    """On the lab's own server. A baseline measured on the pull request's own branch does not end it
    either: the check reads a baseline its base branch holds."""
    world = worlds()
    world.baseline()
    s.git(world.folder, "checkout", "-q", "main")
    setup = world.folder / "poisson.toml"
    rule = '[[rule]]\noutcome = "resolved"\nwhen = "result_contains"\nvalue = "paid"\n\n'
    text = setup.read_text(encoding="utf-8")
    at = text.index("[[rule]]") if "[[rule]]" in text else len(text)
    world.runner.main = s.commit(world.folder, "a rule", {"poisson.toml": f"{text[:at]}\n{rule}{text[at:]}"})
    s.git(world.folder, "push", "-q", "origin", "main")
    world.branch()
    status = world.check().last(s.CONTEXT)
    assert (status["state"], status["description"]) == ("pending", LINE)
    assert world.made("compare") == []

    world.runner.run_id += 1
    world.runner.dispatch("baseline", ref=s.BRANCH)
    assert world.runner.run().last(s.BASELINE_CONTEXT)["state"] == "success"
    assert [one["status"] for one in world.made("baseline")] == ["done", "done"]
    assert world.check().last(s.CONTEXT)["description"] == t.note("baseline_not_on_branch")
