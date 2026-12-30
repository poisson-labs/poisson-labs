"""The lab's gateway: where it listens, its wire, the keys it reads
and never prints, the ledger and the cap. F11.28, F11.30, F11.36, F11.50, F11.56 to F11.59.

Each test starts the gateway through the build's own entry, runs the harness's rollout under
the stand-in Prove as a child process, and reads what the loopback hosts received.
"""

from __future__ import annotations

import datetime
import json
import os
import socket
from decimal import Decimal
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system
from f11_hosts import reply_text

pytestmark = pytest.mark.recorder

MODES = ("record", "live", "replay")


def _other_address() -> str | None:
    """An address of this machine that is not loopback, found without sending anything."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))                 # TEST-NET-1: a datagram socket's connect sends nothing
        found = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    return None if found.startswith("127.") else found


# ---------------------------------------------------------------- F11.28

@pytest.mark.parametrize("mode", MODES)
def test_f11_28_the_gateway_listens_on_loopback_only_and_only_while_its_job_runs(bench: Any, mode: str) -> None:
    """F11.28: the gateway binds `127.0.0.1` only, and nothing listens once its session is closed."""
    session = bench.gateway(mode)
    address = dict(session.environ)[fmt.GATEWAY_VAR]
    assert address.startswith("http://127.0.0.1:"), address
    port = s.port_of(address)
    assert s.listening(port)
    other = _other_address()
    if other is not None:
        with socket.socket() as probe:                  # free on the machine's other address: it was bound to loopback alone
            probe.bind((other, port))
    bench.close(session)
    assert not s.listening(port), "the gateway outlived its session"


def test_f11_28_a_recording_sessions_gateway_is_gone_after_close_on_every_end(benches: Any) -> None:
    """F11.28: through the seam, after `close()` no gateway listens: after a side
    that ran to its end, after one that was stopped, and after one in which nothing ran."""
    # The conversation that is stopped notes its first answer, then pauses for longer than the stop is waited for.
    bench = benches(scenarios=[{"id": "order-status", "input": system.INPUTS["order-status"]},
                               {"id": "sc-slow", "input": "raw Are you there?; sleep 60000; ask Are you still there?"}])
    for how in ("ran", "stopped", "idle"):
        session = bench.record(side=f"side-{how}")
        port = s.port_of(dict(session.environ)[fmt.GATEWAY_VAR])
        if how == "ran":
            assert bench.sweep(session).code == 0
        elif how == "stopped":
            child = bench.start(session, ["sc-slow"], replicates=3)
            s.until(lambda: '"raw"' in bench.seen_file.read_text(encoding="utf-8"))
            assert s.stop(child)[0] == 130
        bench.close(session)
        assert not s.listening(port), how


# ---------------------------------------------------------------- F11.36, F11.56, F11.68

@pytest.mark.parametrize("mode", ("record", "live"))
def test_f11_36_the_variables_are_set_in_the_child_alone(bench: Any, mode: str) -> None:
    """F11.36, F11.68: the session's `environ` is the gateway's address and the mode and nothing
    else; this process's environment and the person's files are as they were; inside the child
    the provider's base-address variable carries that process's own token."""
    before = dict(os.environ)
    files = {p: p.read_bytes() for p in sorted(bench.folder.rglob("*")) if p.is_file() and ".git" not in p.parts}
    session = bench.gateway(mode)
    assert set(dict(session.environ)) == {fmt.GATEWAY_VAR, fmt.MODE_VAR}, sorted(dict(session.environ))
    assert dict(session.environ)[fmt.MODE_VAR] == mode
    ran = bench.sweep(session)
    assert ran.code == 0, ran.stderr
    bench.close(session)
    assert dict(os.environ) == before, "the server's own environment moved"
    after = {p: p.read_bytes() for p in sorted(bench.folder.rglob("*")) if p.is_file() and ".git" not in p.parts}
    assert after == files, "a file in the person's folder was written"
    assert not (bench.folder / ".env").exists()
    [held] = ran.held()[:1]
    gateway = dict(session.environ)[fmt.GATEWAY_VAR].rstrip("/")
    base = held["env"]["OPENAI_BASE_URL"]
    assert base.startswith(gateway + "/p/") and base.endswith("/agent/v1"), base
    assert fmt.TOKEN.fullmatch(base[len(gateway) + 3:-len("/agent/v1")]), base


@pytest.mark.parametrize("mode", MODES)
def test_f11_56_the_apps_process_holds_only_the_placeholder(bench: Any, mode: str) -> None:
    """F11.56: in record, live and replay, every key variable in the app's process holds
    `poisson-labs-no-key`, with real-looking keys planted in the job's environment."""
    if mode == "replay":
        first = bench.record()
        made = bench.sweep(first, ["order-status"])
        bench.close(first)
        session, pair = bench.gateway("replay"), made.run_id
    else:
        session, pair = bench.gateway(mode), None
    received = bench.provider.count()
    ran = bench.sweep(session, ["order-status"], pair_with=pair)
    assert ran.code == 0, ran.stderr
    assert ran.held(), "the app ran and noted nothing"
    for held in ran.held():
        for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", system.KEY_ENV, system.ANTHROPIC_ENV, system.ORDERS_ENV):
            assert held["env"][name] == fmt.PLACEHOLDER, (name, held["env"][name])
    if mode == "replay":
        assert bench.provider.count() == received, "a replay reached the provider"


