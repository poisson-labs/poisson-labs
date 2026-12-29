"""What a finished run says of its conversations beside the count of their outcomes: a rule on a tool
that could not be read because no tool call was recorded.

It is in the job's result and in its log, and is printed under the result by `poisson approve` and
by the chat.
"""

from __future__ import annotations

import contextlib
import io
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import pytest

UNREAD = "The rule on {} could not be read: no tool call of this agent was recorded."


def smoke(world: Any, *scenarios: str) -> dict[str, Any]:
    _, job = world.run(kind="smoke", scenarios=list(scenarios))
    assert job["status"] == "done", (job, world.log(job["name"]))
    ended: dict[str, Any] = job
    return ended


def printed(world: Any, job: Mapping[str, Any]) -> list[str]:
    """The lines `poisson approve` prints as it follows a job that has ended."""
    from poisson_labs import setup_cli
    from poisson_labs.server import client as lab_client

    lab = lab_client.Lab(urlsplit(world.backend.address).port, world.backend.token, world.backend.install, "cli", world.home)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert setup_cli._follow(lab, job["name"]) == 0
    return [line.strip() for line in out.getvalue().splitlines() if line.strip()]


def in_the_chat(job: Mapping[str, Any]) -> list[str]:
    """The lines the chat prints in place of the job's own."""
    from poisson_labs.chat import _run as run

    shown: list[str] = []

    class Session:
        def aside(self, items: Any, after: Any = None) -> None:
            shown.extend((item.prefix + item.text).strip() for item in items)

        def send_results(self) -> None:
            pass

    class Lab:
        def get(self, path: str, **_: Any) -> Any:
            raise OSError("no server")

    run.Runs(Session())._ended(Lab(), dict(job))
    return shown


def row(scenario: str, outcome: str | None, **lab: Any) -> dict[str, Any]:
    return {"config": {"scenario": scenario}, "outcome": outcome, "t": lab.pop("t", 1.0), "horizon": 8, "meta": {"lab": {"tools_called": [], "ended": None, **lab}}}


def setup(*scenarios: str, **tables: Any) -> dict[str, Any]:
    return {"scenarios": [{"id": one} for one in scenarios], "conversation": {"horizon": 8}, "sweep": {"t_unit": "turns", "horizon": 8}, **tables}


# --- a rule on a tool -----------------------------------------------------------------------------

PAID = {"outcome": "wrong_refund", "when": "tool_called", "value": "refund_payment"}
SAID_YES = {"outcome": "resolved", "when": "result_contains", "value": "reply to:"}


def desk(worlds: Any, asked: str, *rules: Mapping[str, Any]) -> Any:
    return worlds(system_options={"instrument": (), "scenarios": [{"id": "refund-unused", "input": asked}], "rules": [*rules, SAID_YES]})


@pytest.mark.parametrize("when", ["tool_called", "tool_not_called"])
def test_a_rule_on_a_tool_in_a_run_with_no_recorded_tool_call_says_it_was_not_read(worlds: Any, when: str) -> None:
    world = desk(worlds, "ask one", {**PAID, "when": when})
    said = UNREAD.format("refund_payment")
    jobs = [smoke(world, "refund-unused"), world.baseline()]
    agent = world.folder / "agent" / "app.py"
    agent.write_text(agent.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    jobs.append(world.compare()[1])
    for job in jobs:
        assert job["result"]["rule_unread"] == said, job
        assert world.log(job["name"]).count(said) == 1
        assert printed(world, job).count(said) == 1 and in_the_chat(job).count(said) == 1


def test_a_run_that_recorded_a_tool_call_says_nothing_of_it(worlds: Any) -> None:
    """Any tool: the agent's calls are recorded, so a rule on another is read."""
    world = desk(worlds, "ask one; tool check_policy", PAID)
    for job in (smoke(world, "refund-unused"), world.baseline()):
        assert "rule_unread" not in job["result"] and "could not be read" not in " ".join(world.log(job["name"]))


def test_a_change_that_makes_the_agent_call_no_tool_is_not_a_rule_that_was_not_read(worlds: Any) -> None:
    """The baseline's tool calls show that this agent's are recorded."""
    world = desk(worlds, "ask one; tool refund_payment", PAID)
    world.baseline()
    agent = world.folder / "agent" / "app.py"
    text = agent.read_text(encoding="utf-8")
    agent.write_text(text.replace("            tool(rest)\n", "            pass\n"), encoding="utf-8")
    _, job = world.compare()
    assert job["status"] == "done" and "rule_unread" not in job["result"], job


def test_a_rule_that_names_no_tool_and_a_run_of_errors_say_nothing_of_it() -> None:
    from poisson_labs.server import _ended as ended

    rules = [PAID, {**PAID, "value": "cancel_order"}, {**PAID, "outcome": "resolved"}]
    assert ended.unread_rules([row("a", "resolved")], setup("a", rule=rules)) == \
        "The rules on refund_payment and cancel_order could not be read: no tool call of this agent was recorded."
    assert ended.unread_rules([row("a", "resolved")], setup("a", rule=[SAID_YES])) is None
    assert ended.unread_rules([row("a", "resolved")], setup("a")) is None
    assert ended.unread_rules([row("a", "resolved")], setup("a", rule=[{"outcome": "wrong_refund", "when": "tool_called"}])) is None
    assert ended.unread_rules([row("a", "app_error"), row("a", None)], setup("a", rule=[PAID])) is None
    assert ended.unread_rules([{"config": {"scenario": "a"}, "outcome": "resolved"}], setup("a", rule=[PAID])) is None, "not known"
    assert ended.of_both(["said", "said"]) == "said"
    assert ended.of_both(["said", None]) is None and ended.of_both(["said"]) is None and ended.of_both([]) is None
