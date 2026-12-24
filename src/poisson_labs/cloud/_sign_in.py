"""`poisson login`: a sign-in approved in the browser, with a code typed there.

The lab asks for a code, shows it with the page to type it at, and asks every few seconds whether
it was approved. The person signs in on Poisson Cloud's own page: the lab opens no browser and
sees no password. The answer that says yes gives the terminal's token, once.

An answer to a poll can be lost on the way, and it may have been that one. So a poll that got no
answer is made again: where the tokens were given, Poisson Cloud sees the same value a second time,
ends both and says so. "Waiting" does not settle it: that is also said to a poll that crossed the one
still being answered. Poisson Cloud remembers a used value for five minutes. Where any answer was
lost, the lab therefore asks once more after the code has run out, and again for up to five minutes
until it is told.

Every way it stops prints one line. "No token was kept" is said only where none is. Where a sign-in
may be valid all the same, because the answer that would have said so never came or could not be
read, the line says that it may be, and where it is ended."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from poisson_labs.cloud import _address, _clock, _ctrl_c, _http, _keep
from poisson_labs.cloud._clean import SENTENCE, clean, day, is_slug, is_the_terminals, is_token, slug

LOGIN_TO = "poisson login --team"
#: Who can end a sign-in the lab has no token for, and where.
END_IT = "An admin, or you, can end it on Poisson Cloud's Tokens page."
MAY_BE_VALID = f"If you approved it in the browser, a sign-in may still be valid there. {END_IT}"
#: The first contract that has signing in.
_FIRST = (1, 3)
_CODE = re.compile(r"[A-Z0-9-]{4,20}")
_PAGE = re.compile(r"https://([A-Za-z0-9][A-Za-z0-9.-]*|\[[0-9A-Fa-f:.]+\])(?::([0-9]{1,5}))?(?:[/?#][!-~]*)?|http://(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]{1,5}))?(?:/[!-~]*)?")
_PAGE_LENGTH = 200
#: How long Poisson Cloud remembers a value that gave its tokens, in seconds. Used again in that time,
#: it ends them. Later "expired" is said of it, as of any value that is not known.
_REMEMBERED = 300
#: Said when the code has run out and the lab still has to ask.
STILL_ASKING = ("The code has run out, but an answer from Poisson Cloud was lost on the way. Asking for up to 5 more minutes whether a "
                "sign-in was made. Ctrl-C stops.")
#: The longest a code lives, and the longest gap between two polls, in seconds.
_LONGEST_LIFE = 300
#: The documents an answer has to be, to count as one.
_TOKENS, _ENDED, _WHOAMI = "poisson.api.device_token/1", "poisson.api.logout/1", "poisson.api.whoami/1"

#: The reasons a sign-in is refused with that the lab has its own words for. For any other, the
#: backend's own sentence is printed.
REFUSED = {
    "expired": "Sign-in ran out: the code was not approved in time. Run poisson login again.",
    "denied": "Sign-in was refused in the browser. Run poisson login to try again.",
    "replayed": "Sign-in failed: it was answered twice, so Poisson Cloud ended it to be safe. Run poisson login again.",
    "try_again": "Sign-in failed on Poisson Cloud's side. Run poisson login again.",
    "no_access": "You signed in, but you are not a member of a team on Poisson Cloud. Ask your team's admin for an invitation.",
    "signin_rule": "Your team asks for Google, GitHub or a passkey. Run poisson login again and sign in that way.",
    "proof_needed": "Your team asks you to confirm your mailbox first. Sign in once in the browser with the emailed code, "
                    "then run poisson login again.",
    "address": "Could not sign in: the address you signed in with is not the one your team invited. Ask your admin.",
}


class Stop(Exception):
    """The command ends here, with this one line and this exit code."""

    def __init__(self, line: str, code: int = 1) -> None:
        super().__init__(line)
        self.line, self.code = line, code
        _ctrl_c.shut()                          # from here the line is said, whatever is pressed


class _NoAnswer(Exception):
    """No answer to a call, or one that says Poisson Cloud failed (a 5xx). A poll like that is made
    again. `sent` is whether the request had left, and so may have been carried out."""

    def __init__(self, line: str, *, sent: bool = True) -> None:
        super().__init__(line)
        self.line, self.sent = line, sent


class _RanOut(Exception):
    """A poll was answered `expired`."""


@dataclass(frozen=True)
class _NotYet:
    """A poll was answered, with no word on the sign-in. `waiting` is whether it said that the code was
    not used so far; `slower` is what it adds to the gap."""

    waiting: bool
    slower: int


@dataclass(frozen=True)
class SignedIn:
    """A sign-in that was kept."""

    by: dict[str, Any]
    team: str
    ends: str
    where: str
    copy: bool


def person(by: dict[str, Any]) -> str:
    """A member's name as it is printed, or their id where they have none."""
    return clean(by["name"] or by["id"])


