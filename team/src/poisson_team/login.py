"""The team login: the passphrase deploy asks for, and the `login` verb.

One passphrase, kept only as an scrypt hash with its salt and parameters in
`data/gate/login.json`. A made passphrase is six words from the EFF's large list, joined by
hyphens. The plain passphrase is in no file, log, process environment or command line.

`login` (run as `docker exec -it poisson-team-lab poisson-team login`) writes a new
`login.json` with a new `epoch`. The gate's session key is derived from `data/gate/secret` and
the epoch, so from then every session made before is refused. Nothing else under `data/`
changes.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import _common as common

SCHEMA = "poisson.team.login/1"
SCRYPT = {"n": 32768, "r": 8, "p": 1}
SALT_BYTES = 16
HASH_BYTES = 32
MIN_LENGTH = 16
WORDS = 6
#: scrypt with n = 32768 and r = 8 needs 32 MiB; the standard library's default limit is lower.
MAXMEM = 64 * 1024 * 1024
WORDLIST = Path(__file__).resolve().parent / "eff_large_wordlist.txt"

SHORT = f"That passphrase is under {MIN_LENGTH} characters."
DIFFER = "The two passphrases differ."


@lru_cache(maxsize=1)
def words() -> tuple[str, ...]:
    """The EFF's large word list (7,776 words; https://www.eff.org/dice, under the Creative Commons
    Attribution licence its NOTICE entry names), less its four words that hold a hyphen
    ("drop-down", "felt-tip", "t-shirt", "yo-yo"), so a made passphrase always reads as six words
    joined by hyphens: 7,772 words, about 77.5 bits for six."""
    found = []
    for line in WORDLIST.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isalpha() and parts[1].islower():
            found.append(parts[1])
    return tuple(found)


def make_passphrase() -> str:
    pool = words()
    return "-".join(secrets.choice(pool) for _ in range(WORDS))


def hash_passphrase(passphrase: str, salt: bytes) -> bytes:
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=SCRYPT["n"], r=SCRYPT["r"], p=SCRYPT["p"],
                          maxmem=MAXMEM, dklen=HASH_BYTES)


def document(passphrase: str, at: datetime) -> dict[str, Any]:
    """`login.json` for a passphrase, with a new salt and a new epoch."""
    salt = secrets.token_bytes(SALT_BYTES)
    return {"schema": SCHEMA,
            "scrypt": {**SCRYPT, "salt": salt.hex(), "hash": hash_passphrase(passphrase, salt).hex()},
            "epoch": secrets.token_hex(16),
            "set_at": common.utc(at)}


def matches(login: dict[str, Any], passphrase: str) -> bool:
    try:
        held = login["scrypt"]
        salt, want = bytes.fromhex(held["salt"]), bytes.fromhex(held["hash"])
        got = hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=int(held["n"]), r=int(held["r"]), p=int(held["p"]),
                             maxmem=MAXMEM, dklen=len(want))
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(got, want)


def write(gate: Path, login: dict[str, Any], owner: tuple[int, int] | None = None) -> None:
    common.write_atomic(gate / "login.json", common.dumps(login), 0o600, owner)


def ask_new(*, keep: bool = False) -> tuple[str | None, bool]:
    """Deploy's passphrase question or `login`'s own question: a passphrase typed twice, at least 16
    characters, or an empty line to have one made. With `keep`, an empty line keeps the current
    one. Returns the passphrase (None to keep) and whether it was made here."""
    default = "keep" if keep else "made"
    while True:
        typed = common.ask(f"The team's passphrase, typed twice, at least {MIN_LENGTH} characters; or an empty line to "
                           f"{'keep the one it has' if keep else 'have one made'}", default, secret=True)
        if typed == default:
            if keep:
                return None, False
            return make_passphrase(), True
        if len(typed) < MIN_LENGTH:
            common.say(SHORT)
            continue
        again = common.ask("again", secret=True)
        if again != typed:
            common.say(DIFFER)
            continue
        return typed, False


def main(argv: list[str]) -> int:
    """`poisson-team login`: a new passphrase, typed twice or made, and a new epoch."""
    data = Path(os.environ.get("POISSON_TEAM_DATA", "/data"))
    gate = data / "gate"
    if not (gate / "login.json").is_file():
        sys.stderr.write(f"poisson-team login: no team login is set up in {gate}.\n")
        return 1
    try:
        passphrase, made = ask_new()
    except common.Ended:
        common.say("Nothing was written.")
        return 0
    assert passphrase is not None
    info = (gate / "login.json").stat()
    write(gate, document(passphrase, common.now()), (info.st_uid, info.st_gid))
    if made:
        common.say(f"The team's new passphrase: {passphrase}")
        common.say("It is shown only now. Every session and client token made before is refused from now on.")
    else:
        common.say("The passphrase is changed. Every session and client token made before is refused from now on.")
    return 0


def read(gate: Path) -> dict[str, Any]:
    return json.loads((gate / "login.json").read_text(encoding="utf-8"))
