"""The price a setup file gives for the model it requests, `[model.price]`.

It is used where the lab's price table has no row for that model: by the gateway that counts a
run's calls against its cap, by the plan that estimates the run, and by the check that a cap can
hold one call. The table's own row stands for a model it has. What the file gives no price for is
counted at the highest multiple the table has, so the cap stays a hard stop. Every figure here is
worked out by hand from the file's three prices.
"""

from __future__ import annotations

import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

import f11_support as s
import f11_system as system
import pp_support as pp

MODEL = system.UNPRICED_MODEL
READ = "2026-12-30"
#: $2 a million input tokens, $0.50 cached and $8 output.
PRICE = {"input": 2.0, "output": 8.0, "cached_input": 0.5, "read_on": READ}
ASKS = [{"id": "order-status", "input": "ask Where is order 7?; tool lookup_order"}, {"id": "other", "input": "ask Something else; tool lookup_order"}]
LINE = (f"The price of the system's model is poisson.toml's, read {READ}: $2 a million input tokens, $0.50 cached, and $8 a million "
        "output tokens. Cache writes and very long prompts are counted at the highest rate the lab's price table has for OpenAI.")


def text_of(price: dict[str, Any]) -> str:
    return "\n[model.price]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in price.items())


def options(model: str = MODEL, price: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    return {"model": model, "extra": text_of(PRICE if price is None else price), "scenarios": ASKS, **more}


def openai(prompt: int, out: int, cached: int = 0) -> dict[str, Any]:
    return {"prompt_tokens": prompt, "completion_tokens": out, "total_tokens": prompt + out, "prompt_tokens_details": {"cached_tokens": cached}}


def counted(bench: Any, usage: dict[str, Any], *, route: str = "chat", model: str = MODEL, cap: str = "500", **asks: Any) -> Decimal:
    """What the gateway counts for one answered call that reported this usage."""
    bench.provider.usage = lambda got: usage
    session = bench.gateway("live", cap_usd=cap)
    wire = s.Wire(session)
    wire.open()
    said = getattr(wire, route)("agent", "hello", model=model, **asks)
    assert said.status == 200, said
    wire.close()
    return Decimal(bench.ledger()[-1]["cost_usd"])


# ---------------------------------------------------------------- what a call counts

@pytest.mark.parametrize(("usage", "asks", "dollars"), [
    # OpenAI does not count its cache writes apart: each uncached token is counted as one, at 1.25 times input.
    (openai(1000, 200), {}, "0.0041"),
    (openai(1000, 200, cached=400), {}, "0.0033"),
    # A cache kept twelve hours is written at 2.5 times input.
    (openai(1000, 200), {"prompt_cache_options": {"ttl": "12h"}}, "0.0066"),
    # A prompt over 272,000 tokens: twice the input, and one and a half times the output.
    (openai(300_000, 200), {}, "1.5024"),
    (openai(300_000, 200, cached=300_000), {}, "0.3024"),
], ids=["plain", "cached", "kept-12h", "long", "long-cached"])
def test_a_call_to_an_openai_model_counts_at_the_files_price(benches: Any, usage: Any, asks: Any, dollars: str) -> None:
    assert counted(benches(**options()), usage, max_tokens=200, **asks) == Decimal(dollars)


@pytest.mark.parametrize(("usage", "dollars"), [
    ({"input_tokens": 1000, "output_tokens": 200}, "0.0036"),
    ({"input_tokens": 0, "output_tokens": 200, "cache_read_input_tokens": 1000}, "0.0021"),
    ({"input_tokens": 0, "output_tokens": 200, "cache_creation_input_tokens": 1000}, "0.0041"),
    ({"input_tokens": 0, "output_tokens": 200, "cache_creation_input_tokens": 1000, "cache_creation": {"ephemeral_1h_input_tokens": 1000}}, "0.0056"),
    # The table has one Anthropic model that bills more for a prompt over 100,000 tokens: five times.
    ({"input_tokens": 150_000, "output_tokens": 200}, "1.508"),
], ids=["plain", "cached", "written-5m", "written-1h", "long"])
def test_a_call_to_an_anthropic_model_counts_at_the_files_price(benches: Any, usage: Any, dollars: str) -> None:
    bench = benches(**options("claude-made-up-9", client="anthropic", instrument=("anthropic",)))
    assert counted(bench, usage, route="messages", model="claude-made-up-9") == Decimal(dollars)


def test_a_file_with_no_cached_price_counts_a_cached_token_as_input(benches: Any) -> None:
    bench = benches(**options(price={"input": 2.0, "output": 8.0}))
    assert counted(bench, openai(1000, 0, cached=1000), max_tokens=200) == Decimal("0.002")


def test_the_tables_price_stands_for_a_model_it_has(benches: Any, worlds: Any) -> None:
    """The file says a thousandth of the table's price for a model the table has: the table's is counted."""
    cheap = {"input": 0.0004, "output": 0.0016, "read_on": READ}
    row = s.price_row(system.MODEL)
    usage = openai(1000, 200)
    assert counted(benches(**options(system.MODEL, cheap)), usage, model=system.MODEL, max_tokens=200) == \
        s.lab("poisson_labs.tape._prices").cost(usage, row, "30m") > Decimal("0.0005")
    plan = worlds(system_options=options(system.MODEL, cheap)).planned(kind="smoke")
    assert plan["ready"] is True and not [one for one in plan["says"] if "poisson.toml's" in one], plan["says"]


def test_the_files_price_prices_no_other_model(benches: Any, worlds: Any) -> None:
    bench = benches(**options())
    wire = s.Wire(bench.gateway("live"))
    wire.open()
    assert wire.chat("agent", "hello", model="another-made-up-model").status == 422 and bench.provider.count() == 0
    world = worlds(system_options=options())
    plan = world.planned(kind="smoke", arm={"kind": "model", "model": "another-made-up-model"})
    told = plan["not_ready"]
    assert told["reason"] == "cannot_price" and told["names"] == ["another-made-up-model"], told
    assert told["sentence"].endswith("so a run could not be held to its cap. Name another model."), told["sentence"]


@pytest.mark.parametrize(("price", "kinds"), [
    ({"input": 0, "output": 8.0}, "input"), ({"input": 2.0, "output": 0}, "output"), ({"input": 0, "output": 0}, "input and output")])
def test_a_price_of_nothing_is_no_price(benches: Any, worlds: Any, price: dict[str, Any], kinds: str) -> None:
    """Tokens at $0 would never count against the cap: nothing is sent, and the plan says why."""
    bench = benches(**options(price=price))
    wire = s.Wire(bench.gateway("live"))
    wire.open()
    assert wire.chat("agent", "hello", model=MODEL, max_tokens=5).status == 422 and bench.provider.count() == 0
    plan = worlds(system_options=options(price=price)).planned(kind="smoke")
    told = plan["not_ready"]
    version = importlib.import_module("poisson_labs.server._runs").lab_version()
    assert plan["ready"] is False and told["reason"] == "cannot_price" and told["sentence"] == (
        f"The price table (version {version}) holds no price for {MODEL}, and poisson.toml gives its {kinds} price as 0, so a run could "
        "not be held to its cap. Name another model, or give its price under [model.price] in poisson.toml."), told


# ---------------------------------------------------------------- the cap

def test_the_gateway_sends_nothing_past_what_the_cap_holds_at_the_files_price(benches: Any) -> None:
    """A call of 50 prompt tokens and 200 output costs $0.001725. It is held, before it is sent, at
    its request's bytes and its 200 tokens at the dearest rates: a little over $0.0024. Under a cap
    of $0.006 two are sent; with $0.00255 left, the third is not."""
    bench = benches(**options())
    bench.provider.usage = lambda got: openai(50, 200)
    session = bench.gateway("live", cap_usd="0.006")
    wire = s.Wire(session)
    wire.open()
    said = [wire.chat("agent", "hello", model=MODEL, max_tokens=200).status for _ in range(3)]
    assert said[:2] == [200, 200] and said[2] != 200 and bench.provider.count() == 2, said
    assert Decimal(session.spent_usd) == Decimal("0.00345")


def test_a_call_that_names_no_limit_is_held_at_the_most_output_of_the_providers_models(benches: Any) -> None:
    """128,000 tokens at $12 a million, the long rate: $1.536 and the request."""
    bench = benches(**options())
    session = bench.gateway("live", cap_usd="1.50")
    wire = s.Wire(session)
    wire.open()
    assert wire.chat("agent", "hello", model=MODEL).status != 200 and bench.provider.count() == 0
    held = session.refused_call
    assert held["max_output_tokens"] == 128_000 and Decimal("1.536") < Decimal(held["held_usd"]) < Decimal("1.54"), held
    said = importlib.import_module("poisson_labs.words").refused_call(held, "1.50")
    assert "the cost of the most output any of its provider's models in the lab's price table gives (128,000 tokens)" in said, said


def test_a_run_stops_where_the_files_price_says(worlds: Any) -> None:
    """Every answer is 128,000 tokens long, $1.024 and its request. A cap of $3.50 holds two of the
    four conversations: a third would have to be held at more than the $1.45 left."""
    world = worlds(system_options=options())
    world.provider.usage = lambda got: openai(10, 128_000)
    plan, job = world.run(kind="baseline", cap_usd="3.50")
    assert plan["ready"] is True and plan["episodes"] == 4, plan["not_ready"]
    assert job["status"] == "stopped" and world.provider.count() == 2, job
    assert Decimal(job["progress"]["spent_usd"]) == 2 * Decimal("1.024025") <= Decimal("3.50"), job["progress"]


def test_a_plan_whose_cap_cannot_hold_one_call_at_the_files_price_is_not_ready(worlds: Any) -> None:
    """A request of 32 KiB at $10 a million, the dearest a twelve-hour write of a long prompt is
    billed, and 128,000 tokens at $12: $1.86368."""
    world = worlds(system_options=options())
    plan = world.planned(kind="baseline", cap_usd="1.80")
    told = plan["not_ready"] or {}
    assert plan["ready"] is False and told["reason"] == "cap_under_hold" and Decimal(told["held_usd"]) == Decimal("1.86368"), told
    assert "of its request and of the most output any of its provider's models in the lab's price table gives (128,000 tokens)" in told["sentence"]
    assert world.planned(kind="baseline", cap_usd=told["fits_usd"])["ready"] is True


# ---------------------------------------------------------------- what the plan says

def test_a_plan_is_estimated_at_the_files_price_and_says_whose_it_is(worlds: Any) -> None:
    from poisson_labs.words import _measure as measures

    world = worlds(measured=False, system_options=options())
    for one in ASKS:
        pp.smoke(world, one["id"])
    plan = world.planned(kind="baseline")
    assert plan["ready"] is True and Decimal(plan["estimate_usd"]) == 4 * Decimal("0.0041"), (plan["estimate_usd"], plan["not_ready"])
    assert plan["says"].count(LINE) == 1, plan["says"]
    assert measures.row(plan).endswith(f"; prices of poisson.toml, read {READ}"), measures.row(plan)
    assert plan["estimate_source"].endswith(f" and of poisson.toml, read {READ}"), plan["estimate_source"]


@pytest.mark.parametrize(("cached", "shown"), [(0.5, "$0.50"), (2.0, "$2"), (5.0, "$2")], ids=["below input", "as input", "above input"])
def test_a_plan_names_the_price_a_cached_token_is_counted_at(benches: Any, worlds: Any, cached: float, shown: str) -> None:
    """A cached token never counts above an input one: a file that gives it a higher price has it
    counted, and named on the plan, at the input price."""
    price = {**PRICE, "cached_input": cached}
    plan = worlds(system_options=options(price=price)).planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    assert plan["says"].count(LINE.replace("$0.50 cached", f"{shown} cached")) == 1, plan["says"]
    million = counted(benches(**options(price=price)), openai(1_000, 0, cached=1_000), max_tokens=200) * 1_000
    assert million == Decimal(shown.removeprefix("$"))


def test_an_edited_price_makes_the_next_plans_estimate(worlds: Any) -> None:
    """The conversations already run are priced at the file as it stands now."""
    world = worlds(measured=False, system_options=options())
    for one in ASKS:
        pp.smoke(world, one["id"])
    world.relay(**options(price={"input": 4.0, "output": 16.0}))
    plan = world.planned(kind="baseline")
    assert Decimal(plan["estimate_usd"]) == 4 * Decimal("0.0082"), (plan["estimate_usd"], plan["not_ready"])


def test_a_price_with_no_date_says_so(worlds: Any) -> None:
    plan = worlds(system_options=options(price={"input": 2.0, "output": 8.0})).planned(kind="smoke")
    [said] = [one for one in plan["says"] if one.startswith("The price of")]
    assert said.startswith("The price of the system's model is poisson.toml's, with no date given: $2 a million input tokens, $2 cached, and $8")


def test_a_plan_that_calls_the_model_nowhere_says_nothing_of_its_price(worlds: Any) -> None:
    plan = worlds(system_options=options()).planned(kind="smoke", arm={"kind": "model", "model": system.MODEL})
    assert plan["ready"] is True and not [one for one in plan["says"] if one.startswith("The price of")], plan["says"]


@pytest.mark.parametrize("model", [MODEL, system.MODEL], ids=["the-files", "the-tables"])
def test_the_terminal_and_the_coding_agent_say_whose_price_it_is(worlds: Any, model: str) -> None:
    cli, mcp = importlib.import_module("poisson_labs.setup_cli"), importlib.import_module("poisson_labs.mcp_plan")
    plan = worlds(system_options=options(model)).planned(kind="smoke")
    wanted = 1 if model == MODEL else 0
    assert cli.plan_lines(plan).count(f"           price     {LINE}") == wanted, cli.plan_lines(plan)
    lines = mcp._plan_lines(plan, mcp._conversations(plan), mcp._cost(plan), mcp._can_catch(plan), mcp._same(plan), mcp.IN_TOOL)
    assert [one["sentence"] for one in lines if one["about"] == "price"] == [LINE] * wanted, lines


# ---------------------------------------------------------------- the other plans

def test_an_experiment_is_held_to_the_files_price_and_says_so(worlds: Any) -> None:
    """One side runs the model the file prices and the other one of the table's."""
    world = worlds(system_options=options())
    asked = {"kind": "experiment", "arms": {"b": {"kind": "model", "model": system.MODEL}}, "max_mde": "0.10"}
    for arm in ({}, {"arm": asked["arms"]["b"]}):
        world.measure({"kind": "baseline", **arm})
    under = world.planned(**asked, cap_usd="1.00")
    told = under["not_ready"] or {}
    assert told.get("reason") == "cap_under_hold" and told["names"] == [MODEL], told
    plan = world.planned(**asked, cap_usd="50.00")
    assert plan["ready"] is True and plan["says"].count(LINE) == 1, (plan["not_ready"], plan["says"])


def test_a_kept_plan_looked_at_again_is_held_to_the_files_price(worlds: Any) -> None:
    """Its job found, since the plan was made, that the agent's requests are larger: read again, the
    plan's cap no longer holds one call at the file's price."""
    world = worlds(system_options=options())
    plan = world.planned(kind="baseline", cap_usd="2.00")
    assert plan["ready"] is True, plan["not_ready"]
    world.names_a_limit(None, held=100_000)
    again = world.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert again["ready"] is False and again["not_ready"]["reason"] == "cap_under_hold", again["not_ready"]


def test_a_call_on_the_other_providers_route_is_counted_at_that_providers_multiples(benches: Any) -> None:
    """The setup's client is OpenAI's, and a judge asks the same model at Anthropic's route: a
    five-minute cache write is 1.25 times input there, as the call and as its conversation's line."""
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 1000}
    bench = benches(**options("claude-made-up-9"))
    assert counted(bench, usage, route="messages", model="claude-made-up-9") == Decimal("0.0025")
    prices = s.lab("poisson_labs.tape._prices")
    spec = importlib.import_module("poisson_labs.harness.setup").load_setup(bench.setup).model
    assert prices.line_cost({"calls": [{"model": "claude-made-up-9", "usage": usage}]}, prices.rows_for(spec)) == Decimal("0.0025")


