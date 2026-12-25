"""Sending results: what may be sent, one result's send, the pass, and one by its name.

A client sends a system's result only while three things hold: it is signed in, the repo's
`[cloud] send` is on, and this machine's answer for this folder is yes. They are read again before
each result, so a no given in another window stops a pass that is already going.

A pass takes by itself only what ended while all of that held: the job's own record says that the
setting was on and which system id the file named when it ended, and it ended in a later second than
the yes and the sign-in. Everything else waits for the offer, or for its name.

What is sent is the local server's own answer for that result, byte for byte. It is said to be sent only
where Poisson Cloud answers with the digest of those bytes; every other answer is said as what it is."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NoReturn
from urllib.parse import quote

from poisson_labs.cloud import _address, _answers, _clock, _http, _keep, _log
from poisson_labs.cloud._clean import SENTENCE, clean, slug
from poisson_labs.cloud._system import System

#: The most a pass sends, the most ids asked about in one call, and the most bytes of one record.
A_PASS, IDS, RECORD_BYTES = 25, 1000, 32 * 1024 * 1024
#: How long the local server is waited for where it reads or writes the setting, in seconds.
SETTING_S = 30.0
_RECEIPT, _HAVE = "poisson.api.result_receipt/1", "poisson.api.results_have/1"

NO_SERVER = "poisson: the lab's local server could not be reached. run poisson up, then try again."
NO_SYSTEM = "No system here that sends results. Run poisson init in your own repo first."
SIGNED_OUT = "not sent: your sign-in has ended. Run poisson login."
OTHER_ID = "not sent: this repo's system id changed since you said yes. To send under the new id, run poisson cloud send on."
NO_LOG = "not sent: the send log in ~/.poisson/cloud cannot be written, so nothing was sent."
#: Said after a pass alone: nothing else is followed by another try.
AGAIN = " It is tried again the next time the lab is used here."

#: The three things sending needs, in the order they are looked at, as a line names the one that is missing.
NOT_SIGNED_IN, SETTING_OFF, NO_YES = "not signed in. Run poisson login", "[cloud] send is off in poisson.toml", "you have not said yes on this machine"


class Missing(Exception):
    """One of the three things does not hold; `what` is the first."""

    def __init__(self, what: str) -> None:
        super().__init__(what)
        self.what = what
        self.line = f"not sent: {what}. poisson cloud send on turns sending on."


class LabSaid(Exception):
    """The local server refused, or was not reached; `line` is what is said of it."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


@dataclass(frozen=True)
class Voice:
    """Where a send speaks: the client's word, what prints a text of one line or more, and what asks
    a question and gives the line typed, or `None` where the person left it."""

    client: str
    say: Callable[[str], None]
    ask: Callable[[str], str | None]


@dataclass(frozen=True)
class Here:
    """One system, the local server that holds its results, and who is speaking."""

    system: System
    lab: Any
    voice: Voice

    def path(self, rest: str) -> str:
        return f"/systems/{quote(self.system.name, safe='')}{rest}"

    def get(self, path: str, **options: Any) -> Any:
        try:
            return self.lab.get(path, **options)
        except OSError:
            raise LabSaid(NO_SERVER) from None


@dataclass(frozen=True)
class Ready:
    """All three hold: the sign-in, the yes, and the variable that keyed names need."""

    account: dict[str, Any]
    token: str
    answer: dict[str, Any]
    key_env: str | None


@dataclass(frozen=True)
class Job:
    """A job that made a result: its name, and what its record says of that result."""

    name: str
    record: str
    send: bool
    system_id: str | None
    ended: datetime | None


def refused(reply: Any) -> NoReturn:
    raise LabSaid(clean(reply.sentence(), SENTENCE))


# --- the three things -----------------------------------------------------------------------------


def signed_in() -> tuple[dict[str, Any], str] | None:
    """The account and its token, where a sign-in is kept that has not ended."""
    found = _keep.found()
    if found.account is None or not found.token or _keep.has_ended(found.account):
        return None
    return found.account, found.token


def setting(here: Here) -> dict[str, Any]:
    """The repo's send setting, as the local server reads it now."""
    held = here.get(here.path("/send"), timeout=SETTING_S)
    if not held.ok or not isinstance(held.body, dict) or not isinstance(held.body.get("send"), bool):
        refused(held)
    return dict(held.body)


