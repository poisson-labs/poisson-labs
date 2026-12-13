"""The tape and the replayer: the open format, the request key, what a
tape may never hold, a miss, the report. F11.29, F11.31 to F11.35, F11.60, F11.61.
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

pytestmark = pytest.mark.recorder

FOUR = ("refund-simple", "refund-partial", "order-status", "address-change")


def recorded(bench: Any, scenarios: Any = ("order-status",), replicates: int = 1, only: Any = None) -> Any:
    session = bench.record(scenarios=only)
    ran = bench.sweep(session, list(scenarios), replicates=replicates)
    bench.close(session)
    assert ran.code == 0, ran.stderr
    return ran


def replayed(bench: Any, first: Any, scenarios: Any = ("order-status",), replicates: int = 1) -> tuple[Any, dict]:
    session = bench.gateway("replay")
    ran = bench.sweep(session, list(scenarios), replicates=replicates, pair_with=first.run_id)
    bench.close(session)
    return ran, bench.json("replay.json")


# ---------------------------------------------------------------- F11.32: the format

def test_f11_32_a_tape_is_one_gzip_json_lines_file_in_the_open_format(bench: Any) -> None:
    """F11.32: one file per conversation, named by its config hash and seed, gzip
    with `mtime=0`, the header's six keys, then one exchange a line with the twelve keys, the
    bodies base64 of the exact bytes."""
    ran = recorded(bench, ["order-status"], replicates=2)
    tapes = bench.tapes()
    assert len(tapes) == 2 == len(ran.rows)
    for path in tapes:
        raw = path.read_bytes()
        assert raw[:2] == b"\x1f\x8b" and raw[4:8] == b"\x00\x00\x00\x00", "not gzip written with mtime=0"
        header, exchanges = fmt.read_tape(path)
        assert tuple(header) == fmt.HEADER_KEYS, list(header)
        assert path.name == fmt.tape_name(header["config_hash"], header["seed"])
        row = next(r for r in ran.rows if r["seed"] == header["seed"])
        assert (header["config_hash"], header["scenario"]) == (row["config_hash"], "order-status")
        assert (header["outcome"], header["t"], header["fingerprint"]) == (None, None, None), "sealed before the job's end"
        [exchange] = exchanges
        assert tuple(exchange) == fmt.EXCHANGE_KEYS, list(exchange)
        got = next(g for g in bench.provider.got if g.sent == fmt.unb64(exchange["response_body"]))
        assert fmt.unb64(exchange["request_body"]) == got.body, "the recorded request is not the bytes sent"
        assert (exchange["ordinal"], exchange["namespace"], exchange["occurrence"]) == (0, "agent", 0)
        assert (exchange["method"], exchange["path"]) == ("POST", "v1/chat/completions")
        assert (exchange["status"], exchange["content_type"]) == (200, "application/json")
        assert exchange["key"] == fmt.request_key("agent", "POST", "v1/chat/completions", got.body)
        assert exchange["usage"] == bench.provider.usage(got)
        assert fmt.is_money(exchange["cost_usd"])
        assert Decimal(exchange["cost_usd"]) == fmt.cost(s.price_row(system.MODEL), exchange["usage"])


def test_f11_32_a_tool_exchange_has_its_tool_path_and_no_price(benches: Any) -> None:
    """F11.32: a tool exchange's namespace is `tool`, its path the tool's name and
    the original path with the credential's parameter removed, its `usage` and `cost_usd` null."""
    bench = benches(scenarios=[{"id": "order-status", "input": "orders 7; ask Thanks"}])
    recorded(bench)
    _, exchanges = bench.tape("order-status")
    tool, model = exchanges
    assert (tool["ordinal"], tool["namespace"], tool["method"], tool["path"]) == (0, "tool", "GET", "orders/orders/7")
    assert (tool["usage"], tool["cost_usd"]) == (None, None)
    assert tool["key"] == fmt.request_key("tool", "GET", "orders/orders/7", fmt.unb64(tool["request_body"]))
    assert (model["ordinal"], model["namespace"]) == (1, "agent")


