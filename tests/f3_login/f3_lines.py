"""Every line a person reads about sending, in one place, character for character.

A test compares what a command printed with these. `{name}` is a job's name and `{team}` a team's
short name; the system is `cs-agents`, its id `cs-agents-prod`, unless a function takes another.
"""

from __future__ import annotations

TEAM = "fixture-team"
RESULT = "cs-agents-compare-4"

# --- turning it on and off --------------------------------------------------------------------------

NOW_ON = "[cloud] send is now on in poisson.toml. This is this repo's setting, so it is your team's.\n"
NOW_OFF = "[cloud] send is now off in poisson.toml. This is this repo's setting, so it is your team's.\n"
FROM_NOW_ON = (f"From now on this machine sends cs-agents' results to Poisson Cloud (team {TEAM}): when a run\n"
               "ends in the chat or under poisson approve, and otherwise the next time the lab is used here.\n")
TAKES_THEM = "Poisson Cloud takes them once an admin has added this system there and turned sending on for it.\n"
SEE_ONE = "See what one sends: poisson results preview NAME\n"
ON = NOW_ON + FROM_NOW_ON + TAKES_THEM + SEE_ONE
ON_NOT_SIGNED_IN = NOW_ON + "Not signed in, so nothing is sent yet. Run poisson login.\n"
OFF = NOW_OFF + "Nothing more of cs-agents is sent from this machine.\n"

NO_SERVER = "poisson: the lab's local server could not be reached. run poisson up, then try again.\n"
CHAT_NO_SERVER = "/cloud needs the lab's local server, which is not running. run poisson up, then type it again."
NO_SYSTEM = "No system here that sends results. Run poisson init in your own repo first.\n"
NOT_WRITTEN = "This machine's answer could not be written to ~/.poisson/cloud. Nothing was changed.\n"
NOTHING_CHANGED = "Nothing was changed."
NOT_TURNED_ON = "Sending was not turned on.\n"


def by_a_person(word: str) -> str:
    """`send on` and `send off` with no terminal. The chat's own line ends the same."""
    return f"cloud send {word}: the send setting is changed by a person, at a terminal. Nothing was changed."


def sent_by_a_person(word: str) -> str:
    """Every other form with no terminal."""
    return f"poisson cloud send {word}: a result is sent by a person, at a terminal. Nothing was sent.\n"


def two_lines(system: str = "cs-agents-prod", name: str = "cs-agents") -> str:
    return f"  system id     {system}\n  name          {name}\n"


CANNOT_TAKE = ("Poisson Cloud cannot take this system id: it allows letters, digits, dots, underscores and\n"
               "dashes, 80 at most. Change [system] id in poisson.toml, once, with your team: it is this\n"
               "agent's name on every machine.\n")
AN_ADMIN_ADDS = "An admin adds this system in Poisson Cloud with:\n" + two_lines()

# --- the chat's third line --------------------------------------------------------------------------

CHAT_NOT_SIGNED_IN = "not signed in, so nothing is sent. run poisson login in a terminal."
CHAT_OFF = "nothing of this repo is sent from this machine: the setting is off."
CHAT_NO_YES = "nothing of this repo is sent from this machine: you have not said yes here. /cloud send on"
CHAT_SENDS = f"this machine sends this repo's results to Poisson Cloud (team {TEAM})."
CHAT_NOT_OPEN = "this version sends nothing from this machine, whatever the setting reads."

# --- what a sign-in says last -----------------------------------------------------------------------

LOGIN_NEVER_ASKED = "Sending results is off for this repo until you turn it on."
LOGIN_NO_TERMINAL = "Sending results is off for this repo. To turn it on, run poisson cloud send on here."
LOGIN_NO_SYSTEM = "Sending is turned on for one repo at a time: run poisson cloud send on there."
LOGIN_OFF = "Sending is off for cs-agents: [cloud] send is off in poisson.toml. poisson cloud send on turns it on."


def login_said_no(day: str) -> str:
    return f"Sending results is off for cs-agents on this machine: you said no on {day}. poisson cloud send on turns it on."


def login_on(day: str) -> str:
    return (f"Sending is on for cs-agents on this machine: you said yes on {day}. Results of runs that end from now on are sent. "
            "Earlier ones: poisson cloud send earlier.")


# --- the ask ----------------------------------------------------------------------------------------

ASK = """This folder's system is cs-agents (system id cs-agents-prod).

Poisson Cloud can keep its results for your team. A result's record holds the verdict,
counts, names and what happened in each conversation: its outcome, the step it ended at,
the tools it called. It never holds a prompt, an output, a file, a path or a key.

  see exactly what one result would send   poisson results preview NAME
  see every field                          poisson results format

Nothing is taken until an admin adds this system as a project in Poisson Cloud and turns
sending on for it there.

"""
ASK_SETTING_ON = "This repo's setting already says to send ([cloud] send in poisson.toml). That is your team's; this question is yours.\n"
QUESTION = "Send the results of cs-agents' runs from this machine, from now on? [y/N]"
STAYS_OFF = "Sending stays off. Turn it on later with poisson cloud send on.\n"


def ask_elsewhere(folder: str, system: str = "cs-agents-prod") -> str:
    return (f"This machine already sends {system} from {folder}. Results from here would be filed with them, under the same project.\n")


# --- the offer of earlier results ---------------------------------------------------------------------


