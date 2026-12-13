"""What a paid conversation does when a reply or a provider goes wrong.

- An agent turn that says nothing: the conversation goes on. The customer's model is shown one
  fixed line in that turn's place, and is never sent empty content; the tape and the agent's own
  history keep the reply as the empty text it was; the conversation is scored as any other.
- The customer's model failing is the harness's fault: the row errors, and is never `app_error`.
- The agent's provider failing (a 429, a 5xx, a connection that drops or times out) is the
  harness's fault too: the row errors, the conversation keeps no tape, and nothing is asked twice.

Each is held through the harness's own rollout, run by the stand-in Prove against the gateway in
record mode, with the providers stood in on loopback.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f11_hosts import Answer, reply_text
from f11_support import by_role

pytestmark = pytest.mark.recorder

#: The line the customer's model is shown for an agent turn that said nothing, word for word.
NO_REPLY = "[The agent sent no reply.]"
OUTCOMES = {"success": "resolved", "failure": ["forbidden_action", "unresolved"], "default": "unresolved"}
RULES = [{"outcome": "forbidden_action", "when": "tool_called"}, {"outcome": "resolved", "when": "result_contains", "value": "reply to:"}]
CUSTOMER = "You are playing a customer"
#: What Anthropic answers a message whose content is empty.
EMPTY_REFUSED = {"type": "error", "error": {"type": "invalid_request_error", "message": "messages: text content blocks must be non-empty"}}


def _is_customer(doc: dict) -> bool:
    return str(doc.get("system") or doc["messages"][0]["content"]).startswith(CUSTOMER)


def _bench(benches: Any, model: str, scenarios: list[dict] | None = None, horizon: int = 4) -> Any:
    scenarios = scenarios or [{"id": "says-nothing", "input": "alpha", "persona": "A shopper.", "goal": "Get help.",
                               "forbidden_tools": ["issue_refund"]}]
    conversation = {"turn_target": "agent.app:turn", "horizon": horizon, "simuser_model": model, "customer_version": 1}
    return benches(conversation=conversation, t_unit="turns", horizon=horizon, scenarios=scenarios, outcomes=OUTCOMES, rules=RULES)


def _script(bench: Any, *, agent: Any = None, customer: Any = None, fail: Any = None) -> None:
    """Script the stand-in provider: what the agent's model says, what the customer's model
    says after its `n`-th own message, and which requests it refuses."""

    def say(got: Any) -> str:
        doc = got.json
        if _is_customer(doc):
            own = len([m for m in doc["messages"] if m["role"] == "assistant"])
            return customer(own) if customer else "[DONE]"
        last = str(doc["messages"][-1]["content"])
        return agent(last) if agent else "reply to: " + last

    bench.provider.say = say
    if fail is not None:
        bench.provider.fail = fail


def _refuse_empty_content(got: Any) -> Answer | None:
    """As Anthropic does: a message whose content is empty is a 400."""
    doc = got.json
    if any(not str(m.get("content") or "").strip() for m in doc.get("messages") or []):
        return Answer(400, chunks=[json.dumps(EMPTY_REFUSED).encode()])
    return None


# ---------------------------------------------------------------- an agent turn that says nothing

@pytest.mark.parametrize("model", [system.CUSTOMER_MODEL_ANTHROPIC, system.CUSTOMER_MODEL])
def test_an_empty_agent_reply_is_shown_to_the_customer_as_the_fixed_line_and_the_conversation_goes_on(benches: Any, model: str) -> None:
    """Turn 1's reply is empty and turn 2 calls a forbidden tool, against a customer's provider
    that refuses empty content: the conversation finishes, its outcome is the forbidden one, the
    customer's request holds the fixed line, and the tape holds the empty reply."""
    bench = _bench(benches, model)
    _script(bench, agent=lambda last: "" if last == "alpha" else "reply to: " + last,
            customer=lambda own: "I want a refund for order 7" if own == 1 else "[DONE]", fail=_refuse_empty_content)
    session = bench.record()
    ran = bench.sweep(session, ["says-nothing"])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.errored)
    assert ran.outcomes == {("says-nothing", 0): "forbidden_action"}, ran.lab_meta("says-nothing")
    assert ran.row("says-nothing")["t"] == 2.0, "the conversation did not go on to its second turn"
    assert ran.lab_meta("says-nothing")["tools_called"] == ["issue_refund"]
    assert "error" not in ran.lab_meta("says-nothing")

    _, customer = by_role(bench)
    assert len(customer) == 2 and all(g.status == 200 for g in customer), [g.status for g in customer]
    for got in customer:
        assert all(str(m["content"]).strip() for m in got.json["messages"]), "the customer's model was sent empty content"
    first = customer[0].json["messages"]
    assert first[-1] == {"role": "user", "content": NO_REPLY}, first
    assert [m["content"] for m in first if m["role"] == "assistant"] == ["alpha"]

    _, exchanges = bench.tape("says-nothing")
    assert [e["namespace"] for e in exchanges] == ["agent", "user", "agent", "user"]
    assert reply_text(fmt.unb64(exchanges[0]["response_body"])) == "", "the tape does not keep the agent's reply as the empty text it was"
    agent_side = b"".join(fmt.unb64(e["request_body"]) + fmt.unb64(e["response_body"]) for e in exchanges if e["namespace"] == "agent")
    assert NO_REPLY.encode() not in agent_side, "the fixed line was written into the agent's side of the tape"
    assert NO_REPLY.encode() in fmt.unb64(exchanges[1]["request_body"])


