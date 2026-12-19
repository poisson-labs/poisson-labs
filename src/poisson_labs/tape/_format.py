"""The open tape format: the request key, the trace fingerprint, a tape's file, and how the lab's
own documents are written.

A recording is a folder of tapes, one per conversation, and `manifest.json`. A tape is
`<config_hash>-<seed>.jsonl.gz`: gzip written with `mtime=0`, JSON lines, the header first and
then one exchange a line in ordinal order. Nothing here opens a connection.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import secrets
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

#: What every key variable of the system's process holds, in every mode. Never forwarded, never
#: recorded.
PLACEHOLDER = "poisson-labs-no-key"
NAMESPACES = ("agent", "user", "judge", "tool")
MODEL_NAMESPACES = ("agent", "user", "judge")
MODES = ("record", "live", "replay")
MODEL_PATHS = ("v1/chat/completions", "v1/messages")
GATEWAY_VARIABLE = "POISSON_LABS_GATEWAY"
MODE_VARIABLE = "POISSON_LABS_MODE"
SETUP_VARIABLE = "POISSON_LABS_SETUP"
#: Set by a job for its gateway: the `[[hosts]]` rows a person has agreed may be sent their key,
#: as JSON, a list of `[name, address, env]`. With it set, a row that needs an agreement and is
#: not in the list is sent nothing. A gateway started without it takes the environment it was
#: handed as its caller's own decision.
AGREED_VARIABLE = "POISSON_LABS_HOSTS_AGREED"
#: Each model provider's own address: the one host its key may be sent to with nobody asked.
OWN_HOSTS = {"openai": "api.openai.com", "anthropic": "api.anthropic.com"}

HEADER_KEYS = ("config_hash", "seed", "scenario", "outcome", "t", "fingerprint")
EXCHANGE_KEYS = ("ordinal", "namespace", "key", "occurrence", "method", "path", "request_body", "status",
                 "content_type", "response_body", "usage", "cost_usd")
MANIFEST_KEYS = ("app", "fork_repo", "fork_commit", "patches_sha256", "wrapper_version", "harness_version", "model",
                 "model_map", "user_model", "prices_version", "price_row", "prove_run_ids", "run_salt", "run",
                 "pinned_date", "template_constants", "created_at", "tapes")
MANIFEST_NAME = "manifest.json"
TAPE_SUFFIX = ".jsonl.gz"
LEDGER_NAME = "ledger.jsonl"
LEDGER_SCHEMA = "poisson.lab.ledger/1"
CONVERSATIONS_NAME = "conversations.jsonl"
REPLAY_NAME = "replay.json"
REPLAY_SCHEMA = "poisson.lab.replay/1"
PLAYED_NAME = "played.json"
PLAYED_SCHEMA = "poisson.lab.played/1"
TAPES_NAME = "tapes.json"
TAPES_SCHEMA = "poisson.lab.tapes/1"

_NAME_PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


class TapeError(ValueError):
    """A file that is not a tape of the open format."""


# --- where a `[[hosts]]` row sends its key --------------------------------------------------------


def host_address(url: Any) -> str | None:
    """A `[[hosts]]` row's address as it is shown and agreed to: its scheme, host, port and path,
    with no credential and no query. `None` for what is no address."""
    from urllib.parse import urlsplit, urlunsplit

    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        where = parts.hostname or ""
        where = f"[{where}]" if ":" in where else where
        return urlunsplit((parts.scheme, where + (f":{parts.port}" if parts.port else ""), parts.path, "", ""))
    except ValueError:
        return None


def own_address(name: Any, url: Any) -> bool:
    """Whether a row is a model provider's, at that provider's own address: named for the
    provider, https, the provider's host, the default port. Any path."""
    from urllib.parse import urlsplit

    host = OWN_HOSTS.get(name) if isinstance(name, str) else None
    if host is None or not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        return parts.scheme.lower() == "https" and (parts.hostname or "").lower() == host and parts.port in (None, 443)
    except ValueError:
        return False


