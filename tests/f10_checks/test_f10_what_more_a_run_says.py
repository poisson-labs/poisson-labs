"""What a pull request is told of a run's results beside them: that conversations were stopped at the
limit on their model calls, and that the results only tell an answer from no answer. Each is the
job's own sentence, once, in the summary of a full run and of a check, and never in the status line."""

from __future__ import annotations

from typing import Any

import f10_support as s
import pytest

from poisson_labs import _scored, words

SAID = {"call_limit": words.call_limit(20), "any_answer": words.ANY_ANSWER}


def saying(scene: s.Scene, more: dict[str, Any]) -> None:
    """Every job of the scene's, had its result this more to say."""
    whole = scene.backend._O26

    def answered(*asked: Any) -> Any:
        held = whole(*asked)
        if isinstance(held.get("result"), dict):
            held["result"] = {**held["result"], **more}
        return held

    scene.backend._O26 = answered


@pytest.mark.parametrize(("tools", "named"), [
    (["refund_payment"], "`refund_payment`"),
    (["refund_payment", "cancel_order"], "`refund_payment` and `cancel_order`"),
    (["a", "[b](http://x)", "<c>"], "`a`, `[b](http://x)` and `<c>`"),
], ids=["one", "two", "names that are Markdown"])
def test_the_summary_says_that_a_rule_on_a_tool_could_not_be_read(tools: list[str], named: str) -> None:
    said = words.summary({"system": "cs-agents", "kind": "baseline", "ending": {"state": "success"}, "rule_unread": _scored.unread(tools)})
    rule = "The rule on" if len(tools) == 1 else "The rules on"
    assert f"\n{rule} {named} could not be read: no tool call of this agent was recorded.\n" in said, said
    assert "could not be read" not in words.summary({"system": "cs-agents", "kind": "baseline", "ending": {"state": "success"}, "rule_unread": None})


@pytest.mark.parametrize("kind", ["baseline", "check"])
@pytest.mark.parametrize("about", ["call_limit", "any_answer", None])
def test_the_summary_says_it(scene: s.Scene, kind: str, about: str | None) -> None:
    saying(scene, {} if about is None else {about: SAID[about]})
    if kind == "baseline":
        scene.runner.dispatch("baseline")
    done = scene.run()
    assert {one: done.summary.count(str(SAID[one])) for one in SAID} == {one: int(one == about) for one in SAID}, done.summary
    assert not [one for one in done.statuses if "horizon" in one["description"] or "no answer" in one["description"]]