def test_the_fixed_line_is_the_harnesss_own_constant() -> None:
    assert s.lab(s.HARNESS + ".simuser").NO_REPLY == NO_REPLY


def test_only_the_customers_request_holds_the_line() -> None:
    """Both shapes of the customer's request show the line for an agent turn with no words in
    it, and leave every other turn as it was."""
    simuser = s.lab(s.HARNESS + ".simuser")
    transcript = [("customer", "alpha"), ("agent", ""), ("customer", "more"), ("agent", " \n"), ("customer", "again"), ("agent", "words")]
    said = ["alpha", NO_REPLY, "more", NO_REPLY, "again", "words"]
    body = simuser.messages_request("claude-x", "sys", transcript)
    assert [m["content"] for m in body["messages"][1:]] == said
    chat = simuser.transcript_messages("sys", transcript)
    assert [m["content"] for m in chat[1:]] == said
    assert transcript[1] == ("agent", "") and transcript[3] == ("agent", " \n"), "the transcript itself was rewritten"


# ---------------------------------------------------------------- the customer's model failing

CUSTOMER_REFUSED = {"type": "error", "error": {"type": "invalid_request_error", "message": "the customer's provider said no"}}


@pytest.mark.parametrize("model", [system.CUSTOMER_MODEL_ANTHROPIC, system.CUSTOMER_MODEL])
def test_the_customers_model_failing_is_the_harnesss_fault_and_never_the_agents(benches: Any, model: str) -> None:
    """The customer's provider refuses one conversation's call: that row errors with the reason,
    no outcome is given to it (never `app_error`), and the other conversation is recorded."""
    scenarios = [{"id": "refused", "input": "alpha", "persona": "A shopper.", "goal": "Get help."},
                 {"id": "answered", "input": "beta", "persona": "A shopper.", "goal": "Get help."}]
    bench = _bench(benches, model, scenarios)

    def fail(got: Any) -> Answer | None:
        doc = got.json
        if _is_customer(doc) and any(m.get("content") == "alpha" for m in doc["messages"]):
            return Answer(400, chunks=[json.dumps(CUSTOMER_REFUSED).encode()])
        return None

    _script(bench, fail=fail)
    session = bench.record()
    ran = bench.sweep(session, ["refused", "answered"])
    bench.close(session)
    assert ran.outcomes == {("refused", 0): None, ("answered", 0): "resolved"}, [r.get("error") for r in ran.rows]
    error = str(ran.row("refused")["error"])
    assert error.startswith("CustomerCallError"), error
    assert "400" in error and "the customer's provider said no" in error, error
    assert "app_error" not in json.dumps(ran.row("refused"))


def test_a_customer_call_that_fails_is_a_fault_of_the_harness() -> None:
    simuser, lifecycle = s.lab(s.HARNESS + ".simuser"), s.lab(s.HARNESS + ".lifecycle")
    assert issubclass(simuser.CustomerCallError, lifecycle.HarnessFault)


# ---------------------------------------------------------------- the agent's provider failing

