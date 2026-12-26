"""What a sign-in leaves on this machine: the terminal's token, and the account beside it.

The token is in the macOS keychain, under one service and one account name of the lab's. Where
there is no keychain, or it refuses, it is the one line of `token.cli`; never both. The account,
`account.json`, holds no secret: whose sign-in it is, at which address, until when, and where its
token is. Both files are under `~/.poisson/cloud`, which no variable moves, readable by their owner
alone. The folder is made only when there is a token to keep.

The two belong together. The account holds a digest of its address and its token, so an account
beside another sign-in's token is no sign-in, and that token is sent nowhere. Signing out, and the
look at what is kept that signing in begins with, hold the folder's lock from the first read to the
last removal, and keeping a sign-in holds it too, so none of them meets another half done."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _address, _clock, _ctrl_c
from poisson_labs.cloud._clean import day, is_the_terminals

#: The keychain's program, by its full path. It is never looked for.
SECURITY = "/usr/bin/security"
#: The one item of the lab's, always asked for by both names together.
SERVICE, ACCOUNT = "poisson-cloud-cli", "poisson-labs"
SCHEMA = "poisson.lab.cloud_account/1"
KEYCHAIN, FILES = "keychain", "files"
#: Stands for a kept token that is no token, or that the keychain does not give. It is never sent.
UNREADABLE = ""
#: How long the keychain is waited for: it may be asking the person to unlock it.
_KEYCHAIN_S = 60
#: How long another command's hold on the folder is waited for, and the gap between two tries, in seconds.
_HOLD_S, _TRY_S = 60, 0.2
_DONE, _NO_ITEM = 0, 44
#: What can be left where something was to be removed: the token, in the keychain; perhaps the token,
#: where the keychain says neither; in the folder, the token's file and the account, or the account alone.
TOKEN_LEFT, MAY_BE_LEFT, FILES_LEFT, ACCOUNT_LEFT = "token", "perhaps", "files", "account"
Left = frozenset[str]
NOTHING: Left = frozenset()
#: Why a token was not kept: neither place took it, Ctrl-C, or another sign-in is there by now.
REFUSED, STOPPED, ANOTHER = "refused", "stopped", "another"


class NotKept(Exception):
    """A token was not kept, and what was written of it is taken back out, all but `left`."""

    def __init__(self, why: str, left: Left = NOTHING) -> None:
        super().__init__(why)
        self.why, self.left = why, left


class Busy(OSError):
    """Another command still held the folder when the wait for it was over."""


@dataclass(frozen=True)
class Found:
    """What is kept: an account and its token. The token is `None` or `UNREADABLE` where there is
    none to send, and the account `None` where it is not one this version reads, or not this token's."""

    account: dict[str, Any] | None
    token: str | None


def folder() -> Path:
    return Path(os.path.expanduser("~")) / ".poisson" / "cloud"


def _account_file() -> Path:
    return folder() / "account.json"


def _token_file() -> Path:
    return folder() / "token.cli"


# --- the keychain ---------------------------------------------------------------------------------


def _security(*words: str, typed: str | None = None) -> tuple[int | None, bytes]:
    """The keychain program's exit code and what it printed; `_NO_ITEM` where this machine has no such
    program, and `None` where it did not run to its end."""
    import subprocess

    given: dict[str, Any] = {"stdin": subprocess.DEVNULL} if typed is None else {"input": typed.encode("ascii")}
    try:
        done = subprocess.run([SECURITY, *words], **given, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,  # noqa: S603
                              timeout=_KEYCHAIN_S, check=False)
    except FileNotFoundError:
        return _NO_ITEM, b""
    except (OSError, subprocess.SubprocessError):
        return None, b""
    return done.returncode, done.stdout


def _put_in_keychain(text: str) -> bool:
    """Put a token in the keychain, in hex and on standard input, so that no command line holds it.
    Whether it is there for certain: the keychain said so, and it is read back."""
    code = _security("-i", typed=f"add-generic-password -U -a {ACCOUNT} -s {SERVICE} -X {text.encode('ascii').hex()}\n")[0]
    return code == _DONE and token(KEYCHAIN) == text


