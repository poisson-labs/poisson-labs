"""Host redirects for tool calls made with hard-coded URLs.

`table` maps a host name to the gateway's base URL for that tool, for example
`{"api.orders.example": "http://127.0.0.1:8765/p/<proc>/tool/orders"}`. A redirected call
keeps its method, path, query and body; only scheme, host and port change. A host not in the
table is left alone, so the network guard sees it.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_lock = threading.Lock()
_requests_table: dict[str, str] = {}
_httpx_table: dict[str, str] = {}
_requests_patched = False
_httpx_patched = False


def rewrite(url: str, table: Mapping[str, str]) -> str:
    """`url` with its scheme, host and port swapped for the table's base, the base's path
    put before the original path; the original path, query and fragment kept."""
    parts = urlsplit(url)
    base = table.get((parts.hostname or "").lower())
    if base is None:
        return url
    b = urlsplit(base)
    return urlunsplit((b.scheme, b.netloc, b.path.rstrip("/") + (parts.path or "/"), parts.query, parts.fragment))


def redirect_requests(table: Mapping[str, str]) -> None:
    """Install the redirect on `requests` calls (`Session.request`, which every helper uses).
    Calling it again replaces the table's entries and keeps the one patch."""
    global _requests_patched
    import requests

    with _lock:
        _requests_table.update({k.lower(): v for k, v in table.items()})
        if _requests_patched:
            return
        original = requests.Session.request

        def request(self: Any, method: str, url: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(url, bytes):
                url = url.decode("utf-8", "replace")
            if isinstance(url, str):
                url = rewrite(url, _requests_table)
            return original(self, method, url, *args, **kwargs)

        requests.Session.request = request  # type: ignore[method-assign,assignment]
        _requests_patched = True


def redirect_httpx(table: Mapping[str, str]) -> None:
    """Install the redirect on `httpx` clients, sync and async. Calling it again replaces the
    table's entries and keeps the one patch."""
    global _httpx_patched
    import httpx

    with _lock:
        _httpx_table.update({k.lower(): v for k, v in table.items()})
        if _httpx_patched:
            return

        def fix(request: httpx.Request) -> None:
            new = rewrite(str(request.url), _httpx_table)
            if new != str(request.url):
                request.url = httpx.URL(new)
                request.headers["host"] = request.url.netloc.decode("ascii")

        sync_send = httpx.Client.send
        async_send = httpx.AsyncClient.send

        def send(self: httpx.Client, request: httpx.Request, *a: Any, **kw: Any) -> httpx.Response:
            fix(request)
            return sync_send(self, request, *a, **kw)

        async def asend(self: httpx.AsyncClient, request: httpx.Request, *a: Any, **kw: Any) -> httpx.Response:
            fix(request)
            return await async_send(self, request, *a, **kw)

        httpx.Client.send = send  # type: ignore[method-assign]
        httpx.AsyncClient.send = asend  # type: ignore[method-assign]
        _httpx_patched = True
