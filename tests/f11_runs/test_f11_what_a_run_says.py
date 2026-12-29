"""What a finished run says of its conversations beside the count of their outcomes: which customer
ended how when there are few, the limit on turns that stopped one, and a rule on a tool that could
not be read because no tool call was recorded.

Each is in the job's result and in its log, and is printed under the result by `poisson approve` and
by the chat.
"""

from __future__ import annotations

import contextlib
import io
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

import f11_system as system
import pytest

LIMIT = "stopped at the limit of {} (horizon under [conversation] in poisson.toml)."
UNREAD = "The rule on {} could not be read: no tool call of this agent was recorded."
OUTCOMES = {"success": "resolved", "failure": ["unresolved", "max_turns"], "default": "max_turns"}
#: Who the customer is, and what it writes after the agent's first reply.
WRITES = {"content": "Thanks. [END goal met]", "leaves": "This is useless. [END gave up]", "goes-on": "And another thing"}
RULES = [{"outcome": "resolved", "when": "ended", "value": "goal_met"}, {"outcome": "unresolved", "when": "ended", "value": "gave_up"}]


def customers(worlds: Any, *people: tuple[str, str], horizon: int = 2, version: int = 2) -> Any:
    """A system whose scenarios are these customers, each `(id, who it is)`."""
    scenarios = [{"id": one, "input": "alpha", "persona": who, "goal": "Get help."} for one, who in people]
    conversation = {"turn_target": "agent.app:turn", "horizon": horizon, "simuser_model": system.CUSTOMER_MODEL, "customer_version": version}
    world = worlds(system_options={"instrument": (), "conversation": conversation, "t_unit": "turns", "horizon": horizon, "scenarios": scenarios,
                                   "outcomes": OUTCOMES, "rules": RULES if version == 2 else [{"outcome": "resolved", "when": "turns_at_most", "value": 1}]})

    def say(got: Any) -> str:
        prompt = got.json["messages"][0]["content"]
        if "Who you are: " not in prompt:
            return "reply to: " + got.json["messages"][-1]["content"]
        said = WRITES[prompt.split("Who you are: ", 1)[1].split("\n", 1)[0]]
        return "[DONE]" if version == 1 and "[END" in said else said

    world.provider.say = say
    return world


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


# --- each customer --------------------------------------------------------------------------------


def test_a_first_run_of_several_customers_names_each_with_its_outcome(worlds: Any) -> None:
    world = customers(worlds, ("refund-used", "content"), ("refund-unused", "leaves"), ("change-date", "content"))
    job = smoke(world, "refund-used", "refund-unused", "change-date")
    said = ["refund-used  resolved", "refund-unused  unresolved", "change-date  resolved"]
    assert job["result"]["sentence"] == "2 of 3 conversations ended resolved; 1 of 3 conversations ended unresolved."
    assert job["result"]["each"] == said
    assert [line for line in world.log(job["name"]) if line in said] == said
    for lines in (printed(world, job), in_the_chat(job)):
        assert [line for line in lines if line in said] == said, lines


def row(scenario: str, outcome: str | None, **lab: Any) -> dict[str, Any]:
    return {"config": {"scenario": scenario}, "outcome": outcome, "t": lab.pop("t", 1.0), "horizon": 8, "meta": {"lab": {"tools_called": [], "ended": None, **lab}}}


def setup(*scenarios: str, **tables: Any) -> dict[str, Any]:
    return {"scenarios": [{"id": one} for one in scenarios], "conversation": {"horizon": 8}, "sweep": {"t_unit": "turns", "horizon": 8}, **tables}


def test_from_two_customers_to_ten_are_named_and_one_or_eleven_are_not() -> None:
    from poisson_labs.server import _ended as ended

    many = [f"customer-{n}" for n in range(1, 12)]
    for n in (1, 2, 10, 11):
        lines = ended.one_by_one([row(one, "resolved") for one in reversed(many[:n])], setup(*many))
        assert lines == ([f"{one}  resolved" for one in many[:n]] if n in (2, 10) else []), n


def test_a_customer_with_no_outcome_is_not_given_one_and_one_with_two_conversations_is_counted() -> None:
    from poisson_labs.server import _ended as ended

    rows = [row("a", "resolved"), row("a", "unresolved"), row("b", "resolved"), row("b", "resolved"), row("c", None)]
    assert ended.one_by_one(rows, setup("a", "b", "c")) == ["a  resolved 1 of 2, unresolved 1 of 2", "b  resolved 2 of 2"]
    assert ended.one_by_one(None, setup("a")) == ended.one_by_one([], setup("a")) == []


def test_a_full_run_names_no_customer(worlds: Any) -> None:
    world = customers(worlds, ("refund-used", "content"), ("refund-unused", "leaves"))
    assert "each" not in world.baseline()["result"]


# --- the limit on turns ---------------------------------------------------------------------------


@pytest.mark.parametrize("version", [1, 2])
def test_a_conversation_stopped_at_the_most_turns_says_the_limit_and_its_key(worlds: Any, version: int) -> None:
    world = customers(worlds, ("endless", "goes-on"), ("refund-used", "content"), version=version)
    alone = smoke(world, "endless")
    said = LIMIT.format("2 turns")
    assert alone["result"]["sentence"] == "1 of 1 conversation ended max_turns." and alone["result"]["each"] == [said]
    assert said in world.log(alone["name"]) and said in printed(world, alone) and said in in_the_chat(alone)
    both = smoke(world, "endless", "refund-used")
    assert both["result"]["each"] == [f"endless  max_turns, {said}", "refund-used  resolved"]
    ended = smoke(world, "refund-used")
    assert "each" not in ended["result"] and "horizon" not in " ".join(world.log(ended["name"]))


def test_the_limit_is_said_only_where_it_is_known_to_have_stopped_the_conversation() -> None:
    from poisson_labs.server import _ended as ended

    doc = setup("a")
    assert ended.turn_limit(row("a", "max_turns", ended="turns", t=8.0), doc) == 8
    assert ended.turn_limit(row("a", "max_turns", t=8.0), doc) == 8
    assert ended.turn_limit(row("a", "max_turns", t=7.0), doc) is None
    assert ended.turn_limit(row("a", "resolved", ended="goal_met", t=8.0), doc) is None, "the customer ended it"
    assert ended.turn_limit(row("a", "app_error", t=8.0, error={"type": "ValueError"}), doc) is None, "the agent's error ended it"
    calls = {**doc, "sweep": {"t_unit": "calls", "horizon": 20}}
    assert ended.turn_limit(row("a", "max_turns", t=8.0), calls) is None, "eight calls are not eight turns"
    assert ended.turn_limit(row("a", "max_turns", ended="turns", t=20.0), calls) == 8
    assert ended.turn_limit(row("a", "max_turns", t=8.0), {"sweep": {"t_unit": "calls", "horizon": 8}}) is None


def test_with_more_customers_than_are_named_the_ones_stopped_are_counted() -> None:
    from poisson_labs.server import _ended as ended

    many = [f"customer-{n}" for n in range(1, 12)]
    rows = [row(one, "max_turns" if at < 3 else "resolved", ended="turns" if at < 3 else "goal_met") for at, one in enumerate(many)]
    assert ended.one_by_one(rows, setup(*many)) == ["3 of 11 conversations " + LIMIT.format("8 turns")]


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
