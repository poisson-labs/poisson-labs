"""What a sign-in leaves on this machine: the terminal's token, and the account beside it.

The token is in the macOS keychain, under one service and one account name of the lab's. Where
there is no keychain, or it refuses, it is the one line of `token.cli`; never both. The account,
`account.json`, holds no secret: whose sign-in it is, at which address, until when, and where its
token is. Both files are under `~/.poisson/cloud`, which no variable moves, readable by their owner
alone. The folder is made only when there is a token to keep.

The two belong together. The account holds a digest of its address and its token, so an account
beside another sign-in's token is no sign-in, and that token is sent nowhere. Whoever writes,
removes or reads the pair holds the folder's lock for that moment."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _address, _ctrl_c
from poisson_labs.cloud._clean import day, is_token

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
_DONE, _NO_ITEM = 0, 44
#: What can be left where something was to be removed: the token, in the keychain; perhaps the token,
#: where the keychain says neither; a file, in the folder.
TOKEN_LEFT, MAY_BE_LEFT, FILES_LEFT = "token", "perhaps", "files"
Left = frozenset[str]
NOTHING: Left = frozenset()
#: Stands for whichever sign-in is kept.
_ANY = (-1, -1)
#: Why a token was not kept: neither place took it, Ctrl-C, or another sign-in is there by now.
REFUSED, STOPPED, ANOTHER = "refused", "stopped", "another"


class NotKept(Exception):
    """A token was not kept, and what was written of it is taken back out, all but `left`."""

    def __init__(self, why: str, left: Left = NOTHING) -> None:
        super().__init__(why)
        self.why, self.left = why, left


@dataclass(frozen=True)
class Found:
    """What is kept: an account and its token, and the `version` they were read at. The token is
    `None` or `UNREADABLE` where there is none to send, and the account `None` where it is not one
    this version reads, or not this token's."""

    account: dict[str, Any] | None
    token: str | None
    version: tuple[int, int] | None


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
    Whether it may be there now: it is there for certain only once it is read back, and a keychain that
    says it did not take it is asked whether an item is there all the same."""
    code = _security("-i", typed=f"add-generic-password -U -a {ACCOUNT} -s {SERVICE} -X {text.encode('ascii').hex()}\n")[0]
    return code in (_DONE, None) or _item() == _DONE


def _out_of_keychain(was_there: bool) -> Left:
    """Delete the item, and say what is left of it."""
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
def _locked(*, make: bool = False) -> Iterator[None]:
    """Hold the folder, so that no other command writes, removes or reads the pair meanwhile. Where
    there is no folder there is nothing to hold, and where the system has no such lock the digest
    still tells a pair that is none."""
    place, at = folder(), None
    if make:
        place.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(place, 0o700)
    try:
        at = os.open(place, os.O_RDONLY | os.O_DIRECTORY)
        fcntl.flock(at, fcntl.LOCK_EX)
    except OSError:
        if make and at is None:
            raise
    try:
        yield
    finally:
        if at is not None:
            os.close(at)


def _there(file: Path) -> bool | None:
    """Whether the file is there, or `None` where the folder does not say."""
    try:
        os.stat(file)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return None
    return True


def _read(file: Path) -> bytes:
    """A file of this person's own that nobody else can write; `OSError` for any other."""
    with file.open("rb") as held:
        about = os.fstat(held.fileno())
        if about.st_uid != os.geteuid() or about.st_mode & 0o022:
            raise PermissionError(file.name)
        return held.read()


def kept() -> bool:
    """Whether a sign-in is kept here, readable or not. It starts nothing and reads no secret."""
    return _there(_account_file()) is True


def may_be_kept() -> bool:
    """The same, and also where the folder does not say."""
    return _there(_account_file()) is not False


def version() -> tuple[int, int] | None:
    """What changes when another sign-in is kept, and `None` while none is."""
    try:
        held = os.stat(_account_file())
    except OSError:
        return None
    return held.st_ino, held.st_mtime_ns