def _out_of_keychain(was_there: bool) -> Left:
    """Delete the item, and say what is left of it: nothing only where the keychain says so plainly."""
    if _security("delete-generic-password", "-s", SERVICE, "-a", ACCOUNT)[0] in (_DONE, _NO_ITEM):
        return NOTHING
    code = _item()
    if code == _NO_ITEM:
        return NOTHING
    return frozenset({TOKEN_LEFT if was_there or code == _DONE else MAY_BE_LEFT})


def _item() -> int | None:
    """Ask for the item and not for its secret, which a locked keychain answers too."""
    return _security("find-generic-password", "-s", SERVICE, "-a", ACCOUNT)[0]


# --- what is kept ---------------------------------------------------------------------------------


@contextmanager
def held() -> Iterator[None]:
    """Hold the folder against every other command that keeps or removes a sign-in, or raise `Busy`.
    It is entered with the door to Ctrl-C open: the other may be waiting for its person's password.
    Where there is no folder, or no such lock, nothing is held; the digest still tells a pair that
    is none."""
    at = None
    with suppress(OSError):
        at = os.open(folder(), os.O_RDONLY | os.O_DIRECTORY)
    try:
        if at is not None:
            _lock(at)
        yield
    finally:
        if at is not None:
            os.close(at)


def _lock(at: int) -> None:
    until = _clock.monotonic() + _HOLD_S
    while True:
        try:
            return fcntl.flock(at, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if _clock.monotonic() >= until:
                raise Busy from None
        except OSError:
            return None
        _clock.sleep(_TRY_S)


def _there(file: Path) -> bool | None:
    """Whether the file is there, or `None` where the folder does not say."""
    try:
        os.stat(file)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None
    return True


def read_file(file: Path) -> bytes:
    """A file of this person's own that nobody else can write; `OSError` for any other."""
    with file.open("rb") as held:
        if not trusted(held.fileno()):
            raise PermissionError(file.name)
        return held.read()


def trusted(at: int) -> bool:
    """Whether an open file is this person's own and nobody else can write it."""
    about = os.fstat(at)
    return about.st_uid == os.geteuid() and not about.st_mode & 0o022


def kept() -> bool:
    """Whether a sign-in is kept here, readable or not. It starts nothing and reads no secret."""
    return _there(_account_file()) is True


def may_be_kept() -> bool:
    """The same, and also where the folder does not say."""
    return _there(_account_file()) is not False


def account() -> dict[str, Any] | None:
    """The account kept, with every key this version writes, or `None` where there is none or it is
    not one this version reads."""
    try:
        held = json.loads(read_file(_account_file()).decode("utf-8"))
        by = held["by"]
        _address.split(held["address"])
        whole = (held["schema"] == SCHEMA and held["kept"] in (KEYCHAIN, FILES) and isinstance(held["team"], str)
                 and isinstance(by["id"], str) and isinstance(by["name"], str | None) and day(held["expires_at"]) is not None
                 and isinstance(held["token_check"], str))
    except (OSError, ValueError, KeyError, TypeError, RecursionError, _address.NotAnAddress):
        return None
    return held if whole else None


def token(where: str) -> str | None:
    """The token kept there, `UNREADABLE` where what is there cannot be read as one, and `None`
    where there is nothing."""
    if where == KEYCHAIN:
        code, raw = _security("find-generic-password", "-s", SERVICE, "-a", ACCOUNT, "-w")
        if code != _DONE:
            return None if code == _NO_ITEM else UNREADABLE
    else:
        try:
            raw = read_file(_token_file())
        except FileNotFoundError:
            return None
        except OSError:
            return UNREADABLE
    try:
        text = raw.decode("ascii").removesuffix("\n")
    except UnicodeDecodeError:
        return UNREADABLE
    return text if is_the_terminals(text) else UNREADABLE


def _check(address: str, text: str) -> str:
    """What ties an account to its token and gives neither away: a token is 32 random bytes."""
    return hashlib.sha256(f"{address}\n{text}".encode()).hexdigest()


def found() -> Found:
    """The account and the token kept, as one."""
    about = account()
    text = token(about["kept"]) if about is not None else None
    if about is not None and text and _check(about["address"], text) != about["token_check"]:
        return Found(None, None)
    return Found(about, text)


def left_over() -> bool:
    """With no account that can be read: whether anything of a sign-in is here all the same."""
    return may_be_kept() or _there(_token_file()) is not False or _item() == _DONE


# --- keeping and removing -------------------------------------------------------------------------


def write_file(file: Path, raw: bytes) -> None:
    """Write a file whole or not at all, never readable by anybody else, not even for a moment."""
    with to_write(file, raw) as put:
        put()


@contextmanager
def to_write(file: Path, raw: bytes) -> Iterator[Callable[[], None]]:
    """The file, written whole beside its place, and what puts it there. Where it could not be put
    there that is known now, by `OSError`; where nobody puts it there, nothing of it is left."""
    if file.is_dir():
        raise IsADirectoryError(file.name)
    temporary = file.with_name(f".{file.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(raw)
        yield lambda: os.replace(temporary, file)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)


def make_folder() -> None:
    """The folder, made where there is none, and its owner's alone either way."""
    folder().mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(folder(), 0o700)


def _write_account(about: dict[str, Any]) -> None:
    write_file(_account_file(), (json.dumps(about, indent=2) + "\n").encode("utf-8"))


def keep(text: str, about: dict[str, Any]) -> tuple[str, bool]:
    """Keep a token and its account, and say where the token is, `KEYCHAIN` or `FILES`, and whether
    the keychain may hold a copy beside the file. A sign-in that is there by now is left as it is.
    Whatever stops it raises `NotKept`. Once it is done the door to Ctrl-C stays shut, for the caller
    to say so."""
    try:
        make_folder()
        with held():
            _ctrl_c.shut()
            if (another := _there(_account_file())) is not False:
                raise NotKept(REFUSED if another is None else ANOTHER)
            there = False
            try:
                there = _put_in_keychain(text)
                _go_on()
                copy = NOTHING if there else _out_of_keychain(False)
                if not there:
                    write_file(_token_file(), (text + "\n").encode("ascii"))
                _write_account({"schema": SCHEMA, **about, "kept": KEYCHAIN if there else FILES,
                                "token_check": _check(about["address"], text), "cli_ended_at": None})
                _go_on()
            except (OSError, NotKept) as stop:
                raise NotKept(stop.why if isinstance(stop, NotKept) else REFUSED, _remove(there)) from None
            return KEYCHAIN if there else FILES, bool(copy)
    except OSError:
        raise NotKept(REFUSED) from None


def note_ended(about: dict[str, Any]) -> bool:
    """Note that Poisson Cloud says this sign-in has ended: its token is never sent again. Another
    sign-in that is kept here by now is left as it is. `False` where the note could not be written:
    the next call with that token is then told the same."""
    try:
        with held():
            kept_now = account()
            if kept_now is not None and kept_now["token_check"] == about["token_check"]:
                _write_account({**kept_now, "cli_ended_at": _clock.stamp()})
    except OSError:
        return False
    return True


def has_ended(about: dict[str, Any]) -> bool:
    """Whether that was noted of this account."""
    return about.get("cli_ended_at") is not None


def still(about: dict[str, Any]) -> bool:
    """Whether the sign-in kept here now is this very one, and has not ended. The keychain is not asked:
    the account holds a digest of its token, and no two sign-ins have the same."""
    kept_now = account()
    return kept_now is not None and not has_ended(kept_now) and kept_now["token_check"] == about["token_check"]


def _go_on() -> None:
    if _ctrl_c.struck():
        raise NotKept(STOPPED)


def remove() -> Left:
    """Remove the sign-in kept here, and say what is left of it. The caller holds the folder."""
    about = account()
    return _remove(about is not None and about["kept"] == KEYCHAIN)


def _remove(in_keychain: bool) -> Left:
    """Take out the token and the account, wherever they are. The account goes last, and stays where
    the token's file does: while it stands, what is left is still said to be a sign-in."""
    left = _out_of_keychain(in_keychain)
    with suppress(OSError):
        if folder().is_dir():
            os.chmod(folder(), 0o700)
    for file, stays in ((_token_file(), FILES_LEFT), (_account_file(), ACCOUNT_LEFT)):
        try:
            file.unlink()
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError:
            return left | {stays}
    return left
