"""`poisson open FILE`: open a check's result file on a developer's own machine.

It starts the local server when it is down (as the chat does), asks the import call
(`POST /imports`) to import the file by its absolute path, waits for the `import` job, and prints
the link to each change the file holds, with a one-time code (`POST /session/code`, as
`poisson up` does). Nothing leaves loopback.
"""

from __future__ import annotations

import os
import sys
import time
import urllib.parse
from pathlib import Path

WAIT_SECONDS = 120.0


def _say(line: str, *, err: bool = False) -> None:
    (sys.stderr if err else sys.stdout).write(line + "\n")


def main(args: list[str]) -> int:
    if len(args) != 1 or args[0].startswith("-"):
        _say("poisson open takes one result file. usage: poisson open FILE", err=True)
        return 2
    path = Path(os.path.abspath(args[0]))
    if not path.is_file():
        _say(f"poisson open: there is no file {args[0]}.", err=True)
        return 1
    from poisson_labs.server import client

    lab = client.started("cli", tell=lambda line: _say(f"poisson open: {line}", err=True))
    if lab is None:
        _say("poisson open: the lab's local server could not be started. run poisson doctor to see what is missing.", err=True)
        return 1
    reply = lab.post("/imports", {"path": str(path), **lab.decided_by()})
    job = reply.body if reply.ok and isinstance(reply.body, dict) else None
    if job is None or not isinstance(job.get("name"), str):
        _say(f"poisson open: {reply.sentence()}", err=True)
        return 1
    deadline = time.monotonic() + WAIT_SECONDS
    while job.get("status") not in ("done", "failed", "stopped") and time.monotonic() < deadline:
        time.sleep(0.2)
        got = lab.get(f"/jobs/{urllib.parse.quote(job['name'], safe='')}")
        if got.ok and isinstance(got.body, dict):
            job = got.body
    if job.get("status") != "done":
        log = lab.get(f"/jobs/{urllib.parse.quote(job['name'], safe='')}/log")
        items = log.body.get("items") if log.ok and isinstance(log.body, dict) else None
        last = items[-1].get("line") if isinstance(items, list) and items and isinstance(items[-1], dict) else None
        _say(f"poisson open: {last if isinstance(last, str) else 'the result file could not be read.'}", err=True)
        return 1
    result = job.get("result") if isinstance(job.get("result"), dict) else {}
    made = result.get("comparisons") if isinstance(result.get("comparisons"), list) else [result]
    names = [one.get("name") for one in made if isinstance(one, dict) and isinstance(one.get("name"), str)]
    if not names:
        _say("The result file was read. It holds no comparison.")
        return 0
    for name in names:
        comparison = lab.get(f"/comparisons/{urllib.parse.quote(name, safe='')}")
        system = comparison.body.get("system") if comparison.ok and isinstance(comparison.body, dict) else None
        runs = comparison.body.get("runs") if comparison.ok and isinstance(comparison.body, dict) else None
        if not isinstance(system, str) and isinstance(runs, dict):
            after = runs.get("after") if isinstance(runs.get("after"), dict) else {}
            system = after.get("system") if isinstance(after.get("system"), str) else None
        code = lab.post("/session/code")
        url = code.body.get("url") if code.ok and isinstance(code.body, dict) else None
        if not isinstance(url, str):
            _say(f"opened            {name} · no link could be made · run poisson up")
            continue
        where = urllib.parse.urlsplit(url)
        page = f"/{urllib.parse.quote(system, safe='')}/changes/{urllib.parse.quote(name, safe='')}" if isinstance(system, str) else "/"
        _say(f"opened            {name} · opened from a result file, not simulated on this machine")
        _say(f"its page          {urllib.parse.urlunsplit((where.scheme, where.netloc, page, where.query, ''))}")
    return 0
