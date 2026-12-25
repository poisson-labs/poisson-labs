"""How the tests talk to a backend: HTTP and nothing else.

Standard library only. Every test builds its requests through `Api`, which sends the
headers the contract names, and reads every answer as a `Reply`.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from decimal import Decimal
from typing import Any, Iterator, Mapping

from . import CONTRACT

AUTO = object()

MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")
#: An id: a kind word, and 26 characters of lowercase Crockford base 32 or (1.3) 32 lowercase hexadecimal characters.
ID = re.compile(r"^[a-z]+_(?:[0-9a-hjkmnp-tv-z]{26}|[0-9a-f]{32})$")
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
WORD = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
#: A project's name, wherever the contract means one:
#: lower-case letters and digits in runs joined by single dashes. It is the slug, never the name a person typed.
PROJECT_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

#: The closed list of `error` words, each with its status.
ERROR_WORDS = {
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
    "too_many_tries": 429,  # 1.3
    "unavailable": 503,
}
ERROR_KEYS = ["schema", "error", "reason", "sentence", "next"]
RECORD_KEYS = ["id", "name", "tenant", "install", "by", "created_at"]
VERDICT_WORDS = [
    "safer", "worse", "trade", "no significant change", "too small to tell",
    "higher", "lower", "mixed",
]
JOB_STATUSES = ["queued", "running", "done", "stopped", "failed"]
CLIENT_WORDS = ["chat", "cli", "mcp", "dashboard", "action", "runner"]
SCOPES = ["read", "plan", "write", "approve", "content", "send", "runner"]


class Num(str):
    """A JSON number kept as the characters it was written with."""

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover
        return f"Num({str.__repr__(self)})"


def loads_exact(raw: bytes | str) -> Any:
    """Parse JSON keeping key order and every number's own characters."""
    return json.loads(raw, parse_float=Num, parse_int=Num, parse_constant=Num)


