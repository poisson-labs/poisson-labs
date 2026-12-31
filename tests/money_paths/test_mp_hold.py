"""What the gateway holds for a call that names no output limit, and what becomes of a call
that does not fit what is left of the cap while other calls of its run are out.

Each test starts the gateway through the build's own entry and speaks its wire itself, against
F11's stand-in provider. The agents here send two and three calls at once, as an agent with
guardrails does.
"""

from __future__ import annotations

import importlib
import json
import threading
import time
from decimal import Decimal
from typing import Any

import pytest

import f11_hosts as hosts
import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"
PRICES = "poisson_labs.tape._prices"
GATEWAY = "poisson_labs.tape._gateway"
#: A model whose answer can cost more than a small cap: 128,000 output tokens at $14 a million.
LARGE = "gpt-5.2"


def gateway(bench: Any, **more: Any) -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), **more)
    bench._sessions.append(session)
    return session


def provider_calls(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith(("/chat/completions", "/messages"))]


def worst(model: str, body: bytes, output: int) -> Decimal:
    prices = importlib.import_module(PRICES)
    return prices.worst_case(len(body), output, prices.price_row(model, provider="openai"), "30m")


def body_of(text: str, model: str = system.MODEL, **more: Any) -> bytes:
    return json.dumps({"model": model, "messages": [{"role": "user", "content": text}], **more}).encode()


class Slow:
    """A provider hook that keeps each call out for a while and counts how many are out at once."""

    def __init__(self, seconds: float = 0.4) -> None:
        self.seconds, self.out, self.most, self._lock = seconds, 0, 0, threading.Lock()

    def __call__(self, got: Any) -> None:
        if not got.route.endswith(("/chat/completions", "/messages")):
            return None
        with self._lock:
            self.out += 1
            self.most = max(self.most, self.out)
        time.sleep(self.seconds)
        with self._lock:
            self.out -= 1
        return None


def at_once(wire: Any, calls: list[dict[str, Any]]) -> list[Any]:
    """Send the calls at the same moment, one thread each, and give their answers in order."""
    answers: list[Any] = [None] * len(calls)
    start = threading.Barrier(len(calls))

    def send(at: int, call: dict[str, Any]) -> None:
        start.wait(10)
        answers[at] = wire.chat(call.pop("ns", "agent"), call.pop("text", f"call {at}"), **call)

    threads = [threading.Thread(target=send, args=(at, dict(call))) for at, call in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    return answers


class Count:
    def __init__(self) -> None:
        self.n = 0

    def __call__(self, *args: Any) -> None:
        self.n += 1


def called(stopped: Count) -> None:
    """Wait for the cap stop, which the gateway calls once its answer is sent, and then for as long
    as a second call would take to come."""
    s.until(lambda: stopped.n)
    time.sleep(0.3)


# ---------------------------------------------------------------- the hold of a call with no output limit

def test_a_call_with_no_output_limit_is_held_at_the_models_maximum_output(bench: Any) -> None:
    """A call that names no output limit is held at its request as input plus the model's own
    maximum output tokens, at the row's dearest rates: an answer that reports no usage counts at
    what was held, and that is the worst case at the row's `max_output_tokens`, not the cap."""
    prices = importlib.import_module(PRICES)
    row = prices.price_row(system.MODEL, provider="openai")
    assert prices.max_output(row) == 32768, row
    bench.provider.usage = lambda got: None
    session = gateway(bench, cap_usd="5.00")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "no limit").status == 200
    expected = worst(system.MODEL, body_of("no limit"), 32768)
    assert Decimal(session.spent_usd) == expected, (session.spent_usd, expected)
    assert expected < Decimal("0.06"), "the hold of one small call is a few cents, not the cap"


def test_every_price_row_names_its_models_maximum_output_and_where_it_was_read(bench: Any) -> None:
    """Each row of the price table carries the model's maximum output tokens with the provider's
    page and the date it was read on, as its prices do."""
    prices = importlib.import_module(PRICES)
    for row in prices.table():
        assert prices.max_output(row) is not None, row.get("model")
        assert str(row.get("max_output_source", "")).startswith("https://"), row.get("model")
        assert hasattr(row.get("max_output_as_of"), "isoformat"), row.get("model")


