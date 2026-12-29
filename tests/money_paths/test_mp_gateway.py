"""The gateway holds the cap before each call, at zero, and for the call that reaches it.

MPT.1 to MPT.9. Each test starts the gateway through the build's own entry and speaks its wire
itself, against F11's stand-in provider.
"""

from __future__ import annotations

import json
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"


def gateway(bench: Any, mode: str = "live", **more: Any) -> Any:
    """One side's gateway on the bench, with the bench's environment, through the build's entry."""
    session = s.lab(TAPE).gateway(mode=mode, folder=bench.job, side="new", environ=bench.environ(), **more)
    bench._sessions.append(session)
    return session


def calls_to_provider(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith(("/chat/completions", "/messages"))]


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


# ---------------------------------------------------------------- MPT.1: the seam's cap

@pytest.mark.parametrize("bad", [None, "Infinity", "NaN", "-1", "-0.01", "lots"])
@pytest.mark.parametrize("mode", ["live", "record"])
def test_mpt_1_a_gateway_that_can_spend_takes_only_a_finite_money_cap(bench: Any, mode: str, bad: Any) -> None:
    """MPT.1: in a mode that can spend, `cap_usd` of None, Infinity, NaN, a negative or a word is
    refused with ValueError before anything listens; a cap of "0" and "1.50" are taken."""
    with pytest.raises(ValueError):
        gateway(bench, mode, cap_usd=bad)
    for good in ("0", "1.50"):
        session = gateway(bench, mode, cap_usd=good)
        bench.close(session)


def test_mpt_1_the_recorder_seam_takes_no_missing_cap(bench: Any) -> None:
    """MPT.1: the recorder seam a fix job and a pin job reach the gateway by refuses a recording
    with no cap, as the gateway does."""
    with pytest.raises(ValueError):
        bench.record(cap_usd=None)


# ---------------------------------------------------------------- MPT.2: a zero cap is the cap stop

