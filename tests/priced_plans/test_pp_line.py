"""PP.1 to PP.5: what the gateway writes for each conversation it closes.

A job's `conversations.jsonl` holds one line a conversation. Beside `side`, `scenario`,
`config_hash`, `seed` and `calls`, a line says which models the conversation ran on, which
scenario definition it ran, which commit it read and when it closed: what a later plan needs to
know whether the line still measures what the plan would run.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import f11_support as s
import f11_system as system
import pp_support as pp
from f11_hosts import LocalServer

SHOPPER = [{"id": "order-status", "input": "Hello", "persona": "A shopper.", "goal": "Help."}]
EXTRAS = s.STANDINS / "extras"


def judge(model: str) -> dict:
    return {"outcome": "wrong_refund", "when": "metric", "adapter": "deepeval", "metric": "agent.metrics:Scored", "model": model,
            "cut": 0.5, "below": True}


def test_pp_1_a_live_conversation_writes_one_line_with_the_six_new_keys(pair: Any) -> None:
    """PP.1: a conversation closed in `live` mode writes one line that keeps the five keys it
    had and gains `agent_model`, `user_model`, `judge_model`, `scenario_sha256`, `commit` and
    `at`. A call-shaped system has no customer (`user_model` null); with no judge rule
    `judge_model` is the empty list; `commit` is the commit the run read; `at` is UTC to the
    second."""
    began = datetime.now(timezone.utc) - timedelta(seconds=2)
    job = pp.smoke(pair, pp.A, pp.B)
    held = pp.lines(pair, job["name"])
    assert sorted(line["scenario"] for line in held) == sorted([pp.A, pp.B]), "not one line a conversation"
    for line in held:
        assert set(pp.OLD_KEYS) | set(pp.LINE_KEYS) <= set(line), sorted(line)
        assert line["agent_model"] == system.MODEL
        assert line["user_model"] is None and line["judge_model"] == []
        assert pp.HEX64.match(line["scenario_sha256"]), line["scenario_sha256"]
        assert line["commit"] == pair.git("rev-parse", "HEAD")
        assert pp.AT.match(line["at"]), line["at"]
        for call in line["calls"]:
            assert {"namespace", "model", "usage"} <= set(call)
    a, b = pp.the_line(pair, job["name"], pp.A), pp.the_line(pair, job["name"], pp.B)
    assert a["scenario_sha256"] != b["scenario_sha256"], "two scenarios with one digest"
    plan_time = pp.parse(pair.planned(kind="smoke")["created_at"])
    ended = datetime.now(timezone.utc) + timedelta(seconds=2)
    for line in held:                                        # the close's time: the wall clock's, or the server's own clock
        at = pp.parse(line["at"])
        assert began <= at <= ended or abs(at - plan_time) < timedelta(minutes=10), line["at"]


def test_pp_1_a_recorded_conversation_writes_the_same_line(pair: Any) -> None:
    """PP.1: `record` mode writes the line as `live` does."""
    pp.smoke(pair, pp.A, pp.B)
    plan = pair.planned(kind="baseline", record=True)
    assert plan["ready"] is True, plan["not_ready"]
    job = pp.ended(pair, plan)
    assert job["status"] == "done" and pair.tapes(job["name"]), pair.log(job["name"])
    held = pp.lines(pair, job["name"])
    assert len(held) == 4
    for line in held:
        assert set(pp.OLD_KEYS) | set(pp.LINE_KEYS) <= set(line), sorted(line)
        assert line["agent_model"] == system.MODEL and pp.AT.match(line["at"]) and pp.HEX64.match(line["scenario_sha256"])


def test_pp_1_the_customers_model_and_the_judges_models_are_the_setups(worlds: Any, monkeypatch: Any) -> None:
    """PP.1: `user_model` is the simulated customer's model as the setup names it, and
    `judge_model` the models the setup's rules name: each once, sorted."""
    monkeypatch.syspath_prepend(str(EXTRAS))
    monkeypatch.setenv("PYTHONPATH", str(EXTRAS) + ":" + __import__("os").environ.get("PYTHONPATH", ""))
    rules = [judge(system.MODEL), judge(system.CUSTOMER_MODEL), judge(system.MODEL), *system.default_rules()]
    world = worlds(system_options={**pp.CONVERSATION, "scenarios": SHOPPER, "rules": rules})
    world.provider.say = lambda got: "0.9"
    job = pp.smoke(world)
    line = pp.the_line(world, job["name"])
    assert line["user_model"] == system.CUSTOMER_MODEL
    assert line["judge_model"] == sorted({system.MODEL, system.CUSTOMER_MODEL})
    assert line["agent_model"] == system.MODEL
    assert {call["namespace"] for call in line["calls"]} >= {"agent"}


