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
30-minute write rate, or its 12-hour rate when the request asked to keep its cache for 12 hours
(`retention`). The tally is then never below OpenAI's charge.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from . import _format as fmt

SIX_PLACES = Decimal("0.000001")
MILLION = Decimal(1_000_000)
PRICE_ROW_KEYS = ("provider", "model", "input_usd_per_mtok", "output_usd_per_mtok", "as_of")
#: How long OpenAI keeps what a request writes to its cache: 30 minutes unless the request asks
#: for 12 hours.
RETENTIONS = ("30m", "12h")
#: The kinds of cache token a row prices at its own rate.
CACHE_KINDS = ("cache_read", "cache_write_5m", "cache_write_1h", "cache_write_30m", "cache_write_12h")


def retention_of(doc: Any) -> str:
    """How long an OpenAI request asked its cache to be kept: `"12h"` when it sets
    `prompt_cache_options.ttl` to `"12h"`, else the default, `"30m"`."""
    options = doc.get("prompt_cache_options") if isinstance(doc, Mapping) else None
    return "12h" if isinstance(options, Mapping) and options.get("ttl") == "12h" else "30m"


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


def worst_case(request_bytes: int, output_limit: int, row: Mapping[str, Any] | None, retention: str | None = None) -> Decimal | None:
    """The most a call can cost at a price row before its answer is known: every byte of its
    request counted as an input token at the dearest rate the row bills input at, and its whole
    output limit at the dearest output rate. For a call the gateway sent, `retention` names the
    one OpenAI cache-write rate its input may be billed at; with none, neither is counted.
    `None` when the row cannot be read."""
    held = None if row is None else rates(row)
    if held is None:
        return None
    skipped = {"output", *(f"cache_write_{one}" for one in RETENTIONS if one != retention)}
    dearest_in = max(rate for kind, rate in held.items() if kind not in skipped)
    return ((Decimal(request_bytes) * dearest_in + Decimal(output_limit) * held["output"]) / MILLION).quantize(SIX_PLACES, rounding=ROUND_CEILING)


#: The request fields a call names its output limit in.
OUTPUT_LIMIT_FIELDS = ("max_tokens", "max_completion_tokens", "max_output_tokens")


def output_limit(doc: Any) -> int | None:
    """The output limit a call's request names: the largest of its limit fields, or `None` for
    a request that names none. It is what the call is held at before it is sent."""
    limit = None
    if isinstance(doc, Mapping):
        for name in OUTPUT_LIMIT_FIELDS:
            held = doc.get(name)
            if isinstance(held, int) and not isinstance(held, bool) and held >= 0:
                limit = held if limit is None else max(limit, held)
    return limit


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
        row = price_row(model if isinstance(model, str) else None, held)
        # Every call of a line was sent by the gateway, and is priced as it billed it.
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
    says whether a line is one of a conversation that ran, whatever its outcome.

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
                                 "at": line["at"], "commit": line["commit"], "cost_usd": money(priced)})
    unmeasured = [scenario for scenario in wanted if counts[scenario] == 0]
    whole = not unmeasured and best is not None
    return {"usd_per_rollout": best[2]["cost_usd"] if whole and best is not None else None,
            "conversations": sum(counts.values()),
            "scenarios": [{"scenario": scenario, "conversations": counts[scenario],
                           "costliest_usd": money(dearest[scenario]) if scenario in dearest else None} for scenario in wanted],
            "costliest": best[2] if whole and best is not None else None,
            "oldest_at": oldest, "prices_version": prices_version(), "unmeasured": unmeasured}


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
    version. `None` for a block that is not measured."""
    costliest = block.get("costliest")
    if not isinstance(costliest, Mapping) or block.get("usd_per_rollout") is None:
        return None
    commit = costliest.get("commit")
    return (f"measured: costliest of {block.get('conversations')} conversations, {str(costliest.get('at'))[:10]}, "
            f"commit {commit[:7] if isinstance(commit, str) and commit else 'none'}, job {costliest.get('job')}; "
            f"prices of table {block.get('prices_version')}")[:200]
