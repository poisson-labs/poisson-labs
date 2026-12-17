"""What the gateway holds for a call, read from the request as its own endpoint reads it: the
endpoint's own limit fields, every answer the request asks for, and the parts of it whose size
its bytes do not bound (an image, a file, a document).

Each test starts the gateway through the build's own entry and speaks its wire itself, against
F11's stand-in provider. A provider that reports no usage has its call counted at what was held
for it, so the tally after one such call is the hold. Nothing here calls a model or spends.
"""

from __future__ import annotations

import datetime
import importlib
import json
from decimal import Decimal
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s
import f11_system as system

TAPE = "poisson_labs.tape"
PRICES = "poisson_labs.tape._prices"
CHAT, MESSAGES = "v1/chat/completions", "v1/messages"
OPENAI, ANTHROPIC = system.MODEL, system.CUSTOMER_MODEL_ANTHROPIC
#: The figures the price table holds for the two models, as their providers publish them: the
#: most tokens one image is billed, the context window, the maximum output.
IMAGE = {OPENAI: 9954, ANTHROPIC: 4784}
WINDOW = {OPENAI: 1_047_576, ANTHROPIC: 1_000_000}
MOST_OUTPUT = {OPENAI: 32768, ANTHROPIC: 128000}
URL = "https://images.example.invalid/receipt.png"
#: A 1x1 PNG, inline: 68 bytes that cost what an image costs.
TINY_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


def gateway(bench: Any, cap: str, **more: Any) -> Any:
    session = s.lab(TAPE).gateway(mode="live", folder=bench.job, side="new", environ=bench.environ(), cap_usd=cap, **more)
    bench._sessions.append(session)
    return session


def provider_calls(bench: Any) -> list[Any]:
    with bench.provider._lock:
        got = list(bench.provider.got)
    return [one for one in got if one.route.endswith(("/chat/completions", "/messages"))]


def request(model: str, content: Any, **more: Any) -> tuple[str, bytes]:
    """A request for the model's own endpoint, as bytes: the path it is sent to, and the body."""
    doc = {"model": model, "messages": [{"role": "user", "content": content}], **more}
    return (MESSAGES if model == ANTHROPIC else CHAT), json.dumps(doc).encode()


def send(wire: Any, path: str, body: bytes) -> Any:
    headers = ({"x-api-key": fmt.PLACEHOLDER, "anthropic-version": "2023-06-01"} if path == MESSAGES
               else {"Authorization": f"Bearer {fmt.PLACEHOLDER}"})
    return wire.send("POST", f"{'user' if path == MESSAGES else 'agent'}/{path}", body, headers)


def hold(model: str, body: bytes, output: int, more_input: int = 0) -> Decimal:
    """The worst case of a request of these bytes and `more_input` further input tokens, at
    `output` output tokens, as the table's row prices it."""
    prices = importlib.import_module(PRICES)
    provider = "anthropic" if model == ANTHROPIC else "openai"
    return prices.worst_case(len(body) + more_input, output, prices.price_row(model, provider=provider), "30m" if provider == "openai" else None)


def held_for(bench: Any, path: str, body: bytes, cap: str = "500.00") -> Decimal:
    """What the gateway holds for one request: sent under a cap far above it to a provider
    that reports no usage, it is counted at what was held."""
    bench.provider.usage = lambda got: None
    session = gateway(bench, cap)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = send(wire, path, body)
    assert said.status == 200, (said.status, said.body[:300])
    spent = Decimal(session.spent_usd)
    wire.close()
    bench.close(session)
    return spent


def refused_under(bench: Any, path: str, body: bytes, cap: str) -> dict[str, Any]:
    """Send one request under a cap and hold that it was refused before it was sent: the
    provider got nothing and nothing was spent. Gives what the session kept of the call."""
    session = gateway(bench, cap)
    wire = s.Wire(session)
    assert wire.open().status == 200
    said = send(wire, path, body)
    assert said.status == 402, (said.status, said.body[:300])
    assert provider_calls(bench) == [] and Decimal(session.spent_usd or "0") == 0, (len(provider_calls(bench)), session.spent_usd)
    refused = session.refused_call
    assert refused is not None, "the session kept nothing of the call it refused"
    wire.close()
    bench.close(session)
    return refused


# ---------------------------------------------------------------- a request that asks for several answers