def ready(here: Here) -> Ready:
    """The three, looked at in their order; `Missing` for the first that does not hold."""
    who = signed_in()
    if who is None:
        raise Missing(NOT_SIGNED_IN)
    held = setting(here)
    if held["send"] is not True:
        raise Missing(SETTING_OFF)
    answer = _yes(who[0], here.system)
    return Ready(*who, answer, held.get("key_env") if isinstance(held.get("key_env"), str) else None)


def _yes(account: dict[str, Any], system: System) -> dict[str, Any]:
    answer = _answers.of(account, system)
    if answer is None or answer["send"] != _answers.YES:
        raise Missing(NO_YES)
    return answer


def _still(here: Here, now: Ready) -> None:
    """The same three before the next result, without asking the keychain again."""
    account = _keep.account()
    if account is None or account["token_check"] != now.account["token_check"] or _keep.has_ended(account):
        raise Missing(NOT_SIGNED_IN)
    if setting(here)["send"] is not True:
        raise Missing(SETTING_OFF)
    _yes(account, here.system)


def said_yes(system: System) -> bool:
    """Whether a sign-in is kept and its answer for this folder is yes, by the files alone. Where it is
    not, nothing is asked of the keychain or of the local server."""
    account = _keep.account()
    if account is None or _keep.has_ended(account):
        return False
    answer = _answers.of(account, system)
    return answer is not None and answer["send"] == _answers.YES


# --- the results of a system ----------------------------------------------------------------------


def jobs(here: Here) -> list[Job]:
    """Every job of this system that made a result, oldest first."""
    out: list[Job] = []
    cursor: str | None = None
    while True:
        page = here.get(f"/jobs?system={quote(here.system.name, safe='')}&limit=200" + (f"&cursor={quote(cursor, safe='')}" if cursor else ""))
        items = page.body.get("items") if page.ok and isinstance(page.body, dict) else None
        if not isinstance(items, list):
            refused(page)
        out += [job for job in map(_job, items) if job is not None]
        cursor = page.body.get("next_cursor")
        if not isinstance(cursor, str) or not cursor:
            break
    # The server lists the newest first, which is all there is to order two of one second by.
    return sorted(reversed(out), key=lambda job: 0.0 if job.ended is None else job.ended.timestamp())


def _job(held: Any) -> Job | None:
    record = held.get("record") if isinstance(held, dict) else None
    if not isinstance(record, dict) or not isinstance(held.get("name"), str) or not isinstance(record.get("id"), str):
        return None
    its = record.get("system_id")
    return Job(held["name"], record["id"], record.get("send") is True, its if isinstance(its, str) else None, _clock.when(held.get("ended_at")))


def _by_itself(job: Job, now: Ready) -> bool:
    """Whether the job ended while everything held: with the setting on, and in a later second than the
    yes and the sign-in, since of two things in one second nobody can say which came first."""
    since = _clock.when(now.answer["at"]), _clock.when(now.account.get("signed_in_at"))
    return job.send and job.ended is not None and all(at is not None and job.ended > at for at in since)


# --- one result -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outcome:
    """What became of one try. `word` is the log's, or `None` where nothing is written; `reason` is why
    it was not sent. Where the next result would meet the same, the pass stops."""

    line: str
    word: str | None
    reason: str | None = None
    received_at: str | None = None

    @property
    def sent(self) -> bool:
        return self.word == _log.SENT

    @property
    def stops(self) -> bool:
        return self.word is None or self.word == _log.WAITING


def _one(here: Here, now: Ready, job: Job, *, again: bool) -> Outcome:
    """Send one result, write down what became of it, and say so."""
    name = clean(job.name)
    raw, kind, outcome = _record(here, now, job, name)
    if outcome is None:
        outcome = _post(here, now, raw, name, again=again) if _log.takes_lines() else Outcome(NO_LOG, None)
    if outcome.reason == "signed_out":
        _keep.note_ended(now.account)
    if outcome.word is not None:
        _log.add(now.account, {"system_id": now.answer["system_id"], "record": job.record, "name": job.name, "kind": kind,
                               "sha256": hashlib.sha256(raw).hexdigest() if raw else None, "outcome": outcome.word, "reason": outcome.reason,
                               "received_at": outcome.received_at, "client": here.voice.client})
    here.voice.say(outcome.line)
    return outcome


