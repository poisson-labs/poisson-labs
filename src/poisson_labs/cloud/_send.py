"""Sending results: what may be sent, one result's send, the pass, and one by its name.

A client sends a system's result only while three things hold: it is signed in, the repo's
`[cloud] send` is on, and this machine's answer for this folder is yes. Every request that carries
anything of a system's goes through one gate (`_ask_cloud`), which reads all three again straight
before it, and the folder with them: first what the local server has to be waited for, and last this
machine's own files. What was given when a send began is what it goes on under: a no, another sign-in,
another folder at the same path, names written another way or a yes given again stops it.

A pass takes by itself only what ended while all of that held: the job's own record says that the
setting was on and which system id the file named when it ended, and it ended in a later second than
the yes and the sign-in. Everything else waits for the offer, or for its name.

What is sent is the local server's own answer for that result, byte for byte. It is said to be sent only
where Poisson Cloud answers with the digest of those bytes; every other answer is said as what it is, and
where the answer was lost after the request had left, that is what is said."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, NoReturn
from urllib.parse import quote

from poisson_labs.cloud import _address, _answers, _clock, _ctrl_c, _http, _keep, _log, _system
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
NOT_NOTED = "This could not be written to ~/.poisson/cloud."
OTHER_ID = "not sent: this repo's system id changed since you said yes. To send under the new id, run poisson cloud send on."
NO_LOG = "not sent: the send log in ~/.poisson/cloud cannot be written, so nothing was sent."
NOT_IN_LOG = "The send log in ~/.poisson/cloud could not be written, so this is not in it, and it may be sent again. Only one copy is kept."
#: Said after a pass alone: nothing else is followed by another try.
AGAIN = " It is tried again the next time the lab is used here."
AGAIN_ONE_COPY = AGAIN.removesuffix(".") + ", and only one copy is kept."

#: What is said of the first of the three things that does not hold, in the order they are looked at.
NOT_SIGNED_IN = "not sent: not signed in. Run poisson login."
SETTING_OFF = "not sent: [cloud] send is off in poisson.toml. poisson cloud send on turns sending on."
NO_YES = "not sent: you have not said yes on this machine. poisson cloud send on turns sending on."
#: And where it holds again, but is not what the send began with.
ANOTHER_SIGN_IN = "not sent: the sign-in on this machine changed meanwhile."
ANOTHER_YES = "not sent: sending was turned on again meanwhile."
OTHER_NAMES = "not sent: how tool names are written was changed in poisson.toml meanwhile."


class Missing(Exception):
    """One of the things sending needs does not hold; `line` is what is said of the first."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


class LabSaid(Exception):
    """The local server refused, or was not reached; `line` is what is said of it."""

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


@dataclass(frozen=True)
class Voice:
    """Where a send speaks: the client's word, what prints a text of one line or more, and what asks
    a question and gives the line typed, or `None` where the person left it. `struck` is whether Ctrl-C
    was typed, for a client that reads it as a key and gets no signal."""

    client: str
    say: Callable[[str], None]
    ask: Callable[[str], str | None]
    struck: Callable[[], bool] = lambda: False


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
    """All three hold: the sign-in, the yes, and how the setup file says names are written, with the
    variable that keyed names need."""

    account: dict[str, Any]
    token: str
    answer: dict[str, Any]
    names: tuple[str, Any]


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
    if setting(here)["send"] is not True:
        raise Missing(SETTING_OFF)
    answer, its = _yes(who[0], here.system), _system.of(here.system.folder)
    if its is None:
        raise Missing(NO_YES)
    return Ready(*who, answer, its.names)


def _yes(account: dict[str, Any], system: System) -> dict[str, Any]:
    answer = _answers.of(account, system)
    if answer is None or answer["send"] != _answers.YES:
        raise Missing(NO_YES)
    return answer