def test_a_request_for_five_answers_is_held_at_five_output_limits_and_refused_under_a_cap_that_fits_one(benches: Any) -> None:
    """A chat completions request with `n` of 5 is billed the output of five answers. Under a
    cap that holds one answer's limit and not five it is refused before it is sent, and what
    was held is five limits; the same request for one answer is sent under that cap."""
    path, five = request(OPENAI, "five answers", max_completion_tokens=8000, n=5)
    _, one = request(OPENAI, "five answers", max_completion_tokens=8000)
    assert hold(OPENAI, one, 8000) < Decimal("0.05") < hold(OPENAI, five, 5 * 8000)
    refused = refused_under(benches(), path, five, "0.05")
    assert Decimal(refused["held_usd"]) == hold(OPENAI, five, 5 * 8000), refused
    assert refused["output_limit"] == 8000, refused
    bench = benches()
    session = gateway(bench, "0.05")
    wire = s.Wire(session)
    wire.open()
    assert send(wire, path, one).status == 200 and len(provider_calls(bench)) == 1


@pytest.mark.parametrize("more, answers", [({"n": 3}, 3), ({"n": 1}, 1), ({"n": None}, 1), ({"n": 2.0}, 2), ({"n": 2.5}, 3),
                                           ({"n": True}, 1), ({"n": "4"}, 1), ({"n": 0}, 1), ({}, 1)])
def test_each_answer_a_chat_completions_request_asks_for_is_held(bench: Any, more: dict[str, Any], answers: int) -> None:
    """The hold counts the output limit once for each answer asked for; a request that names
    no `n`, or one no provider would read as a count, is held as one answer."""
    path, body = request(OPENAI, "several", max_tokens=1000, **more)
    assert held_for(bench, path, body) == hold(OPENAI, body, answers * 1000)


def test_n_with_no_output_limit_is_held_at_the_models_maximum_for_each_answer(bench: Any) -> None:
    path, body = request(OPENAI, "several, no limit", n=4)
    assert held_for(bench, path, body) == hold(OPENAI, body, 4 * MOST_OUTPUT[OPENAI])


def test_the_messages_endpoint_has_no_field_for_several_answers(bench: Any) -> None:
    """`n` is chat completions' field: on the messages endpoint it asks for nothing more."""
    path, body = request(ANTHROPIC, "one answer", max_tokens=64, n=5)
    assert held_for(bench, path, body) == hold(ANTHROPIC, body, 64)


def test_a_prediction_is_held_as_output_beside_the_limit(bench: Any) -> None:
    """The part of a chat completions request's `prediction` the answer does not use is billed
    as output: no more tokens than the prediction has bytes, held at the output rate beside
    the output limit."""
    prediction = {"type": "content", "content": "def total(rows):\n    return sum(row.cost for row in rows)\n" * 40}
    path, body = request(OPENAI, "rewrite it", max_tokens=500, prediction=prediction)
    size = len(json.dumps(prediction, ensure_ascii=False).encode())
    assert size > 2000 and held_for(bench, path, body) == hold(OPENAI, body, 500 + size)


# ---------------------------------------------------------------- the limit fields are each endpoint's own

