"""What a pull request is told of conversations stopped at the limit on their model calls: the job's
own sentence, once, in the summary of a full run and of a check, and never in the status line."""

from __future__ import annotations

from typing import Any

import f10_support as s
import pytest

from poisson_labs import words

SAID = words.call_limit(20)


def limited(scene: s.Scene, said: str | None) -> None:
    """Every job of the scene's, had its run stopped conversations at the limit."""
    whole = scene.backend._O26

    def answered(*asked: Any) -> Any:
        held = whole(*asked)
        if isinstance(held.get("result"), dict) and said is not None:
            held["result"] = {**held["result"], "call_limit": said}
        return held

    scene.backend._O26 = answered


@pytest.mark.parametrize("kind", ["baseline", "check"])
@pytest.mark.parametrize("said", [SAID, None])
def test_the_summary_says_it(scene: s.Scene, kind: str, said: str | None) -> None:
    limited(scene, said)
    if kind == "baseline":
        scene.runner.dispatch("baseline")
    done = scene.run()
    assert SAID is not None and done.summary.count(SAID) == (1 if said else 0), done.summary
    assert not [one for one in done.statuses if "horizon" in one["description"]]
