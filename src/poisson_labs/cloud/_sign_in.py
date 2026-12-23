"""`poisson login`: a sign-in approved in the browser, with a code typed there.

The lab asks for a code, shows it with the page to type it at, and asks every few seconds whether
it was approved. The person signs in on Poisson Cloud's own page: the lab opens no browser and
sees no password. The answer that says yes gives the terminal's token, once.

An answer to a poll can be lost on the way, and it may have been that one. So a poll that got no
answer is made again: where the tokens were given, Poisson Cloud sees the same value a second time,
ends both and says so. It remembers a used value for five minutes. Where any answer was lost, the lab
therefore asks once more after the code has run out, and again for up to five minutes until it is
told.

Every way it stops prints one line. "No token was kept" is said only where none is. Where a sign-in
may be valid all the same, because the answer that would have said so never came or could not be
read, the line says that it may be, and where it is ended."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from poisson_labs.cloud import _address, _clock, _http, _keep
from poisson_labs.cloud._clean import SENTENCE, clean, day, is_slug, is_token, slug

LOGIN_TO = "poisson login --team"
#: Who can end a sign-in the lab has no token for, and where.
END_IT = "An admin, or you, can end it on Poisson Cloud's Tokens page."
MAY_BE_VALID = f"If you approved it in the browser, a sign-in may still be valid there. {END_IT}"
#: The first contract that has signing in.
_FIRST = (1, 3)
_CODE = re.compile(r"[A-Z0-9-]{4,20}")
_PAGE = re.compile(r"https://[!-~]+|http://(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]+)?(?:/[!-~]*)?")
_PAGE_LENGTH = 200
#: How long Poisson Cloud remembers a value that gave its tokens, in seconds. Used again in that time,
#: it ends them. Later "expired" is said of it, as of any value that is not known.
_REMEMBERED = 300
#: Said when the code has run out and the lab still has to ask.
STILL_ASKING = ("The code has run out, but an answer from Poisson Cloud was lost on the way. Asking for up to 5 more minutes whether a "
                "sign-in was made. Ctrl-C stops.")
#: The longest a code can live, in seconds, for the answer to be one the lab takes.
_LONGEST_LIFE = 86400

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


class _NoAnswer(Stop):
    """No answer to a call, or one that says Poisson Cloud failed (a 5xx). A poll like that is made
    again. `sent` is whether the request had left, and so may have been carried out."""

    def __init__(self, line: str, *, sent: bool = True) -> None:
        super().__init__(line)
        self.sent = sent


class _RanOut(Exception):
    """A poll was answered `expired`."""


@dataclass(frozen=True)
class SignedIn:
    """A sign-in that was kept."""

    by: dict[str, Any]
    team: str
    ends: str
    where: str


def person(by: dict[str, Any]) -> str:
    """A member's name as it is printed, or their id where they have none."""
    return clean(by["name"] or by["id"])


def not_reached(address: str, failed: _http.CallFailed) -> str:
    return f"Could not reach Poisson Cloud at {_address.shown(address)}{' ' + failed.note if failed.note else ''}."


def end(address: str, token: str) -> bool:
    """Ask Poisson Cloud to end a sign-in, once. Whether it said the sign-in is ended: 200, or 401
    for one that already was. Ctrl-C while it is asked is no answer."""
    try:
        return _http.call(address, "POST", "/auth/logout", client="cli", token=token).status in (200, 401)
    except (_http.CallFailed, KeyboardInterrupt):
        return False


