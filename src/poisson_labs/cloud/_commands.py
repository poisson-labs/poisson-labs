"""`poisson login`, `poisson logout` and `poisson cloud`.

Each prints what it found or did on standard output. Only `poisson cloud send` sends a result, and only
where a person typed it at a terminal. Whether the three words are there at all is the front door's to
say (`cli.py`), and so is where the local server is: nothing here looks for it by itself."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from functools import partial
from typing import Any

from poisson_labs._terminal import at_terminal, typed_line
from poisson_labs.cloud import _address, _answers, _ask, _clock, _ctrl_c, _http, _keep, _log, _send, _system
from poisson_labs.cloud._clean import clean, day, is_slug, slug
from poisson_labs.cloud._send import Here, Voice
from poisson_labs.cloud._sign_in import END_IT, LOGIN_TO, Flow, Stop, end, holds, not_reached, person, sentence, what_is_left

HELPS = {
    "login": """poisson login [--team SLUG]

Signs you in to Poisson Cloud. It prints a page and a code: open the page in your browser, type the
code there and approve. The token that comes back is kept in the macOS keychain, or in a file only
you can read, and is never shown. Signing in sends none of your results: whether those of this
folder's system are sent is asked after it, once.

  --team SLUG   the team to sign in to, by its short name, for a person who is in more than one.
""",
    "logout": """poisson logout

Signs you out of Poisson Cloud: the sign-in is ended there, and its token is removed from this
machine.
""",
    "cloud": """poisson cloud [--json]
poisson cloud send on | off | now | earlier | NAME [--dir FOLDER]

Says whether this machine is signed in to Poisson Cloud, as whom and until when, what an admin needs
to add this folder's system there, and what was sent from here last. It asks Poisson Cloud whether the
sign-in still holds, and sends nothing.

  --json         one JSON document and nothing else, holding the same facts.

With send, each typed by a person at a terminal, about this folder's system:

  send on        send its results from now on, as each run ends. This writes [cloud] send in
                 poisson.toml, which is your team's setting, and your yes for this machine.
  send off       send nothing more from this machine, and turn the setting off.
  send now       send what waits, 25 results at most.
  send earlier   count the results that are not sent by themselves, and ask whether to send them.
  send NAME      send this one result.

  --dir FOLDER   the folder to act in, in place of the current folder.