def test_a_recordings_manifest_holds_the_files_price(benches: Any) -> None:
    bench = benches(**options())
    wire = s.Wire(session := bench.gateway("record"))
    wire.open()
    assert wire.chat("agent", "hello", model=MODEL, max_tokens=5).status == 200
    wire.close()
    session.close()
    [manifest] = (bench.job / "tapes").rglob("manifest.json")
    assert json.loads(manifest.read_text(encoding="utf-8"))["price_row"] == {
        "provider": "openai", "model": MODEL, "input_usd_per_mtok": "2", "output_usd_per_mtok": "8", "as_of": READ}


def test_a_conversation_that_was_cut_off_is_not_a_model_with_no_price(worlds: Any) -> None:
    """What holds the plan back is the scenario no finished conversation has measured."""
    world = worlds(measured=False, system_options=options())
    for one in ASKS:
        job = pp.smoke(world, one["id"])
        pp.edit(world, job["name"], lambda line: line.update(cut="cap"))
    told = world.planned(kind="baseline")["not_ready"]
    assert told["reason"] == "not_measured", told


#: Where each kind of plan asks whether its cap can hold one call, and the test that tries it with a
#: model only the setup file prices, under a cap that cannot.
TRIED = {
    "demo_recording/_plan.py": ["tests/demo_recording/test_dr_file_price.py::test_a_recording_is_held_to_the_files_price"],
    "experiment/_plan.py": ["test_an_experiment_is_held_to_the_files_price_and_says_so"],
    "fix/_plan.py": ["tests/f15_fix/test_f15_file_price.py::test_a_fix_check_is_held_to_the_files_price"],
    "server/_calls.py": ["test_a_plan_whose_cap_cannot_hold_one_call_at_the_files_price_is_not_ready",
                         "test_a_kept_plan_looked_at_again_is_held_to_the_files_price"],
    "server/_pinjob.py": ["tests/f17_pinned/test_f17_file_price.py::test_a_pin_is_held_to_the_files_price"],
}


