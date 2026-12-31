"""What every answer is made of: JSON as the tools printed it, ids, times, money, and the one
error document.

A tool's document is carried as printed: the same keys in the same order, every number written
with the same characters. So a document is parsed with every number kept as its own text (`Num`)
and written back out by `dumps`, which never reformats one. `NaN` and the infinities are no JSON:
each is written `null`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

CONTRACT = "1.3"
TENANT = "local"

#: Lowercase Crockford base 32.
ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
ID = re.compile(r"^[a-z]+_[0-9a-hjkmnp-tv-z]{26}$")
MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

VERDICT_WORDS = ("safer", "worse", "trade", "no significant change", "too small to tell", "higher", "lower", "mixed")
CLIENT_WORDS = ("chat", "cli", "mcp", "dashboard", "action", "runner")
SCOPES = ("read", "plan", "write", "approve", "content", "send", "runner")
#: What the `mcp` client word is treated as holding.
MCP_SCOPES = ("read", "plan", "content", "send")
#: Contract 1.2: `POST /systems` needs `plan`, so the `mcp` and `action` clients register a folder
#: with what they hold, and no call of the `write` scope is open to `mcp`. Proposing, writing,
#: accepting and skipping setup changes stay `not_allowed` to it, and so do verifying a pin, asking
#: for a production read, and setting and removing a tag.
MCP_WRITES: tuple[str, ...] = ()


# --- JSON, kept as printed ------------------------------------------------------------------------


class Num(str):
    """A JSON number, kept as the characters it was written with."""

    __slots__ = ()


def loads_exact(text: str | bytes) -> Any:
    """Parse JSON keeping key order and every number's own characters."""
    return json.loads(text, parse_float=Num, parse_int=Num, parse_constant=Num)


#: What Python prints for a float that is no number. JSON has no such words.
_NOT_JSON = ("NaN", "Infinity", "-Infinity")


def finite(value: Any) -> Any:
    """`value`, or `None` where it is a float, a decimal or a tool's word that is no number."""
    if isinstance(value, Num):
        return None if value in _NOT_JSON else value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    return value


def dumps(value: Any) -> str:
    """One JSON document on one line. Keys keep their order and a `Num` its characters. What is
    no number is `null`."""
    out: list[str] = []
    _write(value, out)
    return "".join(out)


def _write(value: Any, out: list[str]) -> None:
    value = finite(value)
    if isinstance(value, Num):
        out.append(str(value))
    elif isinstance(value, str):
        out.append(json.dumps(value))
    elif value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        out.append(str(value))
    elif isinstance(value, float):
        out.append(json.dumps(value))
    elif isinstance(value, Decimal):
        out.append(format(value, "f"))
    elif isinstance(value, dict):
        out.append("{")
        first = True
        for key, held in value.items():
            if not first:
                out.append(", ")
            first = False
            out.append(json.dumps(str(key)))
            out.append(": ")
            _write(held, out)
        out.append("}")
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for index, held in enumerate(value):
            if index:
                out.append(", ")
            _write(held, out)
        out.append("]")
    else:
        raise TypeError(f"not JSON: {type(value).__name__}")


def plain(value: Any) -> Any:
    """A value parsed by `loads_exact`, with its numbers as Python's own. `NaN` stays `NaN`: a
    request that sends one is refused for it, and is not read as one that sent nothing."""
    if isinstance(value, dict):
        return {str(key): plain(held) for key, held in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(held) for held in value]
    if isinstance(value, Num):
        return json.loads(value)
    if isinstance(value, Decimal):
        return json.loads(format(value, "f"))
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise TypeError(f"not JSON: {type(value).__name__}")


def pretty(value: Any) -> str:
    """A document as it is written to a file: indented, keys in their order, and a `Num` as
    the characters the tool wrote."""
    out: list[str] = []
    _write_pretty(value, out, 0)
    return "".join(out) + "\n"


def _write_pretty(value: Any, out: list[str], depth: int) -> None:
    pad = "  " * (depth + 1)
    if isinstance(value, dict) and value:
        out.append("{\n")
        for index, (key, held) in enumerate(value.items()):
            out.append(pad + json.dumps(str(key)) + ": ")
            _write_pretty(held, out, depth + 1)
            out.append(",\n" if index < len(value) - 1 else "\n")
        out.append("  " * depth + "}")
    elif isinstance(value, (list, tuple)) and value:
        out.append("[\n")
        for index, held in enumerate(value):
            out.append(pad)
            _write_pretty(held, out, depth + 1)
            out.append(",\n" if index < len(value) - 1 else "\n")
        out.append("  " * depth + "]")
    else:
        _write(value, out)