""",
}
_WRONG = {
    "login": "poisson login: --team takes a team's short name: lowercase letters, digits and single dashes.",
    "logout": "poisson logout: it takes nothing after the word. usage: poisson logout",
    "cloud": "poisson cloud: an argument was given that it does not take. usage: poisson cloud [--json]",
    "send": "poisson cloud send: an argument was given that it does not take. usage: poisson cloud send on|off|now|earlier|NAME [--dir FOLDER]",
}
CANNOT_READ = "The kept sign-in cannot be read. Run poisson login."
BUSY = "Another poisson command is using the sign-in kept on this machine. Nothing was changed. Try again when it has ended."
ENDED = "signed in       no: the sign-in has ended. run poisson login"
#: Finds the local server of this machine for a client's word, or gives `None`. The front door sets it.
find_server: Callable[[str], Any] = lambda client: None  # noqa: E731


class WrongLine(Exception):
    """The command line is wrong: exit 2. The message is the one line said."""


def _out(say: Callable[[str], None], line: str) -> None:
    say(line + "\n")
    sys.stdout.flush()


def _asked(say: Callable[[str], None], question: str) -> str | None:
    """What was typed at a question; `None` where it was left, by Ctrl-C or the end of input."""
    say(question + " ")
    sys.stdout.flush()
    try:
        typed = typed_line()
    except KeyboardInterrupt:
        _ctrl_c.open_for_another()
        typed = None
    if typed is None:
        _out(say, "")
    return typed


def main(word: str, rest: list[str], say: Callable[[str], None]) -> int:
    """One of the three commands. `say` writes a text to standard output. Ctrl-C before a command has
    begun ends it with nothing said, so what stands before it here is kept short."""
    if any(one in ("--help", "-h") for one in rest):
        say(HELPS[word])
        return 0
    with _ctrl_c.guarded():
        try:
            return {"login": _login, "logout": _logout, "cloud": _cloud}[word](rest, Voice("cli", partial(_out, say), partial(_asked, say)))
        except Stop as stop:
            _out(say, stop.line)
            return stop.code
        except _keep.Busy:
            _out(say, BUSY)
            return 1


# --- login ----------------------------------------------------------------------------------------


def _login(rest: list[str], voice: Voice) -> int:
    out, team = voice.say, None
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
    except KeyboardInterrupt:
        if begun:
            raise flow.interrupted() from None
        raise Stop("Stopped. You are still signed in on this machine." if _keep.account() is not None else "Stopped. Nothing was changed.", 130) from None
    # The sign-in is done and was said. Ctrl-C from here on leaves what follows it, and never the sign-in.
    try:
        _ctrl_c.open_again()
        _and_sending(voice)
    except KeyboardInterrupt:
        return 130
    return 0


def _and_sending(voice: Voice) -> None:
    """What a sign-in says last: whether this folder's results are sent, and the question where that was
    never asked. A yes is written through the local server, so with none running it is not asked."""
    say, system, account = voice.say, _system.here(), _keep.account()
    if system is None or account is None:
        return say("Sending is turned on for one repo at a time: run poisson cloud send on there.")
    answer = _answers.of(account, system)
    if answer is None:
        lab = find_server("cli") if at_terminal() else None
        if lab is None:
            return say("Sending results is off for this repo. To turn it on, run poisson cloud send on here.")
        say("Sending results is off for this repo until you turn it on.\n")
        _ask.ask_once(Here(system, lab, voice))
        return
    if answer["send"] == _answers.NO:
        return say(f"Sending results is off for {system.shown} on this machine: you said no on {day(answer['at'])}. poisson cloud send on turns it on.")
    if not system.send:
        return say(f"Sending is off for {system.shown}: [cloud] send is off in poisson.toml. poisson cloud send on turns it on.")
    return say(f"Sending is on for {system.shown} on this machine: you said yes on {day(answer['at'])}. "
               "Results of runs that end from now on are sent. Earlier ones: poisson cloud send earlier.")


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
    if _keep.has_ended(held):
        _clear_ended(out)
        return False
    if held["address"] != address:
        raise Stop(f"You are signed in at {_address.shown(held['address'])}. Run poisson logout first.")
    try:
        answer = _http.call(address, "GET", "/whoami", client="cli", token=found.token)
    except _http.CallFailed as failed:
        raise Stop(f"{not_reached(address, failed)} You are still signed in on this machine.") from None
    if answer.status == 401:
        _clear_ended(out)
        return False
    if not holds(answer, held):
        raise Stop(f"Poisson Cloud at {_address.shown(address)} did not say whether your sign-in still holds. You are still signed in on this machine.")
    if team is not None and team != held["team"]:
        raise Stop(f"Signed in to {slug(held['team'])}. Run poisson logout, then {LOGIN_TO} {team}.")
    out(f"Already signed in as {person(held['by'])}, team {slug(held['team'])}. Run poisson logout first to sign in as someone else.")
    return True


def _clear_ended(out: Callable[[str], None]) -> None:
    _clear(out, lambda left: "Your earlier sign-in had ended. " + (sentence(what_is_left(left)) if left else "Its token is removed from this machine."))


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


def _logout(rest: list[str], voice: Voice) -> int:
    if rest:
        raise WrongLine(_WRONG["logout"])
    try:
        with _keep.held():
            return _sign_out(voice.say)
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
    if _keep.has_ended(held):
        _ctrl_c.shut()
        ended = True                            # Poisson Cloud said so: the token is not sent again
    else:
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


def _cloud(rest: list[str], voice: Voice) -> int:
    return _send_words(rest[1:], voice) if rest[:1] == ["send"] else _status(rest, voice)


def _status(rest: list[str], voice: Voice) -> int:
    """Where things stand. It writes nothing."""
    out = voice.say
    if rest not in ([], ["--json"]):
        raise WrongLine(_WRONG["cloud"])
    found = _keep.found()
    held = found.account
    if held is None or found.token is None:
        # An account that cannot be read is said to be one: `poisson login` then removes it.
        held, state, line = None, *(("not_read", CANNOT_READ) if held is None and _keep.may_be_kept() else ("no", "signed in       no. run poisson login"))
    else:
        state, line = _holds(held, found.token)
    system = None if state == "no" else _system.here()
    if system is not None and (system.title is None or system.id is None):
        system = None
    if rest:
        out(json.dumps(_document(state, held, system, _sending(held, system)), indent=2))
        return 0
    lines = [] if held is None else [f"Poisson Cloud   {_address.shown(held['address'])}"]
    out("\n".join([*lines, line, *([] if system is None else _system_lines(system, _sending_lines(_sending(held, system), partial(_pass_takes, held, system, voice))))]))
    return 0


def _holds(held: dict[str, Any], token: str) -> tuple[str, str]:
    """Whether the kept sign-in still holds: the document's word for it, and the screen's line."""
    if not token:
        return "not_read", CANNOT_READ
    if _keep.has_ended(held):
        return "ended", ENDED
    who = f"signed in       {person(held['by'])}, team {slug(held['team'])}"
    try:
        answer = _http.call(held["address"], "GET", "/whoami", client="cli", token=token)
    except _http.CallFailed as failed:
        return "not_reached", f"{who} (Poisson Cloud could not be reached just now)" + (f" {failed.note}" if failed.note else "")
    if answer.status == 401:
        return "ended", ENDED
    if holds(answer, held):
        return "yes", f"{who}, until {day(held['expires_at'])}"
    return "not_said", f"{who} (Poisson Cloud did not say whether it still holds)"


def _sending(held: dict[str, Any] | None, system: _system.System | None) -> dict[str, Any]:
    """What this machine holds of sending for this system under this sign-in: its answer, what was sent
    last, and the last try where that was not sent. Each is `None` where there is none."""
    if held is None or system is None:
        return {"answer": None, "last_sent": None, "last_try": None}
    answer, tries = _answers.of(held, system), _tries(held, system)
    sent = next((one for one in reversed(tries) if one["outcome"] == _log.SENT), None)
    last = tries[-1] if tries and tries[-1]["outcome"] != _log.SENT else None
    return {
        "answer": None if answer is None else {"send": answer["send"], "at": answer["at"]},
        "last_sent": None if sent is None else {"name": clean(sent["name"]), "at": clean(sent["at"])},
        "last_try": None if last is None else {"name": clean(last["name"]), "outcome": clean(last["outcome"]), "reason": clean(last["reason"] or "?"),
                                               "at": clean(last["at"])},
    }


def _tries(held: dict[str, Any], system: _system.System) -> list[_log.Line]:
    return [one for one in _log.lines(held) if one["system_id"] == system.id]


def _pass_takes(held: dict[str, Any], system: _system.System, voice: Voice) -> bool:
    """Whether `poisson cloud send now` has to do with the last try: a pass takes that result again, or it
    says what is missing. What ended before the yes no pass takes, which the local server's list of jobs says;
    where that cannot be read, the result is named, since by its name it is tried either way."""
    answer = _answers.of(held, system)
    if answer is None or answer["send"] != _answers.YES:
        return True
    lab = find_server("cli")
    try:
        return lab is not None and _send.takes(Here(system, lab, voice), held, answer, _tries(held, system)[-1]["record"])
    except _send.LabSaid:
        return False


def _sending_lines(sending: dict[str, Any], pass_takes: Callable[[], bool]) -> list[str]:
    answer, sent, last = sending["answer"], sending["last_sent"], sending["last_try"]
    lines = ["  this machine  " + ("not asked yet. poisson cloud send on" if answer is None
                                   else f"you said yes on {day(answer['at'])}" if answer["send"] == _answers.YES
                                   else f"you said no on {day(answer['at'])}. poisson cloud send on"),
             "  last sent     " + ("nothing yet" if sent is None else f"{sent['name']}, {_minute(sent['at'])}")]
    if last is not None:
        # What waits is tried by the next pass, where a pass takes it; anything else is tried again only by its
        # name. Where the answer was lost, nobody here knows whether it was sent.
        waits = last["outcome"] == _log.WAITING
        then = "poisson cloud send now says why" if waits and pass_takes() else f"poisson cloud send {last['name']} tries it again"
        lines.append(f"  last try      not {'known' if waits and last['reason'] == 'no_answer' else 'sent'} ({last['reason']}), {_minute(last['at'])}. {then}.")
    return lines


def _minute(stamp: str) -> str:
    """A kept time to the minute, with its zone said: a person reads one without as their own."""
    at = _clock.when(stamp)
    return "?" if at is None else at.strftime("%Y-%m-%d %H:%M UTC")


def _system_lines(system: _system.System, sending: list[str]) -> list[str]:
    name = clean(str(system.title))
    lines = ["", f"this folder     {name}", f"  system id     {system.shown_id}", f"  name          {name}",
             f"  the setting   [cloud] send is {'on' if system.send else 'off'} in poisson.toml", *sending, ""]
    if system.taken:
        return [*lines, "An admin adds this system as a project in Poisson Cloud with the system id and name above,",
                "and turns sending on for it there."]
    return [*lines, _system.CANNOT_TAKE]


def _document(state: str, held: dict[str, Any] | None, system: _system.System | None, sending: dict[str, Any]) -> dict[str, Any]:
    """The same facts as one document. `signed_in` is `yes`, `no`, `ended`, `not_read`,
    `not_reached` or `not_said`."""
    return {
        "schema": "poisson.lab.cloud_status/1", "signed_in": state,
        "address": None if held is None else _address.shown(held["address"]),
        "team": None if held is None else slug(held["team"]),
        "by": None if held is None else person(held["by"]),
        "until": None if held is None else day(held["expires_at"]),
        "system": None if system is None else {"id": system.shown_id, "name": clean(str(system.title)), "id_taken": system.taken, "send": system.send, **sending},
    }


# --- cloud send -----------------------------------------------------------------------------------


def _send_words(rest: list[str], voice: Voice) -> int:
    """`poisson cloud send …`: 0 where what was typed was done, 1 where it was not."""
    word, folder = _send_line(rest)
    if not at_terminal():
        voice.say(_ask.by_a_person(f"poisson cloud send {word}") if word in ("on", "off")
                  else f"poisson cloud send {clean(word)}: a result is sent by a person, at a terminal. Nothing was sent.")
        return 1
    lab = find_server(voice.client)
    if lab is None:
        voice.say(_send.NO_SERVER)
        return 1
    system = _system.here(folder)
    if system is None:
        voice.say(_send.NO_SYSTEM)
        return 1
    here = Here(system, lab, voice)
    if word == "on":
        done = _ask.turn_on(here)
    elif word == "off":
        done = _ask.turn(here, False)
    elif word == "now":
        done = _send.send_waiting(here, typed=True)
    elif word == "earlier":
        done = _send.offer_earlier(here, typed=True)
    else:
        done = _send.send_named(here, word)
    return 0 if done else 1


def _send_line(rest: list[str]) -> tuple[str, str | None]:
    """The one word after `send`, and the folder named with `--dir`."""
    folder = None
    if "--dir" in rest:
        at = rest.index("--dir")
        folder = rest[at + 1] if len(rest) > at + 1 else ""
        rest = rest[:at] + rest[at + 2:]
        if not folder:
            raise WrongLine(_WRONG["send"])
    if len(rest) != 1 or not rest[0] or rest[0].startswith("-"):
        raise WrongLine(_WRONG["send"])
    return rest[0], folder
