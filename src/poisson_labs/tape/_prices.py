"""What a model call costs: the lab's one price table, read as decimals, and the arithmetic the
gateway bills by.

Each kind of token is billed at its row's own rate: plain input at the input price; a cache read
at the row's cache-read rate; a cache write at the row's 5-minute or 1-hour rate, as the reply
splits it; output at the output price; and, for a prompt longer than the row's
`long_above_tokens`, the row's long rates. A row that names no rate for a kind bills that kind at
its input price. Per million tokens, in decimal. Money finer than six places is rounded up to
six, so a tally is never under what was spent.

OpenAI's chat completions reply counts the tokens it wrote to the cache inside `prompt_tokens`
and does not say how many they were. So for a call the gateway sent to OpenAI, every prompt token
the reply does not report as read from the cache is billed as a cache write: at the row's
30-minute write rate, or its 12-hour rate when the request asked to keep any of its cache for
12 hours (`retention`). The tally is then never below OpenAI's charge.

A request can also ask for what the table's rates do not cover: a tier its provider bills above
the standard rates (`billing_tiers`), or work its provider does beyond what the request bounds
(`provider_tools`). The gateway sends neither.

A setup file may carry the price of the model it requests (`[model.price]`). It is used only for
that model, and only where the table has no row for it (`rows_for`).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from . import _format as fmt

SIX_PLACES = Decimal("0.000001")
MILLION = Decimal(1_000_000)
PRICE_ROW_KEYS = ("provider", "model", "input_usd_per_mtok", "output_usd_per_mtok", "as_of")
#: How long OpenAI keeps what a request writes to its cache: 30 minutes unless the request asks
#: for 12 hours, for all of it (`prompt_cache_options`) or at one content part's breakpoint.
RETENTIONS = ("30m", "12h")
#: The field of a chat completions content part that ends a cached prefix there, with a
#: lifetime of its own.
BREAKPOINT = "prompt_cache_breakpoint"
#: The kinds of cache token a row prices at its own rate.
CACHE_KINDS = ("cache_read", "cache_write_5m", "cache_write_1h", "cache_write_30m", "cache_write_12h")


def retention_of(doc: Any) -> str:
    """The longest an OpenAI request asked any of its cache to be kept: `"12h"` when it sets
    `prompt_cache_options.ttl` to `"12h"`, or when any part of it carries a
    `prompt_cache_breakpoint` whose `ttl` is `"12h"`; else the default, `"30m"`.

    A breakpoint covers the whole prefix before it, and each token is billed once at the
    longest lifetime that covers it, so one 12-hour breakpoint can bill nearly all of a
    request's input at the 12-hour write rate. The reference puts the field on the content
    parts of every kind of message and of a prediction; it is looked for on every object of
    the request, so a part of a kind published later is read too."""
    if not isinstance(doc, Mapping):
        return "30m"
    options = doc.get("prompt_cache_options")
    if isinstance(options, Mapping) and options.get("ttl") == "12h":
        return "12h"
    waiting: list[Any] = [doc]
    while waiting:
        value = waiting.pop()
        if isinstance(value, Mapping):
            held = value.get(BREAKPOINT)
            if isinstance(held, Mapping) and held.get("ttl") == "12h":
                return "12h"
            waiting.extend(value.values())
        elif isinstance(value, (list, tuple)):
            waiting.extend(value)
    return "30m"


def prices_version() -> str:
    """The price table's version: the lab package's, since only a release changes the table."""
    import poisson_labs

    return str(poisson_labs.__version__)


def table() -> list[dict[str, Any]]:
    """The price table's rows, as the model access reads them."""
    from poisson_labs.model import prices

    return [dict(row) for row in prices()]


def price_row(model: str | None, rows: Iterable[Mapping[str, Any]] | None = None, provider: str | None = None) -> dict[str, Any] | None:
    """The table's row for a model, or `None`. With `provider` given, that provider's row is
    taken first where two providers name one model."""
    if not model:
        return None
    found = [dict(row) for row in (table() if rows is None else rows) if row.get("model") == model]
    for row in found:
        if provider is not None and row.get("provider") == provider:
            return row
    return found[0] if found else None


def _most(rows: Iterable[Mapping[str, Any]], key: str, base: str) -> Decimal:
    """The highest multiple any of the rows bills `key` at of its own `base` price; 1 where no
    row gives one."""
    found = [Decimal(1)]
    for row in rows:
        held, of = row.get(key), row.get(base)
        if held is not None and of is not None and Decimal(str(of)) > 0:
            found.append(Decimal(str(held)) / Decimal(str(of)))
    return max(found)


