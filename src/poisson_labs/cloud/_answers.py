"""This machine's answers: for which folder, team and system id a person said that results are sent.

`answers.json` is beside the sign-in and is written by the lab alone. An answer holds for one sign-in's
address and team, one folder by its path and its number on disk, and one system id; change any and the
person is asked again. A file that is damaged, or that somebody else can write, holds no answer: nothing
is sent on it, and the next answer replaces it. The callers that write hold the folder (`_keep.held`)."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _clock, _keep
from poisson_labs.cloud._system import System

SCHEMA = "poisson.lab.cloud_answers/1"
YES, NO = "yes", "no"
_TEXTS = ("folder", "folder_id", "at")
#: Not there in an answer given while signed out, or where the file named no id.
_OR_NONE = ("address", "team", "system_id")

Answer = dict[str, Any]


def file() -> Path:
    return _keep.folder() / "answers.json"


def every() -> list[Answer]:
    """Every answer that can be read. One that is damaged is passed over, and takes no other with it."""
    try:
        held = json.loads(_keep.read_file(file()).decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return []
    entries = held.get("answers") if isinstance(held, dict) and held.get("schema") == SCHEMA else None
    return [one for one in entries if _whole(one)] if isinstance(entries, list) else []


def _whole(one: Any) -> bool:
    return (isinstance(one, dict) and all(isinstance(one.get(key), str) for key in _TEXTS) and all(key in one and isinstance(one[key], str | None) for key in _OR_NONE)
            and one.get("send") in (YES, NO) and one.get("earlier") in (YES, NO, None) and _clock.when(one["at"]) is not None)


def _document(answers: list[Answer]) -> bytes:
    return (json.dumps({"schema": SCHEMA, "answers": answers}, indent=2) + "\n").encode("utf-8")


def _write(answers: list[Answer]) -> None:
    _keep.write_file(file(), _document(answers))


def _is(one: Answer, account: dict[str, Any] | None, system: System) -> bool:
    about = account or {}
    return ((one["address"], one["team"]) == (about.get("address"), about.get("team")) and one["system_id"] == system.id
            and (one["folder"], one["folder_id"]) == (str(system.folder), system.folder_id))


def of(account: dict[str, Any], system: System) -> Answer | None:
    """The answer given for this folder and its system id under this sign-in."""
    if system.id is None:
        return None
    return next((one for one in every() if _is(one, account, system)), None)


def yes(account: dict[str, Any] | None, system: System, at: str) -> AbstractContextManager[Callable[[], None]]:
    """A yes that counts from `at`, ready to be written in place of the answer before it, and what writes
    it. `OSError` where it could not be written, before anything that rests on it is done."""
    return _keep.to_write(file(), _document(_with(every(), account, system, YES, at)))


def no(account: dict[str, Any], system: System) -> None:
    """Write a no, in place of the answer before it."""
    _write(_with(every(), account, system, NO, _clock.stamp()))


def take_back(account: dict[str, Any] | None, system: System) -> None:
    """A no for this folder, whoever is signed in and whoever signs in next: each yes that was given
    for it, under any team or id, becomes a no too."""
    now = _clock.stamp()
    answers = [one | {"send": NO, "at": now} if one["folder"] == str(system.folder) and one["send"] == YES else one for one in every()]
    _write(_with(answers, account, system, NO, now))


def _with(answers: list[Answer], account: dict[str, Any] | None, system: System, send: str, at: str) -> list[Answer]:
    about = account or {}
    return [*(one for one in answers if not _is(one, account, system)),
            {"address": about.get("address"), "team": about.get("team"), "folder": str(system.folder), "folder_id": system.folder_id,
             "system_id": system.id, "send": send, "at": at, "earlier": None, "id": secrets.token_hex(8)}]


def same(one: Answer, other: Answer) -> bool:
    """Whether these are one answer and not one given again, which its second alone does not tell."""
    return (one.get("id"), one["at"]) == (other.get("id"), other["at"])


def offered(to: Answer, answer: str) -> None:
    """Note what was said to the offer of earlier results that was made under this very yes."""
    _write([one | {"earlier": answer} if one["send"] == YES and same(one, to) else one for one in every()])


def yes_elsewhere(account: dict[str, Any], system: System) -> Answer | None:
    """A yes for the same system id under this sign-in, given for another folder."""
    return next((one for one in every() if one["send"] == YES and one["system_id"] == system.id and one["folder"] != str(system.folder)
                 and (one["address"], one["team"]) == (account["address"], account["team"])), None)