# --- times ----------------------------------------------------------------------------------------


def utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(UTC_FORMAT)


def parse_utc(text: Any) -> datetime | None:
    """A UTC string as the contract writes one, or ISO 8601 with a zone, as a time. `None` for
    anything else."""
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text, UTC_FORMAT).replace(tzinfo=UTC)
    except ValueError:
        pass
    try:
        read = datetime.fromisoformat(text)
    except ValueError:
        return None
    return read.astimezone(UTC) if read.utcoffset() is not None else None


def is_utc(text: Any) -> bool:
    """Whether a text is a time exactly as `utc` writes one."""
    try:
        return isinstance(text, str) and datetime.strptime(text, UTC_FORMAT).strftime(UTC_FORMAT) == text
    except ValueError:
        return False


def utc_text(text: Any) -> str | None:
    """A tool's time, rewritten as the contract writes one, or `None`."""
    read = parse_utc(text)
    return None if read is None else utc(read)


# --- ids ------------------------------------------------------------------------------------------


def _base32(number: int) -> str:
    digits = ""
    for _ in range(26):
        digits = ALPHABET[number % 32] + digits
        number //= 32
    return digits


def derived_id(install: str, kind: str, own: str) -> str:
    """The id of a record read from a tool's files: the first 128 bits of SHA-256 over the
    install's id, the kind and the tool's own id, joined by line breaks."""
    digest = hashlib.sha256("\n".join((install, kind, own)).encode("utf-8")).digest()
    return f"{kind}_{_base32(int.from_bytes(digest[:16], 'big'))}"


def keyed_id(key: bytes, own: str) -> str:
    """An id of the same kind and the same form as `own`, made from it under a key: the same each
    time, and nothing to whoever does not hold the key."""
    digest = hmac.new(key, own.encode("utf-8"), hashlib.sha256).digest()
    return f"{own.partition('_')[0]}_{_base32(int.from_bytes(digest[:16], 'big'))}"


def new_id(kind: str, moment: datetime) -> str:
    """The id of a record the server makes: 48 bits of time, then 80 random bits, so ids sort
    by the time they were made."""
    millis = int(moment.timestamp() * 1000) & ((1 << 48) - 1)
    return f"{kind}_{_base32((millis << 80) | int.from_bytes(os.urandom(10), 'big'))}"


def new_install() -> str:
    """An install's id: random, and made from nothing on the machine."""
    return f"ins_{_base32(int.from_bytes(os.urandom(16), 'big'))}"


# --- money ----------------------------------------------------------------------------------------


def money(value: Any) -> str | None:
    """A tool's amount as the contract's money string, or `None` where there is none. The
    amount is read in decimal from the characters the tool wrote; it is never recomputed."""
    if value is None or isinstance(value, bool):
        return None
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    if not amount.is_finite() or amount < 0:
        return None
    text = format(amount, "f")
    if "." in text:
        whole, _, places = text.partition(".")
        places = places[:6].rstrip("0") if len(places) > 6 else places
        text = whole + ("." + places if places else "")
    return text if MONEY.match(text) else None


def is_money(value: Any) -> bool:
    return isinstance(value, str) and MONEY.match(value) is not None


# --- errors ---------------------------------------------------------------------------------------

STATUS = {
    "bad_request": 400,
    "unknown_field": 400,
    "no_token": 401,
    "bad_token": 401,
    "not_allowed": 403,
    "not_found": 404,
    "not_in_this_version": 404,
    "ambiguous_name": 409,
    "refused": 409,
    "too_large": 413,
    "unavailable": 503,
}

