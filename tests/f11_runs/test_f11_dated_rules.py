"""An outcome rule of the system's own reads the conversation's day, not the machine's.

`[pin] date_symbols` names the functions the agent asks what day it is, and they answer the
conversation's own date while it runs. A `custom` rule that asks one of them is judging that
conversation, so it gets that date too: when the conversation is recorded, and when the
recording is replayed on any later day. Once the conversation is judged, the function is the
agent's own again.
"""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.unit

DAY = "2026-10-01"
CLOCK = f'''"""The shop's clock, and two rules that ask it the day."""
import json
import os


def today():
    return "the machine's day"


def asked_in(what):
    with open(os.environ["F11_SEEN"], "a", encoding="utf-8") as f:
        f.write(json.dumps({{"what": what, "day": today()}}) + "\\n")


def in_time(sample):
    asked_in("rule")
    return today() == "{DAY}"


def breaks(sample):
    asked_in("rule")
    raise RuntimeError("the rule broke")
'''
OUTCOMES = {"success": "in_time", "failure": ["late"], "default": "late"}


def dated(benches: Any, rule: str) -> Any:
    bench = benches(pin={"date": DAY, "date_symbols": ["agent.clock:today"]}, outcomes=OUTCOMES,
                    rules=[{"outcome": "in_time", "when": "custom", "target": f"agent.clock:{rule}"}])
    (bench.folder / "agent" / "clock.py").write_text(CLOCK, encoding="utf-8")
    return bench


def test_f11_a_dated_rule_replayed_on_another_day_reads_the_conversations_day(benches: Any) -> None:
    bench = dated(benches, "in_time")
    session = bench.record()
    recorded = bench.sweep(session, ["order-status"])
    bench.close(session)
    assert recorded.code == 0 and not recorded.errored, (recorded.stderr, recorded.errored)
    replay = bench.gateway("replay")
    again = bench.sweep(replay, ["order-status"], pair_with=recorded.run_id, name="again")
    bench.close(replay)
    assert again.code == 0 and not again.errored, (again.stderr, again.errored)
    for ran in (recorded, again):
        assert ran.held("rule") and {one["day"] for one in ran.held("rule")} == {DAY}, ran.held("rule")
        assert set(ran.outcomes.values()) == {"in_time"}, ran.outcomes


def test_f11_the_agents_clock_is_its_own_again_once_a_conversation_is_judged(benches: Any) -> None:
    """Also when the rule raised: the next conversation finds the clock as the agent has it."""
    bench = dated(benches, "breaks")
    wrapped = bench.folder / "agent" / "app.py"
    wrapped.write_text(wrapped.read_text(encoding="utf-8").replace(
        "def held():\n", "def held():\n    import atexit\n    from agent import clock\n    atexit.register(clock.asked_in, \"after\")\n", 1), encoding="utf-8")
    session = bench.gateway("live")
    ran = bench.sweep(session, ["order-status"])
    bench.close(session)
    assert len(ran.errored) == 1, ran.rows
    assert [one["day"] for one in ran.held("rule")] == [DAY]
    assert {one["day"] for one in ran.held("after")} == {"the machine's day"}, ran.held("after")