def not_reached(address: str, failed: _http.CallFailed) -> str:
    return f"Could not reach Poisson Cloud at {_address.shown(address)}{' ' + failed.note if failed.note else ''}."


def end(address: str, token: str) -> bool:
    """Ask Poisson Cloud to end a sign-in, once. Whether it said the sign-in is ended: in the call's own
    document, or by 401 for one that already was. Ctrl-C while it is asked is no answer. The command is
    near its end after this, so the door to Ctrl-C is left shut."""
    ended = False
    try:
        try:
            _ctrl_c.open_for_another()
            answer = _http.call(address, "POST", "/auth/logout", client="cli", token=token)
            ended = answer.status == 401 or (answer.status == 200 and _is(answer.doc, _ENDED) and answer.doc.get("ended") is True)
        except _http.CallFailed:
            pass
        _ctrl_c.shut()
    except KeyboardInterrupt:
        pass
    return ended


def holds(answer: _http.Answer, held: dict[str, Any]) -> bool:
    """Whether an answer of `GET /whoami` says that this kept sign-in holds: it is that document, and
    names the member who signed in. A token's answer names no team; one that does names this one."""
    doc = answer.doc
    if answer.status != 200 or not _is(doc, _WHOAMI) or doc.get("signed_in") is not True or not isinstance(doc.get("by"), dict):
        return False
    return doc["by"].get("id") == held["by"]["id"] and doc.get("team", held["team"]) == held["team"]


def _is(doc: Any, schema: str) -> bool:
    return isinstance(doc, dict) and doc.get("schema") == schema


#: What is said of each thing that could not be removed.
_LEFT = {_keep.TOKEN_LEFT: "the keychain did not let the lab remove its token", _keep.MAY_BE_LEFT: "the keychain may still hold its token",
         _keep.FILES_LEFT: "the folder ~/.poisson/cloud did not let the lab remove what is kept there"}
_LEFT[_keep.ACCOUNT_LEFT] = _LEFT[_keep.FILES_LEFT]


def what_is_left(left: _keep.Left) -> str:
    return " and ".join(said for one, said in _LEFT.items() if one in left)


def sentence(text: str) -> str:
    return f"{text[:1].upper()}{text[1:]}."