@pytest.mark.parametrize("limits", [(None, None), (None, None, None), (300, 300, None), (300, None, 4096)])
def test_calls_sent_at_once_all_leave_when_their_holds_fit_together(bench: Any, limits: tuple[int | None, ...]) -> None:
    """An agent that sends two or three calls at once, with and without output limits, under a
    $0.50 cap: every call is answered, because each is held at its own worst case and the holds
    fit the cap together. The tally stays under the cap and the cap stop is not called."""
    slow = Slow()
    bench.provider.fail = slow
    stopped = Count()
    session = gateway(bench, cap_usd="0.50", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    calls = [{} if limit is None else {"max_tokens": limit} for limit in limits]
    answers = at_once(wire, calls)
    assert [a.status for a in answers] == [200] * len(limits), [(a.status, a.body[:120]) for a in answers]
    assert slow.most == len(limits), "the calls did not leave at once"
    assert Decimal(session.spent_usd) < Decimal("0.50") and stopped.n == 0
    assert session.refused_call is None
    assert wire.close().json["capped"] is False


def test_a_one_conversation_smoke_of_an_agent_with_guardrails_finishes_under_its_cap(bench: Any) -> None:
    """One conversation of an agent that sends two guardrail calls and its own call at once,
    turn after turn, none with an output limit, under a $0.50 cap: every call is answered, the
    conversation closes whole and its line is kept."""
    bench.provider.fail = Slow(0.15)
    session = gateway(bench, cap_usd="0.50")
    wire = s.Wire(session)
    wire.open()
    for turn in range(4):
        answers = at_once(wire, [{"text": f"guard a {turn}"}, {"text": f"guard b {turn}"}, {"text": f"agent {turn}"}])
        assert [a.status for a in answers] == [200, 200, 200], (turn, [a.status for a in answers])
    closed = wire.close().json
    assert closed["capped"] is False and closed["calls_by_ns"] == {"agent": 12}, closed
    assert len(bench.ledger()) == 12 and Decimal(session.spent_usd) < Decimal("0.50")


# ---------------------------------------------------------------- a call that does not fit, with others out

def test_a_call_that_does_not_fit_waits_for_the_calls_in_flight_and_then_leaves(bench: Any) -> None:
    """Two calls sent at once, each of whose worst case fits the cap alone and both together do
    not: the second sends nothing while the first is out, is looked at again when the first
    settles at what it really cost, and then leaves. The provider never holds both at once."""
    slow = Slow(0.6)
    bench.provider.fail = slow
    stopped = Count()
    session = gateway(bench, cap_usd="0.01", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    answers = at_once(wire, [{"max_tokens": 4_000}, {"max_tokens": 4_000}])        # each about $0.0064 at worst
    assert sorted(a.status for a in answers) == [200, 200], [(a.status, a.body[:120]) for a in answers]
    assert slow.most == 1, "two calls whose holds pass the cap together were out at once"
    assert len(provider_calls(bench)) == 2 and stopped.n == 0
    assert Decimal(session.spent_usd) <= Decimal("0.01")


def test_a_call_that_still_does_not_fit_with_nothing_in_flight_is_the_cap_stop(bench: Any) -> None:
    """A call that waited for the calls in flight and still does not fit when they have settled
    is refused before it is sent, and the cap stop is called once. Here the first call's answer
    reports no usage, so it counts at all that was held for it."""
    slow = Slow(0.6)
    bench.provider.fail = slow
    bench.provider.usage = lambda got: None
    stopped = Count()
    session = gateway(bench, cap_usd="0.01", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    answers = at_once(wire, [{"max_tokens": 4_000}, {"max_tokens": 4_000}])
    assert sorted(a.status for a in answers) == [200, 402], [(a.status, a.body[:120]) for a in answers]
    assert len(provider_calls(bench)) == 1
    called(stopped)
    assert stopped.n == 1
    assert Decimal(session.spent_usd) <= Decimal("0.01")
    refused = session.refused_call
    assert refused is not None and refused["waited"] is True and refused["output_limit"] == 4_000, refused
    assert (refused["namespace"], refused["model"]) == ("agent", system.MODEL)
    assert Decimal(refused["held_usd"]) > Decimal(refused["left_usd"]) > 0, refused


def test_a_waiting_call_is_refused_at_the_bound(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A call waits for the calls in flight no longer than the gateway's bound, which is the
    longest it waits on a host for one answer. At the bound it is refused, and nothing was sent
    for it."""
    module = importlib.import_module(GATEWAY)
    assert module.WAIT_SECONDS == module.UPSTREAM_SECONDS
    monkeypatch.setattr(module, "WAIT_SECONDS", 0.5)
    gate = threading.Event()
    bench.provider.fail = lambda got: (gate.wait(8), None)[1]
    session = gateway(bench, cap_usd="0.01")
    wire = s.Wire(session)
    wire.open()
    first: list[Any] = []
    thread = threading.Thread(target=lambda: first.append(wire.chat("agent", "first", max_tokens=4_000)))
    thread.start()
    s.until(lambda: len(provider_calls(bench)) == 1)
    began = time.monotonic()
    second = wire.chat("agent", "second", max_tokens=4_000)
    took = time.monotonic() - began
    assert second.status == 402 and 0.4 <= took < 4, (second.status, took)
    assert len(provider_calls(bench)) == 1
    gate.set()
    thread.join(30)
    assert first and first[0].status == 200
    assert session.refused_call is not None and session.refused_call["waited"] is True


# ---------------------------------------------------------------- the cap stays the hard stop

def test_a_call_whose_worst_case_passes_the_whole_cap_is_never_sent(bench: Any) -> None:
    """A call that names no output limit, to a model whose maximum output costs more than the
    whole cap, is refused before it is sent with nothing else in flight: the provider receives
    nothing, nothing is spent, and the session keeps which call it was, its model, what was held
    for it and what was left."""
    stopped = Count()
    session = gateway(bench, cap_usd="0.50", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("agent", "no limit", model=LARGE)
    assert said.status == 402, (said.status, said.body[:200])
    assert provider_calls(bench) == [] and Decimal(session.spent_usd or "0") == 0
    refused = session.refused_call
    assert refused is not None, "the session kept nothing of the call it refused"
    assert (refused["namespace"], refused["model"], refused["output_limit"], refused["max_output_tokens"]) == ("agent", LARGE, None, 128000)
    assert Decimal(refused["held_usd"]) == worst(LARGE, body_of("no limit", LARGE), 128000) > Decimal("0.50")
    assert Decimal(refused["left_usd"]) == Decimal("0.50") and refused["waited"] is False
    called(stopped)
    assert stopped.n == 1
    assert wire.close().json["capped"] is True


def test_calls_that_reach_the_cap_stop_at_it_and_never_pass_it(bench: Any) -> None:
    """A run whose calls truly reach the cap still stops at it: many calls sent at once and one
    after another, none with an output limit, each answer costing a few cents. Calls are
    refused once the cap is reached, the tally never passes the cap, and the ledger's lines sum
    to the tally."""
    bench.provider.fail = Slow(0.05)
    bench.provider.usage = lambda got: {"prompt_tokens": 2000, "completion_tokens": 25000, "total_tokens": 27000}
    stopped = Count()
    session = gateway(bench, cap_usd="0.30", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    statuses: list[int] = []
    for _ in range(6):
        statuses += [a.status for a in at_once(wire, [{}, {}, {}])]
    cap, tally = Decimal("0.30"), Decimal(session.spent_usd)
    assert 402 in statuses and 200 in statuses, statuses
    assert tally <= cap, f"the tally {tally} passed the cap"
    assert s.money_sum([line["cost_usd"] for line in bench.ledger()]) == tally
    assert len(bench.ledger()) == statuses.count(200) == len(provider_calls(bench))
    called(stopped)
    assert stopped.n == 1


def test_a_model_with_no_known_maximum_holds_all_that_is_left(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A model whose price row carries no maximum output keeps the earlier hold: its call with
    no output limit holds all that is left of the cap. An answer with no usage then counts at
    the whole cap, and a second call sent while it is out waits and is refused when it settles."""
    prices = importlib.import_module(PRICES)
    rows = [{key: value for key, value in row.items() if not key.startswith("max_output")} for row in prices.table()]
    monkeypatch.setattr(prices, "table", lambda: [dict(row) for row in rows])
    assert prices.max_output(prices.price_row(system.MODEL)) is None
    slow = Slow(0.6)
    bench.provider.fail = slow
    bench.provider.usage = lambda got: None
    session = gateway(bench, cap_usd="1.00")
    wire = s.Wire(session)
    wire.open()
    answers = at_once(wire, [{"text": "no limit"}, {"text": "no limit either"}])
    assert sorted(a.status for a in answers) == [200, 402], [(a.status, a.body[:120]) for a in answers]
    assert slow.most == 1 and len(provider_calls(bench)) == 1
    assert Decimal(session.spent_usd) == Decimal("1.00"), session.spent_usd


# ---------------------------------------------------------------- a request the host refuses

def test_a_request_the_host_refuses_is_not_billed_and_its_reason_is_kept(bench: Any) -> None:
    """A provider's 400 is not billed: the ledger's line for it holds 0 tokens and $0, and the
    tally does not move. The session keeps the host's own message for the job to say, on one
    line and cut short."""
    reason = "Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead."
    error = json.dumps({"error": {"message": reason + "\n" + "x" * 600, "type": "invalid_request_error"}}).encode()
    bench.provider.fail = lambda got: hosts.Answer(400, chunks=[error]) if got.route.endswith("/chat/completions") else None
    session = gateway(bench, cap_usd="0.50")
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("agent", "hello", model=LARGE, max_tokens=300)
    assert said.status == 400
    line = bench.ledger()[-1]
    assert (line["input_tokens"], line["cached_input_tokens"], line["output_tokens"], line["cost_usd"]) == (0, 0, 0, "0"), line
    assert Decimal(session.spent_usd or "0") == 0
    kept = session.rejected
    assert len(kept) == 1 and (kept[0]["namespace"], kept[0]["model"], kept[0]["status"]) == ("agent", LARGE, 400), kept
    assert kept[0]["message"].startswith(reason) and "\n" not in kept[0]["message"] and len(kept[0]["message"]) <= 300


def test_a_refusal_that_repeats_a_key_keeps_no_message(bench: Any) -> None:
    """A host's message that holds the value of a key the run uses is never kept."""
    environ = bench.environ()
    key = next(value for name, value in environ.items() if name == system.KEY_ENV)
    error = json.dumps({"error": {"message": f"bad request for key {key}"}}).encode()
    bench.provider.fail = lambda got: hosts.Answer(400, chunks=[error]) if got.route.endswith("/chat/completions") else None
    session = gateway(bench, cap_usd="0.50")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "hello", max_tokens=16).status == 400
    assert session.rejected and session.rejected[0]["message"] is None, session.rejected
