"""`poisson demo`: what step 5 says of the requests recorded runs did not show using the edit.

The comparison runs every request. Step 5 names those not seen, says in how many recorded
conversations, and gives the command that leaves them out. That command is typed in the chat, so
where the demo prints the plan and asks, the plan's line names the same one.

What the command reads of the server's plan is changed here, so that some of the fixture demo's
requests are not seen; `test_kd_demo_flow.py` holds step 5 on the real recording, as served.
"""

from __future__ import annotations

from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

stages = kd.make_fixture()


def seen(names: list[str], conversations: int) -> dict[str, Any]:
    return {"scenarios": names, "conversations": conversations, "first_day": "2026-12-10", "last_day": "2026-12-12"}


@pytest.mark.parametrize(("count", "conversations", "said"), [
    (1, 31, "{0} was not seen to use what the edit touches, in 31 recorded conversations. /plan compare --reached leaves it out."),
    (2, 1240, "{0} and {1} were not seen to use what the edit touches, in 1,240 recorded conversations. /plan compare --reached leaves them out."),
])
def test_step_5_names_the_requests_not_seen_and_the_command_that_leaves_them_out(stages: Any, story_demo: Any, count: int, conversations: int,
                                                                                said: str) -> None:
    stage = stages(story_demo)
    ids = [one["id"] for one in kd.Told(story_demo).scenarios]
    code, shown = stage.run("--no-open", env=stage.env(**stage.alter(kd.PLAN_MADE_AT, not_seen=seen(ids[:count], conversations))))
    assert code == 0, shown.text[-2500:]
    line = f"All {len(ids)} requests run. " + said.format(*ids)
    assert shown.flat(5).count(line) == 1, shown.step(5)
    assert shown.flat().count("not seen") == 1, shown.text


def test_a_plan_the_demo_asks_about_names_the_chats_command_and_not_the_tools(stages: Any, story_demo: Any) -> None:
    """With a cost, the demo prints the plan and asks. The first question is of the baseline,
    which has no such line."""
    stage = stages(story_demo)
    ids = [one["id"] for one in kd.Told(story_demo).scenarios]
    screen = stage.screen("--no-open", env=stage.env(**stage.alter(kd.PLAN_MADE_AT, estimate_usd="0.42", not_seen=seen(ids[:1], 31))))
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    assert "not seen" not in screen.flat
    at = screen.type("y")
    assert screen.until(s.RUN_IT, 180, after=at), screen.text[-2500:]
    screen.type("")
    screen.end(120)
    asked = " ".join(screen.text[at:].split())
    assert asked.count("1 scenario was not seen to reach this change, in 31 conversations recorded 2026-12-10 to 2026-12-12. It is in this plan. "
                       "To leave it out: /plan compare --reached") == 1, asked
    assert "all: false" not in asked
