"""Ollama. Its address, the four calls the lab makes to it, and pulling.

The lab speaks to an Ollama on this machine and to no other, and starts no program: whether
Ollama is installed is read from PATH and, on macOS, from `/Applications/Ollama.app`.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import shutil
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from . import _text
from ._objects import DEFAULT_BYTES, DEFAULT_MANIFEST, DEFAULT_TAG, PULL_MARGIN_BYTES, Usage
from ._wire import Line, shut

PROBE_SECONDS = 2.0
PULL_SILENCE_SECONDS = 60.0
APPLICATION = "/Applications/Ollama.app"
ROUTE_PREDICT = 256
WORD_PREDICT = 512
KEEP_ALIVE = "10m"


@dataclass(frozen=True)
class Address:
    host: str  # as the developer wrote it, for the line that names it
    port: int
    connect_to: str  # the address asked: `host`, or this machine's own where `host` means "any"

    @property
    def shown(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{host}:{self.port}"


def loopback(host: str) -> bool:
    """Whether `host` names this machine without being looked up: `localhost`, `127.0.0.0/8`,
    `::1`."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def address(environ: Mapping[str, str]) -> Address | None:
    """`127.0.0.1:11434`, or `OLLAMA_HOST` when it names this machine. None when it points
    away. An address that means "every address of this machine" (`0.0.0.0`, `::`), which
    Ollama's own FAQ sets to share it, is this machine, asked at its loopback address."""
    given = (environ.get("OLLAMA_HOST") or "").strip()
    if not given:
        return Address("127.0.0.1", 11434, "127.0.0.1")
    try:
        parts = urlsplit(given if "://" in given else f"http://{given}")
        port = parts.port
        host = parts.hostname or ""
    except ValueError:
        return None
    if parts.scheme != "http" or parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    port = 11434 if port is None else port
    if not host:
        return Address("127.0.0.1", port, "127.0.0.1")
    if loopback(host):
        return Address(host, port, host)
    try:
        if ipaddress.ip_address(host).is_unspecified:
            return Address(host, port, "::1" if ":" in host else "127.0.0.1")
    except ValueError:
        pass
    return None


def installed(environ: Mapping[str, str]) -> bool:
    """An `ollama` on PATH, or on macOS its application. Nothing is run to find out."""
    if shutil.which("ollama", path=environ.get("PATH", "")):
        return True
    return sys.platform == "darwin" and os.path.exists(APPLICATION)


@dataclass(frozen=True)
class Status:
    """What the lab can see of Ollama, read afresh each time it is asked."""

    state: str  # "away", "not installed", "not running", "running"
    address: Address | None = None
    version: str | None = None
    models: tuple[tuple[str, str], ...] = ()  # (name, digest)

    @property
    def running(self) -> bool:
        return self.state == "running"

    def has(self, tag: str) -> bool:
        return any(name == tag for name, _digest in self.models)

    def digest(self, tag: str) -> str | None:
        return next((digest for name, digest in self.models if name == tag), None)


def _get(where: Address, path: str) -> Any:
    connection = http.client.HTTPConnection(where.connect_to, where.port, timeout=PROBE_SECONDS)
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        answer = connection.getresponse()
        if answer.status != 200:
            raise OSError(f"status {answer.status}")
        return json.loads(answer.read().decode("utf-8"))
    finally:
        connection.close()


def status(environ: Mapping[str, str]) -> Status:
    """The two questions: is it answering and which version, is the model pulled and what
    is its digest. Each waits at most 2 s. Nothing is asked of an Ollama that is not installed,
    or of an address that is not this machine's."""
    where = address(environ)
    if where is None:
        return Status("away")
    if not installed(environ):
        return Status("not installed", where)
    try:
        version = _get(where, "/api/version")["version"]
        listed = _get(where, "/api/tags")["models"]
        models = tuple((str(one["name"]), str(one.get("digest") or "")) for one in listed)
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return Status("not running", where)
    return Status("running", where, str(version), models)


# --- free space -----------------------------------------------------------------------------------


def models_folder(environ: Mapping[str, str]) -> Path:
    given = environ.get("OLLAMA_MODELS")
    if given:
        return Path(given)
    home = environ.get("HOME") or os.path.expanduser("~")
    return Path(home) / ".ollama" / "models"


def free_bytes(environ: Mapping[str, str]) -> int:
    """The free space of the filesystem that holds Ollama's models folder. A folder that is not
    there yet is measured where it will be, and is not made."""
    folder = models_folder(environ)
    for at in (folder, *folder.parents):
        if os.path.exists(at):
            try:
                held = os.statvfs(at)
            except OSError:
                continue
            return int(held.f_bavail) * int(held.f_frsize)
    return 0


def gb(count: int) -> str:
    """Bytes in GB to one decimal: `2.5`."""
    tenths = (count * 10 + 500_000_000) // 1_000_000_000
    return f"{tenths // 10}.{tenths % 10}"


# --- the chat call --------------------------------------------------------------------------------