def host_ask(name: Any, url: Any, env: Any) -> tuple[str, str, str] | None:
    """What a person is asked before a row is sent its key: `(name, address, env)`, or `None`
    for a row that asks nothing, a provider's row at the provider's own address. Every other
    row sends the value of a variable of the person's environment to an address the setup
    file chose: a provider's key to a host that is not the provider's, or any variable to a
    tool host."""
    if own_address(name, url):
        return None
    return (str(name), host_address(url) or str(url), str(env))


def agreed_hosts(environ: Mapping[str, str]) -> frozenset[tuple[str, str, str]] | None:
    """The rows a job says a person agreed to, from `POISSON_LABS_HOSTS_AGREED`, or `None` when
    the variable is not set. A value that cannot be read agrees to nothing."""
    given = environ.get(AGREED_VARIABLE)
    if given is None:
        return None
    try:
        held = json.loads(given)
    except ValueError:
        return frozenset()
    if not isinstance(held, list):
        return frozenset()
    return frozenset((one[0], one[1], one[2]) for one in held
                     if isinstance(one, list) and len(one) == 3 and all(isinstance(part, str) for part in one))


# --- the request key ------------------------------------------------------------------------------


def canonical(value: Any) -> bytes:
    """Canonical JSON: keys sorted, separators `,` and `:`, UTF-8 with non-ASCII written as
    itself, array order kept."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8", "surrogatepass")


def repeated_names(raw: bytes) -> list[str]:
    """The names a JSON body gives more than once within one object, at any depth, each once, in
    the order they repeat; `[]` when the body names each field of each object once, or is not
    JSON. A parser keeps one of two equal names and drops the other, and which one a provider's
    parser keeps is not written down, so a body that repeats a name cannot be read the way its
    provider will read it."""
    seen: list[str] = []

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        names = [name for name, _ in items]
        for name in names:
            if names.count(name) > 1 and name not in seen:
                seen.append(name)
        return dict(items)

    try:
        json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return []
    return seen


def parsed_body(raw: bytes) -> tuple[bool, Any]:
    """`(True, the parsed JSON)` when a request's body parses as JSON, else `(False, its bytes in
    base64)`."""
    try:
        return True, json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return False, base64.b64encode(raw).decode("ascii")


def request_key(namespace: str, method: str, path: str, body: bytes) -> str:
    """The key of one request: the hex SHA-256 of the canonical JSON of
    `{"ns", "method", "path", "body"}`.

    `path` is what follows `/p/<proc>/<ns>/` (`v1/chat/completions`, `v1/messages`), or for a
    tool `<tool name>/<original path>[?<query>]` with every credential already removed. `body` is
    the request's body as it is recorded: keyed as parsed JSON when it parses, else as its bytes
    in base64. No header enters the key and no field of the body is left out of it.
    """
    return hashlib.sha256(canonical({"ns": namespace, "method": method, "path": path, "body": parsed_body(body)[1]})).hexdigest()


# --- the fingerprint ------------------------------------------------------------------------------


def fingerprint(spans: Iterable[Mapping[str, Any]]) -> str:
    """The fingerprint of a conversation's stored trace: the hex SHA-256 of the canonical JSON of
    the sorted list of `[path, errored]` pairs, one per span.

    A span's `path` is the list of `[kind, name]` from its root down to itself, following
    `parent_id` (a span whose parent is not in the trace is a root); `errored` is whether its
    `error` is set. Only `span_id`, `parent_id`, `kind`, `name` and `error` are read.
    """
    held = list(spans)
    by_id = {span.get("span_id"): span for span in held}

    def path(span: Mapping[str, Any] | None) -> list[list[Any]]:
        out: list[list[Any]] = []
        seen: set[Any] = set()
        while span is not None and span.get("span_id") not in seen:
            seen.add(span.get("span_id"))
            out.append([span.get("kind"), span.get("name")])
            span = by_id.get(span.get("parent_id"))
        return list(reversed(out))

    pairs = sorted(([path(span), bool(span.get("error"))] for span in held), key=canonical)
    return hashlib.sha256(canonical(pairs)).hexdigest()


# --- a tape ---------------------------------------------------------------------------------------


def tape_name(config_hash: str, seed: int) -> str:
    """A tape's file name: `<config_hash>-<seed>.jsonl.gz`."""
    return f"{config_hash}-{int(seed)}{TAPE_SUFFIX}"


def safe_part(text: Any) -> bool:
    """Whether `text` can be one part of a file's name: letters, digits, `_`, `.` and `-`, and no
    path separator."""
    return isinstance(text, str) and _NAME_PART.fullmatch(text) is not None and ".." not in text


def tape_bytes(header: Mapping[str, Any], exchanges: Iterable[Mapping[str, Any]]) -> bytes:
    """A tape's bytes: gzip with `mtime=0` over the header's line and each exchange's, in order,
    so the same content always gives the same bytes."""
    text = "".join(json.dumps(dict(line), sort_keys=False) + "\n" for line in (header, *exchanges))
    return gzip.compress(text.encode("utf-8"), mtime=0)


def write_tape(path: str | os.PathLike[str], header: Mapping[str, Any], exchanges: Iterable[Mapping[str, Any]]) -> None:
    """Write a tape whole: its header, then its exchanges in the order given."""
    write_whole(path, tape_bytes(header, exchanges))


def read_tape(path: str | os.PathLike[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """A tape's header and its exchanges, in order.

    `TapeError` for a file that is not gzip JSON lines, whose header lacks one of its six keys,
    or that holds an exchange in a namespace that is not `agent`, `user`, `judge` or `tool`.
    """
    try:
        text = gzip.decompress(Path(path).read_bytes()).decode("utf-8")
        lines = [json.loads(line) for line in text.splitlines() if line.strip()]
    except (OSError, EOFError, ValueError) as error:
        raise TapeError(f"{Path(path).name} is not a tape: {type(error).__name__}") from None
    if not lines or not isinstance(lines[0], dict) or any(key not in lines[0] for key in HEADER_KEYS):
        raise TapeError(f"{Path(path).name} has no tape header")
    for line in lines[1:]:
        if not isinstance(line, dict) or any(key not in line for key in EXCHANGE_KEYS):
            raise TapeError(f"{Path(path).name} holds a line that is not an exchange")
        if line["namespace"] not in NAMESPACES:
            raise TapeError(f"{Path(path).name} holds an exchange in the namespace {line['namespace']!r}, which is not the open format's")
    return lines[0], lines[1:]


def tapes_in(folder: str | os.PathLike[str]) -> list[Path]:
    """The tapes of a side's folder, sorted by file name."""
    side = Path(folder)
    return sorted(p for p in side.glob(f"*{TAPE_SUFFIX}") if p.is_file()) if side.is_dir() else []


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def unb64(text: str | None) -> bytes:
    return base64.b64decode(text or "")


# --- the lab's own files ----------------------------------------------------------------------------


def write_whole(path: str | os.PathLike[str], data: bytes) -> None:
    """Write a file whole: a temporary file in the same folder, then one rename. A write that
    fails leaves the old file as it was and no temporary file behind."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        with open(temporary, "xb") as handle:
            handle.write(data)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_json(path: str | os.PathLike[str], document: Any) -> None:
    """Write a JSON document whole, its keys in the order given."""
    write_whole(path, (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def read_json(path: str | os.PathLike[str]) -> Any:
    """A JSON file's value, or `None` when it is not there or does not parse."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def append_line(path: str | os.PathLike[str], document: Mapping[str, Any]) -> None:
    """Add one JSON line to a file, in one write."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(dict(document), ensure_ascii=False) + "\n").encode("utf-8")
    handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(handle, line)
    finally:
        os.close(handle)


def read_lines(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """The JSON objects of a JSON-lines file, in order; a line that does not parse is left out."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in text.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            out.append(value)
    return out


def sha256_of(path: str | os.PathLike[str]) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