def test_every_plans_cap_check_is_given_the_files_price() -> None:
    """Each kind of plan asks whether its cap can hold one call: with no price rows given, a model
    the setup file prices would hold nothing there. Each gives the rows its system's calls are priced
    at, and has a test that tries it (`TRIED`)."""
    import ast
    from pathlib import Path

    def called(node: ast.AST) -> str | None:
        return (getattr(node.func, "attr", None) or getattr(node.func, "id", None)) if isinstance(node, ast.Call) else None

    source = Path(importlib.import_module("poisson_labs").__file__).parent
    asked = [(file.relative_to(source).as_posix(), {word.arg: called(word.value) for word in node.keywords})
             for file in sorted(source.rglob("*.py")) for node in ast.walk(ast.parse(file.read_text(encoding="utf-8")))
             if called(node) == "cap_under_hold"]
    assert len(asked) == 6 and all(words.get("rows") == "price_rows" for _, words in asked), asked
    assert sorted(file for file, _ in asked) == sorted(file for file, tests in TRIED.items() for _ in tests)
    for file, _, name in (one.rpartition("::") for tests in TRIED.values() for one in tests):
        held = Path(__file__) if not file else Path(__file__).parents[2] / file
        assert f"def {name}(" in held.read_text(encoding="utf-8"), (file, name)