def test_f11_32_a_conversation_that_did_not_end_leaves_no_tape(benches: Any) -> None:
    """F11.32: a tape is closed only when its conversation ends. A sweep stopped
    while a conversation is open leaves the tapes of those that ended, and no other."""
    bench = benches(scenarios=[{"id": "order-status", "input": "ask Where is order 7?"},
                               {"id": "sc-slow", "input": "ask One; sleep 20000; ask Two"}])
    session = bench.record()
    child = bench.start(session, ["order-status", "sc-slow"])
    s.until(lambda: bench.provider.count() >= 2)
    code, out, _ = s.stop(child)
    bench.close(session)
    assert code == 130 and out.strip() == "", "the stand-in Prove prints no document when it is stopped"
    assert [fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()] == ["order-status"]


def test_f11_32_only_the_named_scenarios_are_taped_and_the_rest_still_pass_the_gateway(bench: Any) -> None:
    """F11.48: only conversations of the named scenarios are written to tapes; the
    others' calls pass through the gateway unrecorded, still priced."""
    ran = recorded(bench, ["order-status", "address-change"], only=["address-change"])
    assert not ran.errored
    assert [fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()] == ["address-change"]
    assert len(bench.ledger()) == 2 == bench.provider.count()


# ---------------------------------------------------------------- F11.31: what a tape never holds

def test_f11_31_no_header_no_credential_and_no_key_is_on_a_tape(benches: Any) -> None:
    """F11.31: no tape holds a request header, a query or body credential, the
    placeholder, a key's value or a machine's path, with a marker planted in each."""
    for credential, step in (("query", "orders 7"), ("body", "notify hello")):
        bench = benches(credential=credential, scenarios=[{"id": "order-status", "input": f"ask Where is order 7?; {step}; raw And 8?"}])
        ran = recorded(bench)
        assert not ran.errored, ran.rows
        [path] = bench.tapes()
        raw = fmt.tape_bytes(path)
        for marker in (system.HEADER_MARKER, "X-Shop-Session", "x-shop-session", "Authorization", "authorization", "api_key",
                       fmt.PLACEHOLDER, fmt.OLD_PLACEHOLDER, s.PATH_MARKER, *bench.keys.values()):
            assert marker.encode() not in raw, f"the tape holds {marker!r}"
        _, exchanges = fmt.read_tape(path)
        tool = next(e for e in exchanges if e["namespace"] == "tool")
        if credential == "body":
            assert json.loads(fmt.unb64(tool["request_body"])) == {"text": "hello"}, "the body credential's field was recorded"
        else:
            assert "?" not in tool["path"]


def test_f11_31_a_tape_that_would_hold_a_key_is_deleted(bench: Any) -> None:
    """F11.31: every tape is checked as it is closed against the values of the key
    variables the run used. One that holds a value is deleted; the others stay."""
    key = bench.keys[system.KEY_ENV]

    def say(got: Any) -> str:
        return f"your key is {key}" if "leak" in got.body.decode() else "reply to: fine"

    bench.provider.say = say
    bench.relay(scenarios=[{"id": "order-status", "input": "ask Where is order 7?"}, {"id": "address-change", "input": "ask leak it"}])
    recorded(bench, ["order-status", "address-change"])
    assert [fmt.read_tape(p)[0]["scenario"] for p in bench.tapes()] == ["order-status"], "a tape holding a key's value was kept"
    for name, raw in bench.kept().items():
        if name.endswith(".jsonl.gz"):
            assert key.encode() not in raw


# ---------------------------------------------------------------- F11.60: the request key

def _keys_of(bench: Any, session: Any, calls: Any) -> list[str]:
    wire = s.Wire(session)
    assert wire.open(seed=5).status == 200
    for call in calls:
        assert call(wire).status == 200
    wire.close()
    bench.close(session)
    return [e["key"] for e in bench.tape("order-status")[1]]


