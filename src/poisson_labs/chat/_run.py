"""The run, as the chat shows it while it goes: one line, redrawn in place from the job's
own progress at most once a second, and the job's answer in its place when it ends.

The run belongs to the local server. The chat follows the newest job of its folder's system that
is queued or running: one it started at a plan's `y`, one started elsewhere (the dashboard, a
coding agent) while the chat waits at its prompt, or one already going when the chat opens.
Leaving the chat leaves the job running; the chat never stops a job but at the key handler here,
on a `y` read from the terminal at the stop question.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from poisson_labs.chat import _text as text
from poisson_labs.chat._screen import BLANK, Item, clean, rows

#: The least time between two reads of a job, and between two looks for a job in the job list.
EVERY = 1.0
LOOK_EVERY = 2.0
#: How long one read may take before the line waits for the next.
READ_SECONDS = 2.0
ENDED = ("done", "stopped", "failed")
GOING = ("queued", "running")
STOP_ASK = "stop the run? it keeps what finished. [y/N]"
STOPPED = "Stopped. {done} finished and are kept. There is no verdict."
STOPPED_AT_CAP = "Stopped at its cap of {cap}. {done} finished and are kept. There is no verdict."
REFUSED_CALL = "{said} {done} finished and are kept. There is no verdict."
FAILED = "The run failed. The last lines of its log are below."
NOT_THE_SYSTEMS = "{n} that were not the system's (rate limits, network), not counted as outcomes."
LOG_LINES = 20
#: A read of a job the server does not hold.
GONE: dict[str, Any] = {}


def _whole(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _money(value: Any) -> str | None:
    """A contract money string as written, with its `$` (a money string is shown as given)."""
    return f"${clean(value)}" if isinstance(value, str) and value else None


def _left(seconds: int) -> str:
    if seconds < 60:
        return "under a minute"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"about {minutes} min"
    return f"about {minutes // 60} h {minutes % 60} min"


def _conversations(done: int, total: int | None) -> str:
    if total is None:
        return f"{done} conversation{'' if done == 1 else 's'}"
    return f"{done} of {total} conversation{'' if total == 1 else 's'}"


def running_line(progress: Any) -> str:
    """The `running` line, without its word: `{done} of {N conversations}{spend} · about
    {eta} left`, `{spend}` only when something is priced. Every figure is the job's own."""
    held = progress if isinstance(progress, Mapping) else {}
    said = _conversations(_whole(held.get("episodes_done")) or 0, _whole(held.get("episodes_total")))
    spent, cap = _money(held.get("spent_usd")), _money(held.get("cap_usd"))
    if spent is not None:
        said += f" · {spent}" + (f" of {cap}" if cap is not None else "")
    eta = _whole(held.get("eta_s"))
    if eta:
        said += f" · {_left(eta)} left"
    return said


def failures_line(progress: Any) -> str | None:
    """The second line: failures that were not the system's, when there are any."""
    held = progress if isinstance(progress, Mapping) else {}
    failed = _whole(held.get("failed_not_agent"))
    if not failed:
        return None
    return NOT_THE_SYSTEMS.format(n=f"{failed} failure{'' if failed == 1 else 's'}")


def call_limit(job: Mapping[str, Any]) -> str | None:
    """What a finished job says of conversations stopped at the limit on their model calls."""
    return _said(job, "call_limit")


def notes(job: Mapping[str, Any]) -> list[str]:
    """What a finished job says of its results beside the result: how a first run's conversations
    ended, one by one, that conversations were stopped at the limit on their model calls, that a rule
    on a tool could not be read, and that the results only tell an answer from no answer."""
    return [said for said in (*of_its_run(job), _said(job, "any_answer")) if said is not None]


def of_its_run(job: Mapping[str, Any]) -> list[str]:
    """The notes that no answer about the run's results gives again."""
    result = job.get("result")
    each = result.get("each") if isinstance(result, Mapping) else None
    one_by_one = [clean(one) for one in each if isinstance(one, str)] if isinstance(each, list) else []
    return [*one_by_one, *(said for said in (call_limit(job), _said(job, "rule_unread")) if said is not None)]


def _said(job: Mapping[str, Any], key: str) -> str | None:
    result = job.get("result")
    said = result.get(key) if isinstance(result, Mapping) else None
    return clean(said) if isinstance(said, str) and said else None