def _gate(here: Here, now: Ready) -> None:
    """Everything a send rests on, read again: the setting, the folder by its path, its number on disk,
    the name it is registered under, its system id and how it writes names, the sign-in and its team, and
    the yes. The local server is asked first, since it is waited for, and the files here are read last.
    Each has to be the one the send began with; `Missing` says the first that is not."""
    on = setting(here)["send"] is True
    system, account = _system.of(here.system.folder), _keep.account()
    if account is None or _keep.has_ended(account):
        raise Missing(NOT_SIGNED_IN)
    if account["token_check"] != now.account["token_check"]:
        raise Missing(ANOTHER_SIGN_IN)
    if not on or (system is not None and not system.send):
        raise Missing(SETTING_OFF)
    if system is None or (system.name, system.folder_id) != (here.system.name, here.system.folder_id):
        raise Missing(NO_YES)
    if system.id != now.answer["system_id"]:
        raise Missing(OTHER_ID)
    if not _answers.same(_yes(account, system), now.answer):
        raise Missing(ANOTHER_YES)
    if system.names != now.names:
        raise Missing(OTHER_NAMES)


def _ask_cloud(here: Here, now: Ready, path: str, **what: Any) -> _http.Answer:
    """The one way to Poisson Cloud for anything of a system's: the gate, and then the request, where no
    Ctrl-C came before it."""
    _gate(here, now)
    _or_stop(here)
    return _http.call(now.account["address"], "POST", path, client=here.voice.client, token=now.token, **what)