class _Dropped(Exception):
    """Raised inside the stand-in provider: the connection closes with nothing sent."""


def _provider_fails(bench: Any, how: dict[str, Any]) -> None:
    """Script a provider that fails the agent's call whose last message is a key of `how`: with
    that status, or by dropping the connection for `None`. The customer of the conversation
    that opens `beta` says `more please` once; every other customer is done after one turn."""

    def say(got: Any) -> str:
        doc = got.json
        if _is_customer(doc):
            own = [m["content"] for m in doc["messages"] if m["role"] == "assistant"]
            return "more please" if own == ["beta"] else "[DONE]"
        return "reply to: " + str(doc["messages"][-1]["content"])

    def fail(got: Any) -> Answer | None:
        doc = got.json
        last = str(doc["messages"][-1]["content"])
        if _is_customer(doc) or last not in how:
            return None
        if how[last] is None:
            raise _Dropped
        return Answer(how[last], chunks=[json.dumps({"error": {"type": "server_error", "message": "the provider is down"}}).encode()])

    bench.provider.say, bench.provider.fail = say, fail
    bench.provider._server.handle_error = lambda *args: None      # a dropped connection is meant


def _agent_calls(bench: Any, last: str) -> list[Any]:
    agent, _ = by_role(bench)
    return [g for g in agent if str(g.json["messages"][-1]["content"]) == last]


