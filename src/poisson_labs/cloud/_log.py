"""The send log, `sent.jsonl`: one line for each try to send a result.

It names the result and what became of it, and holds nothing of the result itself, no token, no person's
name and no sentence of Poisson Cloud's. A pass reads from it what was sent and what was refused, and in
which order to try the rest."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from contextlib import suppress
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _clock, _keep

SENT, REFUSED, FAILED, WAITING = "sent", "refused", "failed", "waiting"
#: The reasons a record waits for that are the connection's. Each such try is written, so that the next
#: pass can begin with another record.
CONNECTION = ("unavailable", "unreachable")
_TEXTS = ("at", "address", "team", "system_id", "record", "name", "outcome")

Line = dict[str, Any]


def file() -> Path:
    return _keep.folder() / "sent.jsonl"


def _open() -> int:
    return os.open(file(), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)


def takes_lines() -> bool:
    """Whether a line can be written at all. It is asked before a record leaves."""
    try:
        os.close(_open())
    except OSError:
        return False
    return True


def lines(account: dict[str, Any]) -> list[Line]:
    """What was tried under this sign-in's address and team, oldest first. A damaged line is passed over."""
    try:
        text = _keep.read_file(file()).decode("utf-8", "replace")
    except OSError:
        return []
    out = []
    for one in text.split("\n"):
        try:
            line = json.loads(one)
        except (ValueError, RecursionError):
            continue
        if (isinstance(line, dict) and all(isinstance(line.get(key), str) for key in _TEXTS) and isinstance(line.get("reason"), str | None)
                and (line["address"], line["team"]) == (account["address"], account["team"])):
            out.append(line)
    return out


class Tried:
    """What the log says of each record: the last line, and where in the log it is. A record that was
    sent once stays sent, whatever became of a later try by its name."""

    def __init__(self, tries: Iterable[Line]) -> None:
        self._last: dict[str, tuple[int, Line]] = {}
        self._sent: set[str] = set()
        for at, line in enumerate(tries):
            self._last[line["record"]] = (at, line)
            if line["outcome"] == SENT:
                self._sent.add(line["record"])

    def outcome(self, record: str) -> str | None:
        return SENT if record in self._sent else self._last[record][1]["outcome"] if record in self._last else None

    def waits_for(self, record: str) -> str | None:
        """The reason of the last try, where the record waits."""
        line = self._last[record][1] if record in self._last else {}
        return line.get("reason") if line.get("outcome") == WAITING else None

    def place(self, record: str) -> int:
        return self._last[record][0]


def add(account: dict[str, Any], line: Line) -> None:
    """Write what became of a try. A record that waits again for what it waited for is written once,
    but where the reason is the connection. A log that takes no line changes nothing of what is said:
    the record is tried again, and the answer to that is the same."""
    if line["outcome"] == WAITING and line["reason"] not in CONNECTION and Tried(lines(account)).waits_for(line["record"]) == line["reason"]:
        return
    whole = {"at": _clock.stamp(), "address": account["address"], "team": account["team"], **line}
    with suppress(OSError):
        at = _open()
        try:
            os.write(at, (json.dumps(whole) + "\n").encode("utf-8"))
        finally:
            os.close(at)
