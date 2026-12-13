"""The `lab` container's own command.

    poisson-team lab

1. Each checkout named in `POISSON_TEAM_CHECKOUTS` gets its environment (`envs`), and the
   shim's index is written.
2. The lab's local server starts as built, `poisson up --foreground --port 7878`, with
   `POISSON_LAB_HOME=/data/lab`, on this container's loopback. Nothing opens its port to a
   network.
3. The gate serves on port 8443 of the `inside` network, in front of the local server.
4. Each system with an environment is registered with the local server (its system
   registration call, as the `cli` client, with the local server's token read from its file),
   and `/data/envs/status.json` says, for deploy, which are registered and why any is not.
5. The stop signal sends the local server's stop route first, as `poisson down` does, so a
   running job ends `stopped`, by a person, and what finished is kept. The grace period is
   compose.yaml's 60 seconds.

`HOME` is set (to the in-memory `/tmp`) by compose.yaml: the container runs as the checkouts'
owner, who has no home and no passwd entry in the image.
"""

from __future__ import annotations

import http.client
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import GATE_PORT, LAB_PORT
from . import _common as common
from . import envs
from . import gate as gates

READY = Path(os.environ.get("POISSON_TEAM_READY", "/tmp/poisson-team-ready"))
START_SECONDS = 120


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def f0_call(home: Path, method: str, path: str, body: Any = None, timeout: float = 60) -> tuple[int, Any] | None:
    """One call of the local server's API on loopback, as the `cli` client, with its own token."""
    try:
        token = (home / "service.token").read_text(encoding="utf-8").strip()
        install = (home / "install").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    headers = {"Host": f"127.0.0.1:{LAB_PORT}", "Authorization": f"Bearer {token}", "X-Poisson-Client": "cli",
               "X-Poisson-Contract": gates.F0_CONTRACT, "X-Poisson-Install": install}
    data = None
    if method != "GET":
        data = json.dumps(body if body is not None else {}).encode("utf-8")
        headers.update({"Content-Type": "application/json", "Idempotency-Key": "team-lab-" + secrets.token_hex(8)})
    try:
        c = http.client.HTTPConnection("127.0.0.1", LAB_PORT, timeout=timeout)
        c.request(method, path, body=data, headers=headers)
        reply = c.getresponse()
        raw = reply.read()
        c.close()
    except (OSError, http.client.HTTPException):
        return None
    try:
        return reply.status, json.loads(raw or b"null")
    except ValueError:
        return reply.status, None


def f0_healthy() -> bool:
    try:
        c = http.client.HTTPConnection("127.0.0.1", LAB_PORT, timeout=5)
        c.request("GET", "/api/v1/health", headers={"Host": f"127.0.0.1:{LAB_PORT}", "X-Poisson-Client": "cli",
                                                     "X-Poisson-Contract": gates.F0_CONTRACT})
        reply = c.getresponse()
        reply.read()
        c.close()
        return reply.status == 200
    except (OSError, http.client.HTTPException):
        return False


def register(home: Path, folder: str, name: str) -> tuple[bool, str | None]:
    """Register one checkout's system. One the local server already holds at the same folder is
    registered."""
    made = f0_call(home, "POST", "/api/v1/systems", {"dir": folder})
    if made is None:
        return False, "the lab's server did not answer"
    status, doc = made
    if status in (200, 201):
        return True, None
    listed = f0_call(home, "GET", "/api/v1/systems?limit=200")
    if listed is not None and listed[0] == 200 and isinstance(listed[1], dict):
        for item in listed[1].get("items") or []:
            if isinstance(item, dict) and item.get("name") == name and os.path.realpath(str(item.get("folder") or item.get("dir") or "")) == os.path.realpath(folder):
                return True, None
            if isinstance(item, dict) and item.get("name") == name and not (item.get("folder") or item.get("dir")):
                return True, None
    sentence = doc.get("sentence") if isinstance(doc, dict) else None
    return False, sentence or f"the lab's server refused it ({status})"


