"""What the team container's modules share: the time, files written whole, money, the Poisson
hosts, and a question asked on a terminal."""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------- the time


def now() -> datetime:
    return datetime.now(UTC)


def utc(at: datetime) -> str:
    """A time as every log line and file of the container writes it: UTC, to the second."""
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- files written whole


def write_atomic(path: Path, data: bytes, mode: int, owner: tuple[int, int] | None = None) -> None:
    """Write `path` through a temporary file in its own folder and one rename, with its
    mode set before the rename, so no reader ever sees half a file or a wider mode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(temporary, mode)
        if owner is not None:
            _chown(temporary, owner)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def _chown(path: str | Path, owner: tuple[int, int]) -> None:
    info = os.lstat(path)
    if (info.st_uid, info.st_gid) != owner:
        os.chown(path, owner[0], owner[1])


def make_folder(path: Path, mode: int, owner: tuple[int, int] | None = None) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, mode)
    if owner is not None:
        _chown(path, owner)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def dumps(value: Any) -> bytes:
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


# ---------------------------------------------------------------- money

MONEY = re.compile(r"^[0-9]+(\.[0-9]{1,6})?$")


def money(text: str) -> str | None:
    """A money string as the contract writes one, with at least two places, or `None`."""
    text = text.strip()
    if not MONEY.match(text):
        return None
    places = len(text.partition(".")[2])
    return f"{Decimal(text):.{max(2, places)}f}"


def dollars(value: Decimal | str) -> str:
    """`$40.00`: two places, as the month's cap is written to a person."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError):
        amount = Decimal(0)
    return f"${amount:.2f}"


# ---------------------------------------------------------------- the Poisson hosts

#: Every cloud address any lab code names, and the name under which every Poisson host lives.
#: The proxy refuses each before it reads `egress.txt`; deploy refuses to write one.
POISSON_DOMAIN = "poissonlabs.ai"


def poisson_host(host: str) -> bool:
    name = host.strip().strip(".").lower()
    return name == POISSON_DOMAIN or name.endswith("." + POISSON_DOMAIN)


# ---------------------------------------------------------------- a question on a terminal


class Ended(Exception):
    """Standard input ended before an answer."""


def say(line: str = "") -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


@contextlib.contextmanager
def _no_echo() -> Iterator[None]:
    """Typing not shown, when standard input is a terminal (the passphrase question)."""
    if not sys.stdin.isatty():
        yield
        return
    import termios

    fd = sys.stdin.fileno()
    try:
        old = termios.tcgetattr(fd)
    except termios.error:
        yield
        return
    new = termios.tcgetattr(fd)
    new[3] = new[3] & ~termios.ECHO
    try:
        termios.tcsetattr(fd, termios.TCSANOW, new)
        yield
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, old)
        sys.stdout.write("\n")
        sys.stdout.flush()


def ask(words: str, default: str | None = None, *, secret: bool = False) -> str:
    """Ask one question on one line, `<words> [<default>]: ` or `<words>: `, and
    read one line. An empty line takes the default. End of input raises `Ended`."""
    sys.stdout.write(f"{words} [{default}]: " if default is not None else f"{words}: ")
    sys.stdout.flush()
    if secret:
        with _no_echo():
            line = sys.stdin.readline()
    else:
        line = sys.stdin.readline()
    if line == "":
        raise Ended()
    line = line.rstrip("\r\n")
    if line == "" and default is not None:
        return default
    return line


def confirm(words: str) -> bool | None:
    """`<words> [y/N] `: only `y` is yes. `None` when standard input ended."""
    sys.stdout.write(f"{words} [y/N] ")
    sys.stdout.flush()
    line = sys.stdin.readline()
    if line == "":
        sys.stdout.write("\n")
        return None
    return line.rstrip("\r\n") == "y"