def _record(here: Here, now: Ready, job: Job, name: str) -> tuple[bytes, str | None, Outcome | None]:
    """The result's bytes and its kind, as the local server answers them now, and what stopped it, if
    anything did."""
    got = here.get(f"/results/{quote(job.record, safe='')}/preview?system={quote(here.system.name, safe='')}")
    if got.status == 404:
        return b"", None, Outcome(f"not sent  {name}: this result is no longer on this machine.", _log.REFUSED, "not_here")
    body = got.body if isinstance(got.body, dict) else {}
    if not got.ok and body.get("reason") == "no_names_key":
        needs = clean(now.key_env) if now.key_env else "the variable that holds their key"
        return b"", None, Outcome(f"not sent: tool names are keyed and {needs} is not set.", _log.WAITING, "no_names_key")
    if not got.ok or not isinstance(body.get("system"), dict):
        refused(got)
    if body["system"].get("id") != now.answer["system_id"]:
        return b"", None, Outcome(OTHER_ID, None)
    kind = body.get("kind") if isinstance(body.get("kind"), str) else None
    return got.raw, kind, _too_large(name) if len(got.raw) > RECORD_BYTES else None


def _too_large(name: str) -> Outcome:
    return Outcome(f"not sent  {name}: the record is too large to send.", _log.REFUSED, "too_large")


def _post(here: Here, now: Ready, raw: bytes, name: str, *, again: bool) -> Outcome:
    digest, after = hashlib.sha256(raw).hexdigest(), AGAIN if again else ""
    try:
        answer = _http.call(now.account["address"], "POST", "/results", client=here.voice.client, token=now.token, body=raw,
                            more={"Idempotency-Key": digest, "X-Poisson-Install": here.lab.install})
    except _http.CallFailed as failed:
        return Outcome(not_reached(failed) + after, _log.WAITING, "unreachable")
    if answer.status in (200, 201):
        return _received(answer, now, name, digest)
    if answer.status >= 500:
        return Outcome(UNAVAILABLE + after, _log.WAITING, "unavailable")
    return _refusal(here, now, answer, name)


UNAVAILABLE = "not sent: Poisson Cloud is not available right now."


def not_reached(failed: _http.CallFailed) -> str:
    return "not sent: Poisson Cloud could not be reached." + (f" {failed.note}" if failed.note else "")


def _unread(answer: _http.Answer, name: str) -> str:
    return f"not sent  {name}: Poisson Cloud answered in a way this version of the lab does not read (HTTP {answer.status})."


def _received(answer: _http.Answer, now: Ready, name: str, digest: str) -> Outcome:
    """Sent, where the receipt holds the digest of the very bytes that went."""
    doc = answer.doc if isinstance(answer.doc, dict) else {}
    if doc.get("schema") != _RECEIPT or not isinstance(doc.get("sha256"), str):
        return Outcome(_unread(answer, name), _log.REFUSED, "unread")
    if doc["sha256"] != digest:
        return Outcome(f"not sent  {name}: Poisson Cloud's copy does not match what was sent. Look at it on Poisson Cloud's data page.",
                       _log.FAILED, "digest")
    at = doc.get("received_at")
    return Outcome(f"sent      {name} to Poisson Cloud (team {slug(now.account['team'])})", _log.SENT,
                   received_at=clean(at) if isinstance(at, str) else None)


def _refusal(here: Here, now: Ready, answer: _http.Answer, name: str) -> Outcome:
    """An answer that took nothing. What the next result would meet too waits, and stops a pass; what is
    about this one result ends its turn alone, and so does an answer the lab cannot read."""
    doc = answer.doc if isinstance(answer.doc, dict) else {}
    status, error, reason = answer.status, doc.get("error"), doc.get("reason")
    # A sentence of the backend's is printed as it was given, and none of the lab's words go inside it.
    given = clean(doc["sentence"], SENTENCE) if isinstance(doc.get("sentence"), str) and doc["sentence"] else None

    def waits(why: str, line: str | None) -> Outcome:
        return Outcome(line or _unread(answer, name), _log.WAITING, why)

    if status == 401:
        return waits("signed_out", SIGNED_OUT)
    if status == 403:
        return waits("not_allowed", given)
    if status == 429:
        return waits("too_many_tries", given)
    if 300 <= status < 400:
        return waits("redirect", "not sent: Poisson Cloud answered with a redirect, which the lab does not follow.")
    if status == 400 and error == "unknown_field":
        return waits("older_cloud", "not sent: Poisson Cloud is older than this lab and does not take its records yet.")
    if status == 404 and error == "not_in_this_version":
        return waits("not_served", f"not sent: Poisson Cloud at {_address.shown(now.account['address'])} does not take results from this version of the lab.")
    if status == 409 and reason in ("sending_off", "billing_ended"):
        return waits(reason, given)
    if status == 409 and reason == "project_unknown":
        return waits(reason, f"{given or _unread(answer, name)}\n{an_admin_adds(here.system)}")
    if status == 413:
        return _too_large(name)
    if status == 409 and reason == "record_gone" and given is None:
        return Outcome(f"not sent  {name}: this result was deleted in Poisson Cloud, and the same copy is not taken again.", _log.REFUSED, "record_gone")
    if status == 409 and isinstance(reason, str) and reason and given is not None:
        return Outcome(f"{name}: {given}", _log.REFUSED, clean(reason))
    return Outcome(_unread(answer, name), _log.REFUSED, "unread")


