"""What a sign-in leaves on this machine: the terminal's token, and the account beside it.

The token is in the macOS keychain, under one service and one account name of the lab's. Where
there is no keychain, or it refuses, it is the one line of `token.cli`; never both. The account,
`account.json`, holds no secret: whose sign-in it is, at which address, until when, and where its
token is. Both files are under `~/.poisson/cloud`, which no variable moves, readable by their owner
alone. The folder is made only when there is a token to keep."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _address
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


def _in_keychain(text: str) -> bool:
    """Put a token in the keychain, in hex and on standard input, so that no command line holds it.
    `security -i` does not say whether its command worked, so the item is read back."""
    _security("-i", typed=f"add-generic-password -U -a {ACCOUNT} -s {SERVICE} -X {text.encode('ascii').hex()}\n")
    return token(KEYCHAIN) == text


def _out_of_keychain() -> bool:
    """Delete the item. Whether there is none now."""
    return _security("delete-generic-password", "-s", SERVICE, "-a", ACCOUNT)[0] in (_DONE, _NO_ITEM)


# --- what is kept ---------------------------------------------------------------------------------


def kept() -> bool:
    """Whether a sign-in is kept here, readable or not. It starts nothing and reads no secret."""
    return _account_file().is_file()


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
        held = json.loads(_account_file().read_text(encoding="utf-8"))
        by = held["by"]
        _address.split(held["address"])
        whole = (held["schema"] == SCHEMA and held["kept"] in (KEYCHAIN, FILES) and isinstance(held["team"], str)
                 and isinstance(by["id"], str) and isinstance(by["name"], str | None) and day(held["expires_at"]) is not None)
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
            raw = _token_file().read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            return UNREADABLE
    try:
        text = raw.decode("ascii").removesuffix("\n")
    except UnicodeDecodeError:
        return UNREADABLE
    return text if is_token(text) else UNREADABLE


def left_over() -> bool:
    """With no account that can be read: whether anything of a sign-in is here all the same. The
    keychain is asked for the item and not for its secret."""
    return (kept() or _token_file().is_file()
            or _security("find-generic-password", "-s", SERVICE, "-a", ACCOUNT)[0] == _DONE)


# --- keeping and removing -------------------------------------------------------------------------


def _write(file: Path, text: str) -> None:
    """Write a file whole or not at all, never readable by anybody else, not even for a moment."""
    place = folder()
    place.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(place, 0o700)
    temporary = file.with_name(f".{file.name}.{secrets.token_hex(4)}")
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(temporary, file)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def keep(text: str, about: dict[str, Any]) -> str:
    """Keep a token and its account, and say where the token is: `KEYCHAIN` or `FILES`. Whatever
    stops it, Ctrl-C included, it leaves nothing behind and raises: `OSError` where neither place
    takes it."""
    try:
        where = KEYCHAIN if _in_keychain(text) else FILES
        if where == FILES:
            _out_of_keychain()
            _write(_token_file(), text + "\n")
        _write(_account_file(), json.dumps({"schema": SCHEMA, **about, "kept": where, "cli_ended_at": None}, indent=2) + "\n")
    except BaseException:
        remove()
        raise
    return where


def remove() -> bool:
    """Remove the token and the account, wherever they are. Whether nothing is left of them, as far
    as can be told: a keychain that refuses is held against it only where the token was there."""
    held = account()
    gone = _out_of_keychain() or held is None or held["kept"] != KEYCHAIN
    for file in (_token_file(), _account_file()):
        try:
            file.unlink(missing_ok=True)
        except OSError:
            gone = False
    return gone
