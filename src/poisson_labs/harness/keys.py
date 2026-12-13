"""The request key: what makes two requests the same, and the placeholder every app process
holds where a key would be.

`request_key(namespace, method, path, body)` is the hex SHA-256 of the canonical JSON of
`{"ns": namespace, "method": method, "path": path, "body": B}`. `B` is the parsed JSON body
when the body parses as JSON, otherwise the body's bytes in base64. Canonical JSON has sorted
object keys, no white space between tokens, UTF-8 with non-ASCII written as itself, and array
order kept. Headers never enter the key. Nothing inside the body is normalised, except that
top-level names listed in `volatile` are dropped before hashing; the open harness lists none.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Iterable, Sequence
from typing import Any

#: The value every app process holds in place of a real credential, in every mode.
SENTINEL = "poisson-labs-no-key"

#: Top-level body keys that are never volatile: dropping one would let a changed request match
#: a recording of the unchanged one.
PROTECTED_FIELDS = frozenset({"messages", "tools", "tool_choice", "input"})
_PATH_CHARS = frozenset("./[]$")


def canonical_json(obj: Any) -> bytes:
    """Sorted keys, separators `(",", ":")`, UTF-8, non-ASCII written as itself."""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return text.encode("utf-8", "surrogatepass")


def parse_body(body: bytes) -> tuple[bool, Any]:
    """`(True, parsed)` when `body` is JSON, else `(False, base64 text)`."""
    try:
        return True, json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return False, base64.b64encode(body).decode("ascii")


def drop_volatile(parsed: Any, volatile: Sequence[str]) -> Any:
    """`parsed` without its volatile top-level keys; anything but an object is returned as is."""
    if not volatile or not isinstance(parsed, dict):
        return parsed
    drop = set(volatile)
    return {k: v for k, v in parsed.items() if k not in drop}


def key_of_parsed(namespace: str, method: str, path: str, parsed: Any) -> str:
    """The key of a body already parsed, with its credentials already removed."""
    doc = {"ns": namespace, "method": method, "path": path, "body": parsed}
    return hashlib.sha256(canonical_json(doc)).hexdigest()


def request_key(namespace: str, method: str, path: str, body: bytes, *, volatile: Sequence[str] = ()) -> str:
    """The hex SHA-256 key of one request. `path` is everything after `/p/<proc>/<ns>/`."""
    _, parsed = parse_body(body)
    return key_of_parsed(namespace, method, path, drop_volatile(parsed, volatile))


def volatile_fields(names: Iterable[str]) -> tuple[str, ...]:
    """A checked tuple of volatile top-level body keys.

    Raises ValueError for a name that is not a plain top-level body key (empty, or containing
    any of `. / [ ] $`), and for `messages`, `tools`, `tool_choice` or `input`.
    """
    out: list[str] = []
    for name in names:
        if not isinstance(name, str) or not name:
            raise ValueError(f"a volatile field must be a non-empty name, got {name!r}")
        if any(c in _PATH_CHARS for c in name):
            raise ValueError(f"volatile field {name!r} is not a top-level body key")
        if name in PROTECTED_FIELDS:
            raise ValueError(f"volatile field {name!r} is protected and is never dropped")
        out.append(name)
    return tuple(out)