def an_admin_adds(system: System) -> str:
    return f"An admin adds this system in Poisson Cloud with:\n{system.two_lines()}"


def _send(here: Here, now: Ready, todo: Iterable[Job], *, again: bool, quiet: bool = False) -> tuple[int, bool]:
    """Send these one after another, and say what stopped it. How many were sent, and whether every one
    had its turn. With `quiet` nothing is said where the person turned it off or signed out meanwhile."""
    done = 0
    try:
        for at, job in enumerate(todo):
            if at:
                _still(here, now)
            outcome = _one(here, now, job, again=again)
            done += outcome.sent
            if outcome.stops:
                return done, False
    except Missing as missing:
        if not quiet:
            here.voice.say(missing.line)
        return done, False
    except LabSaid as said:
        here.voice.say(said.line)
        return done, False
    return done, True


# --- the pass -------------------------------------------------------------------------------------


def send_waiting(here: Here, *, typed: bool = False) -> bool:
    """The pass: send what ended since the yes, 25 at most. By itself it says nothing where one of the
    three is missing; typed, it says which. Whether everything that waited was sent."""
    if not typed and not said_yes(here.system):
        return False
    try:
        now = ready(here)
        waiting = _waiting(here, now)
        if not waiting:
            if typed:
                here.voice.say(f"Nothing is waiting to be sent for {here.system.shown}. For older results, run poisson cloud send earlier.")
            return True
        done, whole = _send(here, now, waiting[:A_PASS], again=True, quiet=not typed)
        left = len(waiting) - A_PASS
        if whole and left > 0:
            here.voice.say(_more_wait(here.system.shown, left))
        return done == len(waiting)
    except Missing as missing:
        if typed:
            here.voice.say(missing.line)
    except LabSaid as said:
        here.voice.say(said.line)
    return False


def _more_wait(name: str, left: int) -> str:
    many, them = ("1 more result", "is waiting. It is") if left == 1 else (f"{left} more results", "are waiting. They are")
    return f"{many} of {name} {them} sent the next time the lab is used here, or now with poisson cloud send now."


def _waiting(here: Here, now: Ready) -> list[Job]:
    """What a pass takes, in its order: first what no lost connection has stopped yet, oldest first;
    then the rest, the one tried longest ago first. So one that always fails holds up none behind it."""
    tried = _log.Tried(_log.lines(now.account))
    todo = [job for job in _own(jobs(here), now) if _by_itself(job, now) and tried.outcome(job.record) in (None, _log.WAITING)]
    behind = [job for job in todo if tried.waits_for(job.record) in _log.CONNECTION]
    return [job for job in todo if job not in behind] + sorted(behind, key=lambda job: tried.place(job.record))


def _own(held: list[Job], now: Ready) -> list[Job]:
    """Those made under the system id the yes names."""
    return [job for job in held if job.system_id == now.answer["system_id"]]


# --- one by its name ------------------------------------------------------------------------------


def send_named(here: Here, name: str) -> bool:
    """Send the one result a person named, by its job's name or its own id, also where it was sent
    before. It is looked for among this system's jobs alone. Whether it was sent."""
    say = here.voice.say
    try:
        now = ready(here)
        job = next((one for one in jobs(here) if name in (one.name, one.record)), None)
        if job is None:
            say(f"poisson cloud send: no result named {clean(name)} that this machine made for {here.system.shown}.")
            return False
        if job.system_id != now.answer["system_id"]:
            say(f"poisson cloud send: {clean(name)} was made under another system id ({'no system id' if job.system_id is None else clean(job.system_id)}), "
                f"so it is not sent under {here.system.shown_id}.")
            return False
        return _one(here, now, job, again=False).sent
    except (Missing, LabSaid) as stop:
        say(stop.line)
        return False