def test_pp_1_a_folder_that_is_no_checkout_gives_a_null_commit(worlds: Any) -> None:
    """PP.1: where the code folder is no git checkout the line's `commit` is null, and such a
    line still measures: its basis says `commit none`."""
    world = worlds(checkout=False, system_options={"scenarios": pp.scenarios(pp.A)})
    job = pp.smoke(world)
    assert pp.the_line(world, job["name"])["commit"] is None
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True, plan["not_ready"]
    found = pp.BASIS.match(plan["estimate_source"])
    assert found and found.group(3) == "none", plan["estimate_source"]
    assert plan["measure"]["costliest"]["commit"] is None


def test_pp_2_under_a_model_arm_the_agents_model_is_the_arms(pair: Any) -> None:
    """PP.2: `agent_model` is the model the conversation's agent ran on: under a `model` arm
    the arm's model, not the setup's."""
    job = pp.smoke(pair, pp.A, arm={"kind": "model", "model": system.CUSTOMER_MODEL})
    line = pp.the_line(pair, job["name"])
    assert line["agent_model"] == system.CUSTOMER_MODEL != system.MODEL
    assert {call["model"] for call in line["calls"] if call["namespace"] == "agent"} == {system.CUSTOMER_MODEL}
    assert pp.the_line(pair, pp.smoke(pair, pp.A)["name"])["agent_model"] == system.MODEL


def test_pp_3_only_a_local_arms_agent_calls_are_marked_local(worlds: Any) -> None:
    """PP.3: an `agent` call a `local` arm sent to the local server carries `"local": true`.
    The customer's calls of the same conversation do not, and no call of another arm does."""
    local = LocalServer("llama3.2:latest")
    try:
        world = worlds(environ={"OLLAMA_HOST": f"127.0.0.1:{local.port}"}, system_options={**pp.CONVERSATION, "scenarios": SHOPPER})
        job = pp.smoke(world, arm={"kind": "local", "model": "llama3.2:latest"})
        line = pp.the_line(world, job["name"])
        assert line["agent_model"] == "llama3.2:latest"
        agent = [call for call in line["calls"] if call["namespace"] == "agent"]
        others = [call for call in line["calls"] if call["namespace"] != "agent"]
        assert agent and others, line["calls"]
        assert all(call.get("local") is True for call in agent), agent
        assert not [call for call in others if "local" in call], others
        plain = pp.the_line(world, pp.smoke(world)["name"])
        assert not [call for call in plain["calls"] if "local" in call], plain["calls"]
    finally:
        local.close()


def test_pp_4_replay_writes_no_line(pair: Any) -> None:
    """PP.4: a run on recorded replies writes no line: it measures nothing, and its plan
    carries no measure."""
    pp.smoke(pair, pp.A, pp.B)
    recorded = pp.ended(pair, pair.planned(kind="baseline", record=True))
    assert recorded["status"] == "done", pair.log(recorded["name"])
    plan = pair.planned(kind="compare", arm={"kind": "replay"}, recording=recorded["name"], scenarios=[pp.A])
    assert plan["ready"] is True and plan["measure"] is None, (plan["not_ready"], plan["measure"])
    job = pp.ended(pair, plan)
    assert job["status"] == "done", pair.log(job["name"])
    assert pp.lines(pair, job["name"]) == []


def test_pp_4_a_capped_conversation_writes_no_line(pair: Any, monkeypatch: Any) -> None:
    """PP.4: a conversation the cap stopped writes no line. One that ended before the cap was
    reached keeps its line. (The agent's model is one with no known maximum output, so its
    calls leave under a cap of three calls' cost.)"""
    pp.no_known_maximum(monkeypatch)
    cap = pp.call_usd({"model": system.MODEL, "usage": pp.usage(1000, 200)}) * 3      # the first conversation, and two calls of the second's three
    plan = pair.planned(kind="smoke", scenarios=[pp.A, pp.B], cap_usd=str(cap))
    assert plan["ready"] is True, plan["not_ready"]
    job = pp.ended(pair, plan)
    assert (job["status"], job["stop_reason"]) == ("stopped", "cap"), (job, pair.log(job["name"]))
    assert [line["scenario"] for line in pp.lines(pair, job["name"])] == [pp.A]


def test_pp_5_a_line_holds_no_text_no_key_and_no_path(worlds: Any) -> None:
    """PP.5: a line holds token counts and names of models, never what was said, a key's value
    or a path of this machine."""
    world = worlds(system_options={**pp.CONVERSATION, "scenarios": SHOPPER})
    job = pp.smoke(world)
    text = pp.lines_file(world, job["name"]).read_text(encoding="utf-8")
    assert text.strip()
    for key in world.keys.values():
        assert key not in text, "a key's value is in a line"
    for path in (str(world.folder), str(world.home), str(world.tmp), str(world.tools.store)):
        assert path not in text, "a path is in a line"
    for said in ("reply to:", "Hello", "A shopper.", "Help.", system.PROMPT, system.HEADER_MARKER):
        assert said not in text, f"text is in a line: {said}"
