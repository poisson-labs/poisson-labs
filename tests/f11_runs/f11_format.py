"""The lab's open formats, written out once for the tests to hold a build to.

This is the tests' own statement of the published rules: the request key, the trace
fingerprint, the tape, the manifest, the ledger, the close report and the price arithmetic. It
imports nothing of `poisson_labs`. A build is right when what it writes equals what these
functions give; a disagreement between this file and the published rules is a defect to raise.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Mapping

PLACEHOLDER = "poisson-labs-no-key"
OLD_PLACEHOLDER = "recorded-replies-no-key"               # the old placeholder: never to be seen
NAMESPACES = ("agent", "user", "judge", "tool")
MODEL_NAMESPACES = ("agent", "user", "judge")
MODES = ("record", "replay", "live")
GATEWAY_VAR = "POISSON_LABS_GATEWAY"
MODE_VAR = "POISSON_LABS_MODE"
SETUP_VAR = "POISSON_LABS_SETUP"                          # the setup's path, read by the gateway
NOT_RECORDED = "demo_episode_not_recorded"                # the wire's own word

HEADER_KEYS = ("config_hash", "seed", "scenario", "outcome", "t", "fingerprint")
EXCHANGE_KEYS = ("ordinal", "namespace", "key", "occurrence", "method", "path", "request_body", "status",
                 "content_type", "response_body", "usage", "cost_usd")
MANIFEST_KEYS = ("app", "fork_repo", "fork_commit", "patches_sha256", "wrapper_version", "harness_version", "model",
                 "model_map", "user_model", "prices_version", "price_row", "prove_run_ids", "run_salt", "run",
                 "pinned_date", "template_constants", "created_at", "tapes")
PRICE_ROW_KEYS = ("provider", "model", "input_usd_per_mtok", "output_usd_per_mtok", "as_of")
LEDGER_SCHEMA = "poisson.lab.ledger/1"
LEDGER_KEYS = ("side", "ordinal", "namespace", "model", "input_tokens", "cached_input_tokens", "output_tokens",
               "cost_usd", "at")
OPEN_KEYS = ("mode", "pinned_date", "fork_commit", "tape_id", "model", "opening")
CLOSE_KEYS = ("misses", "unconsumed", "capped", "call_capped", "calls_by_ns", "cost_usd", "abandoned", "tool_calls",
              "tokens_by_ns", "tool_urls")
REPLAY_SCHEMA = "poisson.lab.replay/1"
REPLAY_KEYS = ("schema", "misses", "unconsumed", "judge_served", "unfaithful")
PLAYED_SCHEMA = "poisson.lab.played/1"
PLAYED_KEYS = ("schema", "case", "turns", "tool_calls")
PLAYED_TURNS = ("in_script", "played", "ran_out")
PLAYED_TOOLS = ("in_script", "from_production", "forwarded", "not_asked")

MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
SECOND = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TOKEN = re.compile(r"^[0-9a-f]{16}$")


# ---------------------------------------------------------------- the request key

def canonical(value: Any) -> bytes:
    """Keys sorted, separators `,` and `:`, UTF-8 with non-ASCII written as itself, arrays kept."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass")


def body_of(raw: bytes) -> Any:
    """The parsed JSON when the body parses as JSON, else its bytes in base64."""
    try:
        return json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return base64.b64encode(raw).decode("ascii")


def request_key(namespace: str, method: str, path: str, raw: bytes) -> str:
    """The hex SHA-256 of the canonical JSON of `{ns, method, path, body}`. `path` is what
    follows `/p/<proc>/<ns>/`; for a tool, `<tool name>/<original path>[?<query>]`."""
    return hashlib.sha256(canonical({"ns": namespace, "method": method, "path": path, "body": body_of(raw)})).hexdigest()


# ---------------------------------------------------------------- the fingerprint

def fingerprint(spans: Iterable[Mapping[str, Any]]) -> str:
    """The hex SHA-256 of the canonical JSON of the sorted list of `[path, errored]`, one per
    span: `path` the `[kind, name]` pairs from the span's root down to itself, by `parent_id`."""
    spans = list(spans)
    by_id = {s["span_id"]: s for s in spans}

    def path(span: Mapping[str, Any]) -> list[list[Any]]:
        out, seen = [], set()
        while span is not None and span["span_id"] not in seen:
            seen.add(span["span_id"])
            out.append([span.get("kind"), span.get("name")])
            span = by_id.get(span.get("parent_id"))
        return list(reversed(out))

    pairs = sorted(([path(s), bool(s.get("error"))] for s in spans), key=canonical)
    return hashlib.sha256(canonical(pairs)).hexdigest()


# ---------------------------------------------------------------- tapes

def tape_name(config_hash: str, seed: int) -> str:
    return f"{config_hash}-{int(seed)}.jsonl.gz"


def read_tape(path: Path) -> tuple[dict, list[dict]]:
    lines = [json.loads(line) for line in gzip.decompress(Path(path).read_bytes()).decode("utf-8").splitlines() if line.strip()]
    return lines[0], lines[1:]


def write_tape(path: Path, header: Mapping[str, Any], exchanges: Iterable[Mapping[str, Any]]) -> None:
    """A tape as the format says: gzip with `mtime=0`, the header, then the exchanges in order."""
    text = "".join(json.dumps(line, sort_keys=False) + "\n" for line in (dict(header), *map(dict, exchanges)))
    Path(path).write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))


def tapes_in(folder: Path) -> list[Path]:
    return sorted(Path(folder).glob("*.jsonl.gz")) if Path(folder).is_dir() else []


def unb64(text: str) -> bytes:
    return base64.b64decode(text)


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def tape_bytes(path: Path) -> bytes:
    """Every byte a tape holds, with both bodies of every exchange decoded beside the lines, so
    that a marker hidden in base64 is found."""
    raw = gzip.decompress(Path(path).read_bytes())
    out = [raw]
    for line in raw.decode("utf-8").splitlines()[1:]:
        e = json.loads(line)
        out += [unb64(e["request_body"] or ""), unb64(e["response_body"] or "")]
    return b"\n".join(out)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- prices

def usage_tokens(usage: Mapping[str, Any]) -> tuple[int, int, int, int]:
    """`(input, cached input, output, billed input)` as each provider's usage reports them.
    OpenAI's `prompt_tokens` holds its cached tokens; Anthropic's `input_tokens` does not hold
    its `cache_read_input_tokens`. Either way every input token is billed at the input price."""
    if "prompt_tokens" in usage:
        cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        return int(usage["prompt_tokens"]), cached, int(usage.get("completion_tokens") or 0), int(usage["prompt_tokens"])
    cached = int(usage.get("cache_read_input_tokens") or 0)
    return int(usage["input_tokens"]), cached, int(usage.get("output_tokens") or 0), int(usage["input_tokens"]) + cached


def cost(row: Mapping[str, Any], usage: Mapping[str, Any]) -> Decimal:
    """Input tokens times the row's input price plus output tokens times its output price, per
    million, in decimal, cached input counted at the input price."""
    _, _, out, billed = usage_tokens(usage)
    return (Decimal(billed) * Decimal(str(row["input_usd_per_mtok"])) + Decimal(out) * Decimal(str(row["output_usd_per_mtok"]))) / Decimal(1_000_000)


def is_money(value: Any) -> bool:
    return isinstance(value, str) and MONEY.fullmatch(value) is not None


def strings(value: Any) -> Iterable[str]:
    """Every string in a JSON value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings(v)


def holds(value: Any, marker: str) -> bool:
    return any(marker in s for s in strings(value))
