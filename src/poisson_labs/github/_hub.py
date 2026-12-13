"""The three calls to GitHub, and no others, each to the host `GITHUB_API_URL` names,
with the workflow's token, through the standard library's HTTP client.

    GET  /repos/{repo}/actions/runs/{run_id}   is this a real run, in progress
    GET  /repos/{repo}/pulls/{number}          a hand-started check's pull request; and, at an
                                               interrupt of a pull request's check, whether its
                                               head has moved
    POST /repos/{repo}/statuses/{sha}          the commit status

The token is read from the environment at each call, never kept, printed or written. No proxy
is used and no redirect followed.
"""

from __future__ import annotations

import http.client
import json
import os
import ssl
import time
import urllib.parse
from typing import Any

TIMEOUT = 30.0
STATUS_TRIES = 3
STATUS_WAIT = 2.0
#: The four keys of a status's body, and nothing else.
STATUS_KEYS = ("state", "target_url", "description", "context")


class Unreachable(Exception):
    """GitHub could not be asked, or did not answer."""


def _call(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    base = urllib.parse.urlsplit(os.environ.get("GITHUB_API_URL", ""))
    if base.scheme not in ("http", "https") or not base.hostname:
        raise Unreachable("GITHUB_API_URL is not an address")
    port = base.port or (443 if base.scheme == "https" else 80)
    if base.scheme == "https":
        connection: http.client.HTTPConnection = http.client.HTTPSConnection(base.hostname, port, timeout=TIMEOUT,
                                                                              context=ssl.create_default_context())
    else:
        connection = http.client.HTTPConnection(base.hostname, port, timeout=TIMEOUT)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "poisson-labs",
               "Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", "")}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        connection.request(method, base.path.rstrip("/") + path, body=data, headers=headers)
        reply = connection.getresponse()
        raw = reply.read()
        status = reply.status
    except (OSError, http.client.HTTPException) as error:
        raise Unreachable(type(error).__name__) from None
    finally:
        connection.close()
    try:
        return status, json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, ValueError):
        return status, None


def _quoted(repo: str) -> str:
    owner, _, name = repo.partition("/")
    return f"/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(name, safe='')}"


def run(repo: str, run_id: str) -> dict[str, Any] | None:
    """GitHub's record of this workflow run, or `None`."""
    try:
        status, body = _call("GET", f"{_quoted(repo)}/actions/runs/{urllib.parse.quote(run_id, safe='')}")
    except Unreachable:
        return None
    return body if status == 200 and isinstance(body, dict) else None


def pull(repo: str, number: int) -> dict[str, Any] | None:
    """A pull request, or `None`."""
    try:
        status, body = _call("GET", f"{_quoted(repo)}/pulls/{int(number)}")
    except Unreachable:
        return None
    return body if status == 200 and isinstance(body, dict) else None


def post_status(repo: str, sha: str, *, state: str, description: str, context: str, target_url: str) -> bool:
    """Post one status; a call that fails is tried three times, 2 seconds apart. Whether GitHub
    took it."""
    body = {"state": state, "target_url": target_url, "description": description, "context": context}
    for attempt in range(STATUS_TRIES):
        if attempt:
            time.sleep(STATUS_WAIT)
        try:
            status, _ = _call("POST", f"{_quoted(repo)}/statuses/{urllib.parse.quote(sha, safe='')}", body)
        except Unreachable:
            continue
        if 200 <= status < 300:
            return True
    return False
