"""What the customer was told in each turn is kept with the conversation.

An agent answers some messages with text its own code writes: a fixed line after a refusal, a
receipt after a tool call. No model wrote it, so no span of a model holds it, and the run's record
had nothing of it. A row now keeps what the entry point gave back in each turn, in the order of the
turns, wherever `[capture] content` keeps the text of a conversation, and cut as that text is.
"""

from __future__ import annotations

from typing import Any

import pytest

import f11_support as s
import f11_system as system
from test_f11_harness import OUTCOMES, _customer

FIXED = "Your order is on its way."
RULES = [{"outcome": "matched", "when": "result_contains", "value": "way"}]


def talked(benches: Any, **options: Any) -> dict[str, Any]:
    """One conversation of three turns: the first message answered with a line of the agent's own
    code, then two that its model answers. Gives what the row's record says of it."""
    scenarios = [{"id": "order", "input": f"say {FIXED}", "persona": "keeps-going", "goal": "Get help."}]
    conversation = {"turn_target": "agent.app:turn", "horizon": 3, "simuser_model": system.CUSTOMER_MODEL, "customer_version": 2}
    bench = benches(conversation=conversation, t_unit="turns", horizon=3, scenarios=scenarios, outcomes=OUTCOMES, rules=RULES, **options)
    _customer(bench)
    session = bench.record()
    ran = bench.sweep(session, ["order"])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.errored)
    assert [one["name"] for one in s.spans(ran.row("order"))].count("simulated_user.turn") == 2
    return dict(ran.lab_meta("order"))


@pytest.mark.recorder
def test_each_turns_answer_is_kept_whoever_wrote_it(benches: Any) -> None:
    assert talked(benches)["answers"] == [FIXED, "reply to: And another thing", "reply to: And another thing"]


@pytest.mark.recorder
def test_nothing_of_it_is_kept_where_the_setup_file_keeps_no_text(benches: Any) -> None:
    assert "answers" not in talked(benches, capture={"content": False})


@pytest.mark.recorder
def test_each_is_cut_where_the_setup_file_cuts_a_text(benches: Any) -> None:
    assert talked(benches, capture={"max_observation_bytes": 10})["answers"][0] == FIXED[:10]


def test_a_call_keeps_its_one_answer_in_words(benches: Any) -> None:
    """A dict is no answer in words: what a caller makes of it is the caller's."""
    scenarios = [{"id": "order", "input": f"say {FIXED}"}]
    kept = {}
    for kind in (None, "dict"):
        app = {"result": '{"text": out}'} if kind == "dict" else {}
        bench = benches(scenarios=scenarios, outcomes=OUTCOMES, rules=RULES, result_kind=kind, app=app)
        session = bench.gateway("live")
        ran = bench.sweep(session, ["order"])
        bench.close(session)
        assert ran.code == 0 and not ran.errored, (ran.stderr, ran.errored)
        kept[kind] = ran.lab_meta("order").get("answers")
    assert kept == {None: [FIXED], "dict": None}