def same_document(a: Any, b: Any) -> bool:
    """True when two values parsed by `loads_exact` are the same document:
    the same keys in the same order, the same values, every number written the same.
    This is how "whole and unchanged" and "byte for byte" are held for a tool's
    document carried inside a JSON answer."""
    if isinstance(a, dict) and isinstance(b, dict):
        return list(a.keys()) == list(b.keys()) and all(same_document(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_document(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def walk(value: Any, path: tuple = ()) -> Iterator[tuple[tuple, Any]]:
    """Every value in a JSON tree, with the path to it."""
    yield path, value
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, path + (k,))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, path + (i,))


def documents(value: Any, schema: str | None = None, prefix: str | None = None) -> list[dict]:
    """Every object in the tree whose `schema` is `schema`, or starts with `prefix`."""
    found = []
    for _, v in walk(value):
        if isinstance(v, dict) and isinstance(v.get("schema"), str):
            s = v["schema"]
            if (schema is not None and s == schema) or (prefix is not None and s.startswith(prefix)) \
                    or (schema is None and prefix is None):
                found.append(v)
    return found


def strings(value: Any) -> Iterator[str]:
    """Every string in a JSON tree, keys included."""
    for _, v in walk(value):
        if isinstance(v, str):
            yield str(v)
        if isinstance(v, dict):
            yield from (str(k) for k in v)


def fields(value: Any, name: str) -> list[Any]:
    """Every value held under the key `name`, anywhere in the tree."""
    return [v[name] for _, v in walk(value) if isinstance(v, dict) and name in v]


def money_fields(value: Any) -> list[tuple[tuple, Any]]:
    """Every value held under a key ending `_usd`, with its path."""
    out = []
    for path, v in walk(value):
        if isinstance(v, dict):
            out.extend((path + (k,), x) for k, x in v.items() if str(k).endswith("_usd"))
    return out


def holds(haystack: bytes | str | Any, needle: str) -> bool:
    """True when the marker is anywhere in the bytes, the text or the JSON tree."""
    if isinstance(haystack, bytes):
        return needle.encode() in haystack
    if isinstance(haystack, str):
        return needle in haystack
    return any(needle in s for s in strings(haystack))


class Reply:
    """One HTTP answer."""

    def __init__(self, method: str, url: str, status: int, headers: Mapping[str, str], raw: bytes):
        self.method, self.url, self.status, self.raw = method, url, status, raw
        self.headers = {k.lower(): v for k, v in headers.items()}

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    @property
    def content_type(self) -> str:
        return (self.header("content-type") or "").split(";")[0].strip().lower()

    @property
    def is_json(self) -> bool:
        return self.content_type == "application/json" or self.content_type.endswith("+json")

    @property
    def text(self) -> str:
        return self.raw.decode("utf-8")

    @property
    def json(self) -> Any:
        """The body as plain values. A number with a fraction is a Decimal, never a float."""
        return json.loads(self.raw, parse_float=Decimal)

    @property
    def exact(self) -> Any:
        """The body with key order and every number's characters kept (`loads_exact`)."""
        return loads_exact(self.raw)

    @property
    def first_key(self) -> str | None:
        pairs: list = []
        json.loads(self.raw, object_pairs_hook=lambda p: pairs.append(p) or dict(p))
        return pairs[-1][0][0] if pairs and pairs[-1] else None

    @property
    def error(self) -> str | None:
        body = self.json if self.is_json else None
        return body.get("error") if isinstance(body, dict) else None

    @property
    def reason(self) -> str | None:
        body = self.json if self.is_json else None
        return body.get("reason") if isinstance(body, dict) else None

    def is_error(self, status: int, error: str, reason: str | None = None) -> bool:
        return self.status == status and self.error == error and (reason is None or self.reason == reason)

    def must_be(self, status: int) -> "Reply":
        assert self.status == status, f"{self.method} {self.url} answered {self.status}, not {status}: {self.raw[:400]!r}"
        return self

    def must_replay(self, first: "Reply") -> "Reply":
        """The answer to a key sent again: `Idempotent-Replayed: true` says that it is one, and its status is the
        first answer's or 200."""
        marked = self.header("Idempotent-Replayed")
        assert marked == "true", f"{self.method} {self.url} replayed answered {self.status} with Idempotent-Replayed {marked!r}"
        assert self.status in (first.status, 200), \
            f"{self.method} {self.url} replayed answered {self.status}, not {first.status} or 200: {self.raw[:400]!r}"
        return self

    def must_be_error(self, status: int, error: str, reason: str | None = None) -> "Reply":
        """The answer is the contract's error document with this status, word and reason."""
        assert self.status == status, f"{self.method} {self.url} answered {self.status}, not {status}: {self.raw[:400]!r}"
        body = self.json
        assert self.first_key == "schema" and body["schema"] == "poisson.api.error/1", body
        assert body["error"] == error, f"error is {body['error']!r}, not {error!r}"
        if reason is not None:
            assert body["reason"] == reason, f"reason is {body['reason']!r}, not {reason!r}"
        return self

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Reply {self.status} {self.method} {self.url}>"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # a redirect is an answer, not a journey
        return None


class _Connection(http.client.HTTPConnection):
    """A connection that looks for an answer when its write breaks.

    A backend may answer before it has read the whole body, and close: a body over its limit, 413. The rest
    of the write then fails, with the answer already here to be read. Where there is none, the write's own
    error is raised.
    """

    _early: http.client.HTTPResponse | None = None

    def endheaders(self, message_body: Any = None, *, encode_chunked: bool = False) -> None:
        if self.sock is None:
            self.connect()  # outside the `try`: a connection never made has no answer to look for
        try:
            super().endheaders(message_body, encode_chunked=encode_chunked)
        except ConnectionError as broken:
            try:
                self._early = super().getresponse()
            except (OSError, http.client.HTTPException):
                raise broken from None

    def getresponse(self) -> http.client.HTTPResponse:
        early, self._early = self._early, None
        return super().getresponse() if early is None else early


class _Handler(urllib.request.HTTPHandler):
    def http_open(self, request: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Connection, request)


_opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}), _Handler)


def send(method: str, url: str, headers: Mapping[str, str], body: bytes | None, timeout: float = 30.0) -> Reply:
    """One request and its answer, an answer sent before the body was all read among them (`_Connection`).
    With no answer it raises, as `urllib` does."""
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with _opener.open(request, timeout=timeout) as r:
            return Reply(method, url, r.status, dict(r.headers.items()), r.read())
    except urllib.error.HTTPError as e:
        return Reply(method, url, e.code, dict(e.headers.items()), e.read())