def account() -> dict[str, Any] | None:
    """The account kept, with every key this version writes, or `None` where there is none or it is
    not one this version reads."""
    try:
        held = json.loads(_read(_account_file()).decode("utf-8"))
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
            raw = _read(_token_file())
        except FileNotFoundError:
            return None
        except OSError:
            return UNREADABLE
    try:
        text = raw.decode("ascii").removesuffix("\n")
    except UnicodeDecodeError:
        return UNREADABLE
    return text if is_token(text) else UNREADABLE


def _check(address: str, text: str) -> str:
    """What ties an account to its token and gives neither away: a token is 32 random bytes."""
    return hashlib.sha256(f"{address}\n{text}".encode()).hexdigest()


def found() -> Found:
    """The account and the token kept, read as one."""
    with _locked():
        at, held = version(), account()
        text = token(held["kept"]) if held is not None else None
        if held is not None and text and _check(held["address"], text) != held["token_check"]:
            return Found(None, None, at)
        return Found(held, text, at)


def left_over() -> bool:
    """With no account that can be read: whether anything of a sign-in is here all the same."""
    return may_be_kept() or _there(_token_file()) is not False or _item() == _DONE


# --- keeping and removing -------------------------------------------------------------------------


def _write(file: Path, text: str) -> None:
    """Write a file whole or not at all, never readable by anybody else, not even for a moment."""
    temporary = file.with_name(f".{file.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temporary, file)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def keep(text: str, about: dict[str, Any], over: tuple[int, int] | None = None) -> tuple[str, bool]:
    """Keep a token and its account, and say where the token is, `KEYCHAIN` or `FILES`, and whether
    the keychain may hold a copy beside the file. `over` is the `version` this may write over: a
    sign-in kept since then is left as it is. Whatever stops it raises `NotKept`. Once it is done
    the door to Ctrl-C stays shut, for the caller to say so."""
    try:
        with _locked(make=True):
            _ctrl_c.shut()
            if version() != over:
                raise NotKept(ANOTHER)
            put, there = _put_in_keychain(text), False
            try:
                _go_on()
                there = put and token(KEYCHAIN) == text
                where = KEYCHAIN if there else FILES
                copy = _out_of_keychain(False) if put and not there else NOTHING
                if not there:
                    _write(_token_file(), text + "\n")
                _write(_account_file(), json.dumps({"schema": SCHEMA, **about, "kept": where, "token_check": _check(about["address"], text),
                                                    "cli_ended_at": None}, indent=2) + "\n")
                _go_on()
            except OSError:
                raise NotKept(REFUSED, _remove(there, put)) from None
            except _Struck:
                raise NotKept(STOPPED, _remove(there, put)) from None
            except BaseException:
                _remove(there, put)
                raise
            return where, bool(copy)
    except OSError:
        raise NotKept(REFUSED) from None


class _Struck(Exception):
    """Ctrl-C came while a token was being kept."""


def _go_on() -> None:
    if _ctrl_c.struck():
        raise _Struck


def remove(at: tuple[int, int] | None = _ANY) -> Left:
    """Remove the sign-in that was read at that `version`, and say what is left of it. One that was
    kept since is another, and is left as it is."""
    with _locked():
        if at != _ANY and version() != at:
            return NOTHING
        held = account()
        return _remove(held is not None and held["kept"] == KEYCHAIN, held is None or held["kept"] == FILES)


def _remove(in_keychain: bool, perhaps: bool) -> Left:
    """Take out the token and the account, wherever they are. The keychain is asked where the token
    is there or may be. The account goes last: while it stands, what is left is still said to be a
    sign-in."""
    left = _out_of_keychain(in_keychain) if in_keychain or perhaps else NOTHING
    try:
        if folder().is_dir():
            os.chmod(folder(), 0o700)
    except OSError:
        pass
    for file in (_token_file(), _account_file()):
        try:
            file.unlink()
        except (FileNotFoundError, NotADirectoryError):
            pass
        except OSError:
            left |= {FILES_LEFT}
    return left