# --- the offer of earlier results -----------------------------------------------------------------


def offer_earlier(here: Here, *, typed: bool = False) -> bool:
    """Offer what a pass leaves alone, and send it on a `y`. Straight after a yes it says nothing where
    there is nothing to offer; typed, it says why. `False` where what the person asked for was not
    done; a no is what they asked for."""
    say, name = here.voice.say, here.system.shown

    def otherwise(line: str) -> None:
        if typed:
            say(line)

    try:
        now = ready(here)
        found = _earlier(here, now)
        if not found:
            otherwise(f"This machine holds no earlier results of {name} to send.")
            return True
        held = _held(here, now, found)
        if isinstance(held, str):
            otherwise(held)
            return False
        todo = [job for job in found if job.record not in held]
        if not todo:
            otherwise(f"Poisson Cloud already holds every earlier result of {name} on this machine.")
            return True
        say(f"\n{_how_many(name, len(found), len(todo))}\nSee what one would send: poisson results preview NAME\n")
        yes = is_yes(here.voice.ask(_send_them(len(found), len(todo)) + ("" if typed else " This is asked once.") + " [y/N]"))
        _note_offered(here, now, yes)
        if not yes:
            say("Earlier results stay on this machine. Send them later with poisson cloud send earlier.")
            return True
        return _send_earlier(here, todo)
    except Missing as missing:
        otherwise(missing.line)
    except LabSaid as said:
        say(said.line)
    return False


def is_yes(typed: str | None) -> bool:
    return typed is not None and typed.strip().lower() in ("y", "yes")


def _how_many(name: str, many: int, left: int) -> str:
    if many == 1:
        return f"This machine holds 1 earlier result of {name}. Poisson Cloud does not hold it."
    return f"This machine holds {many} earlier results of {name}. Poisson Cloud holds {many - left or 'none'} of them."


def _send_them(many: int, left: int) -> str:
    if many == 1:
        return "Send it too?"
    return f"Send the {f'{many} earlier results' if left == many else 'other one' if left == 1 else f'other {left}'} too?"


def _earlier(here: Here, now: Ready) -> list[Job]:
    """Every result of this system id that was never sent and that no pass would take."""
    tried = _log.Tried(_log.lines(now.account))
    return [job for job in _own(jobs(here), now) if tried.outcome(job.record) in (_log.REFUSED, _log.FAILED)
            or (tried.outcome(job.record) != _log.SENT and not _by_itself(job, now))]


def _held(here: Here, now: Ready, found: list[Job]) -> set[str] | str:
    """Which of them Poisson Cloud holds already, or the line that says why it did not say."""
    ids, held = [job.record for job in found], set()
    for at in range(0, len(ids), IDS):
        try:
            answer = _http.call(now.account["address"], "POST", "/results/have", client=here.voice.client, token=now.token, body={"ids": ids[at:at + IDS]})
        except _http.CallFailed as failed:
            return not_reached(failed)
        if answer.status == 401:
            _keep.note_ended(now.account)
            return SIGNED_OUT
        have = answer.doc.get("have") if answer.status == 200 and isinstance(answer.doc, dict) and answer.doc.get("schema") == _HAVE else None
        if not isinstance(have, list):
            return UNAVAILABLE
        held.update(one for one in have if isinstance(one, str))
    return held


def _note_offered(here: Here, now: Ready, yes: bool) -> None:
    try:
        with _keep.held():
            _answers.offered(now.account, here.system, _answers.YES if yes else _answers.NO)
    except OSError:
        pass            # nothing is decided by it: the offer is made after a yes, or typed


def _send_earlier(here: Here, todo: list[Job]) -> bool:
    """The `y`: the three are looked at again first, since the question may have waited."""
    try:
        now = ready(here)
    except Missing as missing:
        here.voice.say(missing.line)
        return False
    done, _ = _send(here, now, todo, again=False)
    here.voice.say(f"sent {done} of {len(todo)}.")
    return done == len(todo)