def new_key() -> str:
    return "contract-tests-" + uuid.uuid4().hex


class Api:
    """A client of one address.

    Every call carries `Authorization`, `X-Poisson-Client` and `X-Poisson-Contract`;
    a `POST` also carries a fresh `Idempotency-Key`, and every call but the
    `dashboard` client's carries `X-Poisson-Install`. Each can be replaced
    or left out per call: pass `None` to leave one out.
    """

    def __init__(self, address: str, token: str | None, install: str, client: str = "cli"):
        self.address = address.rstrip("/")
        self.token, self.install, self.client = token, install, client
        #: Headers every call of this client carries beside the contract's: a session's cookie and origin (1.3).
        self.extra: dict[str, str] = {}
        #: The member a session is of, whose id a change's `by` names (1.3); None for a token's client.
        self.member: str | None = None
        self.seen: list[Reply] = []

    def with_(self, **changes: Any) -> "Api":
        other = Api(self.address, self.token, self.install, self.client)
        other.seen, other.extra, other.member = self.seen, dict(self.extra), self.member
        for k, v in changes.items():
            setattr(other, k, v)
        return other

    def url(self, path: str, query: Mapping[str, Any] | None = None) -> str:
        url = self.address + path
        if query:
            url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
        return url

    def call(self, method: str, path: str, *, json_body: Any = AUTO, body: bytes | None = None,
             query: Mapping[str, Any] | None = None, client: Any = AUTO, token: Any = AUTO,
             key: Any = AUTO, install: Any = AUTO, contract: Any = AUTO,
             headers: Mapping[str, str] | None = None, timeout: float = 30.0) -> Reply:
        client = self.client if client is AUTO else client
        token = self.token if token is AUTO else token
        h: dict[str, str] = {}
        if token is not None:
            h["Authorization"] = f"Bearer {token}"
        if client is not None:
            h["X-Poisson-Client"] = client
        contract = CONTRACT if contract is AUTO else contract
        if contract is not None:
            h["X-Poisson-Contract"] = contract
        if key is AUTO:
            key = new_key() if method == "POST" else None
        if key is not None:
            h["Idempotency-Key"] = key
        if install is AUTO:
            install = None if client == "dashboard" else self.install
        if install is not None:
            h["X-Poisson-Install"] = install
        if json_body is not AUTO:
            body = json.dumps(json_body).encode()
        if body is not None:
            h["Content-Type"] = "application/json"
        h.update(self.extra)
        h.update(headers or {})
        reply = send(method, self.url(path, query), h, body, timeout)
        self.seen.append(reply)
        return reply

    def get(self, path: str, **kw: Any) -> Reply:
        return self.call("GET", path, **kw)

    def post(self, path: str, json_body: Any = AUTO, **kw: Any) -> Reply:
        return self.call("POST", path, json_body={} if json_body is AUTO and kw.get("body") is None else json_body, **kw)

    def put(self, path: str, json_body: Any = AUTO, **kw: Any) -> Reply:
        return self.call("PUT", path, json_body=json_body, **kw)

    def delete(self, path: str, **kw: Any) -> Reply:
        return self.call("DELETE", path, **kw)

    def pages(self, path: str, query: Mapping[str, Any] | None = None, limit: int | None = None,
              most: int = 500, **kw: Any) -> list[dict]:
        """Follow `next_cursor` to the end and give every page's body."""
        out, cursor = [], None
        for _ in range(most):
            q = dict(query or {})
            if limit is not None:
                q["limit"] = limit
            if cursor is not None:
                q["cursor"] = cursor
            page = self.get(path, query=q, **kw).must_be(200).json
            assert page["schema"] == "poisson.api.list/1", page.get("schema")
            out.append(page)
            cursor = page["next_cursor"]
            if cursor is None:
                return out
        raise AssertionError(f"{path} did not reach a null next_cursor in {most} pages")

    def items(self, path: str, **kw: Any) -> list[dict]:
        return [item for page in self.pages(path, **kw) for item in page["items"]]


def q(name: str) -> str:
    """A name or an id as one path part."""
    return urllib.parse.quote(str(name), safe="")