def test_f11_60_the_request_key_equals_the_published_rule(benches: Any) -> None:
    """F11.60: golden vectors. Two JSON bodies that differ only in white space and key order
    give one key; a body that is not JSON is keyed by its base64; a header changes nothing; the
    same request in two namespaces gives two keys."""
    bench = benches()
    one = b'{"model":"gpt-4.1-mini","messages":[{"role":"user","content":"caf\xc3\xa9"}]}'
    two = b'{ "messages" : [ {"content": "caf\xc3\xa9", "role": "user"} ],\n  "model": "gpt-4.1-mini" }'
    odd = b"not json \xff\x00"
    keys = _keys_of(bench, bench.record(), [
        lambda w: w.send("POST", "agent/v1/chat/completions", one, {"Authorization": f"Bearer {fmt.PLACEHOLDER}"}),
        lambda w: w.send("POST", "agent/v1/chat/completions", two, {"Authorization": f"Bearer {fmt.PLACEHOLDER}", "X-Other": "header"}),
        lambda w: w.send("POST", "judge/v1/chat/completions", one, {"Authorization": f"Bearer {fmt.PLACEHOLDER}"}),
        lambda w: w.tool("orders", "POST", "/odd", odd),
    ])
    golden = fmt.request_key("agent", "POST", "v1/chat/completions", one)
    assert fmt.HEX64.fullmatch(golden)
    assert keys[0] == keys[1] == golden, "white space, key order or a header moved the key"
    assert keys[2] == fmt.request_key("judge", "POST", "v1/chat/completions", one) != golden, "the key leaves out the namespace"
    assert keys[3] == fmt.request_key("tool", "POST", "orders/odd", odd)
    occurrences = [e["occurrence"] for e in bench.tape("order-status")[1]]
    assert occurrences == [0, 1, 0, 0]


def test_f11_60_the_rule_itself_is_the_published_one() -> None:
    """The request key, written out: the key of a fixed request is a fixed digest. This holds the
    tests' own reference to the published words, so that it cannot drift with a build."""
    assert fmt.canonical({"b": [2, 1], "a": "é"}) == '{"a":"é","b":[2,1]}'.encode()
    assert fmt.request_key("agent", "POST", "v1/chat/completions", b'{"a": 1}') == \
        __import__("hashlib").sha256(b'{"body":{"a":1},"method":"POST","ns":"agent","path":"v1/chat/completions"}').hexdigest()
    assert fmt.request_key("tool", "GET", "orders/x", b"") == \
        __import__("hashlib").sha256(b'{"body":"","method":"GET","ns":"tool","path":"orders/x"}').hexdigest()


@pytest.mark.parametrize("credential", ("query", "body"))
def test_f11_60_credentials_are_removed_before_the_key(benches: Any, credential: str) -> None:
    """F11.60: a query credential, the placeholder in a query, and a body credential are removed
    from what is keyed and from what is recorded."""
    bench = benches(credential=credential)
    if credential == "query":
        call = lambda w: w.tool("orders", "GET", f"/orders/7?api_key={fmt.PLACEHOLDER}&token={fmt.PLACEHOLDER}&size=2")
        expected = fmt.request_key("tool", "GET", "orders/orders/7?size=2", b"")
    else:
        call = lambda w: w.tool("orders", "POST", "/notify", json.dumps({"token": fmt.PLACEHOLDER, "text": "hi"}).encode())
        expected = fmt.request_key("tool", "POST", "orders/notify", b'{"text":"hi"}')
    [key] = _keys_of(bench, bench.record(), [call])
    assert key == expected
    [got] = bench.tools.got
    if credential == "query":
        assert got.path == f"/orders/7?size=2&api_key={bench.keys[system.ORDERS_ENV]}" or \
            sorted(got.path.split("?", 1)[1].split("&")) == sorted(["size=2", f"api_key={bench.keys[system.ORDERS_ENV]}"]), got.path
    else:
        assert got.json == {"token": bench.keys[system.ORDERS_ENV], "text": "hi"}


# ---------------------------------------------------------------- F11.29, F11.33 to F11.35: replay

def test_f11_29_a_covered_replay_completes_with_the_network_shut(benches: Any) -> None:
    """F11.29: in replay, with connect and name lookup made to raise for every address but
    loopback, a covered run completes; the replayer holds no upstream address, so nothing is
    asked of the hosts the setup names, even hosts that are not on this machine."""
    bench = benches()
    first = recorded(bench, FOUR)
    received = (bench.provider.count(), bench.tools.count())
    away = [{"name": "openai", "url": "https://api.openai.example", "location": "header", "field": "Authorization",
             "format": "Bearer {key}", "env": system.KEY_ENV},
            {"name": "anthropic", "url": "https://api.anthropic.example", "location": "header", "field": "x-api-key",
             "format": "{key}", "env": system.ANTHROPIC_ENV},
            {"name": "orders", "url": bench.orders_url, "location": "query", "field": "api_key", "format": "{key}", "env": system.ORDERS_ENV}]
    bench.relay(hosts=away)
    with s.watching() as seen:
        ran, report = replayed(bench, first, FOUR)
    assert ran.code == 0 and not ran.errored, (ran.stderr, ran.rows)
    assert not seen.left, f"the replayer reached for {seen.left}"
    assert seen.to(bench.provider.port) == 0 and seen.to(bench.tools.port) == 0
    assert (bench.provider.count(), bench.tools.count()) == received
    assert report["misses"] == [] and report["unconsumed"] == []