def _ended(now: Ready) -> str:
    """Poisson Cloud answered 401, which alone ends a sign-in here: that is written down, and this is said."""
    return SIGNED_OUT if _keep.note_ended(now.account) else f"{SIGNED_OUT} {NOT_NOTED}"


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
    it was not sent. Where the next result would meet the same, the pass stops, and also where this one
    could not be written down (`logged`)."""

    line: str
    word: str | None
    reason: str | None = None
    received_at: str | None = None
    logged: bool = True

    @property
    def sent(self) -> bool:
        return self.word == _log.SENT

    @property
    def stops(self) -> bool:
        return self.word is None or self.word == _log.WAITING or not self.logged


def _one(here: Here, now: Ready, job: Job, *, again: bool) -> Outcome:
    """Send one result, write down what became of it, and say so."""
    name = clean(job.name)
    raw, kind, outcome = _record(here, now, job, name)
    with _whole(here), _log.opened() as add:
        if outcome is None:
            outcome = Outcome(NO_LOG, None) if add is None else _post(here, now, raw, name, again=again)
        if outcome.word is not None:
            line = {"system_id": now.answer["system_id"], "record": job.record, "name": job.name, "kind": kind,
                    "sha256": hashlib.sha256(raw).hexdigest() if raw else None, "outcome": outcome.word, "reason": outcome.reason,
                    "received_at": outcome.received_at, "client": here.voice.client}
            if not (add is not None and add(now.account, line)) and (outcome.sent or outcome.reason == "no_answer"):
                outcome = replace(outcome, line=f"{outcome.line}\n{NOT_IN_LOG}", logged=False)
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
        needs = clean(now.names[1]) if isinstance(now.names[1], str) else "the variable that holds their key"
        return b"", None, Outcome(f"not sent: tool names are keyed and {needs} is not set.", _log.WAITING, "no_names_key")
    if not got.ok or not isinstance(body.get("system"), dict):
        refused(got)
    if body["system"].get("id") != now.answer["system_id"]:
        return b"", None, Outcome(OTHER_ID, None)
    if body.get("id") != job.record:
        return b"", None, Outcome(f"not sent  {name}: the lab's local server answered with another result.", None)
    kind = body.get("kind") if isinstance(body.get("kind"), str) else None
    return got.raw, kind, _too_large(name) if len(got.raw) > RECORD_BYTES else None


def _too_large(name: str) -> Outcome:
    return Outcome(f"not sent  {name}: the record is too large to send.", _log.REFUSED, "too_large")


def _post(here: Here, now: Ready, raw: bytes, name: str, *, again: bool) -> Outcome:
    digest, after = hashlib.sha256(raw).hexdigest(), AGAIN if again else ""
    try:
        answer = _ask_cloud(here, now, "/results", body=raw, more={"Idempotency-Key": digest, "X-Poisson-Install": here.lab.install})
    except _http.CallFailed as failed:
        if failed.sent:
            return Outcome(f"not known {name}: the connection ended before Poisson Cloud answered, so it may have been sent."
                           + (AGAIN_ONE_COPY if again else ""), _log.WAITING, "no_answer")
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
        return waits("signed_out", _ended(now))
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
        with _ctrl_c.guarded():
            for job in todo:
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


@contextmanager
def _whole(here: Here) -> Iterator[None]:
    """What is one thing to Ctrl-C: from the last look before a request to what is written down and said
    of its answer. One that comes meanwhile is taken before the request, or else at the end, whatever
    became of it."""
    _ctrl_c.shut()
    try:
        yield
    finally:
        _or_stop(here)
        _ctrl_c.open_again()


def _or_stop(here: Here) -> None:
    """Take the Ctrl-C that came until now: a signal that was noted, or a key."""
    if here.voice.struck() or _ctrl_c.struck():
        raise KeyboardInterrupt


# --- the pass -------------------------------------------------------------------------------------


def send_waiting(here: Here, *, typed: bool = False) -> bool:
    """The pass: send what ended since the yes, 25 at most. By itself it says nothing where one of the
    three is missing; typed, it says which. Whether everything that waited was sent."""
    if not typed and not said_yes(here.system):
        return False
    try:
        now = ready(here)
        waiting = _waiting(here, now)
        _or_stop(here)
        if not waiting:
            if typed:
                here.voice.say(f"Nothing is waiting to be sent for {here.system.shown}. For older results, run poisson cloud send earlier.")
            return True
        _, whole = _send(here, now, waiting[:A_PASS], again=True, quiet=not typed)
        # Another terminal may have sent some of them too: the log has what both did.
        tried = _log.Tried(_log.lines(now.account))
        became = [tried.outcome(job.record) for job in waiting]
        left = sum(one in (None, _log.WAITING) for one in became)
        if whole and left:
            here.voice.say(_more_wait(here.system.shown, left))
        return all(one == _log.SENT for one in became)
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


def takes(here: Here, account: dict[str, Any], answer: dict[str, Any], record: str) -> bool:
    """Whether a pass would try this record under this yes, by what the local server lists."""
    now = Ready(account, "", answer, here.system.names)
    return any(job.record == record for job in _waiting(here, now))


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
        return _send(here, now, [job], again=False)[0] == 1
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
        _or_stop(here)
        if isinstance(held, str):
            otherwise(held)
            return False
        todo = [job for job in found if job.record not in held]
        if not todo:
            otherwise(f"Poisson Cloud already holds every earlier result of {name} on this machine.")
            return True
        say(f"\n{_how_many(name, len(found), len(todo))}\nSee what one would send: poisson results preview NAME\n")
        if not is_yes(here.voice.ask(_send_them(len(found), len(todo)) + ("" if typed else " This is asked once.") + " [y/N]")):
            _note_offered(now, _answers.NO)
            say("Earlier results stay on this machine. Send them later with poisson cloud send earlier.")
            return True
        return _send_earlier(here, now, todo)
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
            answer = _ask_cloud(here, now, "/results/have", body={"ids": ids[at:at + IDS]})
        except _http.CallFailed as failed:
            return UNAVAILABLE if failed.sent else not_reached(failed)
        if answer.status == 401:
            return _ended(now)
        have = answer.doc.get("have") if answer.status == 200 and isinstance(answer.doc, dict) and answer.doc.get("schema") == _HAVE else None
        if not isinstance(have, list):
            return UNAVAILABLE
        held.update(one for one in have if isinstance(one, str))
    return held


def _note_offered(now: Ready, answer: str) -> None:
    try:
        with _keep.held():
            if _keep.still(now.account):
                _answers.offered(now.answer, answer)
    except OSError:
        pass            # nothing is decided by it: the offer is made after a yes, or typed


def _send_earlier(here: Here, now: Ready, todo: list[Job]) -> bool:
    """The `y`: it was said to what the question named, so it is good while all of that stands."""
    try:
        _gate(here, now)
    except Missing as missing:
        here.voice.say(missing.line)
        return False
    _note_offered(now, _answers.YES)
    done, _ = _send(here, now, todo, again=False)
    here.voice.say(f"sent {done} of {len(todo)}.")
    return done == len(todo)