def offer(many: int, held: int = 0, *, typed: bool = False) -> str:
    """The offer, up to its question's end. `typed` is `poisson cloud send earlier`, which asks as
    often as it is run, so it does not say that this is asked once."""
    once, left = "" if typed else " This is asked once.", many - held
    if many == 1:
        first, question = "This machine holds 1 earlier result of cs-agents. Poisson Cloud does not hold it.", "Send it too?"
    else:
        first = f"This machine holds {many} earlier results of cs-agents. Poisson Cloud holds {held or 'none'} of them."
        question = f"Send the {f'{many} earlier results' if not held else 'other one' if left == 1 else f'other {left}'} too?"
    return f"{first}\nSee what one would send: poisson results preview NAME\n\n{question}{once} [y/N]"


STAY = "Earlier results stay on this machine. Send them later with poisson cloud send earlier.\n"
NONE_EARLIER = "This machine holds no earlier results of cs-agents to send.\n"
ALL_HELD = "Poisson Cloud already holds every earlier result of cs-agents on this machine.\n"
NONE_WAITS = "Nothing is waiting to be sent for cs-agents. For older results, run poisson cloud send earlier.\n"


def count(sent: int, of: int) -> str:
    return f"sent {sent} of {of}.\n"


# --- what became of one result ------------------------------------------------------------------------


def sent(name: str = RESULT, team: str = TEAM) -> str:
    return f"sent      {name} to Poisson Cloud (team {team})\n"


def not_sent(why: str, name: str = RESULT) -> str:
    return f"not sent  {name}: {why}\n"


def wrong_copy(name: str = RESULT) -> str:
    return not_sent("Poisson Cloud's copy does not match what was sent. Look at it on Poisson Cloud's data page.", name)


def deleted(name: str = RESULT) -> str:
    return not_sent("this result was deleted in Poisson Cloud, and the same copy is not taken again.", name)


def too_large(name: str = RESULT) -> str:
    return not_sent("the record is too large to send.", name)


def not_here(name: str = RESULT) -> str:
    return not_sent("this result is no longer on this machine.", name)


def unread(status: int, name: str = RESULT) -> str:
    return not_sent(f"Poisson Cloud answered in a way this version of the lab does not read (HTTP {status}).", name)


def refused(sentence: str, name: str = RESULT) -> str:
    """A sentence of Poisson Cloud's that is about this one result: which one, and the sentence as given."""
    return f"{name}: {sentence}\n"


#: What a pass ends with where the next one tries again.
AGAIN = " It is tried again the next time the lab is used here."
OLDER_CLOUD = "not sent: Poisson Cloud is older than this lab and does not take its records yet.\n"
SIGNED_OUT = "not sent: your sign-in has ended. Run poisson login.\n"
REDIRECT = "not sent: Poisson Cloud answered with a redirect, which the lab does not follow.\n"
OTHER_ID = "not sent: this repo's system id changed since you said yes. To send under the new id, run poisson cloud send on.\n"
PROXY = "(HTTPS_PROXY is not an http://host:port address)"


def not_served(address: str) -> str:
    return f"not sent: Poisson Cloud at {address} does not take results from this version of the lab.\n"


def unavailable(*, again: bool = True) -> str:
    """Only a pass is followed by another try. A result sent by its name or by the offer is not."""
    return f"not sent: Poisson Cloud is not available right now.{AGAIN if again else ''}\n"


def unreachable(note: str = "", *, again: bool = True) -> str:
    return f"not sent: Poisson Cloud could not be reached.{f' {note}' if note else ''}{AGAIN if again else ''}\n"


def not_known(name: str = RESULT, *, again: bool = True) -> str:
    """The request had left, and the connection ended before the answer came."""
    then = AGAIN.removesuffix(".") + ", and only one copy is kept." if again else ""
    return f"not known {name}: the connection ended before Poisson Cloud answered, so it may have been sent.{then}\n"


def no_key(variable: str) -> str:
    return f"not sent: tool names are keyed and {variable} is not set.\n"


MISSING = {"signed out": "not signed in. Run poisson login", "off": "[cloud] send is off in poisson.toml", "no yes": "you have not said yes on this machine"}


def missing(which: str) -> str:
    """Which of the three is missing, the first of them, where a person typed a form that sends."""
    return f"not sent: {MISSING[which]}.{'' if which == 'signed out' else ' poisson cloud send on turns sending on.'}\n"


def no_result(name: str) -> str:
    return f"poisson cloud send: no result named {name} that this machine made for cs-agents.\n"


def another_id(name: str, was: str, yes: str = "cs-agents-prod") -> str:
    return f"poisson cloud send: {name} was made under another system id ({was}), so it is not sent under {yes}.\n"


# --- `poisson cloud` ------------------------------------------------------------------------------------

NOT_ASKED = "  this machine  not asked yet. poisson cloud send on\n"
NOTHING_YET = "  last sent     nothing yet\n"


def said_yes(day: str) -> str:
    return f"  this machine  you said yes on {day}\n"


def said_no(day: str) -> str:
    return f"  this machine  you said no on {day}. poisson cloud send on\n"


def last_sent(name: str, minute: str) -> str:
    """`minute` is in UTC, as it is kept, and the line says so."""
    return f"  last sent     {name}, {minute} UTC\n"


def last_try(reason: str, minute: str, name: str | None = None) -> str:
    """The last line of the log where it is not `sent`. A result that waits is tried by the next pass;
    one that was refused, only by its name."""
    then = "poisson cloud send now says why." if name is None else f"poisson cloud send {name} tries it again."
    return f"  last try      not sent ({reason}), {minute} UTC. {then}\n"