def test_mpt_2_a_zero_cap_refuses_the_first_call_and_calls_the_cap_stop(bench: Any) -> None:
    """MPT.2: with a cap of "0" the first model call is refused (402), nothing reaches the
    provider, and the gateway calls `on_cap` once, so the job ends stopped at its cap, never
    failed."""
    stopped = Count()
    session = gateway(bench, cap_usd="0", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("agent", "hello", max_tokens=16)
    assert said.status == 402, (said.status, said.body[:200])
    assert calls_to_provider(bench) == []
    called(stopped)
    assert stopped.n == 1, "a refusal at the cap did not call the cap stop"


# ---------------------------------------------------------------- MPT.3: reserved before sending

def test_mpt_3_a_call_whose_worst_case_would_pass_the_cap_is_refused_before_it_leaves(bench: Any) -> None:
    """MPT.3: a call whose own output limit, priced at the table's rate, would pass what is left
    of the cap is refused before it is sent: the provider receives nothing and nothing is spent."""
    session = gateway(bench, cap_usd="0.01")
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("agent", "hello", max_tokens=100_000)        # 100,000 tokens out at $1.60 a million: $0.16
    assert said.status == 402, (said.status, said.body[:200])
    assert calls_to_provider(bench) == []
    assert Decimal(str(session.spent_usd or "0")) == 0


def test_mpt_3_two_calls_at_once_cannot_both_pass_the_cap(bench: Any) -> None:
    """MPT.3: two calls sent at once, each of whose worst case fits under the cap alone and both
    together do not: one is forwarded and the other sends nothing while the first's worst case
    is held. The second is looked at again when the first has its answer and then leaves, so
    the provider never holds both at once and the tally stays under the cap."""
    gate = threading.Event()

    def slow(got: Any) -> None:
        gate.wait(5)
        return None

    bench.provider.fail = slow
    session = gateway(bench, cap_usd="0.01")
    wire = s.Wire(session)
    wire.open()
    answers: list[Any] = []

    def send() -> None:
        answers.append(wire.chat("agent", "hello", max_tokens=4_000))     # each about $0.0064 at worst

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    time.sleep(1.0)
    assert len(calls_to_provider(bench)) == 1 and answers == [], "both calls left while their worst cases passed the cap together"
    gate.set()
    for thread in threads:
        thread.join(30)
    statuses = sorted(a.status for a in answers)
    assert statuses == [200, 200], statuses
    assert len(calls_to_provider(bench)) == 2
    assert Decimal(str(session.spent_usd)) <= Decimal("0.01")


def test_mpt_3_a_call_with_no_output_limit_runs_alone(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """MPT.3: a call naming no output limit, to a model whose maximum output is not known,
    reserves all that is left of the cap, so a second call sent while it is in flight is not
    sent. The second waits for the first and is refused when the first, whose answer reports no
    usage, has counted at all that was held."""
    import importlib

    prices = importlib.import_module("poisson_labs.tape._prices")
    rows = [{key: value for key, value in row.items() if not key.startswith("max_output")} for row in prices.table()]
    monkeypatch.setattr(prices, "table", lambda: [dict(row) for row in rows])
    gate = threading.Event()
    bench.provider.fail = lambda got: (gate.wait(5), None)[1]
    bench.provider.usage = lambda got: None
    session = gateway(bench, cap_usd="1.00")
    wire = s.Wire(session)
    wire.open()
    first: list[Any] = []
    thread = threading.Thread(target=lambda: first.append(wire.chat("agent", "no limit")))
    thread.start()
    time.sleep(0.8)
    second: list[Any] = []
    other = threading.Thread(target=lambda: second.append(wire.chat("agent", "small", max_tokens=8)))
    other.start()
    time.sleep(0.8)
    assert len(calls_to_provider(bench)) == 1 and second == [], "a second call left while the first held all that was left"
    gate.set()
    thread.join(30)
    other.join(30)
    assert first and first[0].status == 200
    assert second and second[0].status == 402, second[0].status
    assert len(calls_to_provider(bench)) == 1


# ---------------------------------------------------------------- MPT.4: usage on every streamed call

def test_mpt_4_a_streamed_call_asks_for_usage(bench: Any) -> None:
    """MPT.4: an OpenAI-shaped streamed request is forwarded with `stream_options.include_usage`
    true, whatever the agent sent."""
    session = gateway(bench, cap_usd="5.00")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "hello", stream=True, max_tokens=16).status == 200
    sent = calls_to_provider(bench)[-1].json
    assert (sent.get("stream_options") or {}).get("include_usage") is True, sent


def test_mpt_4_a_reply_with_no_usage_counts_at_its_worst_case(bench: Any) -> None:
    """MPT.4: a reply that carries no usage is counted at the call's worst case, never at $0 and
    never as `cannot_price`: the answer is given, the tally rises, `on_fault` is not called."""
    bench.provider.usage = lambda got: None
    faults = Count()
    session = gateway(bench, cap_usd="5.00", on_fault=faults)
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("agent", "hello", stream=True, max_tokens=1_000)
    assert said.status == 200, (said.status, said.body[:200])
    assert Decimal(str(session.spent_usd)) >= Decimal("0.0016"), session.spent_usd    # 1,000 tokens out at $1.60 a million
    assert faults.n == 0


# ---------------------------------------------------------------- MPT.5: the cap-crossing conversation is kept

def test_mpt_5_the_call_that_reaches_the_cap_does_not_stop_its_own_conversation(bench: Any) -> None:
    """MPT.5: when a call's answer brings the tally to the cap, the cap stop waits for that
    conversation to close; its line is kept in conversations.jsonl; the stop comes at the close."""
    stopped = Count()
    session = gateway(bench, cap_usd="0.0007", on_cap=stopped)      # one call of the stand-in costs $0.00072
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.chat("agent", "hello", max_tokens=200)
    assert said.status == 200, (said.status, said.body[:200])
    time.sleep(0.5)
    assert stopped.n == 0, "the cap stop came before the conversation that reached the cap closed"
    wire.close()
    called(stopped)
    assert stopped.n == 1
    lines = (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines()
    assert len([line for line in lines if line.strip()]) == 1


def test_mpt_5_a_refusal_after_the_cap_is_reached_stops_at_once(bench: Any) -> None:
    """MPT.5: in the conversation that reached the cap, the next call is refused and the cap stop
    comes then, before the close."""
    stopped = Count()
    session = gateway(bench, cap_usd="0.0007", on_cap=stopped)
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "hello", max_tokens=200).status == 200
    assert wire.chat("agent", "again", max_tokens=200).status == 402
    called(stopped)
    assert stopped.n == 1


# ---------------------------------------------------------------- MPT.6: the price of cache tokens and long prompts

ROW = {"provider": "anthropic", "model": "made-up", "input_usd_per_mtok": "4.00", "output_usd_per_mtok": "20.00",
       "cache_read_usd_per_mtok": "0.20", "cache_write_5m_usd_per_mtok": "5.00", "cache_write_1h_usd_per_mtok": "8.00",
       "long_above_tokens": 200_000, "long_input_usd_per_mtok": "8.00", "long_output_usd_per_mtok": "30.00",
       "as_of": "2026-12-10", "source": "https://example.invalid/pricing"}
RATES = ("cache_read_usd_per_mtok", "cache_write_5m_usd_per_mtok", "cache_write_1h_usd_per_mtok",
         "long_input_usd_per_mtok", "long_output_usd_per_mtok")


LONG_ROW = {**ROW, "long_cache_read_usd_per_mtok": "0.50", "long_cache_write_5m_usd_per_mtok": "10.00",
            "long_cache_write_1h_usd_per_mtok": "16.00"}


def _written(five: int, hour: int) -> dict:
    return {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": five + hour,
            "cache_creation": {"ephemeral_5m_input_tokens": five, "ephemeral_1h_input_tokens": hour}}


@pytest.mark.parametrize("usage, row, expected", [
    pytest.param(_written(1_000_000, 0), ROW, "5", id="cache_write_5m"),
    pytest.param(_written(0, 1_000_000), ROW, "8", id="cache_write_1h"),
    pytest.param(_written(500_000, 500_000), ROW, "6.5", id="cache_write_both"),
    pytest.param({"input_tokens": 0, "cache_creation_input_tokens": 1_000_000, "output_tokens": 0}, ROW, "5", id="cache_write_no_split_is_5m"),
    pytest.param({"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "output_tokens": 0}, ROW, "0.2", id="cache_read"),
    pytest.param({"input_tokens": 300_000, "output_tokens": 100_000}, ROW, "5.4", id="long_prompt"),
    pytest.param({"prompt_tokens": 1_000_000, "completion_tokens": 0, "prompt_tokens_details": {"cached_tokens": 500_000}},
                 {**{k: v for k, v in ROW.items() if not k.startswith(("long", "cache_write"))}, "provider": "openai",
                  "cache_read_usd_per_mtok": "0.10"},
                 "2.05", id="openai_cached"),
    pytest.param({"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "output_tokens": 0},
                 {k: v for k, v in ROW.items() if k not in RATES and k != "long_above_tokens"}, "4", id="no_rates_read_at_input"),
    # A prompt above the row's threshold, every input token counted toward it: its cache tokens
    # at the row's long cache rates where the row carries them, else at its standard cache rates.
    pytest.param({"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "output_tokens": 0}, LONG_ROW, "0.5", id="long_cache_read"),
    pytest.param(_written(1_000_000, 0), LONG_ROW, "10", id="long_cache_write_5m"),
    pytest.param(_written(0, 1_000_000), LONG_ROW, "16", id="long_cache_write_1h"),
    pytest.param({"input_tokens": 100_000, "cache_read_input_tokens": 100_000, "output_tokens": 0}, LONG_ROW, "0.42", id="at_the_threshold_is_standard"),
    pytest.param({"input_tokens": 100_001, "cache_read_input_tokens": 100_000, "output_tokens": 0}, LONG_ROW, "0.850008", id="one_over_is_long"),
    pytest.param({"input_tokens": 0, "cache_read_input_tokens": 1_000_000, "output_tokens": 0}, ROW, "0.2", id="long_prompt_no_long_cache_rate"),
])
def test_mpt_6_cache_tokens_and_long_prompts_are_priced_at_their_own_rates(usage: dict, row: dict, expected: str) -> None:
    """MPT.6: each kind of token is priced at the row's own rate for it, never at a multiple of the
    input rate: a cache read at `cache_read_usd_per_mtok`; a cache write at
    `cache_write_5m_usd_per_mtok` or `cache_write_1h_usd_per_mtok` as the reply's
    `cache_creation` splits it (a reply that does not split it wrote at the 5-minute rate, the
    provider's default); a prompt above `long_above_tokens` at the long rates, its cache tokens
    at `long_cache_read_usd_per_mtok`, `long_cache_write_5m_usd_per_mtok` and
    `long_cache_write_1h_usd_per_mtok` where the row carries them and at its standard cache
    rates where it does not. A row with no such rate prices those tokens at its input rate. (openai_cached: 500,000 at $4.00 and 500,000 at
    $0.10.)"""
    got = s.lab(TAPE).cost(usage, row)
    assert got is not None and Decimal(str(got)) == Decimal(expected), got


def test_mpt_6_the_shipped_table_has_each_providers_own_cache_rates() -> None:
    """MPT.6: every Anthropic row of the shipped price table carries its own cache-read,
    5-minute cache-write and 1-hour cache-write rates, and every OpenAI row its own cache-read
    rate; every row says where and when its rates were read (`as_of`, `source`). The rates are
    the provider's published ones, read row by row: nothing here derives them from the input
    rate."""
    import datetime
    import importlib
    rows = importlib.import_module("poisson_labs.model").prices()
    anthropic = [r for r in rows if r.get("provider") == "anthropic"]
    openai = [r for r in rows if r.get("provider") == "openai"]
    assert anthropic and openai
    for row in anthropic:
        for key in ("cache_read_usd_per_mtok", "cache_write_5m_usd_per_mtok", "cache_write_1h_usd_per_mtok"):
            assert row.get(key) is not None and Decimal(str(row[key])) >= 0, (row["model"], key)
    for row in openai:
        assert row.get("cache_read_usd_per_mtok") is not None, row["model"]
    for row in rows:
        as_of = row.get("as_of")
        assert isinstance(as_of, datetime.date) or (isinstance(as_of, str) and datetime.date.fromisoformat(as_of)), row["model"]
        assert str(row.get("source", "")).startswith("https://"), row["model"]


# ---------------------------------------------------------------- MPT.7: a model arm's tape names its own price

def test_mpt_7_a_model_arms_recording_names_the_arms_price_row(bench: Any) -> None:
    """MPT.7: a recording whose agent calls are swapped to the arm's model writes that model's
    price row in the side's manifest, not the setup's model's."""
    session = gateway(bench, "record", cap_usd="5.00", model=system.CUSTOMER_MODEL)
    wire = s.Wire(session)
    wire.open(scenario="order-status")
    assert wire.chat("agent", "hello", max_tokens=16).status == 200
    wire.close()
    bench.close(session)
    manifests = list((bench.job / "tapes" / "new").rglob("manifest.json"))
    assert manifests, "no manifest was written"
    row = json.loads(manifests[0].read_text(encoding="utf-8")).get("price_row") or {}
    assert row.get("model") == system.CUSTOMER_MODEL, row


# ---------------------------------------------------------------- OpenAI's cache writes

#: A shipped OpenAI row that carries both cache-write rates (30 minutes and 12 hours).
WRITES_MODEL = "gpt-6.1-sol"


def _rate(key: str) -> Decimal:
    row = s.price_row(WRITES_MODEL)
    assert row is not None and row.get(key) is not None, (WRITES_MODEL, key)
    return Decimal(str(row[key]))


def _asked(retention: str) -> dict:
    """What the request carries: nothing for the default 30 minutes, OpenAI's own field for 12 hours."""
    return {"prompt_cache_options": {"ttl": "12h"}} if retention == "12h" else {}


@pytest.mark.parametrize("cached", [0, 600], ids=["no-cached", "cached"])
@pytest.mark.parametrize("retention", ["30m", "12h"])
def test_an_openai_calls_uncached_prompt_tokens_are_tallied_at_the_cache_write_rate(bench: Any, retention: str, cached: int) -> None:
    """OpenAI's chat completions reply does not count the tokens it wrote to the cache apart from
    its prompt tokens, so the gateway counts every prompt token it did not read from the cache at
    the row's 30-minute cache-write rate, or its 12-hour rate where the request asked for 12-hour
    retention: the tally and the ledger never run below what OpenAI charges."""
    usage = {"prompt_tokens": 1000, "completion_tokens": 300, "total_tokens": 1300, "prompt_tokens_details": {"cached_tokens": cached}}
    bench.provider.usage = lambda got: dict(usage)
    session = gateway(bench, cap_usd="5.00")
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = wire.chat("judge", "hello", model=WRITES_MODEL, max_tokens=300, **_asked(retention))
    assert said.status == 200, (said.status, said.body[:200])
    expected = ((1000 - cached) * _rate(f"cache_write_{retention}_usd_per_mtok") + cached * _rate("cache_read_usd_per_mtok")
                + 300 * _rate("output_usd_per_mtok")) / Decimal(1_000_000)
    assert Decimal(str(session.spent_usd)) == expected, (session.spent_usd, expected)
    wire.close()
    bench.close(session)
    [line] = bench.ledger()
    assert Decimal(line["cost_usd"]) == expected, (line["cost_usd"], expected)
    assert expected > ((1000 - cached) * _rate("input_usd_per_mtok") + cached * _rate("cache_read_usd_per_mtok")
                       + 300 * _rate("output_usd_per_mtok")) / Decimal(1_000_000)


def test_a_12_hour_call_is_marked_on_its_conversation_line_and_measured_as_it_was_tallied(bench: Any) -> None:
    """A call that asked for 12-hour retention carries `"cache_retention": "12h"` in its line's
    `calls`; a call that did not carries no such key. Priced again from the line, the
    conversation costs what the gateway tallied for it."""
    usage = {"prompt_tokens": 1000, "completion_tokens": 300, "total_tokens": 1300, "prompt_tokens_details": {"cached_tokens": 600}}
    bench.provider.usage = lambda got: dict(usage)
    session = gateway(bench, cap_usd="5.00")
    wire = s.Wire(session)
    assert wire.open(scenario="order-status").status == 200
    assert wire.chat("judge", "first", model=WRITES_MODEL, max_tokens=300).status == 200
    assert wire.chat("judge", "second", model=WRITES_MODEL, max_tokens=300, **_asked("12h")).status == 200
    wire.close()
    bench.close(session)
    [line] = [json.loads(one) for one in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines() if one.strip()]
    calls = [call for call in line["calls"] if call.get("model") == WRITES_MODEL]
    assert len(calls) == 2, line["calls"]
    assert "cache_retention" not in calls[0] and calls[1].get("cache_retention") == "12h", calls
    tallied = s.money_sum([one["cost_usd"] for one in bench.ledger()])
    assert s.lab(TAPE).line_cost(line) == Decimal(str(tallied)), (s.lab(TAPE).line_cost(line), tallied)


@pytest.mark.parametrize("retention, status", [("30m", 200), ("12h", 402)])
def test_an_openai_call_is_held_at_the_write_rate_its_retention_may_bill(bench: Any, retention: str, status: int) -> None:
    """Before its answer a call is held with every request byte at the dearest rate it may bill:
    with 100,000 bytes and a 1,000-token output limit on this row, about $0.52 at the 30-minute
    write rate and about $1.02 at the 12-hour one (at the input rate it was about $0.42). Under a
    $0.75 cap the first is sent and the second refused before it leaves."""
    session = gateway(bench, cap_usd="0.75")
    wire = s.Wire(session)
    wire.open()
    said = wire.chat("judge", "x" * 100_000, model=WRITES_MODEL, max_tokens=1_000, **_asked(retention))
    assert said.status == status, (said.status, said.body[:200])
    assert len(calls_to_provider(bench)) == (1 if status == 200 else 0)