#: The fixed sentence of each error word, and of the reasons that have one of their own. None is
#: a model's. `{name}` is a variable's name, never its value.
SENTENCES: dict[tuple[str, str | None], str] = {
    ("bad_request", None): "The request could not be read.",
    ("bad_request", "host"): "This server answers only on its own loopback address.",
    ("bad_request", "client"): "The request does not say which client sent it.",
    ("bad_request", "contract"): "The request does not say which contract version it was built against.",
    ("bad_request", "idempotency_key"): "A request that makes or starts something needs an Idempotency-Key.",
    ("bad_request", "install"): "A request that makes a record needs the sender's install id.",
    ("bad_request", "body"): "The request's body is not a JSON object.",
    ("bad_request", "limit"): "A list's limit is a whole number from 1 to 200.",
    ("bad_request", "cursor"): "This cursor is not one this server gave for this list.",
    ("bad_request", "timings_of"): "timings_of takes up to 20 values, each a configuration's hash, a colon and a replicate's number.",
    ("bad_request", "max_bytes"): "max_bytes is a whole number from 1 to 20,000.",
    ("bad_request", "unknown_arm"): "This version does not know that kind of comparison.",
    ("bad_request", "unknown_kind"): "This version does not know that kind of plan.",
    ("bad_request", "unknown_scenario"): "The setup file names no such scenario.",
    ("bad_request", "where"): "A plan runs on this machine or on your own cloud.",
    ("bad_request", "cap_usd"): "A cap is an amount in US dollars, written as text with at most six places.",
    ("bad_request", "invalid_setup"): "This text could not be read as a setup file.",
    ("bad_request", "dir"): "A folder is named by its full path.",
    ("bad_request", "missing_field"): "The request leaves out a field this call needs.",
    ("bad_request", "wrong_field"): "The request holds a field that belongs to another question.",
    ("bad_request", "bad_value"): "A field of the request holds a value this call cannot use.",
    ("bad_request", "unknown_part"): "Poisson words a comparison's verdict, and no other part of a record.",
    ("bad_request", "made_by_name"): "made_by_name is the name of the program that made the plan, 1 to 100 characters.",
    ("bad_request", "max_mde"): "max_mde is the size of change to catch, a decimal fraction above 0 and at most 1 written as text.",
    ("bad_request", "max_mde_hr"): "max_mde_hr is the hazard ratio worth catching, a decimal number above 1 written as text.",
    ("unknown_field", None): "The request holds a field this version does not know.",
    ("no_token", None): "This call needs the server's token.",
    ("bad_token", None): "The token is not this server's.",
    ("bad_token", "session"): "This browser has no session here. Run poisson up, and open the link it prints.",
    ("not_allowed", None): "This client is not allowed to make this call.",
    ("not_allowed", "content"): "Captured text is given only to a call that asks for it by name.",
    ("not_allowed", "origin"): "A page may change something only from this server's own address.",
    ("not_found", None): "There is no record of that name.",
    ("not_found", "no_baseline"): "This system has no baseline yet.",
    ("not_found", "no_setup"): "This system's folder holds no poisson.toml.",
    ("not_found", "content_not_in_file"): "The result file this conversation was read from holds no text.",
    ("not_in_this_version", None): "This is not a call this version of the lab serves.",
    ("refused", None): "The lab refused this.",
    ("refused", "hunt_setting"): ("This hunt varies one of the agent's settings, and a setting's value can be a prompt. "
                                  "The lab makes no record of such a hunt."),
    ("refused", "hunt_damaged"): ("A file of this hunt is missing or cannot be read, or one of its runs is there twice. "
                                  "The lab makes no record of it."),
    ("refused", "expired"): "This plan is more than 24 hours old. Make it again.",
    ("refused", "setup_changed"): "poisson.toml changed after this plan was made, so it is not the plan you approved. Plan again.",
    ("refused", "over_cap"): "This plan's estimate is over its cap.",
    ("refused", "not_ready"): "This plan is not ready to start.",
    ("refused", "key_missing"): "This plan is not ready: the key {name} was not found.",
    ("refused", "no_cap"): "No cap is set: setup asks you for one.",
    ("refused", "no_scenario_filter"): "Prove cannot run chosen scenarios yet: it has no scenario filter. "
                                       "Plan with no scenarios to run every one.",
    ("refused", "arm_not_here"): "This kind of comparison runs from a later version of the lab.",
    ("refused", "where_not_here"): "Running on your own cloud comes with a later version of the lab.",
    ("refused", "no_baseline"): "This system has no baseline to compare against.",
    # The two reasons a comparison's plan states of itself.
    ("refused", "baseline_differs"): "The baseline did not run every scenario this plan covers, so the two sides "
                                     "cannot use the same conversations. Make a new baseline first.",
    ("refused", "reaches_none"): "The change reaches no scenario on the system map, so there is nothing to compare. "
                                 "Run all instead to compare every scenario.",
    ("refused", "started"): "This plan has already been started.",
    ("refused", "running"): "A run of this system on this commit is already queued or running. Nothing was started.",
    ("refused", "over_month_cap"): "This plan's cap is over what is left of this month's cap. Nothing was started.",
    ("refused", "replaced"): "This plan was replaced by a newer one. Start that one.",
    ("refused", "ended"): "This job has already ended.",
    ("refused", "key_reused"): "This Idempotency-Key was used for another request.",
    ("refused", "lab_folder_not_own"): "The folder .poisson/lab holds files that are not the lab's, so nothing was written there.",
    ("refused", "no_setup"): "That folder holds no poisson.toml.",
    ("refused", "name_taken"): "Another folder is already registered under this system's name.",
    ("refused", "no_system_name"): "poisson.toml has no [system] name the lab can use.",
    ("refused", "stale"): "The setup file has changed since this change was proposed. Look at the pending changes again.",
    ("refused", "not_placed"): ("Poisson could not place this change in poisson.toml as it is now. Edit the file, or run "
                                "poisson init to propose it again."),
    ("refused", "setup_unaccepted"): "poisson.toml has not been accepted by a person as it stands.",
    ("refused", "setup_invalid"): "poisson.toml does not validate. Put each problem right, then make the plan again.",
    ("refused", "no_names_key"): "Tool names are keyed, and the variable {name} that holds the key is not set.",
    ("refused", "record_damaged"): "The record of this checkout could not be read.",
    ("refused", "newer_format"): "The record of this checkout was written by a newer version of the lab.",
    ("unavailable", None): "The lab cannot reach what it needs.",
    ("unavailable", "prove_missing"): "poisson-prove was not found on this machine.",
    ("unavailable", "trace_missing"): "poisson-trace was not found on this machine.",
    ("unavailable", "graph_missing"): "poisson-graph was not found on this machine.",
    ("unavailable", "git_missing"): "git was not found on this machine.",
    ("unavailable", "tool_failed"): "A tool the lab runs stopped with an error.",
    ("unavailable", "schema"): "A tool printed a document this version of the lab does not know. A newer version of the lab is needed.",
    ("unavailable", "demo_missing"): "The demo repo is not in this version of the lab.",
    ("unavailable", "write_failed"): "A file could not be written. Nothing was changed.",
    ("unavailable", "file_store"): "The lab's home folder is not there.",
    ("unavailable", "stopping"): "The lab's server is stopping, so nothing was started. Do this again in a moment.",
}