class Flow:
    """One sign-in at one address."""

    def __init__(self, address: str, team: str | None, say: Callable[[str], None]) -> None:
        self.address, self.team, self._say = address, team, say
        self.where = _address.shown(address)
        #: Whether tokens may have been given that nobody here saw.
        self.may_be_valid = False
        #: When the sign-in began, before its code was asked for, and the values of it that are never shown.
        self.began = 0.0
        self._secrets: list[str] = []

    # --- the lines ---

    def _stop(self, line: str) -> Stop:
        return Stop(f"{line} {MAY_BE_VALID}" if self.may_be_valid else line)

    def _unread(self, status: int) -> str:
        return f"Poisson Cloud at {self.where} answered in a way this version of the lab does not read (HTTP {status})"

    def interrupted(self) -> Stop:
        """Ctrl-C, before there was a token to keep."""
        return Stop(self._stop("Stopped. No token was kept.").line, 130)

    def _shows_a_secret(self, *texts: object) -> bool:
        """Whether a text for the screen holds the poll value or a token."""
        return any(secret in text for text in texts if isinstance(text, str) for secret in self._secrets)

    # --- the calls ---

    def _ask(self, method: str, path: str, body: Any = None) -> _http.Answer:
        """One call with no token, and the ways any of them stops the sign-in."""
        try:
            answer = _http.call(self.address, method, path, client="cli", body=body)
        except _http.CallFailed as failed:
            raise _NoAnswer(f"{not_reached(self.address, failed)} No token was kept.", sent=failed.sent) from None
        if 300 <= answer.status < 400:
            raise self._stop(f"Poisson Cloud at {self.where} answered with a redirect, which the lab does not follow. No token was kept.")
        if answer.status == 503:
            raise _NoAnswer("Poisson Cloud is not available right now. No token was kept. Try again later.")
        return answer

    def _ask_first(self, method: str, path: str, body: Any = None) -> _http.Answer:
        """The two calls before the code is shown: there, no answer and too many tries end it."""
        try:
            answer = self._ask(method, path, body)
        except _NoAnswer as none:
            raise Stop(none.line) from None
        if answer.status == 429:
            raise Stop(_sentence(answer.doc) or "Too many sign-in tries from this network. Wait a minute, then run poisson login again.")
        return answer

    # --- the steps ---

    def begin(self) -> tuple[str, str, str, int, int]:
        """See that the address takes sign-ins, and ask for a code: the value to poll with, the page,
        the code, its life and the gap between two polls, both in seconds."""
        too_old = f"Poisson Cloud at {self.where} does not take sign-ins from this version of the lab."
        answer = self._ask_first("GET", "/contract")
        doc = answer.doc if answer.status == 200 and isinstance(answer.doc, dict) else {}
        version, calls = _version(doc.get("contract")), doc.get("calls")
        if version is None or not isinstance(calls, list):
            raise Stop(f"{self._unread(answer.status)}. No token was kept.")
        if version < _FIRST or not any(isinstance(one, dict) and one.get("id") == "C25" and one.get("served") is True for one in calls):
            raise Stop(too_old)
        self.began = _clock.monotonic()
        answer = self._ask_first("POST", "/auth/device", {} if self.team is None else {"team": self.team})
        if answer.status == 404:
            raise Stop(too_old)
        doc = answer.doc if answer.status in (200, 201) and isinstance(answer.doc, dict) else {}
        poll, life, gap = doc.get("poll"), doc.get("expires_in"), doc.get("interval")
        if not isinstance(poll, str) or not _seconds(life) or not _seconds(gap):
            raise Stop(f"{self._unread(answer.status)}. No token was kept.")
        self._secrets = [poll]
        code, page = doc.get("user_code"), doc.get("verification_uri")
        if not (isinstance(code, str) and _CODE.fullmatch(code) and _is_page(page) and code not in page) or self._shows_a_secret(code, page):
            raise Stop(f"Poisson Cloud at {self.where} answered a sign-in page or code the lab does not show. No token was kept.")
        return poll, page, code, life, gap

    def wait(self, poll: str, life: int, gap: int) -> SignedIn:
        """Ask until the code is approved, refused or out of time, and longer only where an answer was
        lost. After the answer that gives the tokens the same value is never asked with again.

        The code's life is counted from before it was asked for. `unused` is a moment before which the
        value was surely not used: that one, or when the last poll went out that was answered "waiting"."""
        ends, unused, line = self.began + life, self.began, REFUSED["expired"]
        lost = told = False                     # whether any poll went without an answer; whether the wait was explained
        while True:
            sent_at = _clock.monotonic()
            if sent_at >= ends and (not lost or sent_at > ends + _REMEMBERED):
                raise self._stop(line)          # it woke later than it meant to
            line, self.may_be_valid = REFUSED["expired"], True
            try:
                got = self._poll(poll)
            except _RanOut:
                # It proves that nothing was given only while a used value would still be remembered.
                self.may_be_valid = lost and _clock.monotonic() - unused >= _REMEMBERED
                raise self._stop(line) from None
            except _NoAnswer as none:
                if not none.sent and not lost:
                    self.may_be_valid = False   # it never left, and all before it were answered
                    raise self._stop(none.line) from None
                line, lost = none.line, True
            else:
                if isinstance(got, SignedIn):
                    return got
                gap += got.slower
                unused = sent_at if got.waiting else unused
            self.may_be_valid = lost
            now = _clock.monotonic()
            if now + gap >= ends and (not lost or now + gap > ends + _REMEMBERED):
                raise self._stop(line)
            if now >= ends and not told:
                self._say(STILL_ASKING)
                told = True
            _clock.sleep(gap)

    def _poll(self, poll: str) -> SignedIn | _NotYet:
        """One poll."""
        answer = self._ask("POST", "/auth/device/token", {"poll": poll})
        doc = answer.doc if isinstance(answer.doc, dict) else {}
        if answer.status == 429:
            return _NotYet(False, 5)
        if answer.status == 200 and _is(doc, _TOKENS) and doc.get("status") == "pending":
            return _NotYet(True, 5 if doc.get("slow_down") is True else 0)
        if answer.status == 409:
            if doc.get("reason") == "expired":
                raise _RanOut
            if refused := self._refused(doc):
                raise Stop(refused)
        token, unread = doc.get("cli_token"), f"{self._unread(answer.status)}. No token was kept."
        if is_token(token):
            return self._given(answer.status, str(token), doc)
        if answer.status >= 500:
            raise _NoAnswer(unread)
        raise self._stop(unread)

    def _given(self, status: int, token: str, doc: dict[str, Any]) -> SignedIn:
        """The tokens came. From here the sign-in is kept, or it is ended with the one in hand: also
        on Ctrl-C, and also where the rest of the answer is not one the lab reads. The coding agent's
        token, beside it in the answer, is not kept, and an answer without one is as good."""
        ends = day(doc.get("expires_at"))
        try:
            by, team = doc.get("by"), doc.get("team")
            self._secrets += [one for one in (token, doc.get("mcp_token")) if is_token(one)]
            if (status != 201 or not is_the_terminals(token) or not _is(doc, _TOKENS) or ends is None or not isinstance(team, str) or not isinstance(by, dict)
                    or not isinstance(by.get("id"), str) or not isinstance(by.get("name"), str | None)
                    or self._shows_a_secret(by["id"], by.get("name"), team)):
                if end(self.address, token):
                    raise Stop(f"{self._unread(status)}, so the sign-in was ended. No token was kept.")
                raise Stop(f"{self._unread(status)}. No token was kept. {_not_confirmed(None)}")
            by = {"id": by["id"], "name": by.get("name")}
            where, copy = _keep.keep(token, {"address": self.address, "team": team, "by": by, "expires_at": doc["expires_at"],
                                             "signed_in_at": _clock.now().strftime("%Y-%m-%dT%H:%M:%SZ")})
            return SignedIn(by, team, str(ends), where, copy)
        except _keep.NotKept as not_kept:
            why, left = not_kept.why, not_kept.left
        except KeyboardInterrupt:
            why, left = _keep.STOPPED, _keep.NOTHING
        ended = end(self.address, token)
        stays = "" if ended else f" {_not_confirmed(ends)}"
        nothing = sentence(what_is_left(left)) if left else "No token was kept."
        if why == _keep.ANOTHER:
            another = "Another sign-in was kept on this machine while this one waited, so this one was"
            raise Stop(f"{another} ended. Run poisson cloud to see the other." if ended else f"{another} not kept.{stays}")
        if why == _keep.STOPPED:
            raise Stop(f"Stopped. {nothing}{stays}", 130)
        raise Stop(f"Signed in, but the token could not be kept on this machine{', so the sign-in was ended' if ended else ''}. {nothing}{stays}")

    def _refused(self, doc: dict[str, Any]) -> str | None:
        """What a refusal says, or `None` for one that says nothing the lab can print."""
        reason, teams = doc.get("reason"), doc.get("teams")
        if isinstance(reason, str) and reason in REFUSED:
            return REFUSED[reason]
        if self._shows_a_secret(doc.get("sentence"), *(teams if isinstance(teams, list) else ())):
            return None
        if reason != "team_required" or not isinstance(teams, list) or not teams:
            return _sentence(doc)
        named = ", ".join(slug(one) for one in teams[:10]) + (f" and {len(teams) - 10} more" if len(teams) > 10 else "")
        first = slug(next((one for one in teams if is_slug(one)), None))
        another = f"Run {LOGIN_TO} {first}, or name another."
        if self.team is None:
            return f"You are in more than one team: {named}. {another}"
        if len(teams) == 1:
            return f'You are not in the team "{self.team}". Your team: {named}. Run {LOGIN_TO} {first}.'
        return f'You are not in the team "{self.team}". Your teams: {named}. {another}'


def _not_confirmed(ends: str | None) -> str:
    until = f" until {ends}" if ends else ""
    return f"Poisson Cloud did not confirm that the sign-in is ended, so it may stay valid there{until}. {END_IT}"


def _is_page(text: object) -> bool:
    """Whether this is an address of a page the lab shows: `https`, or `http` on this machine."""
    found = _PAGE.fullmatch(text) if isinstance(text, str) and len(text) <= _PAGE_LENGTH else None
    return found is not None and _address.is_place(found[1] or found[3], found[2] or found[4])


def _seconds(value: object) -> bool:
    return type(value) is int and 0 < value <= _LONGEST_LIFE


def _sentence(doc: Any) -> str | None:
    said = doc.get("sentence") if isinstance(doc, dict) else None
    return clean(said, SENTENCE) if isinstance(said, str) and said.strip() else None


def _version(text: object) -> tuple[int, int] | None:
    found = re.fullmatch(r"([0-9]{1,4})\.([0-9]{1,4})", text) if isinstance(text, str) else None
    return (int(found[1]), int(found[2])) if found else None
