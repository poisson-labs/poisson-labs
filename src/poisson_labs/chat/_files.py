"""The chat's own files: all under the developer's state folder, never in the project.

    poisson-labs/                      0700
        first-run                      the first time the chat opened on this machine
        learn.json                     the items done, and whether notes are on
        errors.log                     tracebacks, newest last, the newest megabyte
        chat/<folder id>/folder.json   the folder's absolute path
        chat/<folder id>/<started>.jsonl   one session's turns, the 50 newest sessions
        chat/<folder id>/recall.txt    the lines typed in this folder, the 1,000 newest

Every file is 0600. `model.json` beside them belongs to the model access: it is read here for
one thing, the name of the variable a key is read from, so that no line holding that key is
ever written.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ._text import KEY_NOT_KEPT

FIRST_RUN_SCHEMA = "poisson.chat.first_run/1"
LEARN_SCHEMA = "poisson.chat.learn/1"
FOLDER_SCHEMA = "poisson.chat.folder/1"
SESSIONS_KEPT = 50
RECALL_KEPT = 1000
LOG_BYTES = 1_048_576
_KEY_ENDINGS = ("_KEY", "_TOKEN", "_SECRET")


def state_dir(environ: Mapping[str, str]) -> Path:
    """`$XDG_STATE_HOME/poisson-labs`, or `~/.local/state/poisson-labs` when that variable is
    unset or not absolute."""
    given = environ.get("XDG_STATE_HOME", "")
    top = Path(given) if given and os.path.isabs(given) else Path(os.path.expanduser("~")) / ".local" / "state"
    return top / "poisson-labs"


def now() -> str:
    """The time, in UTC, as the files write it."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _folder(path: Path) -> None:
    os.makedirs(path, mode=0o700, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _write(path: Path, data: bytes) -> None:
    """Write a whole file, 0600, in one step: a reader never sees half of it."""
    part = path.with_name(path.name + ".part")
    handle = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(handle, 0o600)
        os.write(handle, data)
    finally:
        os.close(handle)
    os.replace(part, path)


def _append(path: Path, data: bytes) -> None:
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.fchmod(handle, 0o600)
        os.write(handle, data)
    finally:
        os.close(handle)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


class Files:
    """The chat's files for one session in one folder."""

    def __init__(self, state: Path, folder: str, environ: Mapping[str, str]) -> None:
        self.state = state
        self.folder = folder
        self._environ = environ
        self.chat = state / "chat" / hashlib.sha256(folder.encode("utf-8", "surrogateescape")).hexdigest()[:16]
        self._started = datetime.now(UTC).strftime("%Y-%m-%dT%H-%M-%S.%fZ")
        self._transcript: Path | None = None
        self._recall: list[str] | None = None
        self._sign_in: tuple[int, int] | None = None
        self._tokens: set[str] = set()
        self._token_not_read = False
        self._asked_for: tuple[int, int] | None = None

    # what is never written

    def _secrets(self) -> list[str]:
        """The value of each variable whose name ends in `_KEY`, `_TOKEN` or `_SECRET`, and of
        the variable the model access reads a key from, and the token of a sign-in to Poisson
        Cloud. A variable set to nothing hides nothing."""
        names = {name for name in self._environ if name.endswith(_KEY_ENDINGS)}
        chosen = _read_json(self.state / "model.json")
        if isinstance(chosen, dict) and isinstance(chosen.get("key_env"), str):
            names.add(chosen["key_env"])
        return [value for value in (self._environ.get(name, "") for name in names) if value] + sorted(self._cloud_tokens())

    def _cloud_tokens(self) -> set[str]:
        """The token of the sign-in kept on this machine, and of any kept earlier in this session.
        The keychain is asked once for each sign-in, not at each line, and never while none is kept.
        Where it did not give the token it is asked again at the next line typed."""
        from poisson_labs.cloud import _keep

        now_kept = _keep.version()
        if now_kept is not None and now_kept not in (self._sign_in, self._asked_for):
            account = _keep.account()
            token = _keep.token(account["kept"]) if account is not None else _keep.UNREADABLE
            if token:
                self._tokens.add(token)
            self._token_not_read = token == _keep.UNREADABLE
            if self._token_not_read:
                self._asked_for = now_kept
            else:
                self._sign_in = now_kept
        elif now_kept is None:
            self._token_not_read = False
        return self._tokens

    def holds_key(self, line: str) -> bool:
        """Whether the line holds a key, or could: while the token of a kept sign-in is not known,
        anything of a token's form may be it."""
        from poisson_labs.cloud._clean import may_hold_a_token

        return any(secret in line for secret in self._secrets()) or (self._token_not_read and may_hold_a_token(line))

    def kept(self, line: str) -> str:
        """A line as it may be written: itself, or the fixed words when it holds a key."""
        return KEY_NOT_KEPT if self.holds_key(line) else line

    # first run

    def opened_before(self) -> bool:
        return (self.state / "first-run").is_file()

    def write_first_run(self, version: str) -> None:
        _folder(self.state)
        document = {"schema": FIRST_RUN_SCHEMA, "at": now(), "version": version}
        _write(self.state / "first-run", (json.dumps(document) + "\n").encode("utf-8"))

    # teaching

    def learn(self) -> tuple[bool, list[str]]:
        """Whether notes are on, and the items done."""
        held = _read_json(self.state / "learn.json")
        if not isinstance(held, dict):
            return True, []
        done = held.get("done")
        return held.get("notes") is not False, [one for one in done if isinstance(one, str)] if isinstance(done, list) else []

    def write_learn(self, notes: bool, done: list[str]) -> None:
        _folder(self.state)
        document = {"schema": LEARN_SCHEMA, "notes": notes, "done": done}
        _write(self.state / "learn.json", (json.dumps(document) + "\n").encode("utf-8"))

    # this folder's history

    def _open_folder(self) -> None:
        _folder(self.state)
        _folder(self.state / "chat")
        _folder(self.chat)
        about = self.chat / "folder.json"
        if not about.is_file():
            _write(about, (json.dumps({"schema": FOLDER_SCHEMA, "path": self.folder}) + "\n").encode("utf-8", "surrogateescape"))

    def recall(self) -> list[str]:
        """The lines typed in this folder, oldest first. A line that was not kept is not
        recalled."""
        if self._recall is None:
            try:
                text = (self.chat / "recall.txt").read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            self._recall = text.splitlines()
        return [line for line in self._recall if line != KEY_NOT_KEPT]

    def add_recall(self, typed: str) -> None:
        self.recall()
        assert self._recall is not None
        line = self.kept(typed.replace("\n", " "))
        self._recall.append(line)
        self._open_folder()
        file = self.chat / "recall.txt"
        if len(self._recall) > RECALL_KEPT:
            self._recall = self._recall[-RECALL_KEPT:]
            _write(file, "".join(one + "\n" for one in self._recall).encode("utf-8"))
        else:
            _append(file, (line + "\n").encode("utf-8"))

    def add_turn(self, typed: str, answer: list[str]) -> None:
        """One turn of this session's transcript: the line as typed and the answer's lines as
        printed, plain."""
        self._open_folder()
        if self._transcript is None:
            self._transcript = self.chat / f"{self._started}.jsonl"
            older = sorted(self.chat.glob("*.jsonl"))
            for file in older[: max(0, len(older) - (SESSIONS_KEPT - 1))]:
                try:
                    os.remove(file)
                except OSError:
                    pass
        turn = {"at": now(), "typed": self.kept(typed), "answer": [self.kept(line) for line in answer]}
        self._asked_for = None
        _append(self._transcript, (json.dumps(turn, ensure_ascii=False) + "\n").encode("utf-8", "replace"))

    # failures

    @property
    def log(self) -> Path:
        return self.state / "errors.log"

    def log_error(self, traceback_text: str) -> None:
        """A traceback, newest last. The log keeps its newest megabyte, cut at a line's start."""
        _folder(self.state)
        lines = [self.kept(line) for line in traceback_text.rstrip("\n").split("\n")]
        entry = (now() + "\n" + "\n".join(lines) + "\n").encode("utf-8", "replace")
        try:
            held = self.log.read_bytes()
        except OSError:
            held = b""
        whole = held + entry
        if len(whole) > LOG_BYTES:
            whole = whole[-LOG_BYTES:]
            cut = whole.find(b"\n")
            whole = whole[cut + 1 :] if cut >= 0 else whole
            _write(self.log, whole)
        else:
            _append(self.log, entry)