def file_rows(spec: Any, rows: Iterable[Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The price a setup file gives for the model it requests, as rows of the table: one for each
    provider a call can be sent to, the setup's own client's first. None for a file with no
    `[model.price]`, for a model the table has a row for (the table's stands), and for an input
    or output price of 0, under which nothing would count against a cap. `spec` is the setup's
    `[model]`.

    The file gives an input, an output and a cached input price. What it gives none for is billed
    at the highest multiple the table has for that provider, so that no call counts at less than
    its provider can bill for it: a cache write of each kind, and, for a prompt longer than the
    shortest any model of the provider is billed more for, every kind. A call that names no output limit is held at
    the most output any model of the provider gives. `from_file` marks the row."""
    from poisson_labs.harness.frameworks import FRAMEWORKS

    price, model = getattr(spec, "price", None), getattr(spec, "requested", None)
    held = table() if rows is None else [dict(row) for row in rows]
    if price is None or not model or price_row(model, held) is not None or zero_prices(price):
        return []
    client = str(getattr(spec, "client", ""))
    first = str(FRAMEWORKS[client].provider) if client in FRAMEWORKS else client
    return [_file_row(str(model), price, provider, held) for provider in dict.fromkeys((first, "openai", "anthropic"))]


def _file_row(model: str, price: Any, provider: str, held: list[dict[str, Any]]) -> dict[str, Any]:
    """One provider's row of `file_rows`."""
    given, out, cached = (Decimal(str(one)) for one in (price.input, price.output, price.cached_input))
    own = [row for row in held if row.get("provider") == provider]
    dollars = {"input": given, "output": out, "cache_read": cached}
    dollars.update({kind: given * _most(own, f"{kind}_usd_per_mtok", "input_usd_per_mtok") for kind in CACHE_KINDS[1:]})
    made: dict[str, Any] = {"provider": provider, "model": model, "as_of": price.read_on, "from_file": True}
    above = [row["long_above_tokens"] for row in own if _whole(row, "long_above_tokens")]
    if above:
        made["long_above_tokens"] = min(above)
        dollars["long_input"] = given * _most(own, "long_input_usd_per_mtok", "input_usd_per_mtok")
        dollars["long_output"] = out * _most(own, "long_output_usd_per_mtok", "output_usd_per_mtok")
        dollars["long_cache_read"] = cached * _most(own, "long_cache_read_usd_per_mtok", "cache_read_usd_per_mtok")
        for kind in CACHE_KINDS[1:]:
            most = max(_most(own, f"long_{kind}_usd_per_mtok", "input_usd_per_mtok") * given, dollars["long_input"], dollars[kind])
            dollars[f"long_{kind}"] = most
    made.update({f"{kind}_usd_per_mtok": one for kind, one in dollars.items()})
    outputs = [row["max_output_tokens"] for row in own if max_output(row) is not None]
    if outputs:
        made["max_output_tokens"] = max(outputs)
    return made


def zero_prices(price: Any) -> list[str]:
    """Which of a setup file's input and output prices are 0: tokens of that kind would never
    count against a cap, so such a file gives no price."""
    return [kind for kind in ("input", "output") if not getattr(price, kind, 0) > 0]


def rows_for(spec: Any) -> list[dict[str, Any]]:
    """The rows a system's calls are priced at: the table's, and the setup file's own price for
    the model it requests where the table has none (`file_rows`)."""
    held = table()
    return [*held, *file_rows(spec, held)]


def money(amount: Decimal | int | str) -> str:
    """A money string: at most six places (finer is rounded up), no trailing zero, and `"0"` for
    nothing."""
    value = Decimal(str(amount)).quantize(SIX_PLACES, rounding=ROUND_CEILING)
    if value == 0:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def published_row(row: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """A price row as a manifest holds it: its five keys, prices as money strings, the date as
    `YYYY-MM-DD`."""
    if row is None:
        return None
    as_of = row.get("as_of")
    return {"provider": row.get("provider"), "model": row.get("model"),
            "input_usd_per_mtok": money(Decimal(str(row["input_usd_per_mtok"]))),
            "output_usd_per_mtok": money(Decimal(str(row["output_usd_per_mtok"]))),
            "as_of": as_of.isoformat() if hasattr(as_of, "isoformat") else (None if as_of is None else str(as_of))}


def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value < 0:
        raise ValueError("not a token count")
    return int(value)


def usage_tokens(usage: Any) -> tuple[int, int, int, int] | None:
    """`(input, cached input, output, billed input)` of a provider's usage object, or `None` when
    it gives no token counts.

    The first three are as the provider reports them: OpenAI's `prompt_tokens` already holds its
    cached tokens; Anthropic's `input_tokens` holds neither its `cache_read_input_tokens` nor its
    `cache_creation_input_tokens`. Billed input is every input token: for Anthropic the three
    added together.
    """
    if not isinstance(usage, Mapping):
        return None
    try:
        if "prompt_tokens" in usage:
            given = _count(usage["prompt_tokens"])
            details = usage.get("prompt_tokens_details")
            cached = _count((details.get("cached_tokens") if isinstance(details, Mapping) else None) or 0)
            return given, cached, _count(usage.get("completion_tokens") or 0), given
        if "input_tokens" in usage:
            given = _count(usage["input_tokens"])
            cached = _count(usage.get("cache_read_input_tokens") or 0)
            written = _count(usage.get("cache_creation_input_tokens") or 0)
            return given, cached, _count(usage.get("output_tokens") or 0), given + cached + written
    except ValueError:
        return None
    return None


def _rate(row: Mapping[str, Any], key: str, default: Decimal) -> Decimal:
    held = row.get(key)
    if held is None:
        return default
    value = Decimal(str(held))
    if not value.is_finite() or value < 0:
        raise InvalidOperation
    return value


def token_kinds(usage: Any, retention: str | None = None) -> dict[str, int] | None:
    """A usage's tokens by the kind each is billed as: `input` (neither read from the cache nor
    written to it), `cache_read`, `cache_write_5m`, `cache_write_1h`, `cache_write_30m`,
    `cache_write_12h` and `output`; or `None` when the usage gives no token counts.

    OpenAI's `prompt_tokens` holds its cached tokens, so they are taken out of `input`. With a
    `retention` (`"30m"` or `"12h"`, for a call the gateway sent), the rest of its prompt tokens
    are counted as written to the cache for that long, since the reply does not count its writes
    apart. Anthropic's `cache_creation` splits its cache writes by how long they are kept; writes
    it does not split were kept for five minutes, the provider's default.
    """
    tokens = usage_tokens(usage)
    if tokens is None:
        return None
    given, cached, out, _ = tokens
    none_written = {"cache_write_5m": 0, "cache_write_1h": 0, "cache_write_30m": 0, "cache_write_12h": 0}
    if "prompt_tokens" in usage:
        uncached = max(given - cached, 0)
        if retention in RETENTIONS:
            return {"input": 0, "cache_read": cached, **none_written, f"cache_write_{retention}": uncached, "output": out}
        return {"input": uncached, "cache_read": cached, **none_written, "output": out}
    try:
        written = _count(usage.get("cache_creation_input_tokens") or 0)
        split = usage.get("cache_creation")
        hour = _count((split.get("ephemeral_1h_input_tokens") if isinstance(split, Mapping) else None) or 0)
        five = _count((split.get("ephemeral_5m_input_tokens") if isinstance(split, Mapping) else None) or 0)
    except ValueError:
        return None
    # Writes the split does not account for are billed, at the five-minute rate.
    five += max(written - five - hour, 0)
    return {"input": given, "cache_read": cached, **none_written, "cache_write_5m": five, "cache_write_1h": hour, "output": out}


def rates(row: Mapping[str, Any], prompt_tokens: int | None = None) -> dict[str, Decimal] | None:
    """A row's rate for each kind of token, per million, for a prompt of `prompt_tokens` input
    tokens of every kind together; `None` for a row whose prices cannot be read.

    A prompt above the row's `long_above_tokens` is billed at the row's long input and output
    rates, and its cache tokens at the row's long cache rates where it carries them; a kind with
    no long cache rate stays at the row's standard cache rate, except OpenAI's two write kinds on
    a row with no write price, which bill as input at either length. With no `prompt_tokens` the
    answer is the dearest the row can bill each kind at, which is what a call is held at before
    its answer is known: there a kind with no long cache rate is taken as raised in the
    proportion the input rate is raised, so the hold is never short.
    A cache read is never billed above the input rate.
    """
    try:
        price_in, price_out = _rate(row, "input_usd_per_mtok", Decimal(-1)), _rate(row, "output_usd_per_mtok", Decimal(-1))
        if price_in < 0 or price_out < 0:
            return None
        held = {"input": price_in, "cache_read": min(_rate(row, "cache_read_usd_per_mtok", price_in), price_in),
                **{kind: _rate(row, f"{kind}_usd_per_mtok", price_in) for kind in CACHE_KINDS[1:]}, "output": price_out}
        above = row.get("long_above_tokens")
        if above is None or isinstance(above, bool) or not isinstance(above, int):
            return held
        long_in, long_out = _rate(row, "long_input_usd_per_mtok", price_in), _rate(row, "long_output_usd_per_mtok", price_out)
        # The row's own cache rates for a long prompt, each where the provider publishes one.
        long_cache = {kind: _rate(row, f"long_{kind}_usd_per_mtok", Decimal(-1)) for kind in CACHE_KINDS}
    except (InvalidOperation, ValueError, TypeError):
        return None
    long_cache = {kind: rate for kind, rate in long_cache.items() if rate >= 0}
    # OpenAI's write kinds bill as input where the row has no write price, at a long prompt's too.
    for kind in ("cache_write_30m", "cache_write_12h"):
        if row.get(f"{kind}_usd_per_mtok") is None and kind not in long_cache:
            long_cache[kind] = long_in
    if "cache_read" in long_cache:
        long_cache["cache_read"] = min(long_cache["cache_read"], long_in)      # a cache read is never above input
    raised = {kind: (long_out if kind == "output" else long_in if kind == "input" else long_cache[kind] if kind in long_cache
                     else long_in if price_in == 0 else rate * long_in / price_in) for kind, rate in held.items()}
    if prompt_tokens is None:
        return {kind: max(rate, raised[kind]) for kind, rate in held.items()}
    if prompt_tokens > above:
        return {**held, **long_cache, "input": long_in, "output": long_out}
    return held


def cost(usage: Any, row: Mapping[str, Any] | None, retention: str | None = None) -> Decimal | None:
    """What a usage costs at a price row, rounded as the gateway rounds (up to six places), or
    `None` when it cannot be priced: no row, or a usage with no token counts. `retention` is
    given for a call the gateway sent (`token_kinds`)."""
    kinds = token_kinds(usage, retention)
    if row is None or kinds is None:
        return None
    held = rates(row, sum(count for kind, count in kinds.items() if kind != "output"))
    if held is None:
        return None
    return (sum((Decimal(count) * held[kind] for kind, count in kinds.items()), Decimal(0)) / MILLION).quantize(SIX_PLACES, rounding=ROUND_CEILING)


def max_output(row: Mapping[str, Any] | None) -> int | None:
    """The most output tokens a row's model gives in one answer, as the provider publishes it
    (`max_output_tokens`), or `None` for a row that does not carry it."""
    held = None if row is None else row.get("max_output_tokens")
    return held if isinstance(held, int) and not isinstance(held, bool) and held > 0 else None


#: The largest context window either provider publishes for a model of the table (OpenAI's
#: model pages, read 2026-12-16). A part of a request whose size its bytes do not bound is held
#: at this many input tokens on a row that carries no context window of its own.
MOST_INPUT_TOKENS = 1_050_000


def _whole(row: Mapping[str, Any] | None, key: str) -> int | None:
    held = None if row is None else row.get(key)
    return held if isinstance(held, int) and not isinstance(held, bool) and held > 0 else None


def max_input(row: Mapping[str, Any] | None) -> int:
    """The most input tokens one request to a row's model can be billed: its context window as
    the provider publishes it (`max_input_tokens`), or, for a row that does not carry it, the
    largest any model of the table has."""
    return _whole(row, "max_input_tokens") or MOST_INPUT_TOKENS


def max_image(row: Mapping[str, Any] | None) -> int:
    """The most input tokens one image can be billed on a row's model (`max_image_tokens`), or,
    for a row that does not carry it, the model's whole context window."""
    return _whole(row, "max_image_tokens") or max_input(row)


def media_tokens(images: int, others: int, row: Mapping[str, Any] | None) -> int:
    """The input tokens held for the parts of a request whose bytes do not bound their size:
    each image at the most one image can be billed, each other such part (a file, a document,
    a part of a kind the lab does not know) at the model's context window, and all of them
    together at no more than that window, which is the most one request's input can be."""
    if images <= 0 and others <= 0:
        return 0
    return min(max(images, 0) * max_image(row) + max(others, 0) * max_input(row), max_input(row))


def worst_case(request_bytes: int, output_limit: int, row: Mapping[str, Any] | None, retention: str | None = None, *,
               choices: int = 1, more_output: int = 0, images: int = 0, others: int = 0, more_input: int = 0) -> Decimal | None:
    """The most a call can cost at a price row before its answer is known: every byte of its
    request counted as an input token at the dearest rate the row bills input at, and its whole
    output limit at the dearest output rate. For a call the gateway sent, `retention` names the
    one OpenAI cache-write rate its input may be billed at; with none, neither is counted.

    A request that asks for several answers (`choices`) is billed the output of each, so its
    limit counts that many times. `more_output` are output tokens billed beside the limit. A
    request's `images` and its `others` (parts no byte count bounds) are held as input at
    `media_tokens`. `more_input` are input tokens billed beside the request's own (those its
    provider adds for the tools it names). `None` when the row cannot be read."""
    held = None if row is None else rates(row)
    if held is None:
        return None
    skipped = {"output", *(f"cache_write_{one}" for one in RETENTIONS if one != retention)}
    dearest_in = max(rate for kind, rate in held.items() if kind not in skipped)
    tokens_in = Decimal(request_bytes) + Decimal(media_tokens(images, others, row)) + Decimal(max(more_input, 0))
    tokens_out = Decimal(output_limit) * Decimal(max(choices, 1)) + Decimal(max(more_output, 0))
    return ((tokens_in * dearest_in + tokens_out * held["output"]) / MILLION).quantize(SIX_PLACES, rounding=ROUND_CEILING)


CHAT_COMPLETIONS, MESSAGES = "v1/chat/completions", "v1/messages"
#: The request fields a call names its output limit in, by the endpoint it is sent to: each
#: endpoint's own, as its provider's reference lists them. A field an endpoint does not take
#: limits nothing there, whatever a request says in it.
OUTPUT_LIMIT_FIELDS = {CHAT_COMPLETIONS: ("max_tokens", "max_completion_tokens"), MESSAGES: ("max_tokens",)}


def output_limit(doc: Any, path: str = CHAT_COMPLETIONS) -> int | None:
    """The output limit a call's request names for the endpoint it is sent to: the largest of
    that endpoint's limit fields, or `None` for a request that names none. It is what each
    answer of the call is held at before it is sent."""
    limit = None
    if isinstance(doc, Mapping):
        for name in OUTPUT_LIMIT_FIELDS.get(path, ()):
            held = doc.get(name)
            if isinstance(held, int) and not isinstance(held, bool) and held >= 0:
                limit = held if limit is None else max(limit, held)
    return limit


def harness_limit(namespace: str, provider: str | None) -> int | None:
    """The output limit the harness names on a model call it makes itself, on the route of the
    model's provider: the simulated customer's (`user`) or a judge's. `None` for any other call,
    whose limit is not the harness's to name."""
    from poisson_labs.harness import adapters, simuser

    return {("user", "openai"): simuser.CUSTOMER_MAX_COMPLETION_TOKENS, ("user", "anthropic"): simuser.CUSTOMER_MAX_TOKENS,
            ("judge", "openai"): adapters.JUDGE_MAX_COMPLETION_TOKENS, ("judge", "anthropic"): adapters.JUDGE_MAX_TOKENS,
            }.get((namespace, str(provider)))


def choices(doc: Any, path: str = CHAT_COMPLETIONS) -> int:
    """How many answers a request asks for: chat completions' `n`, each billed its own output;
    one on the messages endpoint, which has no such field, and for a request that names none."""
    asked = doc.get("n") if isinstance(doc, Mapping) and path == CHAT_COMPLETIONS else None
    if isinstance(asked, bool) or not isinstance(asked, (int, float)) or asked != asked or asked in (float("inf"), float("-inf")):
        return 1
    return max(1, -int(-asked // 1))


def predicted_output(doc: Any, path: str = CHAT_COMPLETIONS) -> int:
    """The output tokens a chat completions request can be billed beside its output limit: the
    tokens of its `prediction` that the answer does not use, which OpenAI bills as output. No
    more than the prediction's bytes, for each answer asked for."""
    held = doc.get("prediction") if isinstance(doc, Mapping) and path == CHAT_COMPLETIONS else None
    if held is None:
        return 0
    try:
        size = len(json.dumps(held, ensure_ascii=False).encode("utf-8", "surrogatepass"))
    except (TypeError, ValueError):
        size = len(repr(held).encode("utf-8", "replace"))
    return size * choices(doc, path)


#: The kinds of content part an image is given in, on either endpoint.
IMAGE_PARTS = frozenset({"image", "image_url"})
#: The kinds of content part whose bytes in the request are its text, on either endpoint: what
#: the model reads of them is no more tokens than they have bytes. A part of this kind may hold
#: parts of its own (a tool's result that carries an image), which are looked at in turn.
TEXT_PARTS = frozenset({"text", "refusal", "thinking", "redacted_thinking", "tool_use", "tool_result", "search_result",
                        "server_tool_use", "web_search_tool_result", "code_execution_tool_result",
                        "bash_code_execution_tool_result", "text_editor_code_execution_tool_result", "tool_search_tool_result",
                        # A tool added or withdrawn inside a message: its definition is in the
                        # request's bytes, and what a tool it adds is billed is `tool_tokens`'s.
                        "tool_addition", "tool_removal"})


def media_parts(doc: Any) -> tuple[int, int]:
    """`(images, others)`: how many parts of a request's messages are images, and how many are
    of another kind whose size the request's bytes do not bound.

    An image costs the tokens of its pixels however few bytes carry it, and one given by URL or
    by file id has no bytes in the request at all; the same holds for a file or a document,
    whose pages no byte count bounds. So every image part counts, inline or not, and so does
    every file or document part and every part of a kind this module does not know. A document
    given as plain text, or as parts of its own, is text: its own parts are looked at in turn.
    The system prompt's parts and each message's are read; a tool's definition is not a part."""
    found = [0, 0]

    def look(value: Any, depth: int = 0) -> None:
        if isinstance(value, (list, tuple)):
            for one in value:
                look(one, depth)
            return
        if not isinstance(value, Mapping) or depth > 16:
            return
        kind = value.get("type")
        source = value.get("source")
        if isinstance(kind, str) and kind in IMAGE_PARTS:
            found[0] += 1
        elif kind == "document" and isinstance(source, Mapping) and source.get("type") in ("text", "content"):
            look(source.get("content"), depth + 1)
        elif isinstance(kind, str) and kind in TEXT_PARTS:
            look(value.get("content"), depth + 1)
        else:
            found[1] += 1

    if isinstance(doc, Mapping):
        look(doc.get("system"))
        messages = doc.get("messages")
        for message in messages if isinstance(messages, (list, tuple)) else []:
            if isinstance(message, Mapping):
                look(message.get("content"))
    return found[0], found[1]


def call_hold(request_bytes: int, doc: Any, path: str, row: Mapping[str, Any] | None, retention: str | None = None) -> Decimal | None:
    """What is held for one call before it is sent, from its request as the endpoint at `path`
    reads it: `worst_case` at the request's own output limit (the model's maximum output for a
    request that names none), for as many answers as it asks for, with its prediction, its
    images and other unsized parts, and the input its provider adds for its tools. `None` when the row cannot be read, or carries no maximum
    output for a request that names no limit."""
    limit = output_limit(doc, path)
    ceiling = limit if limit is not None else max_output(row)
    if ceiling is None:
        return None
    images, others = media_parts(doc)
    return worst_case(request_bytes, ceiling, row, retention, choices=choices(doc, path), more_output=predicted_output(doc, path),
                      images=images, others=others, more_input=tool_tokens(doc, path))


#: The `tools` entry types on the messages endpoint that the caller runs itself: a custom tool
#: (no type, or `custom`) and the client tools Anthropic defines by prefix, of any version. Any
#: other type is a server tool, which Anthropic runs: web search, web fetch, code execution,
#: tool search, the MCP toolset, and any tool of that kind published later.
CALLER_TOOL_TYPES = {MESSAGES: ("custom",), CHAT_COMPLETIONS: ("function", "custom")}
CALLER_TOOL_PREFIXES = {MESSAGES: ("bash_", "text_editor_", "computer_", "browser_", "memory_", "wait_"), CHAT_COMPLETIONS: ()}
#: The top-level request fields that have the provider do work for the caller that the request
#: does not bound, by endpoint. Anthropic's: remote MCP servers and the code execution
#: container; `fallbacks`, a retry on other models at their own output limits; `thread`, a
#: conversation the provider holds, whose input the request does not carry; and `compaction`,
#: a summarizing pass billed beside the call. OpenAI's: web search.
PROVIDER_TOOL_FIELDS = {MESSAGES: ("mcp_servers", "container", "fallbacks", "thread", "compaction"),
                        CHAT_COMPLETIONS: ("web_search_options",)}
#: The messages endpoint's field whose `edits` change the conversation on the provider's side,
#: and the prefix of the edit types that only clear what is there (tool results, thinking),
#: of any version. An edit of any other type runs a model pass of its own (compaction) or is
#: of a kind published later.
CONTEXT_EDITS = "context_management"
CLEARING_EDIT_PREFIX = "clear_"

#: Input tokens the messages endpoint bills for a request's tools beyond the request's own
#: bytes, from Anthropic's pricing page (platform.claude.com/docs/en/about-claude/pricing, read
#: 2026-12-18). A request with any tool is given a tool-use system prompt, at most 804 tokens on
#: the models the page lists. Each client tool Anthropic defines adds its own, by type prefix,
#: of any version, at the largest figure the page gives for it on any model: the bash tool 325,
#: the text editor 974, the computer toolset about 4,590, and the browser toolset about 6,670,
#: with about 880 more when every optional member is on. A client tool the page gives no
#: figure for (the memory tool, a type published later) is held at the largest of these.
TOOL_SYSTEM_PROMPT_TOKENS = 804
CLIENT_TOOL_TOKENS = {"bash_": 325, "text_editor_": 974, "computer_": 4_590, "browser_": 6_670 + 880}
UNPUBLISHED_TOOL_TOKENS = max(CLIENT_TOOL_TOKENS.values())


#: The content block of Anthropic's `inline-tools` beta that adds a tool inside a message, and
#: what its `tool` may be: a `tool_definition`, whose `definition` is a `tools` entry of any
#: kind (a custom tool, a client tool, a server tool), or a reference to a tool the request
#: already declares or to one of its MCP servers' tools, which adds nothing new.
TOOL_ADDITION = "tool_addition"
TOOL_DEFINITION = "tool_definition"
TOOL_REFERENCES = ("tool_reference", "mcp_tool_reference", "mcp_toolset_reference")


def message_tools(doc: Any, path: str = CHAT_COMPLETIONS) -> tuple[list[Any], int]:
    """`(entries, unread)`: the `tools` entries a messages request defines inside its messages
    and its system prompt, by a `tool_addition` block, and how many such blocks name a tool
    this module cannot read. Chat completions has no such block."""
    if path != MESSAGES or not isinstance(doc, Mapping):
        return [], 0
    entries: list[Any] = []
    unread = 0
    places: list[Any] = [doc.get("system")]
    messages = doc.get("messages")
    places += [message.get("content") for message in messages if isinstance(message, Mapping)] if isinstance(messages, list) else []
    for place in places:
        for part in place if isinstance(place, list) else []:
            if not isinstance(part, Mapping) or part.get("type") != TOOL_ADDITION:
                continue
            tool = part.get("tool")
            kind = tool.get("type") if isinstance(tool, Mapping) else None
            if kind == TOOL_DEFINITION and isinstance(tool.get("definition"), Mapping):
                entries.append(tool["definition"])
            elif kind not in TOOL_REFERENCES:
                unread += 1
    return entries, unread


def tool_tokens(doc: Any, path: str = CHAT_COMPLETIONS) -> int:
    """The input tokens a request is billed for its tools beyond its own bytes, as the endpoint
    at `path` bills them: on the messages endpoint, the tool-use system prompt when `tools`
    names any tool, in `tools` or in a message, and each Anthropic-defined client tool's own
    tokens. A custom tool's
    definition is in the request's bytes, and so is a chat completions function's: those add
    nothing here."""
    named = doc.get("tools") if isinstance(doc, Mapping) and path == MESSAGES else None
    tools = (list(named) if isinstance(named, list) else []) + message_tools(doc, path)[0]
    if not tools:
        return 0
    added = TOOL_SYSTEM_PROMPT_TOKENS
    for tool in tools:
        kind = tool.get("type") if isinstance(tool, Mapping) else None
        if kind is None or kind in CALLER_TOOL_TYPES[MESSAGES] or not isinstance(kind, str):
            continue
        prefix = next((one for one in CLIENT_TOOL_TOKENS if kind.startswith(one)), None)
        added += CLIENT_TOOL_TOKENS[prefix] if prefix is not None else UNPUBLISHED_TOOL_TOKENS
    return added


def provider_tools(doc: Any, path: str = CHAT_COMPLETIONS) -> list[str]:
    """What a request names that its provider runs itself, as the endpoint at `path` reads it:
    the fields of `PROVIDER_TOOL_FIELDS` that hold a value, each `context_management` edit
    that does more than clear, the type of each `tools` entry the caller does not run, whether in
    `tools` or defined in a message (`message_tools`), a `tool_addition` that cannot be read, and, on
    chat completions, a search model, which searches before it answers. Such a call can be
    billed beyond what its request bounds (a server tool can call the model more than once, a
    search is billed a fee of its own, and a compaction pass is billed outside the answer's
    own usage), so it is not held."""
    if not isinstance(doc, Mapping):
        return []
    # A field left out or null asks for nothing, and so does an empty list (of MCP servers, of
    # fallbacks); an empty `web_search_options` turns web search on with its defaults.
    named = [name for name in PROVIDER_TOOL_FIELDS.get(path, ()) if doc.get(name) is not None and doc.get(name) != []]
    management = doc.get(CONTEXT_EDITS) if path == MESSAGES else None
    edits = management.get("edits") if isinstance(management, Mapping) else None
    for edit in edits if isinstance(edits, list) else []:
        kind = edit.get("type") if isinstance(edit, Mapping) else None
        if kind is not None and not (isinstance(kind, str) and kind.startswith(CLEARING_EDIT_PREFIX)):
            named.append(f"{CONTEXT_EDITS}: {str(kind)[:64]}")
    tools = doc.get("tools")
    inline, unread = message_tools(doc, path)
    if unread:
        named.append(TOOL_ADDITION)
    for tool in (list(tools) if isinstance(tools, list) else []) + inline:
        kind = tool.get("type") if isinstance(tool, Mapping) else None
        if kind is None or kind in CALLER_TOOL_TYPES.get(path, ()):
            continue
        if isinstance(kind, str) and kind.startswith(CALLER_TOOL_PREFIXES.get(path, ())):
            continue
        named.append(str(kind)[:64])
    model = doc.get("model")
    if path == CHAT_COMPLETIONS and isinstance(model, str) and "-search-" in f"{model}-":
        named.append(model)
    return named


#: The request fields that name the tier a call is billed at, by endpoint, each with the values
#: billed at the table's standard rates or below. On chat completions `service_tier` is
#: standard at `default`, below it at `flex`, and at `auto` whatever the project's settings
#: name; its other values (`fast`, `priority`, `scale`) are billed above. On the messages
#: endpoint `speed` is standard at `standard`, and `inference_geo` at `global`; fast mode and
#: a single region each multiply every token's price. That endpoint's own `service_tier`
#: chooses between capacities at one price and is not listed.
STANDARD_TIERS: dict[str, dict[str, tuple[str, ...]]] = {
    CHAT_COMPLETIONS: {"service_tier": ("auto", "default", "flex")},
    MESSAGES: {"speed": ("standard",), "inference_geo": ("global",)},
}


def billing_tiers(doc: Any, path: str = CHAT_COMPLETIONS) -> list[str]:
    """The tiers a request names that its provider bills above the standard rates, as the
    endpoint at `path` reads it: each field of `STANDARD_TIERS` set to a value not listed
    there, as `field "value"`. A field left out or null names no tier. A value the reference
    does not list is not known to be standard and is named too; one that is not a short word
    is named by its field alone. The price table holds the standard rates only, so no hold
    made from it bounds such a call."""
    if not isinstance(doc, Mapping):
        return []
    named = []
    for name, standard in STANDARD_TIERS.get(path, {}).items():
        value = doc.get(name)
        if value is None or (isinstance(value, str) and value in standard):
            continue
        plain = isinstance(value, str) and 0 < len(value) <= 32 and value.replace("_", "").replace("-", "").isalnum() and value.isascii()
        named.append(f'{name} "{value}"' if plain else name)
    return named


def named_limit(jobs: Iterable[tuple[str, str | Path]], *, agent_model: str | None, made_at: str) -> int | None:
    """The output limit the agent's calls are known to name: the largest limit any call the
    agent made to `agent_model` named, in the conversations of the system's jobs that ran on
    that model and closed no more than thirty days before `made_at`. `None` when there is no
    such call, and when any of them named no limit or was written down before limits were:
    then a call may be held at the model's maximum output, and a plan counts on that."""
    made = _moment(made_at)
    largest: int | None = None
    for _, folder in jobs:
        for line in fmt.read_lines(Path(folder) / fmt.CONVERSATIONS_NAME):
            at = _moment(line.get("at"))
            if line.get("agent_model") != agent_model or at is None or made is None or (made - at).total_seconds() > MEASURE_SECONDS:
                continue
            calls = line.get("calls")
            for call in calls if isinstance(calls, list) else []:
                if not isinstance(call, Mapping) or call.get("namespace") != "agent" or call.get("local") is True \
                        or call.get("model") != agent_model:
                    continue
                limit = call.get("output_limit")
                if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
                    return None
                largest = limit if largest is None else max(largest, limit)
    return largest


#: What one call's request is counted at, in bytes, where a plan knows no request of the agent's:
#: 32 KiB. An agent's first request is its system prompt, its tools' schemas and one message,
#: a few kilobytes for most agents, and requests grow as a conversation goes on; this leaves
#: room for a first request several times the usual size. At the table's dearest input rate
#: it adds under $2 to one call's hold, and under 7 cents on a row whose input is $2 a million.
REQUEST_ALLOWANCE_BYTES = 32_768
#: The same for the simulated customer, whose request is the harness's own: its prompt, what the
#: scenario tells it and the messages so far. A first one is one to three kilobytes.
CUSTOMER_REQUEST_BYTES = 8_192


def largest_request(jobs: Iterable[tuple[str, str | Path]], *, agent_model: str | None, made_at: str) -> int | None:
    """The most input tokens one of the agent's calls is known to have been held at: the
    largest `input_held` of any call the agent made to `agent_model`, in the conversations of
    the system's jobs that ran on that model and closed no more than thirty days before
    `made_at`. `None` when no such call carries it."""
    made = _moment(made_at)
    largest: int | None = None
    for _, folder in jobs:
        for line in fmt.read_lines(Path(folder) / fmt.CONVERSATIONS_NAME):
            at = _moment(line.get("at"))
            if line.get("agent_model") != agent_model or at is None or made is None or (made - at).total_seconds() > MEASURE_SECONDS:
                continue
            calls = line.get("calls")
            for call in calls if isinstance(calls, list) else []:
                if not isinstance(call, Mapping) or call.get("namespace") != "agent" or call.get("local") is True \
                        or call.get("model") != agent_model:
                    continue
                size = call.get("input_held")
                if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
                    largest = size if largest is None else max(largest, size)
    return largest


def known_calls(jobs: Iterable[tuple[str, str | Path]], *, namespace: str, made_at: str, agent_model: str | None = None,
                scenarios: Iterable[str] | None = None) -> dict[str, tuple[int | None, int | None]]:
    """The models a system's calls of one namespace are known to have been made to, each with
    what `named_limit` and `largest_request` say of the agent's own model: the largest output
    limit its calls named (`None` when one named none, or was written down before limits were)
    and the most input tokens one was held at (`None` with none known). Read from the
    conversations that closed no more than thirty days before `made_at`; with `agent_model`, of
    those whose agent ran on it, and with `scenarios`, of those that ran one of them."""
    made = _moment(made_at)
    wanted = None if scenarios is None else set(scenarios)
    limits: dict[str, list[int | None]] = {}
    sizes: dict[str, int] = {}
    for _, folder in jobs:
        for line in fmt.read_lines(Path(folder) / fmt.CONVERSATIONS_NAME):
            at = _moment(line.get("at"))
            if at is None or made is None or (made - at).total_seconds() > MEASURE_SECONDS:
                continue
            if (agent_model is not None and line.get("agent_model") != agent_model) or (wanted is not None and line.get("scenario") not in wanted):
                continue
            calls = line.get("calls")
            for call in calls if isinstance(calls, list) else []:
                model = call.get("model") if isinstance(call, Mapping) else None
                if not isinstance(model, str) or not model or call.get("namespace") != namespace or call.get("local") is True:
                    continue
                limits.setdefault(model, []).append(_whole(call, "output_limit"))
                size = _whole(call, "input_held")
                if size is not None:
                    sizes[model] = max(size, sizes.get(model, 0))
    return {model: (None if None in named else max(named), sizes.get(model)) for model, named in limits.items()}  # type: ignore[type-var]


def plan_hold(model: str | None, limit: int | None, request: int | None = None,
              rows: Iterable[Mapping[str, Any]] | None = None) -> Decimal | None:
    """What a plan counts as held for one call of the agent's to a model: `worst_case` at the
    output limit its calls are known to name (the model's maximum output with none known), for
    a request of `request` input tokens (the largest the agent's calls are known to have been
    held at; `REQUEST_ALLOWANCE_BYTES` with none known), at the dearest rate the gateway could
    hold it at. `None` for a model with no row, or whose row gives no maximum."""
    row = price_row(model, rows)
    tokens = limit if limit is not None else max_output(row)
    if row is None or tokens is None:
        return None
    size = request if request is not None else REQUEST_ALLOWANCE_BYTES
    kept = (None, *RETENTIONS) if row.get("provider") == "openai" else (None,)
    holds = [worst_case(size, tokens, row, one) for one in kept]
    return None if any(one is None for one in holds) else max(holds)  # type: ignore[type-var]


# --- what a conversation that finished measures (the job spec's `[cost]` row) -------------------------

#: What a line must carry, beside the keys it always had, to measure anything.
MEASURE_KEYS = ("agent_model", "user_model", "judge_model", "scenario_sha256", "commit", "at")
#: How long a finished conversation measures its scenario for.
MEASURE_SECONDS = 30 * 24 * 60 * 60


def line_cost(line: Mapping[str, Any], rows: Iterable[Mapping[str, Any]] | None = None) -> Decimal | None:
    """What one conversation's line costs at the table: each call priced on its own, rounded up
    to six places, and summed. A call the local model server answered costs nothing and needs
    no row. `None` when a call cannot be priced, and for a line that holds no list of calls."""
    calls = line.get("calls")
    if not isinstance(calls, list):
        return None
    held = table() if rows is None else rows
    total = Decimal(0)
    for call in calls:
        if not isinstance(call, Mapping):
            return None
        if call.get("local") is True:
            continue
        model = call.get("model")
        # Every call of a line was sent by the gateway, and is priced as it billed it: at the row
        # of the provider that answered, which its usage shows.
        used = call.get("usage")
        route = ("openai" if "prompt_tokens" in used else "anthropic") if isinstance(used, Mapping) else None
        row = price_row(model if isinstance(model, str) else None, held, provider=route)
        kept = call.get("cache_retention")
        one = cost(call.get("usage"), row, kept if kept in RETENTIONS else "30m")
        if one is None and row is not None and call.get("usage") is None:
            # A reply that carried no usage was counted at the call's worst case, which its line keeps.
            try:
                one = Decimal(str(call["counted_usd"]))
            except (KeyError, InvalidOperation):
                one = None
            if one is not None and (not one.is_finite() or one < 0):
                one = None
        if one is None:
            return None
        total += one
    return total


def _moment(text: Any) -> Any:
    import datetime

    if not isinstance(text, str):
        return None
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def measure(jobs: Iterable[tuple[str, str | Path]], scenarios: Iterable[str], *, digests: Mapping[str, str],
            agent_model: str | None, user_model: str | None, judge_model: Iterable[str], made_at: str,
            finished: Any, rows: Iterable[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """The measure of one side of a plan: which of its scenarios a finished conversation
    measures, and what the costliest of those conversations costs at the current table.

    `jobs` are the system's jobs as `(name, folder)`, the earliest made first. `scenarios` are
    the side's, in the setup's order, and `digests` each one's digest in the setup the side runs
    on. The three models are the side's. `made_at` is the plan's own time. `finished(job, line)`
    says whether a line is one of a conversation that ran and was not cut off, whatever its outcome.

    Only each job's `conversations.jsonl` is read: no tape and no ledger. A line measures its
    scenario when it carries every key of `MEASURE_KEYS`, names one of the side's scenarios with
    that scenario's digest, ran on the side's three models, closed no more than thirty days
    before the plan was made, ran, and can be priced whole. Where two lines cost the same
    the earlier `at` stands, then the earlier job, then the earlier line of its file.

    Answers the block a plan carries: `usd_per_rollout` (a money string, `None` while a
    scenario is not measured), `conversations`, `scenarios` (each `{scenario, conversations,
    costliest_usd}`), `costliest` (`{job, side, scenario, seed, at, commit, cost_usd}` or
    `None`), `oldest_at`, `prices_version` and `unmeasured`.
    """
    held = table() if rows is None else [dict(row) for row in rows]
    wanted = list(dict.fromkeys(scenarios))
    counts = {scenario: 0 for scenario in wanted}
    dearest: dict[str, Decimal] = {}
    best: tuple[Decimal, Any, dict[str, Any]] | None = None
    oldest: str | None = None
    for name, line, at in _side_lines(jobs, wanted, digests, agent_model, user_model, judge_model, made_at):
        scenario = line["scenario"]
        priced = line_cost(line, held)
        if priced is None:
            continue
        try:
            if not finished(name, line):
                continue
        except Exception:  # noqa: BLE001, S112 - a conversation whose end cannot be read measures nothing
            continue
        counts[scenario] += 1
        if scenario not in dearest or priced > dearest[scenario]:
            dearest[scenario] = priced
        if oldest is None or line["at"] < oldest:
            oldest = line["at"]
        # Jobs come in the order they were made and lines in their file's order, so among
        # equals only an earlier close takes the place of the one already held.
        if best is None or priced > best[0] or (priced == best[0] and at < best[1]):
            best = (priced, at, {"job": name, "side": line.get("side"), "scenario": scenario, "seed": line.get("seed"),
                                 "at": line["at"], "commit": line["commit"], "cost_usd": money(priced),
                                 **_file_priced(line, held)})
    unmeasured = [scenario for scenario in wanted if counts[scenario] == 0]
    whole = not unmeasured and best is not None
    return {"usd_per_rollout": best[2]["cost_usd"] if whole and best is not None else None,
            "conversations": sum(counts.values()),
            "scenarios": [{"scenario": scenario, "conversations": counts[scenario],
                           "costliest_usd": money(dearest[scenario]) if scenario in dearest else None} for scenario in wanted],
            "costliest": best[2] if whole and best is not None else None,
            "oldest_at": oldest, "prices_version": prices_version(), "unmeasured": unmeasured}


def _file_priced(line: Mapping[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """`file_price`, for a conversation with a call priced from the setup file: the model, the day
    its price was read (`None` when the file does not say) and the other models its calls
    were priced from the table for. Nothing for any other conversation."""
    called = [price_row(call.get("model"), rows) for call in line.get("calls") or [] if isinstance(call, Mapping) and call.get("local") is not True]
    own = next((row for row in called if row is not None and row.get("from_file") is True), None)
    if own is None:
        return {}
    others = sorted({str(row["model"]) for row in called if row is not None and row.get("from_file") is not True})
    return {"file_price": {"model": own["model"], "read_on": own["as_of"], "beside": others}}


def _side_lines(jobs: Iterable[tuple[str, str | Path]], wanted: list[str], digests: Mapping[str, str], agent_model: str | None,
                user_model: str | None, judge_model: Iterable[str], made_at: str) -> Any:
    """Each conversation line of the jobs that is one of a side's: `(job, line, at)` for a line
    that carries every key of `MEASURE_KEYS`, names one of the side's scenarios with that
    scenario's digest, ran on the side's three models and closed no more than thirty days
    before the plan was made."""
    judges = sorted({str(one) for one in judge_model})
    made = _moment(made_at)
    for name, folder in jobs:
        for line in fmt.read_lines(Path(folder) / fmt.CONVERSATIONS_NAME):
            scenario = line.get("scenario")
            if any(key not in line for key in MEASURE_KEYS) or not isinstance(scenario, str) or scenario not in wanted:
                continue
            if scenario not in digests or line["scenario_sha256"] != digests[scenario]:
                continue
            if line["agent_model"] != agent_model or line["user_model"] != user_model or line["judge_model"] != judges:
                continue
            at = _moment(line["at"])
            if at is None or made is None or (made - at).total_seconds() > MEASURE_SECONDS:
                continue
            yield name, line, at


def unpriced(jobs: Iterable[tuple[str, str | Path]], scenarios: Iterable[str], *, digests: Mapping[str, str],
             agent_model: str | None, user_model: str | None, judge_model: Iterable[str], made_at: str,
             rows: Iterable[Mapping[str, Any]] | None = None) -> list[str]:
    """The models a side's conversations called that the table holds no row for, each once, in
    the order met, among the lines of the scenarios given. A conversation may call a model the
    setup does not declare (an agent that picks its own); its line cannot be priced, and a plan
    resting on it could not be held to its cap."""
    held = table() if rows is None else [dict(row) for row in rows]
    found: list[str] = []
    for _, line, _ in _side_lines(jobs, list(dict.fromkeys(scenarios)), digests, agent_model, user_model, judge_model, made_at):
        calls = line.get("calls")
        for call in calls if isinstance(calls, list) else []:
            model = call.get("model") if isinstance(call, Mapping) else None
            if isinstance(model, str) and model and call.get("local") is not True and price_row(model, held) is None and model not in found:
                found.append(model)
    return found


def basis(block: Mapping[str, Any]) -> str | None:
    """The one line that says where a measured figure came from, for the spec's `[cost] basis`:
    how many conversations, the costliest one's date, its commit and its job, and the table's
    version, with the setup file's own price where a call was priced from it. `None` for a block
    that is not measured."""
    costliest = block.get("costliest")
    if not isinstance(costliest, Mapping) or block.get("usd_per_rollout") is None:
        return None
    commit = costliest.get("commit")
    own = costliest.get("file_price")
    also = f" and of poisson.toml, {'read ' + str(own['read_on']) if own.get('read_on') else 'no date given'}" if isinstance(own, Mapping) else ""
    return (f"measured: costliest of {block.get('conversations')} conversations, {str(costliest.get('at'))[:10]}, "
            f"commit {commit[:7] if isinstance(commit, str) and commit else 'none'}, job {costliest.get('job')}; "
            f"prices of table {block.get('prices_version')}{also}")[:200]