#: The fixed sentence of each Poisson Cloud feature the local server can name: the live calls'
#: words, and hosted compute, which `POST /systems/{system}/plans` answers 402 for.
#: Where the product names a feature as a paid line, the sentence is that line's own words, so
#: the product's pages and the server say the same: the timeline's, the memo's and the shared
#: setup's.
#: Where a cloud-feature answer sends its reader: a page to open. No command signs in yet.
PLATFORM = "https://poissonlabs.ai/platform/"
CLOUD_SENTENCES = {
    "timeline": "Every change from every machine and pull request, over 30 days, is a Poisson Cloud feature.",
    "shared_setup": "One setup the team shares is a Poisson Cloud feature.",
    "memo": "A printable memo for this change is a Poisson Cloud feature.",
    "pull_requests": "The verdict on every pull request is a Poisson Cloud feature.",
    "drift": "Provider drift detection is a Poisson Cloud feature.",
    "hosted_compute": "Running on hosted compute is a Poisson Cloud feature.",
}


class Refuse(Exception):
    """An answer that is the contract's error document."""

    def __init__(self, error: str, reason: str | None = None, *, sentence: str | None = None,
                 next: str | None = None, name: str | None = None, status: int | None = None) -> None:
        super().__init__(error, reason)
        self.error, self.reason, self.next = error, reason, next
        self.status = STATUS[error] if status is None else status
        if sentence is None:
            sentence = SENTENCES.get((error, reason)) or SENTENCES[(error, None)]
        self.sentence = sentence.format(name=name) if name is not None and "{name}" in sentence else sentence

    def document(self) -> dict[str, Any]:
        return {"schema": "poisson.api.error/1", "error": self.error, "reason": self.reason,
                "sentence": self.sentence, "next": self.next}


def cloud_feature(feature: str) -> dict[str, Any]:
    """The 402 answer's document."""
    return {"schema": "poisson.api.cloud_feature/1", "cloud_feature": True, "feature": feature,
            "sentence": CLOUD_SENTENCES[feature], "next": PLATFORM}


class CloudFeature(Exception):
    """An answer that is the cloud-feature document, with status 402."""

    def __init__(self, feature: str) -> None:
        super().__init__(feature)
        self.feature = feature


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> bytes:
    """A request body with its keys in one order, for a digest that does not depend on how the
    sender ordered them (a request's key order is never checked)."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