@pytest.mark.parametrize("mode", ("record", "live"))
@pytest.mark.parametrize("credential", ("query", "body"))
def test_f11_56_each_key_goes_where_its_host_row_says_and_nowhere_else(benches: Any, mode: str, credential: str) -> None:
    """F11.56: each request a stand-in host receives carries its row's planted key exactly where
    the row says (header, query or body) and never the placeholder; nothing the lab kept holds a
    planted key."""
    step = "orders 7" if credential == "query" else "notify hello"
    bench = benches(credential=credential, scenarios=[{"id": "order-status", "input": f"ask Where is order 7?; {step}"}])
    session = bench.gateway(mode)
    ran = bench.sweep(session)
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    [model_call] = bench.provider.got
    assert model_call.headers["authorization"] == f"Bearer {bench.keys[system.KEY_ENV]}"
    [tool_call] = bench.tools.got
    if credential == "query":
        assert tool_call.path == f"/orders/7?api_key={bench.keys[system.ORDERS_ENV]}", tool_call.path
    else:
        assert tool_call.json == {"token": bench.keys[system.ORDERS_ENV], "text": "hello"}
    for got in (model_call, tool_call):
        assert fmt.PLACEHOLDER.encode() not in got.everything(), "the placeholder was forwarded"
    for name, raw in bench.kept().items():
        for key in bench.keys.values():
            assert key.encode() not in raw, f"{name} holds a planted key"
        assert fmt.OLD_PLACEHOLDER.encode() not in raw