@pytest.mark.parametrize("model, more, limit", [
    (OPENAI, {"max_output_tokens": 1}, None),                                   # another endpoint's field limits nothing
    (OPENAI, {"max_output_tokens": 1, "max_tokens": 300}, 300),
    (OPENAI, {"max_tokens": 300, "max_completion_tokens": 700}, 700),
    (OPENAI, {"max_completion_tokens": 300}, 300),
    (ANTHROPIC, {"max_tokens": 64, "max_completion_tokens": 9000, "max_output_tokens": 9000}, 64),
    (ANTHROPIC, {"max_completion_tokens": 1}, None),
    (ANTHROPIC, {"max_output_tokens": 1}, None),
])
def test_an_output_limit_is_read_from_the_fields_the_calls_endpoint_takes(bench: Any, model: str, more: dict[str, Any], limit: int | None) -> None:
    """A field an endpoint does not take does not lower what is held: a request that names its
    limit only in another endpoint's field is held at the model's maximum output, and the
    conversation's line keeps the limit the endpoint read, `null` for none."""
    path, body = request(model, "a limit in some field", **more)
    assert held_for(bench, path, body) == hold(model, body, limit if limit is not None else MOST_OUTPUT[model])
    lines = [json.loads(line) for line in (bench.job / "conversations.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [call.get("output_limit", "absent") for call in lines[0]["calls"]] == [limit], lines[0]["calls"]


def test_chat_completions_naming_only_another_endpoints_limit_is_refused_under_a_cap_below_the_models_maximum(bench: Any) -> None:
    """A chat completions request whose only limit is `max_output_tokens: 1` can be answered
    with the model's whole maximum output. Under a cap below that it is not sent."""
    path, body = request(OPENAI, "a limit the endpoint does not read", max_output_tokens=1)
    assert Decimal("0.02") < hold(OPENAI, body, MOST_OUTPUT[OPENAI])
    refused = refused_under(bench, path, body, "0.02")
    assert refused["output_limit"] is None and refused["max_output_tokens"] == MOST_OUTPUT[OPENAI], refused
    assert Decimal(refused["held_usd"]) == hold(OPENAI, body, MOST_OUTPUT[OPENAI]), refused


# ---------------------------------------------------------------- parts whose size the bytes do not bound

def image_url(url: str = URL) -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": url}}


def image(source: dict[str, Any]) -> dict[str, Any]:
    return {"type": "image", "source": source}


def document(source: dict[str, Any]) -> dict[str, Any]:
    return {"type": "document", "source": source}


TEXT = {"type": "text", "text": "what does this show?"}
PARTS = [
    # chat completions
    (OPENAI, [TEXT, image_url()], 1, 0),
    (OPENAI, [TEXT, image_url("data:image/png;base64," + TINY_PNG)], 1, 0),
    (OPENAI, [TEXT, image_url(), image_url(), image_url()], 3, 0),
    (OPENAI, [TEXT, {"type": "file", "file": {"file_id": "file-made-up-1"}}], 0, 1),
    (OPENAI, [TEXT, {"type": "file", "file": {"filename": "a.pdf", "file_data": "data:application/pdf;base64,JVBERi0xLjQK"}}], 0, 1),
    (OPENAI, [TEXT, {"type": "input_audio", "input_audio": {"data": "UklGRg==", "format": "wav"}}], 0, 1),
    (OPENAI, [TEXT, {"type": "a_kind_of_part_nobody_knows", "url": URL}], 0, 1),
    (OPENAI, [TEXT, image_url(), {"type": "file", "file": {"file_id": "file-made-up-1"}}], 1, 1),
    (OPENAI, [TEXT, {"type": "text", "text": "and this?"}], 0, 0),
    # messages
    (ANTHROPIC, [TEXT, image({"type": "url", "url": URL})], 1, 0),
    (ANTHROPIC, [TEXT, image({"type": "file", "file_id": "file_made_up_1"})], 1, 0),
    (ANTHROPIC, [TEXT, image({"type": "base64", "media_type": "image/png", "data": TINY_PNG})], 1, 0),
    (ANTHROPIC, [TEXT, document({"type": "url", "url": "https://files.example.invalid/a.pdf"})], 0, 1),
    (ANTHROPIC, [TEXT, document({"type": "file", "file_id": "file_made_up_2"})], 0, 1),
    (ANTHROPIC, [TEXT, document({"type": "base64", "media_type": "application/pdf", "data": "JVBERi0xLjQK"})], 0, 1),
    (ANTHROPIC, [TEXT, document({"type": "text", "media_type": "text/plain", "data": "plain words"})], 0, 0),
    (ANTHROPIC, [TEXT, document({"type": "content", "content": [TEXT, image({"type": "url", "url": URL})]})], 1, 0),
    (ANTHROPIC, [{"type": "tool_result", "tool_use_id": "toolu_1", "content": [TEXT, image({"type": "url", "url": URL})]}], 1, 0),
    (ANTHROPIC, [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "words"}, {"type": "thinking", "thinking": "hm", "signature": "s"}], 0, 0),
    (ANTHROPIC, [TEXT, {"type": "container_upload", "file_id": "file_made_up_3"}], 0, 1),
    (ANTHROPIC, [TEXT, document({"type": "file", "file_id": "a"}), document({"type": "file", "file_id": "b"}), image({"type": "url", "url": URL})], 1, 2),
]


def media_tokens(model: str, images: int, others: int) -> int:
    """Each image at the most one image is billed, each other unsized part at the context
    window, and all of them together at no more than the window."""
    return min(images * IMAGE[model] + others * WINDOW[model], WINDOW[model]) if images or others else 0


@pytest.mark.parametrize("model, content, images, others", PARTS)
def test_an_image_a_file_and_a_document_are_held_at_the_most_they_can_be_billed(bench: Any, model: str, content: Any, images: int,
                                                                                 others: int) -> None:
    """An image part is held at the most tokens one image is billed on its model, beside the
    request's bytes, whether it is given inline, by URL or by file id; a file, a document and
    a part of a kind the lab does not know at the model's context window; text parts at their
    bytes alone. Parts held inside a tool's result or a document count the same."""
    path, body = request(model, content, max_tokens=64)
    assert held_for(bench, path, body) == hold(model, body, 64, media_tokens(model, images, others))


def test_an_image_in_the_system_prompt_counts(bench: Any) -> None:
    path, body = request(ANTHROPIC, "hello", max_tokens=64, system=[TEXT, image({"type": "url", "url": URL})])
    assert held_for(bench, path, body) == hold(ANTHROPIC, body, 64, IMAGE[ANTHROPIC])


def test_a_tools_definition_is_not_a_part(bench: Any) -> None:
    """A tool's schema holds `type` keys of its own; none of them is a part of a message."""
    tools = [{"type": "function", "function": {"name": "look", "parameters": {"type": "object", "properties": {"image": {"type": "string"}}}}}]
    path, body = request(OPENAI, "use the tool", max_tokens=64, tools=tools)
    assert held_for(bench, path, body) == hold(OPENAI, body, 64)


@pytest.mark.parametrize("model, part, more", [
    (OPENAI, image_url(), IMAGE[OPENAI]),
    (ANTHROPIC, image({"type": "file", "file_id": "file_made_up_1"}), IMAGE[ANTHROPIC]),
    (OPENAI, {"type": "file", "file": {"file_id": "file-made-up-1"}}, WINDOW[OPENAI]),
    (ANTHROPIC, document({"type": "url", "url": "https://files.example.invalid/a.pdf"}), WINDOW[ANTHROPIC]),
])
def test_a_call_with_a_part_given_by_reference_is_refused_under_a_cap_below_its_hold(bench: Any, model: str, part: dict[str, Any],
                                                                                    more: int) -> None:
    """A request whose image or file is given by URL or by file id carries none of its bytes.
    Under a cap that would hold the request's bytes and its output limit, and does not hold
    the part, it is not sent."""
    path, body = request(model, [TEXT, part], max_tokens=16)
    by_bytes, whole = hold(model, body, 16), hold(model, body, 16, more)
    cap = ((by_bytes + whole) / 2).quantize(Decimal("0.000001"))
    assert by_bytes < cap < whole
    refused = refused_under(bench, path, body, str(cap))
    assert Decimal(refused["held_usd"]) == whole and refused["output_limit"] == 16, refused


def test_a_model_with_no_figure_of_its_own_holds_the_largest_the_table_knows_never_nothing(bench: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a row that carries no image figure an image is held at the model's context window;
    on a row that carries no context window either, at the largest window of any model in the
    table. Never at its bytes alone."""
    prices = importlib.import_module(PRICES)
    shipped = prices.table()
    largest = max(row["max_input_tokens"] for row in shipped)
    assert prices.MOST_INPUT_TOKENS == largest
    path, body = request(OPENAI, [TEXT, image_url()], max_tokens=64)
    for drop, figure in (("max_image", WINDOW[OPENAI]), ("max_i", largest)):
        rows = [{key: value for key, value in row.items() if not key.startswith(drop)} for row in shipped]
        monkeypatch.setattr(prices, "table", lambda rows=rows: [dict(row) for row in rows])
        assert held_for(bench, path, body) == hold(OPENAI, body, 64, figure), drop
        monkeypatch.undo()


def test_every_price_row_names_its_context_window_and_any_image_figure_with_where_it_was_read(bench: Any) -> None:
    """Each row of the price table carries the model's context window with the provider's page
    and the date it was read on, and the same for the most one image is billed where the row
    carries that figure, which is never above the window."""
    prices = importlib.import_module(PRICES)
    rows = prices.table()
    assert rows
    for row in rows:
        model = row.get("model")
        assert type(row.get("max_input_tokens")) is int and row["max_input_tokens"] >= row["max_output_tokens"], model
        assert str(row.get("max_input_source", "")).startswith("https://"), model
        assert type(row.get("max_input_as_of")) is datetime.date and row["max_input_as_of"] <= datetime.date.today(), model
        image_keys = {"max_image_tokens", "max_image_as_of", "max_image_source"}
        assert not (image_keys & set(row)) or image_keys <= set(row), model
        if "max_image_tokens" in row:
            assert type(row["max_image_tokens"]) is int and 0 < row["max_image_tokens"] <= row["max_input_tokens"], model
            assert str(row["max_image_source"]).startswith("https://"), model
            assert type(row["max_image_as_of"]) is datetime.date and row["max_image_as_of"] <= datetime.date.today(), model
    assert {row["model"]: row.get("max_image_tokens") for row in rows if row["model"] in IMAGE} == IMAGE
    assert {row["model"]: row["max_input_tokens"] for row in rows if row["model"] in WINDOW} == WINDOW
