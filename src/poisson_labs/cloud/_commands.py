"""`poisson login`, `poisson logout` and `poisson cloud`.

Each prints what it found or did on standard output. None sends a result, and none asks anything of
the local server. Whether the three words are there at all is the front door's to say (`cli.py`)."""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from poisson_labs.cloud import _address, _ctrl_c, _http, _keep
from poisson_labs.cloud._clean import clean, day, is_slug, slug
from poisson_labs.cloud._sign_in import END_IT, LOGIN_TO, Flow, Stop, end, holds, not_reached, person, sentence, what_is_left

HELPS = {
    "login": """poisson login [--team SLUG]

Signs you in to Poisson Cloud. It prints a page and a code: open the page in your browser, type the
code there and approve. The token that comes back is kept in the macOS keychain, or in a file only
you can read, and is never shown. Signing in sends none of your results.

  --team SLUG   the team to sign in to, by its short name, for a person who is in more than one.
""",
    "logout": """poisson logout

Signs you out of Poisson Cloud: the sign-in is ended there, and its token is removed from this
machine.
""",
    "cloud": """poisson cloud [--json]

Says whether this machine is signed in to Poisson Cloud, as whom and until when, and what an admin
needs to add this folder's system there. It asks Poisson Cloud whether the sign-in still holds, and
sends nothing.

  --json   one JSON document and nothing else, holding the same facts.
""",
}
_WRONG = {
    "login": "poisson login: --team takes a team's short name: lowercase letters, digits and single dashes.",
    "logout": "poisson logout: it takes nothing after the word. usage: poisson logout",
    "cloud": "poisson cloud: an argument was given that it does not take. usage: poisson cloud [--json]",
}
CANNOT_READ = "The kept sign-in cannot be read. Run poisson login."
BUSY = "Another poisson command is using the sign-in kept on this machine. Nothing was changed. Try again when it has ended."
#: What Poisson Cloud takes as a system's id.
_SYSTEM_ID = re.compile(r"[A-Za-z0-9._-]{1,80}")


class WrongLine(Exception):
    """The command line is wrong: exit 2. The message is the one line said."""


def main(word: str, rest: list[str], say: Callable[[str], None]) -> int:
    """One of the three commands. `say` writes a text to standard output."""
    def out(line: str) -> None:
        say(line + "\n")
        sys.stdout.flush()

    if any(one in ("--help", "-h") for one in rest):
        say(HELPS[word])
        return 0
    with _ctrl_c.guarded():
        try:
            return {"login": _login, "logout": _logout, "cloud": _status}[word](rest, out)
        except Stop as stop:
            out(stop.line)
            return stop.code
        except _keep.Busy:
            out(BUSY)
            return 1


# --- login ----------------------------------------------------------------------------------------


def _login(rest: list[str], out: Callable[[str], None]) -> int:
    team = None
    if rest:
        if len(rest) != 2 or rest[0] != "--team" or not is_slug(rest[1]):
            raise WrongLine(_WRONG["login"])
        team = rest[1]
    try:
        address = _address.chosen()
    except _address.NotAnAddress as wrong:
        raise WrongLine(str(wrong)) from None
    flow, begun = Flow(address, team, out), False
    try:
        with _keep.held():
            if _signed_in_already(flow, out):
                return 0
        begun = True
        out(f"Signing in to Poisson Cloud at {flow.where}" + ("" if address == _address.DEFAULT else f" (set by {_address.VARIABLE})"))
        poll, page, code, life, gap = flow.begin()
        out(f"\n  open   {page}\n  type   {code}\n\nWaiting for you to approve in the browser. The code works for {_how_long(life)}. Ctrl-C stops.")
        done = flow.wait(poll, life, gap)
        kept = "in the keychain" if done.where == _keep.KEYCHAIN else "in ~/.poisson/cloud, readable only by you"
        copy = " The keychain may hold a copy of it, which the lab could not remove." if done.copy else ""
        out(f"\nSigned in as {person(done.by)}, team {slug(done.team)}.\nThis sign-in ends on {done.ends}. Run poisson login again then.\n"
            f"Its token is kept {kept}. It is not shown.{copy}\n\nSigning in sends nothing.")
        return 0
    except KeyboardInterrupt:
        if begun:
            raise flow.interrupted() from None
        raise Stop("Stopped. You are still signed in on this machine." if _keep.account() is not None else "Stopped. Nothing was changed.", 130) from None