def chat(line: Line, environ: Mapping[str, str], *, tag: str, system: str, user: str, schema: Any, predict: int) -> tuple[str | None, Usage | None]:
    """`POST /api/chat`, one request, the whole reply or nothing."""
    where = address(environ)
    if where is None:
        return None, None
    body = json.dumps(
        {
            "model": tag,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "format": schema,
            "options": {"temperature": 0, "seed": 0, "num_predict": predict},
            "keep_alive": KEEP_ALIVE,
        }
    ).encode("utf-8")
    connection = line.connect("http", where.connect_to, where.port)
    try:
        connection.request("POST", "/api/chat", body=body, headers={"Content-Type": "application/json", "Accept": "application/json"})
        answer = connection.getresponse()
        data = answer.read()
    finally:
        shut(connection)
    line.left()
    if answer.status != 200:
        return None, None
    reply = json.loads(data.decode("utf-8"))
    if not isinstance(reply, dict):
        return None, None
    used = _text.usage(reply.get("prompt_eval_count"), reply.get("eval_count"))
    message = reply.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if reply.get("done") is not True or reply.get("done_reason") == "length" or not isinstance(content, str):
        return None, used
    return content, used


# --- pulling --------------------------------------------------------------------------------------


class Pull:
    """One pull, in a thread of its own. The chat goes on; `lines` are handed out
    once each, by `download`."""

    def __init__(self, tag: str, environ: Mapping[str, str], where: Address, ended: Callable[[Pull], None]) -> None:
        self.tag = tag
        self.default = tag == DEFAULT_TAG
        self.state = "running"  # then "ready", "stopped" or "no space"
        self._environ = environ
        self._where = where
        self._ended = ended
        self._lock = threading.Lock()
        self._totals: dict[str, int] = {}
        self._completed: dict[str, int] = {}
        self._lines: list[str] = []
        self._connection: http.client.HTTPConnection | None = None

    def start(self) -> None:
        threading.Thread(target=self._run, name="poisson-model-pull", daemon=True).start()

    # --- what the chat is shown ---

    @property
    def running(self) -> bool:
        return self.state == "running"

    def total(self) -> int | None:
        with self._lock:
            if self.default:
                return DEFAULT_BYTES
            return sum(self._totals.values()) or None

    def pct(self) -> int:
        """Whole percents, rounded down: 100 is said by the ready line and by nothing before it."""
        total = self.total()
        with self._lock:
            done = sum(self._completed.values())
        if not total:
            return 0
        return max(0, min(99, done * 100 // total))

    def size(self) -> str | None:
        total = self.total()
        return None if total is None else f"{gb(total)} GB"

    def take_lines(self) -> tuple[str, ...]:
        with self._lock:
            lines, self._lines = tuple(self._lines), []
        return lines

    # --- the pull itself ---

    def _run(self) -> None:
        try:
            outcome = self._stream()
        except (OSError, ValueError, http.client.HTTPException):
            outcome = "stopped"
        finally:
            if self._connection is not None:
                shut(self._connection)
        lines: list[str] = []
        if outcome == "ready":
            lines.append(f"{self.tag} is ready. free text now gets a model's answer.")
            self._ended(self)
            if self.default:
                seen = status(self._environ)
                if seen.running and seen.has(DEFAULT_TAG) and seen.digest(DEFAULT_TAG) != DEFAULT_MANIFEST:
                    lines.append(differs_line())
        elif outcome == "stopped":
            lines.append(f"the pull stopped at {self.pct()}%. /model ollama {self.tag} resumes it.")
        else:
            lines.append(outcome)
            outcome = "no space"
        with self._lock:
            self._lines.extend(lines)
            self.state = outcome

    def _stream(self) -> str:
        """Read the pull's stream to its end. Gives `ready`, `stopped`, or the line that says
        there is not the space for it."""
        connection = http.client.HTTPConnection(self._where.connect_to, self._where.port, timeout=PULL_SILENCE_SECONDS)
        self._connection = connection
        body = json.dumps({"model": self.tag, "stream": True}).encode("utf-8")
        connection.request("POST", "/api/pull", body=body, headers={"Content-Type": "application/json"})
        answer = connection.getresponse()
        if answer.status != 200:
            return "stopped"
        checked = self.default  # the default model's space was checked before the question
        while True:
            raw = answer.readline()
            if not raw:
                return "stopped"
            if not raw.strip():
                continue
            event = json.loads(raw.decode("utf-8"))
            if not isinstance(event, dict) or event.get("error"):
                return "stopped"
            digest, total, completed = event.get("digest"), event.get("total"), event.get("completed")
            if isinstance(digest, str) and isinstance(total, int) and not isinstance(total, bool):
                if not checked:
                    checked = True
                    free = free_bytes(self._environ)
                    if free < total + PULL_MARGIN_BYTES:
                        return no_space_line(free, total)
                with self._lock:
                    self._totals[digest] = total
                    if isinstance(completed, int) and not isinstance(completed, bool):
                        self._completed[digest] = max(self._completed.get(digest, 0), min(completed, total))
            if event.get("status") == "success":
                return "ready"


def differs_line() -> str:
    """The default model's line, when the files on this machine are not the release's."""
    return (
        f"the {DEFAULT_TAG} on this machine is not the one this release was tested with. "
        "it still words answers; the guard still checks every one."
    )


def no_space_line(free: int, size: int = DEFAULT_BYTES) -> str:
    return f"Not enough free space: {gb(size)} GB to download and {gb(free)} GB free. Nothing was pulled."