def test_f11_35_a_replay_gives_every_conversation_what_it_recorded(bench: Any) -> None:
    """F11.35: a recording is of the conversations as they ran, whatever
    their outcome, and a replay gives each the outcome it had."""
    first = recorded(bench, FOUR, replicates=2)
    assert set(first.outcomes.values()) == {"resolved", "wrong_refund"}, first.outcomes
    assert len(bench.tapes()) == 8, "a conversation was left off the tapes"
    ran, report = replayed(bench, first, FOUR, replicates=2)
    assert ran.outcomes == first.outcomes
    assert [(r["config_hash"], r["seed"], r["t"]) for r in ran.rows] == [(r["config_hash"], r["seed"], r["t"]) for r in first.rows]
    assert report["misses"] == [] and report["unconsumed"] == [] and report["judge_served"] is False


def test_f11_35_the_same_ask_twice_is_two_occurrences_answered_in_order(benches: Any) -> None:
    """F11.35: the same request made twice is two exchanges with one key,
    occurrences 0 and 1, and a replay answers them in that order."""
    bench = benches(scenarios=[{"id": "order-status", "input": "raw Again; raw Again"}])
    count = iter(range(1, 100))
    bench.provider.say = lambda got: f"answer number {next(count)}"
    first = recorded(bench)
    _, exchanges = bench.tape("order-status")
    assert [e["occurrence"] for e in exchanges] == [0, 1] and exchanges[0]["key"] == exchanges[1]["key"]
    ran, _ = replayed(bench, first)
    assert [fmt.unb64(h["body"]) for h in ran.held("raw")] == [fmt.unb64(e["response_body"]) for e in exchanges]
    assert b"answer number 1" in fmt.unb64(ran.held("raw")[0]["body"]) and b"answer number 2" in fmt.unb64(ran.held("raw")[1]["body"])


def test_f11_33_a_miss_is_an_error_and_never_a_live_call(bench: Any) -> None:
    """F11.33: a request with no exchange on the tape gets the gateway's
    error, the provider receives nothing, and the conversation ends for a reason that is not the
    system's. This holds with a real-looking key in the environment."""
    first = recorded(bench)
    received = bench.provider.count()
    bench.relay(scenarios=[{"id": "order-status", "input": "ask Something that was never recorded"}])
    assert bench.environ()[system.KEY_ENV].startswith("sk-")
    with s.watching() as seen:
        ran, report = replayed(bench, first)
    assert bench.provider.count() == received and seen.to(bench.provider.port) == 0, "a missed request was forwarded"
    [row] = ran.rows
    assert row["outcome"] is None and row["error"], "a miss was given an outcome"
    assert [{k: m[k] for k in ("side", "ordinal", "namespace")} for m in report["misses"]] == [{"side": "new", "ordinal": 0, "namespace": "agent"}]


def test_f11_33_the_gateways_answer_to_a_miss_is_an_error(bench: Any) -> None:
    """F11.33: by hand on the wire, a missed request is answered with an error status, and the
    close report counts it."""
    first = bench.record()
    wire = s.Wire(first)
    wire.open(seed=9)
    wire.chat("agent", "on the tape")
    wire.close()
    bench.close(first)
    session = bench.gateway("replay")
    again = s.Wire(session)
    assert again.open(seed=9).status == 200
    assert again.chat("agent", "never asked before").status >= 400
    report = again.close().json
    assert report["misses"] == 1 and report["unconsumed"] == 1
    bench.close(session)
    assert bench.provider.count() == 1


