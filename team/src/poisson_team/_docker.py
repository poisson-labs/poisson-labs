"""Docker, as deploy reaches it: the `docker` command on PATH and the socket `DOCKER_HOST` names
(default `unix:///var/run/docker.sock`; README)."""

from __future__ import annotations

import calendar
import http.client
import json
import os
import re
import socket
import subprocess
import time
from typing import Any

from . import EDGE_CONTAINER, LAB_CONTAINER, PROJECT

DEFAULT_HOST = "unix:///var/run/docker.sock"
#: The edge service in compose.yaml, and where it is given the hosts list.
EDGE_SERVICE = "edge"
EDGE_HOSTS_FILE = "/team/egress.txt"


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float = 10) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


def socket_answers() -> bool:
    """Whether the Docker daemon answers `/_ping` on the socket deploy was given."""
    host = os.environ.get("DOCKER_HOST") or DEFAULT_HOST
    try:
        if host.startswith("unix://"):
            path = host[len("unix://"):]
            if not os.path.exists(path):
                return False
            connection: http.client.HTTPConnection = _UnixConnection(path)
        elif host.startswith("tcp://"):
            where = host[len("tcp://"):].rstrip("/")
            name, _, port = where.rpartition(":")
            connection = http.client.HTTPConnection(name or where, int(port or 2375), timeout=10)
        else:
            return False
        connection.request("GET", "/_ping")
        reply = connection.getresponse()
        reply.read()
        connection.close()
        return reply.status == 200
    except (OSError, http.client.HTTPException, ValueError):
        return False


def run(*args: str, input: bytes | None = None, timeout: float = 600, capture: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], input=input, capture_output=capture, timeout=timeout, check=False)


def out(done: subprocess.CompletedProcess) -> str:
    return (done.stdout or b"").decode("utf-8", "replace") if isinstance(done.stdout, bytes) else (done.stdout or "")


def host_name() -> str | None:
    done = run("info", "--format", "{{.Name}}", timeout=60)
    name = out(done).strip()
    return name if done.returncode == 0 and name else None


def image_id(ref: str) -> str | None:
    done = run("image", "inspect", "--format", "{{.Id}}", ref, timeout=60)
    found = out(done).strip()
    return found if done.returncode == 0 and found.startswith("sha256:") else None


def compose(folder: str, *verb: str, capture: bool = False, timeout: float = 900, project: str = PROJECT) -> subprocess.CompletedProcess:
    return run("compose", "-p", project, "-f", os.path.join(folder, "compose.yaml"), *verb, capture=capture, timeout=timeout)


def compose_line(folder: str, *verb: str, project: str = PROJECT) -> str:
    return " ".join(["docker", "compose", "-p", project, "-f", os.path.join(folder, "compose.yaml"), *verb])


PROJECT_LABEL = "com.docker.compose.project"


def project_of(name: str = EDGE_CONTAINER) -> str:
    """The compose project the container `name` runs under, from the label Compose gives it:
    the project a `docker compose` line must name to act on it. Containers started by `deploy`
    run under `PROJECT`; ones started with `docker compose up` in the team folder run under
    that folder's name. `PROJECT` when the label cannot be read."""
    done = run("inspect", "--format", "{{json .Config.Labels}}", name, timeout=60)
    try:
        labels = json.loads(out(done)) if done.returncode == 0 else None
    except ValueError:
        labels = None
    found = labels.get(PROJECT_LABEL) if isinstance(labels, dict) else None
    return found if isinstance(found, str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", found) else PROJECT


def inspect(name: str) -> dict[str, Any] | None:
    done = run("inspect", "--format", "{{json .}}", name, timeout=60)
    if done.returncode != 0:
        return None
    try:
        found = json.loads(out(done))
    except ValueError:
        return None
    if isinstance(found, list):
        found = found[0] if found else None
    return found if isinstance(found, dict) else None


def health(name: str = LAB_CONTAINER) -> str | None:
    done = run("inspect", "--format", "{{json .State.Health}}", name, timeout=60)
    if done.returncode != 0:
        return None
    try:
        found = json.loads(out(done))
    except ValueError:
        return None
    return found.get("Status") if isinstance(found, dict) else None


def edge_hosts() -> str | None:
    """The hosts list as the running edge container reads it, or `None` when it is not running
    or the file cannot be read there."""
    done = run("exec", EDGE_CONTAINER, "cat", EDGE_HOSTS_FILE, timeout=60)
    return out(done) if done.returncode == 0 else None


_STARTED = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?(?:Z|([+-])(\d\d):(\d\d))$")


def started_ns(name: str = EDGE_CONTAINER) -> int | None:
    """When the running container `name` last started, in nanoseconds since the epoch, or `None`
    when it is not running or Docker's answer cannot be read. Docker writes the time as RFC 3339
    with up to nine decimal places, which is the precision a file's modification time has."""
    done = run("inspect", "--format", "{{.State.StartedAt}}", name, timeout=60)
    found = _STARTED.match(out(done).strip()) if done.returncode == 0 else None
    if found is None:
        return None
    try:
        seconds = calendar.timegm(time.strptime(found.group(1), "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, OverflowError):
        return None
    if found.group(3):
        offset = int(found.group(4)) * 3600 + int(found.group(5)) * 60
        seconds -= offset if found.group(3) == "+" else -offset
    if seconds <= 0:
        return None                                       # Docker's zero time: it never started
    return seconds * 10**9 + int((found.group(2) or "").ljust(9, "0")[:9])


def logs(name: str, tail: int) -> str:
    done = run("logs", "--tail", str(tail), name, timeout=60)
    return out(done) + (done.stderr or b"").decode("utf-8", "replace")