def team_settings() -> dict[str, Any]:
    return {"name": os.environ.get("POISSON_TEAM", ""), "address": os.environ.get("POISSON_TEAM_ADDRESS", "127.0.0.1"),
            "port": int(os.environ.get("POISSON_TEAM_PORT", "443")), "https": int(os.environ.get("POISSON_TEAM_HTTPS", "1")),
            "month_cap_usd": os.environ.get("POISSON_TEAM_MONTH_CAP_USD", "")}


def prepare(data: Path, checkouts: list[str]) -> list[dict[str, Any]]:
    """Every checkout's environment; returns one row a checkout for `status.json`."""
    from poisson_labs.server import _setup as setups

    rows, index = [], []
    for folder in checkouts:
        setup = setups.read(Path(folder))
        name = setup.get("system", "name") if setup is not None else None
        if not isinstance(name, str) or not name:
            rows.append({"folder": folder, "name": None, "state": "not_registered", "why": "its poisson.toml names no [system] name"})
            continue
        ready, why, env = envs.build(data, Path(folder), name)
        if ready:
            index.append({"folder": folder, "slug": name, "env": str(env)})
            rows.append({"folder": folder, "name": name, "state": "pending", "why": None})
        else:
            rows.append({"folder": folder, "name": name, "state": "not_registered", "why": why})
    envs.write_index(data, index)
    return rows


def main(argv: list[str]) -> int:
    data = Path(os.environ.get("POISSON_TEAM_DATA", "/data"))
    home = Path(os.environ.get("POISSON_LAB_HOME", str(data / "lab")))
    checkouts = [c for c in json.loads(os.environ.get("POISSON_TEAM_CHECKOUTS") or "[]") if isinstance(c, str)]
    asked = threading.Event()
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        signal.signal(getattr(signal, name), lambda *_: asked.set())
    try:
        READY.unlink()
    except OSError:
        pass

    rows = prepare(data, checkouts)

    env = {**os.environ, "POISSON_LAB_BACKGROUND": "1", "POISSON_LAB_HOME": str(home)}
    lab = subprocess.Popen([sys.executable, "-m", "poisson_labs", "up", "--foreground", "--port", str(LAB_PORT)], cwd="/tmp"
                           if os.path.isdir("/tmp") else None, env=env, stdin=subprocess.DEVNULL)
    deadline = time.monotonic() + START_SECONDS
    while not f0_healthy():
        if lab.poll() is not None or time.monotonic() > deadline or asked.is_set():
            _say("poisson-team lab: the lab's server did not start.")
            if lab.poll() is None:
                lab.terminate()
            return 1
        time.sleep(0.2)

    def log(line: str) -> None:
        _say(line)

    gate = gates.serve(data=data, team=team_settings(), listen=("0.0.0.0", GATE_PORT), lab_port=LAB_PORT, clock=common.now, log=log)

    for row in rows:
        if row["state"] == "pending":
            ok, why = register(home, row["folder"], row["name"])
            row["state"], row["why"] = ("registered", None) if ok else ("not_registered", why)
    envs.write_status(data, rows)
    READY.write_text("ready\n", encoding="utf-8")

    code = 0
    while not asked.is_set():
        if lab.poll() is not None:
            _say("poisson-team lab: the lab's server stopped.")
            code = 1
            break
        asked.wait(0.5)
    if lab.poll() is None:
        # As `poisson down` does: the local server's stop route first, so a running job ends
        # stopped by a person and what finished is kept; then the local server's own SIGTERM.
        f0_call(home, "POST", "/_server/stop", timeout=55)
        try:
            lab.wait(50)
        except subprocess.TimeoutExpired:
            lab.terminate()
            try:
                lab.wait(5)
            except subprocess.TimeoutExpired:
                lab.kill()
    gate.close()
    try:
        READY.unlink()
    except OSError:
        pass
    return code