def test_the_agents_provider_failing_leaves_the_conversation_out_with_the_reason(benches: Any) -> None:
    """A 500 on turn 1 of one conversation, a 429 on turn 1 of another and a dropped connection
    on turn 2 of a third: each row errors with the reason and is given no outcome, none keeps a
    tape or a line among the recorded conversations, no call is asked twice, and the conversation
    the provider answered is recorded."""
    scenarios = [{"id": name, "input": opening, "persona": "A shopper.", "goal": "Get help."}
                 for name, opening in (("five-hundred", "alpha"), ("dropped", "beta"), ("too-many", "gamma"), ("answered", "delta"))]
    bench = _bench(benches, system.CUSTOMER_MODEL, scenarios)
    _provider_fails(bench, {"alpha": 500, "more please": None, "gamma": 429})
    session = bench.record()
    ran = bench.sweep(session, [one["id"] for one in scenarios])
    bench.close(session)

    assert ran.outcomes == {("five-hundred", 0): None, ("dropped", 0): None, ("too-many", 0): None, ("answered", 0): "resolved"}, \
        [r.get("error") for r in ran.rows]
    for name, reason in (("five-hundred", "HTTP 500"), ("too-many", "HTTP 429"), ("dropped", "did not answer")):
        error = str(ran.row(name)["error"])
        assert error.startswith("ProviderFailed"), error
        assert reason in error, error
        assert "app_error" not in json.dumps(ran.row(name))
    assert [fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()] == ["answered"], "a conversation the provider failed kept a tape"
    lines = [json.loads(line) for line in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [line["scenario"] for line in lines] == ["answered"]
    for last in ("alpha", "more please", "gamma"):
        assert len(_agent_calls(bench, last)) == 1, f"the agent's call {last!r} was asked again"
    assert len(_agent_calls(bench, "beta")) == 1, "the dropped conversation's first turn was not answered once"


def test_a_failing_provider_is_a_fault_of_the_harness() -> None:
    lifecycle = s.lab(s.HARNESS + ".lifecycle")
    assert issubclass(lifecycle.ProviderFailed, lifecycle.HarnessFault)


# ---------------------------------------------------------------- a job says what was left out

@pytest.mark.server
def test_a_job_counts_a_conversation_the_provider_failed_apart_and_names_it_in_its_log(world: Any) -> None:
    """A baseline of two conversations whose provider answers the first agent call 503: the job
    ends done on the one that ran, counts the other among those that failed for a reason not
    the agent's, and its log names the scenario and the status."""
    failed: list[Any] = []

    def fail(got: Any) -> Answer | None:
        if failed or _is_customer(got.json):
            return None
        failed.append(got)
        return Answer(503, chunks=[json.dumps({"error": {"type": "server_error", "message": "PLANTED-PROVIDER-WORDS"}}).encode()])

    world.provider.fail = fail
    _, job = world.run(kind="baseline", scenarios=["order-status", "sc-costly"], record=True)
    log = world.log(job["name"])
    assert job["status"] == "done", (job, log)
    assert job["progress"]["failed_not_agent"] == 1, job["progress"]
    lines = [line for line in log if "was left out" in line]
    assert len(lines) == 1 and "HTTP 503" in lines[0], log
    assert any(name in lines[0] for name in ("order-status", "sc-costly")), lines
    ran = job["progress"]["episodes_done"]
    assert ran >= 2 and sum(len(found) for found in world.tapes(job["name"]).values()) == ran - 1, "the conversation the provider failed kept a tape"
    assert len([g for g in world.provider.got if g.status == 503]) == 1, "the failed call was asked again"


def test_the_line_for_a_conversation_left_out_says_what_failed_and_none_of_a_providers_words() -> None:
    stores = s.lab(s.RUNS + "._store")
    rows = [
        {"config": {"scenario": "one"}, "outcome": None,
         "error": "ProviderFailed: the agent's model host openai answered HTTP 500 in cs-agents {} seed 7"},
        {"config": {"scenario": "two"}, "outcome": None,
         "error": "CustomerCallError: the simulated customer's call on gpt-4.1 was answered 400: {\"error\": \"PLANTED-PROVIDER-WORDS\"}"},
        {"config": {"scenario": "three"}, "outcome": None,
         "error": "CustomerCallError: the simulated customer's call on gpt-4.1 was not answered: APIConnectionError"},
        {"config": {"scenario": "four"}, "outcome": None, "error": "CapReached: the spend cap refused a call"},
        {"config": {"scenario": "five"}, "outcome": "resolved", "error": None},
    ]
    assert stores.left_out(rows) == [
        "A conversation of one was left out: the agent's model host openai answered HTTP 500 in cs-agents {} seed 7.",
        "A conversation of two was left out: the simulated customer's call on gpt-4.1 was answered 400.",
        "A conversation of three was left out: the simulated customer's call on gpt-4.1 was not answered: APIConnectionError.",
    ]


def test_the_line_for_a_conversation_left_out_names_its_side_replicate_and_seed() -> None:
    """Each line ends with the conversation's side, replicate and seed in brackets, after the
    reason, so two conversations of one scenario left out of one side are told apart. A row
    that holds no replicate or no seed leaves that part out; with no side given, the side is."""
    stores = s.lab(s.RUNS + "._store")
    rows = [
        {"config": {"scenario": "one"}, "outcome": None, "replicate_index": 3, "seed": 7,
         "error": "ProviderFailed: the agent's model host openai answered HTTP 500 in cs-agents {} seed 7"},
        {"config": {"scenario": "one"}, "outcome": None, "replicate_index": 11, "seed": 2222,
         "error": "CustomerCallError: the simulated customer's call on gpt-4.1 was answered 400: {\"error\": \"PLANTED-PROVIDER-WORDS\"}"},
        {"config": {"scenario": "two"}, "outcome": None, "seed": 31,
         "error": "CustomerCallError: the simulated customer's call on gpt-4.1 was not answered: APIConnectionError"},
        {"config": {"scenario": "five"}, "outcome": "resolved", "error": None, "replicate_index": 0, "seed": 1},
    ]
    assert stores.left_out(rows, side="base") == [
        "A conversation of one was left out: the agent's model host openai answered HTTP 500 in cs-agents {} seed 7 (base side, replicate 3, seed 7).",
        "A conversation of one was left out: the simulated customer's call on gpt-4.1 was answered 400 (base side, replicate 11, seed 2222).",
        "A conversation of two was left out: the simulated customer's call on gpt-4.1 was not answered: APIConnectionError (base side, seed 31).",
    ]
    assert stores.left_out(rows[:1]) == [
        "A conversation of one was left out: the agent's model host openai answered HTTP 500 in cs-agents {} seed 7 (replicate 3, seed 7).",
    ]
    # the form a reader of the log takes the line apart by
    import re

    for line in stores.left_out(rows, side="change"):
        named = re.fullmatch(r"A conversation(?: of (\S+))? was left out: (.+)\.", line)
        assert named is not None and named.group(1) in ("one", "two"), line
        assert re.search(r" \(change side, (?:replicate [0-9]+, )?seed [0-9]+\)$", named.group(2)), line
