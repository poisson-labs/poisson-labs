"""Where a model key would be read from, by its variable's name, and the one place the chat
keeps a key a person types. A key is looked for the way a run looks for it (a file of the keys
folder, the shell, the folder's `.env`, the keychain), and only whether it is there is kept. A
key typed at the first run's hidden question goes straight to the keychain and nowhere else."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from . import _text as text


def _in_keychain(name: str) -> bool:
    """Whether the macOS keychain holds an item of this name. The item's value is never asked for."""
    from poisson_labs.server import _files as files

    return files.in_keychain(name)


def keychain_here() -> bool:
    """Whether a key typed here can be kept in a keychain."""
    from poisson_labs.server import _files as files

    return files.keychain_here()


def may_be_a_key(typed: str) -> bool:
    """Whether what was typed could be a key: no key begins with `/` or holds a space, and a
    command or a sentence typed at the hidden question does."""
    return bool(typed) and not typed.startswith("/") and not any(one.isspace() for one in typed)


def store(name: str, value: str) -> bool:
    """Keep a typed key in the keychain under its variable's name. Gives back whether it was kept;
    the value is never in what is said of it. What can be no key is never handed on."""
    from poisson_labs.server import _files as files

    if not may_be_a_key(value):
        return False
    try:
        return files.store_in_keychain(name, value)
    except Exception:  # noqa: BLE001 - a write that failed is said as not stored, with nothing of the value
        return False


def where(name: str, folder: str, environ: Mapping[str, str]) -> str | None:
    """Where this variable's key was found, in words, or `None` when it is missing."""
    from poisson_labs.server import _files as files
    from poisson_labs.server import _setup as setups

    if files.key_file(name, environ) is not None:
        return text.KEY_IN_FILE
    if environ.get(name):
        return text.KEY_IN_SHELL
    if setups.in_env_file(Path(folder), name):
        return text.KEY_IN_ENV_FILE
    if _in_keychain(name):
        return text.KEY_IN_KEYCHAIN
    return None


def lines(folder: str, environ: Mapping[str, str]) -> list[tuple[str, str, str]]:
    """One row for each key variable: its name, `missing` or where it was found, and what it is for."""
    out = []
    for name, purpose in text.KEY_VARIABLES:
        found = where(name, folder, environ)
        out.append((name, text.KEY_MISSING if found is None else text.KEY_FOUND.format(where=found), purpose))
    return out


def missing(rows: list[tuple[str, str, str]]) -> list[str]:
    """The variables `lines` found nowhere, in its order."""
    return [name for name, state, _ in rows if state == text.KEY_MISSING]


#: A key variable's name, as the keychain keeps it: only such a name is asked for.
_ASKABLE = re.compile(r"[A-Z_][A-Z0-9_]{0,127}")


def _row(entry: object) -> tuple[str, str, str, bool] | None:
    """One key of the local server's key report: its name, `missing` or where it was found, what
    it is for, and whether it may be asked for. A key the report names in a shape the chat does
    not read is left out."""
    if not isinstance(entry, Mapping) or not isinstance(entry.get("name"), str):
        return None
    name = entry["name"]
    where = text.KEY_WHERE.get(str(entry.get("where"))) if entry.get("found") is True else None
    found = entry.get("found") is True
    state = (text.KEY_FOUND.format(where=where) if where else "found") if found else text.KEY_MISSING
    purpose = dict(text.KEY_VARIABLES).get(name) or (text.KEY_FOR_MODEL if entry.get("needed_for") == "model"
                                                    else f"for {text.clean(entry.get('needed_for'))}")
    return text.clean(name), state, purpose, not found and _ASKABLE.fullmatch(name) is not None


def listed(lab: Any, system: str | None) -> Any:
    """The server's answer to the keys list for the system this chat is set up in, so a key that
    only another system's folder holds is not shown as found here. With no system set up, or
    from a server that does not answer for one (it is older, or does not know this system
    yet), the plain list."""
    from urllib.parse import quote

    if system:
        reply = lab.get(f"/keys?system={quote(str(system), safe='')}", timeout=10.0)
        if reply.ok:
            return reply
    return lab.get("/keys", timeout=10.0)


def command(session: Any, args: list[str]) -> None:
    """`/keys`: the keys a run of a system set up here needs, read from the local server's key
    report, each by its name, `missing` or where it was found, and what it is for, never a
    value. Then each key the report names missing is asked for at the first run's hidden question,
    which keeps what is typed in the keychain alone."""
    from poisson_labs.server import client as lab_client

    from ._screen import Item

    if args:
        session.emit([Item(text=text.takes_nothing("/keys"))])
        return
    lab = lab_client.find("chat")
    try:
        reply = None if lab is None else listed(lab, getattr(session, "system", None))
    except OSError:
        reply = None
    report = reply.body.get("keys") if reply is not None and reply.ok and isinstance(reply.body, dict) else None
    if not isinstance(report, list):
        said = reply.sentence() if reply is not None and isinstance(reply.body, dict) else text.KEYS_NOT_READ
        error = str(reply.body.get("error")) if reply is not None and isinstance(reply.body, dict) else ""
        session.emit([Item(prefix=text.REFUSAL_WORDS.get(error, text.REFUSED).ljust(10) + "  ", text=text.clean(said))])
        return
    found = [row for row in (_row(entry) for entry in report) if row is not None]
    if not found:
        session.emit([Item(prefix="  ", text=text.KEYS_NONE)])
        return
    wide = max(len(name) for name, _, _, _ in found)
    state = max(len(where) for _, where, _, _ in found)
    session.emit([*(Item(prefix="  ", text=f"{name.ljust(wide)}  {where.ljust(state)}  {purpose}") for name, where, purpose, _ in found),
                  Item(prefix="  ", text=text.KEYS_LOOKED)])
    session._missing = [name for name, _, _, askable in found if askable]
    session._ask_keys()
