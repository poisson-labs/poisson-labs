"""A person's yes and no: `send on`, `send off`, and the one question.

Each writes two things: this machine's answer, which is the person's own, and the repo's `[cloud] send`,
which is their team's and goes through the local server. Both are written or neither is. The question is
asked once for a folder, a team and a machine, at a terminal, and an answer nobody gave is not kept."""

from __future__ import annotations

from typing import Any

from poisson_labs.cloud import _answers, _ctrl_c, _keep, _send, _system
from poisson_labs.cloud._clean import clean, slug
from poisson_labs.cloud._send import Here, LabSaid
from poisson_labs.cloud._system import CANNOT_TAKE

NOT_WRITTEN = "This machine's answer could not be written to ~/.poisson/cloud. Nothing was changed."
NOTHING_CHANGED = "Nothing was changed."
STAYS_OFF = "Sending stays off. Turn it on later with poisson cloud send on."
#: The longest folder that is shown whole.
_FOLDER = 200
_ABOUT = """This folder's system is {name} (system id {id}).

Poisson Cloud can keep its results for your team. A result's record holds the verdict,
counts, names and what happened in each conversation: its outcome, the step it ended at,
the tools it called. It never holds a prompt, an output, a file, a path or a key.

  see exactly what one result would send   poisson results preview NAME
  see every field                          poisson results format

Nothing is taken until an admin adds this system as a project in Poisson Cloud and turns
sending on for it there.
"""
_ALREADY_ON = "This repo's setting already says to send ([cloud] send in poisson.toml). That is your team's; this question is yours."
_FROM_NOW_ON = """From now on this machine sends {whose} results to Poisson Cloud (team {team}): when a run
ends in the chat or under poisson approve, and otherwise the next time the lab is used here.
Poisson Cloud takes them once an admin has added this system there and turned sending on for it.
See what one sends: poisson results preview NAME"""


def by_a_person(command: str) -> str:
    """What `send on` and `send off` say with no terminal."""
    return f"{command}: the send setting is changed by a person, at a terminal. Nothing was changed."


# --- on and off -----------------------------------------------------------------------------------


def turn(here: Here, on: bool) -> bool:
    """`send on` or `send off`, typed by a person. Whether it was done, and it says so either way."""
    system, say = here.system, here.voice.say
    if on and _cannot_take(system):
        say(f"{system.two_lines()}\n{CANNOT_TAKE}\nSending was not turned on.")
        return False
    who = _send.signed_in()
    account = None if who is None else who[0]
    with _ctrl_c.guarded():
        stopped = _write_both(here, account, on)
        # Ctrl-C is only noted from the first write to the line that says what is so now.
        say(stopped if stopped is not None else _done(here, account, on))
        _ctrl_c.open_again()
    return stopped is None


def turn_on(here: Here) -> bool:
    """`send on`, and then the offer of what was made before it."""
    if not turn(here, True):
        return False
    _send.offer_earlier(here)
    return True


def _cannot_take(system: _system.System) -> bool:
    """A file that cannot be read says nothing of its id: the local server says what is wrong with it."""
    return system.file is not None and not system.taken


def _write_both(here: Here, account: dict[str, Any] | None, on: bool) -> str | None:
    """The answer, then the setting. Where the setting is not written the answer is put back as it was,
    and the line that says why is given."""
    try:
        _keep.make_folder()
        with _keep.held():
            _ctrl_c.shut()
            before = _answers.raw()
            if on:
                _answers.give(account, here.system, _answers.YES)
            else:
                _answers.take_back(account, here.system)
            try:
                _set(here, on)
            except LabSaid as said:
                return f"{said.line}\n{NOTHING_CHANGED}" if _put_back(before) else said.line
            except BaseException:
                _put_back(before)
                raise
    except OSError:
        return NOT_WRITTEN
    return None


def _put_back(before: bytes | None) -> bool:
    try:
        _answers.put_back(before)
    except OSError:
        return False
    return True


def _set(here: Here, on: bool) -> None:
    """Write the repo's setting through the local server, and keep how names are written as it is."""
    held = _send.setting(here)
    try:
        wrote = here.lab.put(here.path("/send"), {"send": on, "tool_names": held.get("tool_names") or "clear", "key_env": held.get("key_env"),
                                                  **here.lab.decided_by()}, timeout=_send.SETTING_S)
    except OSError:
        now = _system.of(here.system.folder)
        if now is not None and now.file is not None and now.send is on:
            return              # it was written, and only the answer was lost
        raise LabSaid(_send.NO_SERVER) from None
    if not wrote.ok or not isinstance(wrote.body, dict) or wrote.body.get("send") is not on:
        _send.refused(wrote)


def _done(here: Here, account: dict[str, Any] | None, on: bool) -> str:
    now = f"[cloud] send is now {'on' if on else 'off'} in poisson.toml. This is this repo's setting, so it is your team's."
    if not on:
        return f"{now}\nNothing more of {here.system.shown} is sent from this machine."
    if account is None:
        return f"{now}\nNot signed in, so nothing is sent yet. Run poisson login."
    return f"{now}\n{_FROM_NOW_ON.format(whose=here.system.whose, team=slug(account['team']))}"


# --- the question ---------------------------------------------------------------------------------


def ask_once(here: Here) -> None:
    """The question, where this folder has no answer under the sign-in kept here. The caller has seen
    that a person is at a terminal."""
    system, say = here.system, here.voice.say
    account = _keep.account()
    if account is None or _keep.has_ended(account) or _answers.of(account, system) is not None or system.file is None or _send.signed_in() is None:
        return
    if _cannot_take(system):
        say(f"{system.two_lines()}\n{CANNOT_TAKE}")
        return
    try:
        on = _send.setting(here)["send"] is True
    except LabSaid:
        return                  # a yes could not be written either: it is asked another time
    say(_ABOUT.format(name=system.shown, id=system.shown_id))
    if on:
        say(_ALREADY_ON)
    other = _answers.yes_elsewhere(account, system)
    if other is not None:
        say(f"This machine already sends {system.shown_id} from {clean(other['folder'], _FOLDER)}. "
            "Results from here would be filed with them, under the same project.")
    typed = here.voice.ask(f"Send the results of {system.whose} runs from this machine, from now on? [y/N]")
    if typed is None:
        return
    if not _send.is_yes(typed):
        _keep_no(account, system)
        say(STAYS_OFF)
    elif turn(here, True):
        say(_send.an_admin_adds(system))
        _send.offer_earlier(here)


def _keep_no(account: dict[str, Any], system: _system.System) -> None:
    try:
        with _keep.held():
            _answers.give(account, system, _answers.NO)
    except OSError:
        pass                    # sending is off without it, and the question comes again