def _how_long(seconds: int) -> str:
    count, unit = (seconds // 60, "minute") if seconds >= 60 else (seconds, "second")
    return f"{count} {unit}{'' if count == 1 else 's'}"


def _signed_in_already(flow: Flow, out: Callable[[str], None]) -> bool:
    """Whether a kept sign-in still holds, said. One that has ended, or that cannot be read, is removed
    and said, and a new one can start."""
    address, team = flow.address, flow.team
    found = _keep.found()
    held = found.account
    if held is None or not found.token:
        if held is not None or _keep.left_over():
            ends = day(held["expires_at"]) if held is not None else None
            stays = f"It may stay valid on Poisson Cloud until {ends}." if ends else "It may still be valid on Poisson Cloud."
            _clear(out, lambda left: "The sign-in kept on this machine could not be read, "
                   f"{f'and {what_is_left(left)}' if left else 'so it is removed'}. {stays} {END_IT}")
        return False
    if held["address"] != address:
        raise Stop(f"You are signed in at {_address.shown(held['address'])}. Run poisson logout first.")
    try:
        answer = _http.call(address, "GET", "/whoami", client="cli", token=found.token)
    except _http.CallFailed as failed:
        raise Stop(f"{not_reached(address, failed)} You are still signed in on this machine.") from None
    if answer.status == 401:
        _clear(out, lambda left: "Your earlier sign-in had ended. "
               + (sentence(what_is_left(left)) if left else "Its token is removed from this machine."))
        return False
    if not holds(answer, held):
        raise Stop(f"Poisson Cloud at {_address.shown(address)} did not say whether your sign-in still holds. You are still signed in on this machine.")
    if team is not None and team != held["team"]:
        raise Stop(f"Signed in to {slug(held['team'])}. Run poisson logout, then {LOGIN_TO} {team}.")
    out(f"Already signed in as {person(held['by'])}, team {slug(held['team'])}. Run poisson logout first to sign in as someone else.")
    return True


def _clear(out: Callable[[str], None], line: Callable[[_keep.Left], str]) -> None:
    """Remove a sign-in before a new one, and say so: the two are one thing to Ctrl-C. Where the
    folder lets no file go it would take none either, and it ends there."""
    _ctrl_c.shut()
    left = _keep.remove()
    if left & {_keep.FILES_LEFT, _keep.ACCOUNT_LEFT}:
        raise Stop(line(left))
    out(line(left))
    _ctrl_c.open_again()


# --- logout ---------------------------------------------------------------------------------------


def _logout(rest: list[str], out: Callable[[str], None]) -> int:
    if rest:
        raise WrongLine(_WRONG["logout"])
    try:
        with _keep.held():
            return _sign_out(out)
    except KeyboardInterrupt:
        raise Stop("Stopped. Nothing was changed.", 130) from None


def _sign_out(out: Callable[[str], None]) -> int:
    """End the sign-in kept here and remove it, while the folder is held."""
    found = _keep.found()
    held = found.account
    if held is None and not _keep.left_over():
        out("Not signed in.")
        return 0
    ends = day(held["expires_at"]) if held is not None else None
    until = f" until {ends}" if ends else ""
    if held is None or not found.token:
        _ctrl_c.shut()
        out(_unread_and(_keep.remove()) + f" could not be read, so Poisson Cloud was not asked to end it, and it may stay valid there{until}. {END_IT}")
        return 1
    ended = end(held["address"], found.token)
    # From here to the line that says it Ctrl-C is only noted: `end` leaves its door shut.
    left = _keep.remove()
    if ended:
        out(f"Signed out of {slug(held['team'])}. The sign-in is ended, "
            + (f"but {what_is_left(left)}." if left else "and its token is removed from this machine."))
        return 1 if left else 0
    start = (f"Not signed out: {what_is_left(left)}." if _keep.FILES_LEFT in left
             else f"Signed out on this machine, but {what_is_left(left)}." if left else "Signed out on this machine: the token is removed.")
    out(f"{start} Poisson Cloud did not confirm that the sign-in is ended, so it may stay valid there{until}. {END_IT}")
    return 1


def _unread_and(left: _keep.Left) -> str:
    if not left:
        return "Signed out on this machine: what was kept of the sign-in is removed. It"
    if left & {_keep.FILES_LEFT, _keep.ACCOUNT_LEFT}:
        return f"Not signed out: {what_is_left(left)}. The token"
    whose = what_is_left(left).replace("remove its token", "remove the sign-in's token")
    return f"Signed out on this machine, but {whose}. The token"


# --- cloud ----------------------------------------------------------------------------------------


def _status(rest: list[str], out: Callable[[str], None]) -> int:
    """Where things stand. It writes nothing."""
    if rest not in ([], ["--json"]):
        raise WrongLine(_WRONG["cloud"])
    found = _keep.found()
    held = found.account
    if held is None or found.token is None:
        # An account that cannot be read is said to be one: `poisson login` then removes it.
        held, state, line = None, *(("not_read", CANNOT_READ) if held is None and _keep.may_be_kept() else ("no", "signed in       no. run poisson login"))
    else:
        state, line = _holds(held, found.token)
    system = None if state == "no" else _this_folders_system()
    if rest:
        out(json.dumps(_document(state, held, system), indent=2))
        return 0
    lines = [] if held is None else [f"Poisson Cloud   {_address.shown(held['address'])}"]
    out("\n".join([*lines, line, *([] if system is None else _system_lines(system))]))
    return 0


def _holds(held: dict[str, Any], token: str) -> tuple[str, str]:
    """Whether the kept sign-in still holds: the document's word for it, and the screen's line."""
    if not token:
        return "not_read", CANNOT_READ
    who = f"signed in       {person(held['by'])}, team {slug(held['team'])}"
    try:
        answer = _http.call(held["address"], "GET", "/whoami", client="cli", token=token)
    except _http.CallFailed as failed:
        return "not_reached", f"{who} (Poisson Cloud could not be reached just now)" + (f" {failed.note}" if failed.note else "")
    if answer.status == 401:
        return "ended", "signed in       no: the sign-in has ended. run poisson login"
    if holds(answer, held):
        return "yes", f"{who}, until {day(held['expires_at'])}"
    return "not_said", f"{who} (Poisson Cloud did not say whether it still holds)"


def _this_folders_system() -> dict[str, Any] | None:
    """The system whose `poisson.toml` is here, or the nearest above up to the top of the checkout,
    where the local server has that very folder registered. A file nobody registered is no system,
    and the demo's is left out."""
    from poisson_labs import cli, client, demo

    try:
        setup = cli._find_setup(os.getcwd())
        if setup is None:
            return None
        folder = Path(os.path.realpath(setup)).parent
        if not _registered(client.home_folder(), folder) or demo.record_path(folder).is_file():
            return None
        file = tomllib.loads(Path(setup).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    system, cloud = file.get("system"), file.get("cloud")
    name, its_id = (system.get("name"), system.get("id")) if isinstance(system, dict) else (None, None)
    if not isinstance(name, str) or not isinstance(its_id, str):
        return None
    return {"id": clean(its_id), "name": clean(name), "taken": _SYSTEM_ID.fullmatch(its_id) is not None,
            "send": isinstance(cloud, dict) and cloud.get("send") is True}


def _registered(home: Path, folder: Path) -> bool:
    """Whether one of the local server's pointers names this folder, by its real path."""
    for file in home.joinpath("systems").glob("*.json"):
        try:
            held = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            continue
        where = held.get("folder") if isinstance(held, dict) and held.get("schema") == "poisson.lab.system_pointer/1" else None
        if isinstance(where, str) and os.path.isabs(where) and os.path.realpath(where) == str(folder):
            return True
    return False


def _system_lines(system: dict[str, Any]) -> list[str]:
    lines = ["", f"this folder     {system['name']}", f"  system id     {system['id']}", f"  name          {system['name']}",
             f"  the setting   [cloud] send is {'on' if system['send'] else 'off'} in poisson.toml", ""]
    if system["taken"]:
        return [*lines, "An admin adds this system as a project in Poisson Cloud with the system id and name above,",
                "and turns sending on for it there."]
    return [*lines, "Poisson Cloud cannot take this system id: it allows letters, digits, dots, underscores and",
            "dashes, 80 at most. Change [system] id in poisson.toml, once, with your team: it is this",
            "agent's name on every machine."]


def _document(state: str, held: dict[str, Any] | None, system: dict[str, Any] | None) -> dict[str, Any]:
    """The same facts as one document. `signed_in` is `yes`, `no`, `ended`, `not_read`,
    `not_reached` or `not_said`."""
    return {
        "schema": "poisson.lab.cloud_status/1", "signed_in": state,
        "address": None if held is None else _address.shown(held["address"]),
        "team": None if held is None else slug(held["team"]),
        "by": None if held is None else person(held["by"]),
        "until": None if held is None else day(held["expires_at"]),
        "system": None if system is None else {"id": system["id"], "name": system["name"], "id_taken": system["taken"], "send": system["send"]},
    }