def stopped_sentence(job: Mapping[str, Any]) -> str:
    """A stopped job's sentence: what finished is kept, and there is no verdict. A stop at the
    cap names the cap; one made by a call refused before it was sent, with the tally under the
    cap, says which call and what to set, and never that the cap was reached."""
    held = job.get("progress") if isinstance(job.get("progress"), Mapping) else {}
    done = _conversations(_whole(held.get("episodes_done")) or 0, _whole(held.get("episodes_total")))
    cap = _money(held.get("cap_usd"))
    if job.get("stop_reason") == "cap" and job.get("refused_call") is not None:
        from poisson_labs import words

        said = words.refused_call(job["refused_call"], held.get("cap_usd"))
        if said is not None:
            return REFUSED_CALL.format(said=clean(said), done=done)
    if job.get("stop_reason") == "cap" and cap is not None:
        return STOPPED_AT_CAP.format(cap=cap, done=done)
    return STOPPED.format(done=done)


class Runs:
    """The job the chat follows, and its line under what was printed."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.job: str | None = None
        self.progress: Any = None
        self.status: str | None = None
        #: What the demo's record said before the job, for the line that says it made its edit.
        self.demo: Any = None
        #: What is said under the job's `done` in place of the verdict's answer, when the chat
        #: that started it has its own answer for it (the first run's one conversation).
        self.after: Any = None
        self._read_at = 0.0
        self._looked_at = 0.0
        #: Jobs already followed to their end, and jobs that were going when the chat last looked.
        self._seen: set[str] = set()

    # --- the lab -------------------------------------------------------------------------------------

    def _lab(self) -> Any:
        if not self.session.system:
            return None
        try:
            from poisson_labs.server import client as lab_client

            return lab_client.find("chat")
        except Exception:  # noqa: BLE001 - the line never stops the chat
            return None

    def _read(self, lab: Any, name: str) -> Any:
        try:
            held = lab.get(f"/jobs/{quote(name, safe='')}", timeout=READ_SECONDS)
        except Exception:  # noqa: BLE001 - a read that fails is tried at the next second
            return None
        if held.status == 404:
            return GONE
        return held.body if held.ok and isinstance(held.body, dict) else None

    # --- what is followed ------------------------------------------------------------------------------

    def follow(self, name: Any, *, demo: Any = None, after: Any = None) -> None:
        """Follow a job this chat started: its line is drawn from the next read on. `after`,
        when given, is called with the lab once the job ends done, and what it prints stands
        under the job's `done` where the verdict's answer would."""
        if isinstance(name, str):
            self.job, self.progress, self.status, self.demo, self.after = name, None, "queued", demo, after
            self._read_at = 0.0
            self._seen.add(name)

    def look(self) -> bool:
        """Look for a job of this system that is queued or running, and follow the newest.
        Gives back whether one is now followed."""
        if self.job is not None:
            return True
        now = time.monotonic()
        if now - self._looked_at < LOOK_EVERY:
            return False
        self._looked_at = now
        lab = self._lab()
        if lab is None:
            return False
        try:
            listed = lab.get(f"/jobs?system={quote(str(self.session.system), safe='')}", timeout=READ_SECONDS)
        except Exception:  # noqa: BLE001
            return False
        items = listed.body.get("items") if listed.ok and isinstance(listed.body, dict) else None
        going = [one for one in items or [] if isinstance(one, dict) and one.get("status") in GOING
                 and isinstance(one.get("name"), str) and one["name"] not in self._seen]
        if not going:
            return False
        newest = going[0]
        self.job, self.progress, self.status, self.after = newest["name"], newest.get("progress"), newest.get("status"), None
        # On a demo system, what its record says now, for the line that says it made its edit.
        self.demo = self.session._demo_of(lab)
        self._seen.add(newest["name"])
        self._read_at = 0.0
        return True

    def tick(self) -> bool:
        """Read the followed job when a second has gone by since the last read; print its answer
        when it has ended. Gives back whether the line changed."""
        if self.job is None:
            return self.look()
        now = time.monotonic()
        if now - self._read_at < EVERY:
            return False
        self._read_at = now
        lab = self._lab()
        if lab is None:
            return False
        held = self._read(lab, self.job)
        if held is GONE:
            # The server holds no job of that name: there is nothing to follow.
            self.job, self.status, self.progress, self.demo, self.after = None, None, None, None, None
            return True
        if held is None:
            return False
        before = (self.status, self.progress)
        self.status, self.progress = held.get("status"), held.get("progress")
        if self.status in ENDED:
            self._ended(lab, held)
            return True
        return (self.status, self.progress) != before

    def rows(self) -> list[str]:
        """The rows drawn above the prompt while a job is followed: the running line, and the
        failures that were not the system's when there are any."""
        if self.job is None:
            return []
        word = "running" if self.status == "running" else "queued"
        out = [f"{word:<10}  {running_line(self.progress)}"]
        failures = failures_line(self.progress)
        if failures is not None:
            out.append(f"{'':<10}  {failures}")
        return out

    # --- the stop ---------------------------------------------------------------------------------------

    def interrupt(self) -> bool:
        """Ctrl-C while a job is followed: the stop question, asked once. Only a `y` read
        from the terminal there stops the job; anything else leaves it running. Gives back
        whether Ctrl-C was taken here."""
        session = self.session
        if self.job is None or session.out.script:
            return False
        lab = self._lab()
        if lab is None:
            return False
        # The one place the chat stops a job: the `y` read at the stop question.
        if session.out.ask(STOP_ASK):
            stopped = lab.post(f"/jobs/{quote(self.job, safe='')}/stop", lab.decided_by())
            if not stopped.ok:
                session.aside([Item(prefix=text.REFUSED.ljust(10) + "  ", text=clean(stopped.sentence()))])
            self._read_at = 0.0
            self.tick()
        return True

    # --- the end ----------------------------------------------------------------------------------------

    def _ended(self, lab: Any, job: Mapping[str, Any]) -> None:
        """The job's answer in place of its line."""
        name, demo, status, after = self.job, self.demo, job.get("status"), self.after
        self.job, self.progress, self.status, self.demo, self.after = None, None, None, None, None
        session = self.session
        items: list[Item] = []
        if status == "stopped":
            items.append(Item(prefix="stopped".ljust(10) + "  ", text=stopped_sentence(job)))
        elif status == "failed":
            items.append(Item(prefix="failed".ljust(10) + "  ", text=FAILED))
            items += self._log(lab, str(name))
        else:
            items.append(Item(prefix="done".ljust(10) + "  ", text=clean(str(name)), value=True))
            ran = self._ran(lab, job)
            if ran:
                items += rows("ran", [ran])
            items += [Item(prefix=" " * 12, text=one) for one in of_its_run(job)]
        failures = failures_line(job.get("progress"))
        if failures is not None:
            items.append(Item(prefix=" " * 12, text=failures))
        if status != "done":
            session.aside(items)
        elif after is not None:
            session.aside(items, after=lambda: after(lab))
        else:
            result = job.get("result")
            found = result.get("name") if isinstance(result, Mapping) else None
            session.aside(items, after=lambda: session.ended(lab, demo, job.get("kind"), found))
        session.send_results()

    def _ran(self, lab: Any, job: Mapping[str, Any]) -> str | None:
        """The command the job's run ran, as the plan that started it names it."""
        started = job.get("started")
        plan = started.get("plan") if isinstance(started, Mapping) else None
        if not isinstance(plan, str):
            return None
        try:
            held = lab.get(f"/plans/{quote(plan, safe='')}", timeout=READ_SECONDS)
        except Exception:  # noqa: BLE001 - the answer is printed without it
            return None
        ran = held.body.get("ran") if held.ok and isinstance(held.body, dict) else None
        return clean(ran) if isinstance(ran, str) and ran else None

    def _log(self, lab: Any, name: str) -> list[Item]:
        try:
            held = lab.get(f"/jobs/{quote(name, safe='')}/log", timeout=READ_SECONDS)
        except Exception:  # noqa: BLE001
            return []
        lines = held.body.get("items") if held.ok and isinstance(held.body, dict) else None
        out: list[Item] = []
        for one in (lines or [])[-LOG_LINES:]:
            if isinstance(one, dict) and isinstance(one.get("line"), str):
                out += rows("log", [one["line"]])
        return out


__all__ = ["BLANK", "Runs", "failures_line", "running_line", "stopped_sentence"]