class Flow:
    """One sign-in at one address."""

    def __init__(self, address: str, team: str | None, say: Callable[[str], None]) -> None:
        self.address, self.team, self._say = address, team, say
        self.where = _address.shown(address)
        #: Whether tokens may have been given that nobody here saw.
        self.may_be_valid = False

    # --- the lines ---

    def _stop(self, line: str) -> Stop:
        return Stop(f"{line} {MAY_BE_VALID}" if self.may_be_valid else line)

    def _unread(self, status: int) -> str:
        return f"Poisson Cloud at {self.where} answered in a way this version of the lab does not read (HTTP {status})"

    def interrupted(self) -> Stop:
        """Ctrl-C, before there was a token to keep."""
        return Stop(self._stop("Stopped. No token was kept.").line, 130)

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
        """The two calls before the code is shown: there, too many tries end it."""
        answer = self._ask(method, path, body)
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
        answer = self._ask_first("POST", "/auth/device", {} if self.team is None else {"team": self.team})
        if answer.status == 404:
            raise Stop(too_old)
        doc = answer.doc if answer.status in (200, 201) and isinstance(answer.doc, dict) else {}
        poll, life, gap = doc.get("poll"), doc.get("expires_in"), doc.get("interval")
        if not isinstance(poll, str) or not _seconds(life) or not _seconds(gap):
            raise Stop(f"{self._unread(answer.status)}. No token was kept.")
        code, page = doc.get("user_code"), doc.get("verification_uri")
        if not (isinstance(code, str) and _CODE.fullmatch(code) and isinstance(page, str) and len(page) <= _PAGE_LENGTH and _PAGE.fullmatch(page)
                and code not in page):
            raise Stop(f"Poisson Cloud at {self.where} answered a sign-in page or code the lab does not show. No token was kept.")
        return poll, page, code, life, gap

    def wait(self, poll: str, life: int, gap: int) -> SignedIn:
        """Ask until the code is approved, refused or out of time, and longer only where an answer was
        lost. After the answer that gives the tokens the same value is never asked with again."""
        ends, told = _clock.monotonic() + life, False
        lost = False                            # whether any poll went without an answer
        silent: float | None = None             # when the first such poll went out since the last answer
        while True:
            sent_at, line = _clock.monotonic(), REFUSED["expired"]
            self.may_be_valid = True
            try:
                got = self._poll(poll)
            except _RanOut:
                # It proves that nothing was given only while a used value would still be remembered.
                self.may_be_valid = silent is not None and _clock.monotonic() - silent > _REMEMBERED
                raise self._stop(line) from None
            except _NoAnswer as none:
                if not none.sent and not lost:
                    raise                       # it never left, and all before it were answered
                line, lost = none.line, True
                silent = sent_at if silent is None else silent
            else:
                if isinstance(got, SignedIn):
                    return got
                gap, silent = gap + got, None
            now = _clock.monotonic()
            # Once the code has run out, "waiting" is said only to a poll that crossed the one that gave
            # the tokens, so it settles nothing.
            self.may_be_valid = silent is not None or now >= ends
            if now + gap >= ends and (not lost or now + gap > ends + _REMEMBERED):
                raise self._stop(line)
            if now >= ends and not told:
                self._say(STILL_ASKING)
                told = True
            _clock.sleep(gap)

    def _poll(self, poll: str) -> SignedIn | int:
        """One poll: the sign-in, or, where it is not approved yet, the seconds to add to the gap."""
        answer = self._ask("POST", "/auth/device/token", {"poll": poll})
        doc = answer.doc if isinstance(answer.doc, dict) else {}
        if answer.status == 429 or (answer.status == 200 and doc.get("status") == "pending"):
            return 5 if answer.status == 429 or doc.get("slow_down") is True else 0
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
        token, beside it in the answer, is not read."""
        ends = day(doc.get("expires_at"))
        try:
            by, team = doc.get("by"), doc.get("team")
            if (status != 201 or ends is None or not isinstance(team, str) or not isinstance(by, dict) or not isinstance(by.get("id"), str)
                    or not isinstance(by.get("name"), str | None)):
                if end(self.address, token):
                    raise Stop(f"{self._unread(status)}, so the sign-in was ended. No token was kept.")
                raise Stop(f"{self._unread(status)}. No token was kept. {_not_confirmed(None)}")
            by = {"id": by["id"], "name": by.get("name")}
            where = _keep.keep(token, {"address": self.address, "team": team, "by": by, "expires_at": doc["expires_at"],
                                       "signed_in_at": _clock.now().strftime("%Y-%m-%dT%H:%M:%SZ")})
        except OSError:
            if end(self.address, token):
                raise Stop("Signed in, but the token could not be kept on this machine, so the sign-in was ended. No token was kept.") from None
            raise Stop(f"Signed in, but the token could not be kept on this machine. No token was kept. {_not_confirmed(ends)}") from None
        except KeyboardInterrupt:
            ended = end(self.address, token)
            raise Stop("Stopped. No token was kept." + ("" if ended else f" {_not_confirmed(ends)}"), 130) from None
        return SignedIn(by, team, str(ends), where)

    def _refused(self, doc: dict[str, Any]) -> str | None:
        """What a refusal says, or `None` for one that says nothing the lab can print."""
        reason, teams = doc.get("reason"), doc.get("teams")
        if isinstance(reason, str) and reason in REFUSED:
            return REFUSED[reason]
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


def _seconds(value: object) -> bool:
    return type(value) is int and 0 < value <= _LONGEST_LIFE


def _sentence(doc: Any) -> str | None:
    said = doc.get("sentence") if isinstance(doc, dict) else None
    return clean(said, SENTENCE) if isinstance(said, str) and said.strip() else None


def _version(text: object) -> tuple[int, int] | None:
    found = re.fullmatch(r"([0-9]{1,4})\.([0-9]{1,4})", text) if isinstance(text, str) else None
    return (int(found[1]), int(found[2])) if found else None
