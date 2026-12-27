"""A person's yes and no: `send on`, `send off`, and the one question.

Each writes two things: this machine's answer, which is the person's own, and the repo's `[cloud] send`,
which is their team's and goes through the local server. Turning on takes an older yes back, writes the
setting, and writes the yes last; turning off takes the yes back first. So whatever stops it half way,
nothing is sent that was not before, and what is said is what the files hold then. The question is asked
once for a folder, a team and a machine, at a terminal, and an answer nobody gave is not kept. An answer
counts for the sign-in and the system it was asked of, while both are here."""

from __future__ import annotations

from typing import Any

from poisson_labs.cloud import _answers, _clock, _ctrl_c, _keep, _send, _system
from poisson_labs.cloud._clean import clean, slug
from poisson_labs.cloud._send import Here, LabSaid
from poisson_labs.cloud._system import CANNOT_TAKE

NOT_WRITTEN = "This machine's answer could not be written to ~/.poisson/cloud. Nothing was changed."
NOTHING_CHANGED = "Nothing was changed."
AS_IT_WAS = "This machine's answer is as it was."
YES_NOT_WRITTEN = "This machine's answer could not be written to ~/.poisson/cloud."
_NOT_KEPT = "changed meanwhile, so your answer was not kept and nothing is sent. To turn sending on, run poisson cloud send on."
CHANGED = f"The sign-in on this machine {_NOT_KEPT}"
OTHER_SYSTEM = f"This folder's system {_NOT_KEPT}"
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


def turn(here: Here, on: bool, *, asked: dict[str, Any] | None = None) -> bool:
    """`send on` or `send off`, typed by a person, or the yes to the question that was `asked` of this
    sign-in. Whether it was done, and it says so either way."""
    system, say = here.system, here.voice.say
    if on and _cannot_take(system):
        say(f"{system.two_lines()}\n{CANNOT_TAKE}\nSending was not turned on.")
        return False
    who = None if asked is not None else _send.signed_in()
    account = asked if who is None else who[0]
    with _ctrl_c.guarded():
        stopped = _on(here, account) if on else _off(here, account)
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


def _on(here: Here, account: dict[str, Any] | None) -> str | None:
    """An older yes is taken back, then the setting is written, and then the yes. What stopped it, where
    something did."""
    before, stays = _system.of(here.system.folder), AS_IT_WAS
    try:
        counts_from = _clock.stamp(max([_clock.now(), *(job.ended for job in _send.jobs(here) if job.ended is not None)]))
        _keep.make_folder()
        with _keep.held():
            if (changed := _changed(account, here.system)) is not None:
                return changed
            _ctrl_c.shut()
            with _answers.yes(account, here.system, counts_from) as write:
                if account is not None and (_answers.of(account, here.system) or {}).get("send") == _answers.YES:
                    _answers.no(account, here.system)
                    stays = _nothing_more(here)
                _set(here, True)
                try:
                    write()
                except OSError:
                    return f"{_setting_is(here)}\n{YES_NOT_WRITTEN} {stays}"
    except LabSaid as said:
        if stays != AS_IT_WAS:
            return f"{said.line}\n{stays} {_setting_is(here)}"
        same = _in_file(here) == (None if before is None else before.file)
        return f"{said.line}\n{NOTHING_CHANGED if same else f'{_setting_is(here)} {stays}'}"
    except OSError:
        return NOT_WRITTEN
    return None


def _off(here: Here, account: dict[str, Any] | None) -> str | None:
    """The yes is taken back, which alone ends the sending from here, and then the setting."""
    try:
        _keep.make_folder()
        with _keep.held():
            _ctrl_c.shut()
            _answers.take_back(account, here.system)
            try:
                _set(here, False)
            except LabSaid as said:
                return f"{said.line}\n{_nothing_more(here)} {_setting_is(here)}"
    except OSError:
        return NOT_WRITTEN
    return None


def _changed(account: dict[str, Any] | None, system: _system.System) -> str | None:
    """What is said where the sign-in or the folder's system is not the one an answer was given for."""
    if account is not None and not _keep.still(account):
        return CHANGED
    now = _system.of(system.folder)
    if now is None or (now.name, now.folder_id, now.id) != (system.name, system.folder_id, system.id):
        return OTHER_SYSTEM
    return None


def _in_file(here: Here) -> dict[str, Any] | None:
    now = _system.of(here.system.folder)
    return None if now is None else now.file


def _setting_is(here: Here) -> str:
    """The repo's setting as its file has it at this moment."""
    now = _system.of(here.system.folder)
    if now is None or now.file is None:
        return "poisson.toml cannot be read now, so look at [cloud] send in it."
    return f"[cloud] send is {'on' if now.send else 'off'} in poisson.toml."


def _set(here: Here, on: bool) -> None:
    """Write the repo's setting through the local server, which has to be able to read it first. How names
    are written is not said, so it stays as the file has it by then, whoever changed it meanwhile."""
    _send.setting(here)
    try:
        wrote = here.lab.put(here.path("/send"), {"send": on, **here.lab.decided_by()}, timeout=_send.SETTING_S)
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
        return f"{now}\n{_nothing_more(here)}"
    if account is None:
        return f"{now}\nNot signed in, so nothing is sent yet. Run poisson login."
    return f"{now}\n{_FROM_NOW_ON.format(whose=here.system.whose, team=slug(account['team']))}"


def _nothing_more(here: Here) -> str:
    return f"Nothing more of {here.system.shown} is sent from this machine."


# --- the question ---------------------------------------------------------------------------------


def ask_once(here: Here) -> bool:
    """The question, where this folder has no answer under the sign-in kept here. The caller has seen
    that a person is at a terminal. Whether anything may be sent after it in the same turn: not where it
    was asked and no yes was kept."""
    system, say = here.system, here.voice.say
    account = _keep.account()
    if account is None or _keep.has_ended(account) or _answers.of(account, system) is not None or system.file is None or _send.signed_in() is None:
        return True
    if _cannot_take(system):
        say(f"{system.two_lines()}\n{CANNOT_TAKE}")
        return True
    try:
        on = _send.setting(here)["send"] is True
    except LabSaid:
        return True             # a yes could not be written either: it is asked another time
    say(_ABOUT.format(name=system.shown, id=system.shown_id))
    if on:
        say(_ALREADY_ON)
    other = _answers.yes_elsewhere(account, system)
    if other is not None:
        say(f"This machine already sends {system.shown_id} from {clean(other['folder'], _FOLDER)}. "
            "Results from here would be filed with them, under the same project.")
    typed = here.voice.ask(f"Send the results of {system.whose} runs from this machine, from now on? [y/N]")
    if typed is None:
        return False
    if not _send.is_yes(typed):
        say(_keep_no(account, system))
        return False
    if not turn(here, True, asked=account):
        return False
    say(_send.an_admin_adds(system))
    _send.offer_earlier(here)
    return True


def _keep_no(account: dict[str, Any], system: _system.System) -> str:
    """Write the no, for the sign-in and the system the question named, and give what is said of it."""
    try:
        with _keep.held():
            if (changed := _changed(account, system)) is not None:
                return changed
            _answers.no(account, system)
    except OSError:
        pass                    # sending is off without it, and the question comes again
    return STAYS_OFF