def test_f11_56_the_customers_key_is_its_own_rows(benches: Any) -> None:
    """F11.56: a simulated customer on an Anthropic model is forwarded to the
    `anthropic` row's address with that row's key in `x-api-key`."""
    bench = benches(conversation={"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL_ANTHROPIC},
                    t_unit="turns", horizon=2,
                    scenarios=[{"id": "order-status", "input": "Where is my order?", "persona": "A shopper.", "goal": "Find the order."}])
    session = bench.gateway("live")
    ran = bench.sweep(session)
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    customer = bench.provider.under("anthropic")
    assert customer and all(g.route.endswith("/messages") for g in customer)
    assert all(g.headers["x-api-key"] == bench.keys[system.ANTHROPIC_ENV] for g in customer)
    assert all("authorization" not in g.headers or bench.keys[system.KEY_ENV] not in g.headers["authorization"] for g in customer)
    assert all(g.headers["authorization"] == f"Bearer {bench.keys[system.KEY_ENV]}" for g in bench.provider.under("openai"))


# ---------------------------------------------------------------- F11.30

def test_f11_30_recording_changes_no_byte_of_an_answer(benches: Any) -> None:
    """F11.30: in record, the bytes the client receives are the bytes the provider sent, for a
    plain answer and for a streamed one."""
    bench = benches(scenarios=[{"id": "order-status", "input": "raw Where is order 7?; rawstream And order 8?"}])
    session = bench.record()
    ran = bench.sweep(session)
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    plain, streamed = ran.held("raw")
    sent_plain, sent_streamed = bench.provider.got
    assert fmt.unb64(plain["body"]) == sent_plain.sent and plain["status"] == 200
    assert fmt.unb64(streamed["body"]) == sent_streamed.sent
    assert streamed["content_type"].startswith("text/event-stream")
    assert sent_streamed.json["stream"] is True
    _, exchanges = bench.tape("order-status")
    assert [fmt.unb64(e["response_body"]) for e in exchanges] == [sent_plain.sent, sent_streamed.sent]
    assert reply_text(sent_streamed.sent) == "reply to: And order 8?"


# ---------------------------------------------------------------- F11.58

def test_f11_58_the_open_and_the_close_answer_the_published_wire(benches: Any) -> None:
    """F11.58: the open's answer and the close report hold exactly the published wire's keys; a
    second open in one process is 409."""
    bench = benches(pin={"date": "2026-10-01"})
    session = bench.gateway("live")
    wire = s.Wire(session)
    opened = wire.open(call_cap=8)
    assert opened.status == 200, opened.body
    assert set(opened.json) == set(fmt.OPEN_KEYS), sorted(opened.json)
    assert opened.json["mode"] == "live" and opened.json["model"] == system.MODEL and opened.json["opening"] is None
    assert opened.json["pinned_date"] == "2026-10-01"
    assert opened.json["fork_commit"] == s.head_commit(bench.folder)
    assert wire.open().status == 409, "a second open in one process was taken"
    assert wire.chat("agent", "hello").status == 200
    closed = wire.close()
    assert closed.status == 200 and set(closed.json) == set(fmt.CLOSE_KEYS), sorted(closed.json)
    report = closed.json
    assert (report["misses"], report["unconsumed"], report["tool_urls"]) == (0, 0, [])
    assert not report["capped"] and not report["call_capped"]
    assert report["calls_by_ns"] == {"agent": 1}
    assert fmt.is_money(report["cost_usd"])
    assert Decimal(report["cost_usd"]) == fmt.cost(s.price_row(system.MODEL), bench.provider.usage(bench.provider.got[0]))
    assert wire.open().status == 200, "the process could not open again after its close"


def test_f11_58_with_no_pin_the_date_is_the_jobs_start_in_utc_for_every_conversation(bench: Any) -> None:
    """F11.58: with no `[pin] date`, `pinned_date` is the job's start date in UTC, the same for
    every conversation of the job."""
    session = bench.gateway("live")
    today = datetime.datetime.now(datetime.timezone.utc).date()
    dates = set()
    for seed in (1, 2):
        wire = s.Wire(session)
        dates.add(wire.open(seed=seed).json["pinned_date"])
        wire.close()
    [date] = dates
    assert datetime.date.fromisoformat(date) in (today, today - datetime.timedelta(days=1))


def test_f11_58_a_replay_with_no_tape_of_the_name_is_not_recorded(bench: Any) -> None:
    """F11.58: in replay, an open for a conversation the side has no tape of is 404 with the
    wire's own error type, and the open's `mode` says replay where there is one."""
    first = bench.record()
    made = bench.sweep(first, ["order-status"])
    bench.close(first)
    header, _ = bench.tape("order-status")
    session = bench.gateway("replay")
    missing = s.Wire(session).open(scenario="order-status", seed=header["seed"] + 1, config_hash=header["config_hash"])
    assert missing.status == 404 and missing.json == {"error": {"type": fmt.NOT_RECORDED}}, missing.body
    held = s.Wire(session).open(scenario="order-status", seed=header["seed"], config_hash=header["config_hash"])
    assert held.status == 200 and held.json["mode"] == "replay", held.body
    assert made.code == 0


def test_f11_58_the_gateway_connects_to_no_address_the_setup_does_not_name(bench: Any) -> None:
    """F11.58: in record the gateway opens connections only to the addresses the setup's
    `[[hosts]]` rows name."""
    session = bench.record()
    gateway = s.port_of(dict(session.environ)[fmt.GATEWAY_VAR])
    with s.watching() as seen:
        wire = s.Wire(session)
        assert wire.open().status == 200
        assert wire.chat("agent", "hello").status == 200
        assert wire.tool("orders", "GET", "/orders/7").status == 200
        assert wire.close().status == 200
        bench.close(session)
    assert not seen.left, seen.left
    assert {port for _, port in seen.connects} <= {gateway, bench.provider.port, bench.tools.port}, seen.connects
    assert seen.to(bench.provider.port) >= 1 and seen.to(bench.tools.port) >= 1


# ---------------------------------------------------------------- F11.59

def _cached(usage: dict) -> Any:
    def give(got: Any) -> dict:
        if got.route.endswith("/messages"):
            return {"input_tokens": 400, "output_tokens": 300, "cache_read_input_tokens": 600, "cache_creation_input_tokens": 0}
        return dict(usage)
    return give


def _three_namespaces(bench: Any, session: Any) -> dict:
    wire = s.Wire(session)
    assert wire.open().status == 200
    assert wire.chat("agent", "PLANTED-PROMPT-TEXT-agent").status == 200
    assert wire.messages("user", "PLANTED-PROMPT-TEXT-user").status == 200
    assert wire.chat("judge", "PLANTED-PROMPT-TEXT-judge", model=system.CUSTOMER_MODEL).status == 200
    return wire.close().json


def test_f11_59_each_forwarded_model_call_is_one_priced_ledger_line(benches: Any) -> None:
    """F11.59: one `ledger.jsonl` line per forwarded model call with exactly the ledger's keys and
    no text; `cost_usd` is the table's arithmetic with cached input at the row's cache-read rate
    (its input rate when the row has none), in `agent`, `user` and `judge` alike; the tally is the
    sum."""
    bench = benches(conversation={"turn_target": "agent.app:turn", "horizon": 2, "simuser_model": system.CUSTOMER_MODEL_ANTHROPIC},
                    t_unit="turns", horizon=2,
                    scenarios=[{"id": "order-status", "input": "Where is my order?", "persona": "A shopper.", "goal": "Find it."}])
    usage = {"prompt_tokens": 1000, "completion_tokens": 300, "total_tokens": 1300, "prompt_tokens_details": {"cached_tokens": 600}}
    bench.provider.usage = _cached(usage)
    session = bench.gateway("live")
    report = _three_namespaces(bench, session)
    bench.close(session)
    lines = bench.ledger()
    assert [line["namespace"] for line in lines] == ["agent", "user", "judge"]
    models = [system.MODEL, system.CUSTOMER_MODEL_ANTHROPIC, system.CUSTOMER_MODEL]
    for n, (line, model, got) in enumerate(zip(lines, models, bench.provider.got)):
        assert set(line) == set(fmt.LEDGER_KEYS), sorted(line)
        assert (line["side"], line["ordinal"], line["model"]) == ("new", n, model)
        reported = bench.provider.usage(got)
        tokens_in, cached, tokens_out, billed = fmt.usage_tokens(reported)
        assert (line["input_tokens"], line["cached_input_tokens"], line["output_tokens"]) == (tokens_in, cached, tokens_out)
        assert fmt.is_money(line["cost_usd"]), line["cost_usd"]
        row = s.price_row(model)
        price_in, price_out = Decimal(str(row["input_usd_per_mtok"])), Decimal(str(row["output_usd_per_mtok"]))
        price_read = Decimal(str(row.get("cache_read_usd_per_mtok", price_in)))
        assert price_read <= price_in, (model, price_read)
        priced = ((billed - cached) * price_in + cached * price_read + tokens_out * price_out) / Decimal(1_000_000)
        assert Decimal(line["cost_usd"]) == priced, (model, line["cost_usd"], priced)
        assert fmt.SECOND.fullmatch(line["at"]), line["at"]
    raw = (bench.job / "ledger.jsonl").read_bytes()
    assert b"PLANTED-PROMPT-TEXT" not in raw and b"reply to" not in raw, "the ledger holds text"
    assert str(bench.folder).encode() not in raw
    for key in bench.keys.values():
        assert key.encode() not in raw
    assert Decimal(report["cost_usd"]) == s.money_sum([line["cost_usd"] for line in lines])


def test_f11_59_cached_input_is_billed_at_the_rows_cache_read_price(bench: Any) -> None:
    """F11.59: a call whose input was all read from cache costs those tokens at the row's cache-read
    rate (its input rate when the row has none), never above the input price and never $0."""
    usage = {"prompt_tokens": 1000, "completion_tokens": 0, "total_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 1000}}
    bench.provider.usage = lambda got: dict(usage)
    session = bench.gateway("live")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "hello").status == 200
    wire.close()
    bench.close(session)
    [line] = bench.ledger()
    row = s.price_row(system.MODEL)
    price_read = Decimal(str(row.get("cache_read_usd_per_mtok", row["input_usd_per_mtok"])))
    assert price_read <= Decimal(str(row["input_usd_per_mtok"])), price_read
    assert Decimal(line["cost_usd"]) == Decimal(1000) * price_read / Decimal(1_000_000) > 0


def test_f11_59_a_tool_call_is_no_ledger_line_and_a_replay_writes_none(bench: Any) -> None:
    """F11.59: tool calls are not priced and are not ledger lines; a replay writes
    no line and its tally is `"0"`."""
    first = bench.record()
    wire = s.Wire(first)
    wire.open(seed=3)
    wire.chat("agent", "hello")
    wire.tool("orders", "GET", "/orders/7")
    wire.close()
    bench.close(first)
    assert [line["namespace"] for line in bench.ledger()] == ["agent"]
    (bench.job / "ledger.jsonl").unlink()
    session = bench.gateway("replay")
    again = s.Wire(session)
    assert again.open(seed=3).status == 200
    assert again.chat("agent", "hello").status == 200
    assert again.tool("orders", "GET", "/orders/7").status == 200
    report = again.close().json
    bench.close(session)
    assert bench.ledger() == []
    assert Decimal(report["cost_usd"]) == 0 and (report["misses"], report["unconsumed"]) == (0, 0)


# ---------------------------------------------------------------- F11.50, F11.51 (the gateway's half)

def _one_call(bench: Any) -> Decimal:
    """What one of the agent's calls costs at the table's prices, on the stand-in's usage."""
    from f11_hosts import OPENAI_USAGE
    return fmt.cost(s.price_row(system.MODEL), OPENAI_USAGE)


@pytest.mark.parametrize("mode", ("live", "record"))
def test_f11_50_at_the_cap_the_gateway_answers_no_further_request(bench: Any, mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """F11.50: a run that is not recorded goes through the gateway all the same;
    once the tally reaches the cap the provider receives no request, and the conversations
    that had finished are kept. The same in a recording. (The agent's model is one with no
    known maximum output, so its calls leave under a cap of two calls' cost.)"""
    s.no_known_maximum(monkeypatch)
    cap = _one_call(bench) * 2                                   # reached by the second call, exactly
    session = bench.gateway(mode, cap_usd=str(cap))
    ran = bench.sweep(session, ["order-status", "address-change", "sc-costly"])
    bench.close(session)
    assert bench.provider.count() == 2, "a call left after the cap was reached"
    assert ran.outcomes[("order-status", 0)] == "resolved" and ran.outcomes[("address-change", 0)] == "resolved"
    assert ran.outcomes[("sc-costly", 0)] is None, "a conversation the cap cut short has an outcome"
    lines = bench.ledger()
    assert len(lines) == 2 and s.money_sum([line["cost_usd"] for line in lines]) == cap
    if mode == "live":
        assert bench.tapes() == [], "a run that is not recorded wrote a tape"
    else:
        assert sorted(fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()) == ["address-change", "order-status"]


def test_f11_50_under_the_cap_every_call_is_forwarded_and_tallied(bench: Any) -> None:
    """F11.50: a run that is not recorded still sends every model call
    through the gateway, so every call is a ledger line."""
    session = bench.gateway("live", cap_usd="5.00")
    ran = bench.sweep(session, ["order-status", "sc-costly"])
    bench.close(session)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    assert bench.provider.count() == 4 == len(bench.ledger())
    assert all(g.headers["authorization"] == f"Bearer {bench.keys[system.KEY_ENV]}" for g in bench.provider.got)


def test_f11_51_a_call_the_table_cannot_price_is_not_run_on_hope(benches: Any) -> None:
    """F11.51: a call for a model the price table does not hold gets the gateway's error and no
    ledger line; it is never counted as $0. An answer with no usage is passed on and counted at its
    worst case (every byte of the request body an input token, its `max_tokens` as output tokens),
    never at $0 and never refused."""
    bench = benches()
    session = bench.gateway("live", cap_usd="5.00")
    wire = s.Wire(session)
    wire.open()
    unknown = wire.chat("agent", "hello", model=system.UNPRICED_MODEL)
    assert unknown.status >= 400, "an unpriced model was answered"
    bench.provider.usage = lambda got: None
    no_usage = wire.chat("agent", "hello again", max_tokens=50)
    assert no_usage.status == 200, "an answer with no usage was refused rather than counted at its worst case"
    report = wire.close().json
    bench.close(session)
    from decimal import ROUND_CEILING
    sent = json.dumps({"model": system.MODEL, "messages": [{"role": "user", "content": "hello again"}], "max_tokens": 50}).encode()
    row = s.price_row(system.MODEL)
    worst = ((len(sent) * Decimal(str(row["input_usd_per_mtok"])) + 50 * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000))
    worst = worst.quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
    assert [(line["model"], Decimal(line["cost_usd"])) for line in bench.ledger()] == [(system.MODEL, worst)], bench.ledger()
    assert Decimal(report["cost_usd"]) == worst > 0, "an answer with no usage was not counted at its worst case"
    assert not report["capped"], "an unpriced call was read as the cap"
    assert s.price_row(system.UNPRICED_MODEL) is None


# ---------------------------------------------------------------- F11.57

@pytest.mark.parametrize("mode", MODES)
def test_f11_57_a_host_no_row_names_ends_the_conversation_as_the_harnesss_fault(benches: Any, mode: str) -> None:
    """F11.57: with the system's code calling a host no `[[hosts]]` row names, and
    swallowing the refusal, the conversation is errored (never an outcome) in record, live and
    replay alike."""
    plain = [{"id": "order-status", "input": "ask Where is order 7?"}]
    bench = benches(scenarios=plain)
    pair = None
    if mode == "replay":
        first = bench.record()
        pair = bench.sweep(first).run_id
        bench.close(first)
        assert len(bench.tapes()) == 1
    bench.relay(scenarios=[{"id": "order-status", "input": "ask Where is order 7?; escape"}])
    session = bench.gateway(mode)
    ran = bench.sweep(session, pair_with=pair)
    bench.close(session)
    [row] = ran.rows
    assert row["outcome"] is None and row["error"], "an escape was given an outcome"
    assert system.ESCAPE_HOST in row["error"], row["error"]


@pytest.mark.parametrize("mode", ("record", "live"))
def test_f11_57_a_host_a_row_names_is_reached_through_the_gateway(benches: Any, mode: str) -> None:
    """F11.57: a tool host called by its hard-coded address, when a `[[hosts]]` row names it,
    reaches the stand-in tool host through the gateway, the row's key added on the way."""
    bench = benches(scenarios=[{"id": "order-status", "input": "orders 7"}],
                    rules=[{"outcome": "resolved", "when": "result_contains", "value": "answered-by"}])
    session = bench.gateway(mode)
    ran = bench.sweep(session)
    bench.close(session)
    assert ran.outcomes == {("order-status", 0): "resolved"}, (ran.rows, ran.stderr)
    [got] = bench.tools.got
    assert got.path == f"/orders/7?api_key={bench.keys[system.ORDERS_ENV]}"
    [noted] = ran.held("orders")
    assert json.loads(noted["body"])["from"] == bench.tools.FROM_HOST