def test_f11_34_the_report_lists_misses_exchanges_never_asked_for_and_the_judge(bench: Any) -> None:
    """F11.34: `replay.json` is `poisson.lab.replay/1` and lists every miss with its
    ordinal and namespace, every exchange never asked for, and whether a `judge` exchange was
    served."""
    first = bench.record()
    wire = s.Wire(first)
    wire.open(seed=9)
    wire.chat("agent", "one")
    wire.chat("judge", "is it right?", model=system.CUSTOMER_MODEL)
    wire.chat("agent", "two")
    wire.close()
    bench.close(first)
    session = bench.gateway("replay")
    again = s.Wire(session)
    again.open(seed=9)
    assert again.chat("agent", "one").status == 200
    assert again.chat("judge", "is it right?", model=system.CUSTOMER_MODEL).status == 200
    assert again.chat("user", "nobody recorded this").status >= 400
    again.close()
    bench.close(session)
    report = bench.json("replay.json")
    assert report["schema"] == fmt.REPLAY_SCHEMA and set(report) >= {"schema", "misses", "unconsumed", "judge_served"}
    assert [{k: m[k] for k in ("side", "ordinal", "namespace")} for m in report["misses"]] == [{"side": "new", "ordinal": 2, "namespace": "user"}]
    assert [{k: m[k] for k in ("side", "ordinal", "namespace")} for m in report["unconsumed"]] == [{"side": "new", "ordinal": 2, "namespace": "agent"}]
    assert report["judge_served"] is True
    for item in (*report["misses"], *report["unconsumed"]):
        assert not fmt.holds(item, "nobody recorded this") and not fmt.holds(item, "two")


def test_f11_34_a_tape_holding_another_namespace_is_refused_when_read(bench: Any) -> None:
    """F11.34: no namespace but the four is the open format's; a tape holding another is
    refused when it is read, so the conversation it names does not replay."""
    first = recorded(bench)
    [path] = bench.tapes()
    header, exchanges = fmt.read_tape(path)
    fmt.write_tape(path, header, [{**e, "namespace": "onboard"} for e in exchanges])
    ran, _ = replayed(bench, first)
    assert [r["outcome"] for r in ran.rows] == [None]


# ---------------------------------------------------------------- F11.61: what decides whether tapes serve

def test_f11_61_tapes_follow_the_requests_and_not_the_rest_of_the_setup(benches: Any) -> None:
    """F11.61: with the setup changed in its cap, a citation, a comment and its key
    order, a replay has zero misses."""
    bench = benches()
    first = recorded(bench, FOUR)
    bench.relay(cap=9.5, cited="cs-agents:agent/app.py:99", comment="A comment that reaches no request.", reverse=True)
    ran, report = replayed(bench, first, FOUR)
    assert ran.outcomes == first.outcomes and not ran.errored, ran.rows
    assert report["misses"] == [] and report["unconsumed"] == []


@pytest.mark.parametrize("change", ("prompt", "model", "input", "tools"))
def test_f11_61_a_change_that_alters_a_request_misses(benches: Any, change: str) -> None:
    """F11.61: with a prompt, a model name, a scenario's input or a tool definition changed, the
    replay misses, at the first request, in the `agent` namespace. Changing every header's
    fingerprint changes nothing: the fingerprint chooses no tape."""
    bench = benches(scenarios=[{"id": "order-status", "input": "ask Where is order 7?"}])
    first = recorded(bench)
    for path in bench.tapes():                                   # the fingerprint decides nothing
        header, exchanges = fmt.read_tape(path)
        fmt.write_tape(path, {**header, "fingerprint": "0" * 64}, exchanges)
    ran, report = replayed(bench, first)
    assert not ran.errored and report["misses"] == [], "a changed fingerprint made a covered replay miss"
    changed = {"prompt": {"app": {"prompt": "You are a different agent now."}},
               "model": {"model": system.CUSTOMER_MODEL},
               "input": {"scenarios": [{"id": "order-status", "input": "ask Where is order 8?"}]},
               "tools": {"app": {"tools": [{"type": "function", "function": {"name": "another_tool", "parameters": {"type": "object"}}}]}}}[change]
    bench.relay(**changed)
    ran, report = replayed(bench, first)
    assert [r["outcome"] for r in ran.rows] == [None]
    assert [(m["ordinal"], m["namespace"]) for m in report["misses"]] == [(0, "agent")]


def test_f11_61_a_changed_scenario_id_has_no_tape_of_its_name(benches: Any) -> None:
    """F11.61: the tape's name holds the cell's hash, so a scenario under another
    id has no tape: the open answers that it was not recorded."""
    bench = benches(scenarios=[{"id": "order-status", "input": "ask Where is order 7?"}])
    first = recorded(bench)
    bench.relay(scenarios=[{"id": "order-state", "input": "ask Where is order 7?"}])
    session = bench.gateway("replay")
    ran = bench.sweep(session, ["order-state"], pair_with=first.run_id)
    bench.close(session)
    assert [r["outcome"] for r in ran.rows] == [None]
    assert bench.provider.count() == 1
