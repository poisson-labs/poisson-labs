"""`poisson github run`: the workflow's one step on the team's own runner.

It reads GitHub's event and makes a check of a pull request's head commit, or a baseline. Nothing
is planned or started unless GitHub confirms that this workflow run is real and in progress.
The caps are read from the base branch's copy of the workflow file, never the pull request's own
and never the process's environment. A plan is started only when its estimate is inside both
caps, and only the plan this invocation made. What reaches the pull request is a commit status,
the run's summary and a result file.

Exit codes: 0 when every system got its final status, whatever its state; 1 when any
ended in `error` or its final status could not be posted; 2 when it refused to run at all.
"""

from __future__ import annotations

import json
import os
import shlex
import signal
import sys
import threading
import time
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from poisson_labs import __version__
from poisson_labs import _scored as scored
from poisson_labs import result_file as results
from poisson_labs import scenario_files
from poisson_labs import words

from . import _git as g
from . import _hub as hub
from . import _lab as labs
from . import _workflow as workflow

NOT_A_RUN = "This command runs inside the Poisson workflow on your runner."
REQUIRED = ("GITHUB_REPOSITORY", "GITHUB_RUN_ID", "GITHUB_EVENT_NAME", "GITHUB_EVENT_PATH", "GITHUB_API_URL", "GITHUB_TOKEN")
POLL_SECONDS = 10.0
#: How many looks at a job in a row may bring no job, or one in a status the server does not
#: have, before the check gives it up: about two minutes. A server that is busy, or cannot read a
#: file for a moment, is back well before that, and giving up sooner would throw away a run that is
#: being paid for. One good answer starts the count again. A 404 is not asked again: the server has
#: no such job, and will have none.
POLL_TRIES = 12
CONTRACT = "1.1"
SETUP = "poisson.toml"
NO_SERVER = "The lab's local server could not be reached or started on this runner."
NO_NAMES = "git could not list the files this pull request changes, so nothing was simulated."
JOB_GONE = "The lab's server no longer has the job this run started, so its result cannot be read."
JOB_SILENT = f"The lab's server gave no answer about the job this run started, asked {POLL_TRIES} times in a row."
ENDED = ("done", "stopped", "failed")
GOING_ON = ("queued", "running")
#: How long the command waits for a job it asked to stop: as long as the server's own stop may
#: take. The server interrupts the job's tools, waits `SERVER_PATIENCE` seconds for them, then
#: kills them and writes the job's end. A shorter wait here would report a job still running.
SERVER_PATIENCE = 15.0
STOP_WAIT = SERVER_PATIENCE + 15.0


class Refusal(Exception):
    """The command runs nothing: one line, exit 2."""


@dataclass
class Event:
    name: str
    kind: str                     # check | baseline
    head: str                     # the commit simulated
    run_sha: str                  # the commit GitHub's run must name
    number: int | None = None
    branch: str | None = None
    base_sha: str | None = None
    base_ref: str | None = None
    fork: bool = False
    by_hand: bool = False


@dataclass
class Ending:
    reason: str | None
    state: str
    description: str
    log_line: str | None = None
    refusal: str | None = None


@dataclass
class System:
    folder: str                   # as POISSON_SYSTEMS names it
    path: Path
    slug: str
    files: dict[str, bytes] = field(default_factory=dict)
    report: dict[str, Any] = field(default_factory=dict)
    comparison_name: str | None = None


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


# --- money ------------------------------------------------------------------------------------------


def _money(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        held = Decimal(str(value))
    except InvalidOperation:
        return None
    return held if held.is_finite() and held >= 0 else None


def _text(amount: Decimal) -> str:
    return format(amount, "f")


def _read(said: Any, last: Mapping[str, Any]) -> dict[str, Any]:
    """A job as the server's newest answer gives it, with what that answer leaves out kept from
    `last`: its name, which is the one it was started under, its status, its cap and its counts.
    What an earlier answer said it had spent is kept too, but never as what an ended job spent: it
    then stands beside, under `spent_by_then`. An answer in a status the server does not have is
    not read."""
    said = said if isinstance(said, dict) and said.get("status", "queued") in (*GOING_ON, *ENDED, None) else {}
    held = {**last, **said, "name": last.get("name") or said.get("name")}
    if not isinstance(said.get("status"), str):
        held["status"] = last.get("status")
    before, now = (one if isinstance(one, dict) else {} for one in (last.get("progress"), said.get("progress")))
    progress = {**before, **{key: value for key, value in now.items() if value is not None}}
    if _money(now.get("cap_usd")) is None:
        progress["cap_usd"] = before.get("cap_usd")
    if _money(now.get("spent_usd")) is None:
        progress.pop("spent_usd", None)
        by_then = before.get("spent_usd") or before.get("spent_by_then")
        if by_then is not None:
            progress["spent_by_then" if held["status"] in ENDED else "spent_usd"] = by_then
    return {**held, "progress": progress}


def _counted(job: Mapping[str, Any]) -> Decimal:
    """What a job counts for in the month: what it spent, once it has ended and its record says so.
    Until then its cap, or what it is known to have spent where that is more."""
    progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
    spent = _money(progress.get("spent_usd"))
    if job.get("status") in ENDED and spent is not None:
        return spent
    return max(_money(progress.get("cap_usd")) or Decimal(0), spent or Decimal(0), _money(progress.get("spent_by_then")) or Decimal(0))


def _spent(progress: Mapping[str, Any]) -> Any:
    """The spend a stopped job's line gives: its own, or the last one read before it stopped."""
    return progress.get("spent_usd") or progress.get("spent_by_then") or "0"


def result_says(job: Mapping[str, Any], note: str) -> str | None:
    """What a finished job says of its results beside them, for the summary: `call_limit`, that
    conversations were stopped at the limit on their model calls, `rule_unread`, that a rule on a tool
    could not be read, or `any_answer`, that the results only tell an answer from no answer. `None` when it says nothing of that."""
    result = job.get("result")
    said = result.get(note) if isinstance(result, dict) else None
    return said if isinstance(said, str) and said else None


def _not_run(reason: str, measuring_spent: Decimal | None, **fields: Any) -> str:
    """The status of a job not started for what it may cost: the fixed line, which says that
    nothing was spent, or the one that says what a first baseline's measuring spent before it."""
    if measuring_spent is None:
        return words.status_note(reason, **fields)
    return words._status.after_measuring(reason, spent=measuring_spent, **fields)


def _when(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        held = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return held.astimezone(UTC) if held.tzinfo else held.replace(tzinfo=UTC)


# --- the event --------------------------------------------------------------------------------------


def _event(env: dict[str, str], doc: dict[str, Any], root: Path) -> Event:
    name = env["GITHUB_EVENT_NAME"]
    if name == "pull_request":
        pr = doc.get("pull_request") if isinstance(doc.get("pull_request"), dict) else {}
        head, base = pr.get("head") or {}, pr.get("base") or {}
        head_repo = ((head.get("repo") or {}).get("full_name")) if isinstance(head.get("repo"), dict) else None
        base_repo = ((base.get("repo") or {}).get("full_name")) if isinstance(base.get("repo"), dict) else None
        sha = head.get("sha")
        if not isinstance(sha, str) or not isinstance(base.get("sha"), str):
            raise Refusal("This pull_request event names no head and base commit.")
        number = doc.get("number") if isinstance(doc.get("number"), int) else pr.get("number")
        return Event(name, "check", sha, sha, number=number if isinstance(number, int) else None, branch=head.get("ref"),
                     base_sha=base["sha"], base_ref=base.get("ref"), fork=head_repo is None or head_repo != (base_repo or env["GITHUB_REPOSITORY"]))
    sha = env.get("GITHUB_SHA") or ""
    if name == "workflow_dispatch":
        inputs = doc.get("inputs") if isinstance(doc.get("inputs"), dict) else {}
        run = inputs.get("run") or "check"
        if run == "baseline":
            return Event(name, "baseline", sha, sha, by_hand=True)
        if run == "check":
            given = str(inputs.get("pr") or "").strip()
            if not given.isdigit() or int(given) <= 0:
                raise Refusal("A check started by hand needs the pull request's number: Run workflow with pr set.")
            return Event(name, "check", "", sha, number=int(given), by_hand=True)
        raise Refusal("poisson github run makes a check or a baseline, nothing else.")
    if name == "push":
        default = ((doc.get("repository") or {}).get("default_branch")) if isinstance(doc.get("repository"), dict) else None
        after = doc.get("after") if isinstance(doc.get("after"), str) else sha
        if not default or doc.get("ref") != f"refs/heads/{default}":
            raise Refusal("A push makes a baseline only on the default branch.")
        copy = g.show(root, after, workflow.PATH)
        settings = workflow.read(copy) if copy is not None else None
        if settings is None or not settings.on_push:
            raise Refusal("This push makes no baseline: poisson.yml on this commit does not say POISSON_BASELINE_ON_PUSH: \"yes\".")
        return Event(name, "baseline", after, after)
    raise Refusal(f"poisson github run makes nothing for a {name} event.")


def _confirmed(env: dict[str, str], event: Event) -> bool:
    """GitHub answers for this run, with this token, that it is in progress, of this repository,
    for this event, and names the commit being checked."""
    run = hub.run(env["GITHUB_REPOSITORY"], env["GITHUB_RUN_ID"])
    if run is None:
        return False
    repository = run.get("repository") if isinstance(run.get("repository"), dict) else {}
    return (run.get("status") == "in_progress" and repository.get("full_name") == env["GITHUB_REPOSITORY"]
            and run.get("event") == event.name and bool(event.run_sha) and run.get("head_sha") == event.run_sha)


# --- the command ------------------------------------------------------------------------------------


def main(args: list[str]) -> int:
    if args:
        _say("poisson github run takes no argument. usage: poisson github run")
        return 2
    env = dict(os.environ)
    if env.get("GITHUB_ACTIONS") != "true" or any(not env.get(name) for name in REQUIRED):
        _say(NOT_A_RUN)
        return 2
    try:
        doc = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        _say(NOT_A_RUN)
        return 2
    here = Path(os.getcwd())
    root = g.root(here) or here
    try:
        event = _event(env, doc if isinstance(doc, dict) else {}, root)
    except Refusal as refusal:
        _say(str(refusal))
        return 2
    if not _confirmed(env, event):
        _say(NOT_A_RUN)
        return 2
    if event.kind == "check" and event.by_hand:
        pull = hub.pull(env["GITHUB_REPOSITORY"], event.number or 0)
        head, base = (pull or {}).get("head") or {}, (pull or {}).get("base") or {}
        if not isinstance(head.get("sha"), str) or not isinstance(base.get("sha"), str):
            _say("GitHub does not know that pull request, so nothing was checked.")
            return 2
        event.head, event.branch, event.base_sha, event.base_ref = head["sha"], head.get("ref"), base["sha"], base.get("ref")
        # A check started by hand is checked, fork or not. A person pressed Run workflow, so a
        # maintainer asked for it.
        event.fork = False
    return Run(env, event, root).run()


def missing_key(lab: Any, slug: str) -> str | None:
    """The first key the keys list names missing for this system, or `None`. The list is asked
    for the one system the check runs, so a key that only another system's folder holds is not
    taken for found here. A server from before the list took a system refuses the field, and is
    asked for the plain list. The plan made next keeps its own key check either way."""
    keys = lab.get("/keys", query={"system": slug})
    if not keys.ok:
        keys = lab.get("/keys")
    if not keys.ok or not isinstance(keys.json, dict):
        return None
    for key in keys.json.get("keys") or []:
        if isinstance(key, dict) and key.get("found") is False and isinstance(key.get("name"), str):
            return key["name"]
    return None


class Run:
    def __init__(self, env: dict[str, str], event: Event, root: Path) -> None:
        self.env, self.event, self.root = env, event, root
        self.repo = env["GITHUB_REPOSITORY"]
        self.server_url = env.get("GITHUB_SERVER_URL") or "https://github.com"
        self.run_id, self.attempt = env["GITHUB_RUN_ID"], env.get("GITHUB_RUN_ATTEMPT") or "1"
        self.target_url = f"{self.server_url.rstrip('/')}/{self.repo}/actions/runs/{self.run_id}/attempts/{self.attempt}"
        self.lab: labs.Lab | None = None
        self.settings: workflow.Settings | None = None
        self.failed = False
        self.interrupted = threading.Event()
        self.month_spent = Decimal(0)

    # ---- the frame of every ending

    def context(self, slug: str) -> str:
        return f"poisson / {slug}" + (" / baseline" if self.event.kind == "baseline" else "")

    def post(self, system: System, state: str, description: str) -> bool:
        return hub.post_status(self.repo, self.event.head, state=state, description=description[: words._status.LIMIT],
                               context=self.context(system.slug), target_url=self.target_url)

    def note(self, system: System, reason: str, **slots: Any) -> bool:
        return self.post(system, words._status.state_of(reason), words.status_note(reason, **slots))

    def end(self, system: System, ending: Ending) -> None:
        """Post the final status, write the summary and the result, for one system."""
        posted = self.post(system, ending.state, ending.description)
        if not posted or ending.state == "error":
            self.failed = True
        report = {**system.report, "system": system.slug, "kind": self.event.kind, "posted": posted, "log_line": ending.log_line,
                  "refusal": ending.refusal, "ending": {"state": ending.state, "description": ending.description, "reason": ending.reason},
                  "started": {"event": self.event.name, "run": self.run_id, "attempt": self.attempt},
                  "text": bool(self.settings and self.settings.text and system.comparison_name and ending.reason is None)}
        text = words.summary(report)
        summary_file = self.env.get("GITHUB_STEP_SUMMARY")
        if summary_file:
            try:
                with open(summary_file, "a", encoding="utf-8") as out:
                    out.write(text + "\n")
            except OSError:
                pass
        temp = self.env.get("RUNNER_TEMP")
        if temp:
            files = {**system.files, "summary.md": text.encode("utf-8")}
            manifest = {"schema": results.SCHEMA, "made_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "lab_version": __version__,
                        "contract": CONTRACT, "system": {"slug": system.slug, "name": system.slug},
                        "comparison": system.comparison_name,
                        "status": {"state": ending.state, "description": ending.description, "reason": ending.reason},
                        "pr": self.pr_record(), "run": {"event": self.event.name, "id": _int(self.run_id), "attempt": _int(self.attempt)},
                        "started_by": "action", "text": bool(report["text"])}
            try:
                results.write(Path(temp) / "poisson-result" / system.slug, files, manifest)
            except (OSError, ValueError):
                pass

    def pull_request(self) -> dict[str, Any] | None:
        """What a check's job is told of its pull request, for its result record: six keys, and
        `None` for a baseline."""
        e = self.event
        if e.kind != "check" or e.number is None:
            return None
        return {"number": e.number, "branch": e.branch or None, "commit": e.head or None, "base_branch": e.base_ref or None,
                "base_commit": e.base_sha or None, "url": f"{self.server_url.rstrip('/')}/{self.repo}/pull/{e.number}"}

    def pr_record(self) -> dict[str, Any] | None:
        """The result file's `pr`: the pull request's number, branch and commits, and the merge
        base."""
        e = self.event
        if e.kind != "check" or e.number is None:
            return None
        merge = g.merge_base(self.root, e.base_sha, e.head) if e.base_sha and e.head else None
        return {"number": e.number, "branch": e.branch, "commit": e.head, "base_branch": e.base_ref, "base_commit": e.base_sha,
                "merge_base": merge}

    # ---- the systems before they are registered

    def named(self, folders: tuple[str, ...]) -> list[System]:
        out = []
        for folder in folders:
            path = Path(os.path.normpath(self.root / folder))
            slug = None
            try:
                doc = tomllib.loads((path / SETUP).read_text(encoding="utf-8"))
                held = (doc.get("system") or {}).get("name") if isinstance(doc.get("system"), dict) else None
                slug = held if isinstance(held, str) and held else None
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
                pass
            out.append(System(folder, path, slug or (path.name or "system")))
        return out

    def process_systems(self) -> list[System]:
        held = self.env.get("POISSON_SYSTEMS") or "."
        return self.named(tuple(one for one in held.split(":") if one) or (".",))

    def all_end(self, systems: list[System], ending: Ending) -> int:
        for system in systems:
            self.end(system, ending)
        return 1 if self.failed else 0

    # ---- the run

    def run(self) -> int:
        e = self.event
        if self.env.get("RUNNER_ENVIRONMENT") != "self-hosted":
            reason = "hosted_runner"
            return self.all_end(self.process_systems(), Ending(reason, "pending", words.status_note(reason)))
        copy_at = e.base_sha if e.kind == "check" else e.head
        copy = g.show(self.root, copy_at, workflow.PATH) if copy_at else None
        if copy is None:
            reason = "not_on_base" if e.kind == "check" else "settings_not_read"
            return self.all_end(self.process_systems(), Ending(reason, "pending", words.status_note(reason)))
        self.settings = workflow.read(copy)
        if self.settings is None:
            return self.all_end(self.process_systems(), Ending("settings_not_read", "pending", words.status_note("settings_not_read")))
        systems = self.named(self.settings.systems)
        head = g.text(self.root, "rev-parse", "HEAD")
        if head != e.head or not g.as_committed(self.root, [system.path for system in systems]):
            return self.all_end(systems, Ending("wrong_commit", "error", words.status_note("wrong_commit")))
        try:
            self.lab = labs.connect()
        except labs.Unreachable:
            return self.all_end(systems, Ending(None, "error", words._status.did_not_finish(NO_SERVER), refusal=NO_SERVER))
        previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)}
        for sig in previous:
            signal.signal(sig, self._interrupt)
        try:
            for system in systems:
                if self.interrupted.is_set():
                    break
                try:
                    self.system(system)
                except labs.Unreachable:
                    self.end(system, Ending(None, "error", words._status.did_not_finish(NO_SERVER), refusal=NO_SERVER))
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            self.lab.close()
        return 1 if self.failed else 0

    def _interrupt(self, signum: int, frame: Any) -> None:
        self.interrupted.set()

    def system(self, system: System) -> None:
        e, lab, settings = self.event, self.lab, self.settings
        assert lab is not None and settings is not None
        made = lab.post("/systems", {"dir": str(system.path)})
        if not made.ok:
            sentence = made.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        record = made.json if isinstance(made.json, dict) else {}
        system.slug = record.get("name") if isinstance(record.get("name"), str) else system.slug
        slug = labs.q(system.slug)
        report = system.report
        scenarios: list[str] | None = None

        if e.kind == "check":
            self.note(system, "starting")
            if e.fork:
                self.end(system, Ending("fork", "pending", words.status_note("fork")))
                return
            merge = g.merge_base(self.root, e.base_sha or "", e.head)
            if merge is None:
                sentence = "The base and the head of this pull request have no commit in common in this checkout."
                self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
                return
            asked = lab.post(f"/systems/{slug}/downstream", {"ask": "pull_request", "base": merge, "head": e.head})
            if not asked.ok:
                sentence = asked.sentence()
                self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
                return
            envelope = (asked.json or {}).get("downstream")
            outcomes = self.downstream(system, asked.json or {}, envelope)
            report.update(head=e.head[:7])
            names = g.changed(self.root, merge, e.head)
            if names is None:
                # Whether the setup is the baseline's is read from this list, so nothing is planned.
                self.end(system, Ending(None, "error", words._status.did_not_finish(NO_NAMES), refusal=NO_NAMES))
                return
            report["edits_workflow"] = workflow.PATH in names
            if self.setup_changed(system, names):
                self.end(system, Ending("setup_changed", "pending", words.status_note("setup_changed")))
                return
            found = lab.get(f"/systems/{slug}/baseline")
            if not found.ok:
                if found.status == 404:
                    self.end(system, Ending("no_baseline", "pending", words.status_note("no_baseline")))
                else:
                    sentence = found.sentence()
                    self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
                return
            run = (found.json or {}).get("run") if isinstance(found.json, dict) else None
            commit = run.get("commit") if isinstance(run, dict) else None
            sha = commit.get("sha") if isinstance(commit, dict) else None
            if not isinstance(sha, str) or commit.get("dirty") is not False or not g.is_ancestor(self.root, sha, merge):
                self.end(system, Ending("baseline_not_on_branch", "pending", words.status_note("baseline_not_on_branch")))
                return
            report["baseline"] = {"name": run.get("name"), "commit": sha[:7]}
            self.baseline_line(system, found)
            if sha != merge:
                report["behind"] = g.count_between(self.root, sha, merge)
            whole = outcomes["whole"]
            not_run: list[tuple[str, str]] = []
            if settings.scenarios == "all" or not whole:
                scenarios = None
            else:
                scenarios = [name for name, outcome in outcomes["scenarios"] if outcome in ("reached", "unknown")]
                not_run = [(name, outcome) for name, outcome in outcomes["scenarios"] if outcome not in ("reached", "unknown")]
                if not scenarios:
                    seen = outcomes["not_seen"]
                    note = words.status_note("reaches_none") if seen is None else \
                        words.status_note("none_seen", conversations=seen["conversations"], days=words._plan.days(seen))
                    self.end(system, Ending("reaches_none", "success", note))
                    return
            report["not_run"], report["not_seen"] = not_run, outcomes["not_seen"]
        missing = missing_key(lab, slug)
        if missing is not None:
            self.end(system, Ending("no_key", "pending", words.status_note("no_key", variable=missing)))
            return
        # What is left of this month, by the server's clock.
        jobs, now = lab.items("/jobs")
        now = now or datetime.now(UTC)
        spent = Decimal(0)
        for job in jobs:
            started = job.get("started") if isinstance(job, dict) else None
            if not isinstance(started, dict) or started.get("client") != "action":
                continue
            at = _when(started.get("at"))
            if at is None or (at.year, at.month) != (now.year, now.month):
                continue
            # A job that may yet spend counts at its cap. One that has ended counts at what it
            # spent, which the server writes for every job it ends ("0" for one that made no
            # call); a record with no spend at all is counted at its cap, never at nothing.
            spent += _counted(job)
        self.month_spent = spent
        left = max(Decimal(0), settings.month - spent)
        report["month"] = {"spent": spent, "cap": settings.month_text}
        if left <= 0:
            # Nothing is left of the month: no plan is made, and no cap of nothing is sent.
            self.over_month(system, None, left)
            return
        # What the run may still spend of its own cap: all of it, until a first baseline measures.
        run_left = settings.cap
        cap = settings.cap_text if settings.cap <= left else _text(left)
        body: dict[str, Any] = {"kind": "compare" if e.kind == "check" else "baseline", "where": "this_machine", "cap_usd": cap}
        if e.kind == "check":
            body["arm"] = {"kind": "working_tree"}
            if scenarios is not None:
                body["scenarios"] = scenarios
            else:
                # Every scenario, said as such: with neither, a plan is of those the baseline ran.
                body["all"] = True
        planned = lab.post(f"/systems/{slug}/plans", body)
        if not planned.ok:
            sentence = planned.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        plan = planned.json if isinstance(planned.json, dict) else {}
        report["ran"] = [line for line in (plan.get("ran"),) if isinstance(line, str)]
        told = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
        measuring_spent: Decimal | None = None       # what a first baseline's measuring spent, once it has
        if e.kind == "baseline" and told.get("reason") == "not_measured" and isinstance(told.get("next"), dict) and left > 0:
            # A runner's first baseline has nothing measured: the smoke the plan names measures
            # it, once, under this run's cap and counted in the month; then it is planned again.
            # The two are one run and share its cap: the baseline's is what the smoke left of it,
            # or what is left of the month where that is less.
            measuring_spent = self.measure_first(system, dict(told["next"]), cap, left)
            if measuring_spent is None:
                return
            spent += measuring_spent
            self.month_spent = spent
            left = max(Decimal(0), settings.month - spent)
            run_left = max(Decimal(0), settings.cap - measuring_spent)
            report["month"] = {"spent": spent, "cap": settings.month_text}
            # As above, no plan is made with nothing left, and no cap of nothing is sent.
            if run_left <= 0:
                self.end(system, Ending("over_cap", "pending", _not_run("over_cap", measuring_spent, cap=settings.cap_text)))
                return
            if left <= 0:
                self.over_month(system, None, left, measuring_spent)
                return
            cap = _text(min(run_left, left))
            body["cap_usd"] = cap
            planned = lab.post(f"/systems/{slug}/plans", body)
            if not planned.ok:
                sentence = planned.sentence()
                self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
                return
            plan = planned.json if isinstance(planned.json, dict) else {}
            report["ran"] = [*report["ran"], *(line for line in (plan.get("ran"),) if isinstance(line, str))]
            told = plan.get("not_ready") if isinstance(plan.get("not_ready"), dict) else {}
        # A plan held back only for its estimate being above its cap goes on to the two notes
        # below, which say which cap it was: the workflow's own or what is left of the month's.
        if plan.get("ready") is not True and told.get("reason") != "over_cap":
            sentence = told.get("line") if told.get("reason") == "prove_refused" and isinstance(told.get("line"), str) else told.get("sentence")
            if e.kind == "check" and scored.of_scoring(sentence):
                # No verdict stands on two ways of scoring, and nothing is wrong with the change.
                self.end(system, Ending("scoring_changed", "pending", words.status_note("scoring_changed"), refusal=sentence))
                return
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        estimate = _money(plan.get("estimate_usd"))
        if estimate is None:
            self.end(system, Ending("no_estimate", "pending", _not_run("no_estimate", measuring_spent)))
            return
        if estimate > run_left:
            self.end(system, Ending("over_cap", "pending", _not_run(
                "over_cap", measuring_spent, estimate=plan["estimate_usd"], left=run_left, cap=settings.cap_text)))
            return
        if estimate > left:
            self.over_month(system, plan["estimate_usd"], left, measuring_spent)
            return
        episodes = plan.get("episodes") if isinstance(plan.get("episodes"), int) else 0
        covers = plan.get("covers") if isinstance(plan.get("covers"), list) else []
        plan_cap = plan.get("cap_usd") if isinstance(plan.get("cap_usd"), str) else cap
        if e.kind == "check":
            self.post(system, "pending", words.status_note("running", conversations=episodes, scenarios=len(covers), cap=plan_cap))
        else:
            self.post(system, "pending", words._status.baseline_running(episodes, plan_cap))
        key = f"poisson-github-{system.slug}-{self.run_id}-{self.attempt}"
        # The server holds the month's cap too: it counts what is running at its cap, under its
        # own lock, so two checks started together cannot both fit the same month.
        pull = self.pull_request()
        started = lab.post(f"/plans/{labs.q(plan.get('name') or '')}/start",
                           {"month_cap_usd": settings.month_text, **({} if pull is None else {"pr": pull})}, key=key)
        if not started.ok and started.reason() == "over_month_cap":
            self.over_month(system, plan["estimate_usd"], left, measuring_spent)
            return
        if not started.ok or not isinstance(started.json, dict):
            sentence = started.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        queued = self.started(started.json, plan, plan_cap)
        try:
            job = self.watch(system, queued)
        except BaseException:
            # Every way this command ends before its job does stops the job: a poll that
            # fails, an error nobody expected, a signal that came as an exception.
            self.stop(queued)
            raise
        if job is None:
            return
        progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
        status = job.get("status")
        if status == "failed":
            log, _ = lab.items(f"/jobs/{labs.q(job.get('name') or '')}/log")
            last = log[-1].get("line") if log and isinstance(log[-1], dict) else None
            self.end(system, Ending(None, "error", words._status.did_not_finish(None), log_line=last if isinstance(last, str) else None))
            return
        if status == "stopped":
            done, total = progress.get("episodes_done"), progress.get("episodes_total")
            if job.get("stop_reason") == "cap":
                self.end(system, Ending("stopped_cap", "pending", words.status_note(
                    "stopped_cap", done=done or 0, conversations=total or 0, spent=_spent(progress),
                    cap=progress.get("cap_usd") or plan_cap)))
            else:
                self.end(system, Ending("stopped", "pending", words.status_note("stopped", done=done or 0, conversations=total or 0)))
            return
        if e.kind == "baseline":
            # `success` is GitHub's word for "the baseline finished", and its line is the words
            # layer's resolved line, read from the baseline's own Prove document (the baseline
            # call, `GET /systems/{system}/baseline`): Prove 0.6.0's count of conversations that
            # ended in a success, of those kept. Where the document gives no count the line is
            # left empty, never filled in.
            line = self.baseline_line(system, lab.get(f"/systems/{slug}/baseline"))
            for note in ("call_limit", "rule_unread", "any_answer"):
                system.report[note] = result_says(job, note)
            self.end(system, Ending(None, "success", words._status.measured_first(line) if measuring_spent is not None else line))
            return
        self.read(system, job, plan)

    def measure_first(self, system: System, body: dict[str, Any], cap: str, left: Decimal) -> Decimal | None:
        """Plan the measuring smoke a first baseline names, start it and follow it to its end.
        `left` is what is left of the month before it. What it spent, or `None` when the step has
        ended (the smoke was refused, failed or stopped), with that ending posted."""
        lab, settings = self.lab, self.settings
        assert lab is not None and settings is not None
        body.update(where="this_machine", cap_usd=cap)
        planned = lab.post(f"/systems/{labs.q(system.slug)}/plans", body)
        plan = planned.json if planned.ok and isinstance(planned.json, dict) else None
        if plan is None or plan.get("ready") is not True:
            told = (plan or {}).get("not_ready") if isinstance((plan or {}).get("not_ready"), dict) else {}
            sentence = told.get("sentence") if plan is not None else planned.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return None
        system.report["measured_first"] = {"name": plan.get("name")}
        episodes = plan.get("episodes") if isinstance(plan.get("episodes"), int) else 0
        plan_cap = plan.get("cap_usd") if isinstance(plan.get("cap_usd"), str) else cap
        self.post(system, "pending", words._status.measuring_first(episodes, plan_cap))
        key = f"poisson-github-{system.slug}-{self.run_id}-{self.attempt}-measure"
        started = lab.post(f"/plans/{labs.q(plan.get('name') or '')}/start", {"month_cap_usd": settings.month_text}, key=key)
        if not started.ok and started.reason() == "over_month_cap":
            self.over_month(system, plan.get("estimate_usd"), left)
            return None
        if not started.ok or not isinstance(started.json, dict):
            sentence = started.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return None
        job = self.watch(system, self.started(started.json, plan, plan_cap))
        if job is None:
            return None
        progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
        status = job.get("status")
        if status == "failed":
            log, _ = lab.items(f"/jobs/{labs.q(job.get('name') or '')}/log")
            last = log[-1].get("line") if log and isinstance(log[-1], dict) else None
            self.end(system, Ending(None, "error", words._status.did_not_finish(None), log_line=last if isinstance(last, str) else None))
            return None
        if status == "stopped":
            done, total = progress.get("episodes_done"), progress.get("episodes_total")
            if job.get("stop_reason") == "cap":
                self.end(system, Ending("stopped_cap", "pending", words.status_note(
                    "stopped_cap", done=done or 0, conversations=total or 0, spent=_spent(progress),
                    cap=progress.get("cap_usd") or plan_cap)))
            else:
                self.end(system, Ending("stopped", "pending", words.status_note("stopped", done=done or 0, conversations=total or 0)))
            return None
        return self.count(system, job)

    def baseline_line(self, system: System, held: Any) -> str:
        """The words layer's line for a baseline, or "" with no count. Why the baseline has no
        agent version goes to the report, for the summary."""
        if not held.ok or not isinstance(held.json, dict):
            return ""
        said = {line.about: line.text for line in words.baseline(held.json, {"name": system.slug}).lines}
        system.report["no_version"] = said.get("no_version")
        return said.get("resolved", "")

    # ---- watching the job

    @staticmethod
    def started(said: dict[str, Any], plan: Mapping[str, Any], cap: str) -> dict[str, Any]:
        """The job a start made, as its answer gives it. A job goes by its plan's name and runs under
        its plan's cap, so both are known where the answer leaves them out."""
        name = said.get("name") if isinstance(said.get("name"), str) and said.get("name") else plan.get("name")
        return _read(said, {"name": name, "status": "queued", "progress": {"cap_usd": cap}})

    def count(self, system: System, job: Mapping[str, Any]) -> Decimal:
        """Put a job of this run in the summary's month, on top of what the month held before it,
        and give what it counts."""
        assert self.settings is not None
        counted = _counted(job)
        system.report["month"] = {"spent": self.month_spent + counted, "cap": self.settings.month_text}
        return counted

    def watch(self, system: System, job: dict[str, Any]) -> dict[str, Any] | None:
        """Follow a job to its end, counted in the month at each look, so that every way the step
        ends says what the job spent. `None` when the step has ended before the job did, with that
        ending posted: the runner cancelled it, or the server no longer answers for the job."""
        lab = self.lab
        assert lab is not None
        first, unread = True, 0
        while True:
            self.count(system, job)
            if self.interrupted.is_set():
                self.cancelled(system, job)
                return None
            if not first:
                self.interrupted.wait(POLL_SECONDS)
                if self.interrupted.is_set():
                    self.cancelled(system, job)
                    return None
            first = False
            reply = lab.get(f"/jobs/{labs.q(job.get('name') or '')}")
            held = reply.json if reply.ok else None
            if not isinstance(held, dict) or held.get("status") not in (*GOING_ON, *ENDED):
                unread += 1
                if reply.status == 404 or unread >= POLL_TRIES:
                    said = reply.sentence()
                    self.lost(system, job, JOB_GONE if reply.status == 404 else f"{JOB_SILENT} It last said: {said}" if said else JOB_SILENT)
                    return None
            else:
                job, unread = _read(held, job), 0
                if job.get("status") in ENDED:
                    self.count(system, job)
                    return job

    def lost(self, system: System, job: dict[str, Any], sentence: str) -> None:
        """End a system whose job the server does not answer for. The job is asked to stop, and is
        counted as it was last read."""
        self.count(system, self.stop(job))
        self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))

    def over_month(self, system: System, estimate: Any, left: Decimal, measuring_spent: Decimal | None = None) -> None:
        """End a system not run for the month's cap. The status says so with no figure but what a
        first baseline's measuring spent, when it did; the estimate (when a plan was made), what
        is left and the month's cap go to the log and the summary."""
        settings = self.settings
        assert settings is not None
        system.report["month"] = {**(system.report.get("month") or {}), "cap": settings.month_text, "left": _text(left), "estimate": estimate}
        _say(words._summary.month_left(estimate, _text(left), settings.month_text))
        self.end(system, Ending("over_month_cap", "pending", _not_run("over_month_cap", measuring_spent)))

    def stop(self, job: dict[str, Any]) -> dict[str, Any]:
        """Ask the server to stop a job and wait for it to end, for as long as the server's own
        stop may take: it interrupts the job's tools, waits, and then kills them. `job` as it was
        last read; nothing here raises, since it runs on the way out of an error too."""
        lab = self.lab
        assert lab is not None
        path = f"/jobs/{labs.q(job.get('name') or '')}"
        try:
            stopped = lab.post(f"{path}/stop", {})
            job = _read(stopped.json if stopped.ok else None, job)
            deadline = time.monotonic() + STOP_WAIT
            # A server that has no such job has nothing to wait for.
            while stopped.status != 404 and job.get("status") not in ENDED and time.monotonic() < deadline:
                time.sleep(0.2)
                got = lab.get(path)
                job = _read(got.json if got.ok else None, job)
        except (labs.Unreachable, OSError):
            pass
        return job

    def cancelled(self, system: System, job: dict[str, Any]) -> None:
        """The runner cancelled the step. The job is stopped; what finished is kept."""
        job = self.stop(job)
        self.count(system, job)
        progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
        reason = "stopped"
        if self.event.name == "pull_request" and self.event.number is not None:
            # GitHub's run does not say why it was cancelled; the pull request's head does.
            pull = hub.pull(self.repo, self.event.number)
            moved = ((pull or {}).get("head") or {}).get("sha")
            if isinstance(moved, str) and moved != self.event.head:
                reason = "superseded"
        if reason == "superseded":
            self.end(system, Ending(reason, "pending", words.status_note(reason)))
        else:
            self.end(system, Ending(reason, "pending", words.status_note(
                reason, done=progress.get("episodes_done") or 0, conversations=progress.get("episodes_total") or 0)))

    # ---- what's downstream, and whether the setup changed

    def downstream(self, system: System, record: dict[str, Any], envelope: Any) -> dict[str, Any]:
        from poisson_labs.downstream import not_seen_of
        from poisson_labs.downstream._words import lists_of, words_of

        report = system.report
        scenarios: list[tuple[str, str]] = []
        not_seen: dict[str, Any] | None = None
        whole = False
        try:
            said = words_of(envelope, setup_changed=False)
            not_seen = not_seen_of(envelope)
            whole = said.whole
            report["downstream"] = {"headline": said.headline, "whole": said.whole,
                                    "lines": [(line.about, line.sentence) for line in said.lines]}
            lists = lists_of(envelope)
            report["changed"] = (list(lists.changed.items), lists.changed.left_out)
            report["reaches"] = (list(lists.reaches.items), lists.reaches.left_out)
            report["scenarios"] = (list(lists.scenarios.items), lists.scenarios.left_out)
            listed = {"changed": [dict(one) for one in lists.changed.items], "reaches": [dict(one) for one in lists.reaches.items],
                      "scenarios": [dict(one) for one in lists.scenarios.items],
                      "not_on_map": [{"name": one.get("name"), "reason": one.get("reason")} for one in lists.not_on_map.items],
                      "not_looked_at": [dict(one) for one in lists.not_looked_at.items]}
        except Exception:  # noqa: BLE001 - an answer that cannot be worded is shown as not whole
            listed, said = {}, None
        walk = envelope.get("walk") if isinstance(envelope, dict) else None
        for row in (walk or {}).get("scenarios") or []:
            if isinstance(row, dict) and isinstance(row.get("scenario"), str):
                scenarios.append((row["scenario"], str(row.get("outcome"))))
        brief = {key: held for key, held in envelope.items() if key not in ("map", "walk", "declared")} if isinstance(envelope, dict) else None
        if isinstance(brief, dict) and isinstance(brief.get("asked"), dict):
            asked = dict(brief["asked"])
            for key in ("files", "unplaced"):
                if isinstance(asked.get(key), list):
                    asked[key] = len(asked[key])
            brief["asked"] = asked
        doc = {key: held for key, held in record.items() if key != "downstream"}
        if isinstance(doc.get("ran"), str):
            doc["ran"] = self.relative(doc["ran"], system.path)
            report.setdefault("ran_downstream", doc["ran"])
        doc["downstream"] = brief
        doc["words"] = None if said is None else {"whole": said.whole, "headline": said.headline,
                                                  "lines": [{"about": line.about, "sentence": line.sentence} for line in said.lines]}
        doc["lists"] = listed
        system.files["downstream.json"] = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        return {"whole": whole, "scenarios": scenarios, "not_seen": not_seen}

    def setup_changed(self, system: System, names: list[str]) -> bool:
        """Whether the pull request's diff names this system's `poisson.toml` or one of its
        scenario files: a file some `[[scenarios]]` table's `files` pattern matches. The
        patterns are the head's, and each is matched from the system's folder, so a file of
        that name anywhere else in the checkout, another system's included, is not one."""
        rel = os.path.relpath(system.path, self.root).replace(os.sep, "/")
        folder = "" if rel == "." else rel
        try:
            doc = tomllib.loads((system.path / SETUP).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            doc = {}
        patterns = scenario_files.patterns(doc)
        for name in names:
            inner = scenario_files.inside(name, folder)
            if inner is not None and (inner == SETUP or scenario_files.is_scenario_file(patterns, inner)):
                return True
        return False

    @staticmethod
    def relative(line: str, folder: Path) -> str:
        """A command's paths written relative to the system's folder: a path inside
        it as relative, any other absolute path as `<path>`."""
        try:
            words_ = shlex.split(line)
        except ValueError:
            return "<a command>"
        real = os.path.realpath(folder)
        out = []
        for word in words_:
            flag, equals, value = word.partition("=") if word.startswith("--") else ("", "", word)
            target = value if equals or not flag else word
            if os.path.isabs(target):
                inside = os.path.realpath(target)
                shown = os.path.relpath(inside, real) if inside == real or inside.startswith(real + os.sep) else "<path>"
                target = shown
            out.append(f"{flag}={target}" if equals else target)
        return shlex.join(out)

    # ---- reading a finished comparison

    def read(self, system: System, job: dict[str, Any], plan: dict[str, Any]) -> None:
        lab, report, settings = self.lab, system.report, self.settings
        assert lab is not None and settings is not None
        result = job.get("result") if isinstance(job.get("result"), dict) else {}
        for note in ("call_limit", "rule_unread", "any_answer"):
            report[note] = result_says(job, note)
        name = result.get("name") or job.get("name") or ""
        c = labs.q(name)
        served = lab.get(f"/comparisons/{c}")
        if not served.ok or not isinstance(served.json, dict):
            sentence = served.sentence()
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        comparison = served.json
        system.comparison_name = comparison.get("name") or name
        system.files["comparison.json"] = _without_repos(served.raw)
        check = lab.get(f"/comparisons/{c}/check")
        check_doc = check.json if check.ok and isinstance(check.json, dict) else {}
        if check.ok:
            system.files["check.json"] = check.raw
        runs = comparison.get("runs") if isinstance(comparison.get("runs"), dict) else {}
        names = {side: (runs.get(side) or {}).get("name") for side in ("before", "after")}
        for side, run in names.items():
            if isinstance(run, str):
                got = lab.get(f"/runs/{labs.q(run)}")
                if got.ok:
                    system.files[f"runs/{side}.json"] = _without_repos(got.raw)
                rows, _ = lab.items(f"/runs/{labs.q(run)}/rows")
                system.files[f"rows/{side}.jsonl"] = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
        pairs, _ = lab.items(f"/comparisons/{c}/rows")
        system.files["pairs.jsonl"] = "".join(json.dumps(pair, ensure_ascii=False) + "\n" for pair in pairs).encode("utf-8")
        where = lab.get(f"/comparisons/{c}/where")
        if where.ok:
            system.files["where.json"] = where.raw
        success = words.success_of(comparison.get("prove")) or words.RESOLVED
        for pair in pairs:
            sides = {side: pair.get(side) for side in ("before", "after")} if isinstance(pair, dict) else {}
            if all(isinstance(one, dict) and one.get("outcome") == success for one in sides.values()):
                continue
            for side, one in sides.items():
                if isinstance(one, dict) and isinstance(one.get("row"), str) and isinstance(names.get(side), str):
                    got = lab.get(f"/runs/{labs.q(names[side])}/rows/{labs.q(one['row'])}")
                    if got.ok:
                        system.files[f"spans/{one['row']}.json"] = got.raw
        if settings.text:
            for side, run in names.items():
                if not isinstance(run, str):
                    continue
                for line in system.files.get(f"rows/{side}.jsonl", b"").decode("utf-8").splitlines():
                    row = json.loads(line).get("id")
                    got = lab.get(f"/runs/{labs.q(run)}/rows/{labs.q(row)}/content", headers={"X-Poisson-Content": "yes"})
                    held = got.json if got.ok and isinstance(got.json, dict) else None
                    if held is None:
                        continue
                    # Prompts and outputs only; an error's message is left out.
                    items = [item for item in held.get("items") or [] if isinstance(item, dict) and item.get("role") in ("prompt", "output")]
                    system.files[f"content/{row}.json"] = (json.dumps({**held, "items": items}, ensure_ascii=False) + "\n").encode("utf-8")
        tested = comparison.get("tested") if isinstance(comparison.get("tested"), dict) else {}
        progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
        covers = plan.get("covers") if isinstance(plan.get("covers"), list) else []
        every = len(covers) + len(report.get("not_run") or [])
        seconds = None
        began, ended = _when(job.get("started_at")), _when(job.get("ended_at"))
        if began and ended:
            seconds = max(0.0, (ended - began).total_seconds())
        report["simulated"] = {"run": len(covers), "of": every, "conversations": tested.get("conversations"),
                               "spent": progress.get("spent_usd") or tested.get("cost_usd"), "cap": plan.get("cap_usd"), "seconds": seconds}
        report["comparison"] = comparison
        report["check"] = check_doc
        ran = [line for line in report.get("ran") or []]
        if isinstance(comparison.get("ran"), str):
            ran.append(comparison["ran"])
        held_check = check_doc.get("check") if isinstance(check_doc.get("check"), dict) else None
        checked = _check_command(held_check, comparison.get("ran"))
        if checked:
            ran.append(checked)
        if isinstance(report.get("ran_downstream"), str):
            ran.insert(0, report["ran_downstream"])
        report["ran"] = [self.relative(line, system.path) for line in ran]
        prove = comparison.get("prove")
        if not isinstance(prove, dict):
            # The server read no document of Prove's: its own sentence says why, and nothing is known
            # of whether the two sides were the same conversations.
            sentence = comparison.get("sentence") if isinstance(comparison.get("sentence"), str) else None
            if comparison.get("not_read") is not None:
                sentence = words.verdict(comparison).lines[0].text
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        if prove.get("seed_identity_match") is not True:
            self.end(system, Ending("not_paired", "pending", words.status_note("not_paired")))
            return
        report["same"] = tested.get("conversations")
        line = words.status_line(comparison, check_doc)
        if not line:
            sentence = comparison.get("sentence") if isinstance(comparison.get("sentence"), str) else None
            self.end(system, Ending(None, "error", words._status.did_not_finish(sentence), refusal=sentence))
            return
        self.end(system, Ending(None, words._status.check_state(comparison, check_doc), line))


def _without_repos(raw: bytes) -> bytes:
    """A run, or a comparison and the two runs it carries, as the result file holds them: what the
    server served, less each run's `repos`. That key names the branch, the commit and a digest of
    every other repository the setup declares, a private one's too, and anyone signed in to GitHub
    can download a public repository's artifacts. The rest is written as the server writes it,
    every number with the characters it was served with."""
    from poisson_labs.server import _wire as wire

    served = wire.loads_exact(raw)
    inside = served.get("runs")
    runs = [run for run in (served, *(inside.values() if isinstance(inside, dict) else ())) if isinstance(run, dict) and "repos" in run]
    if not runs:
        return raw
    for run in runs:
        del run["repos"]
    return wire.dumps(served).encode("utf-8")


def _check_command(check: Any, compared: Any) -> str | None:
    """Prove's `check` as the job ran it, from the `check/1` document it kept: the two runs, one
    `--event=NAME` for each event the gate was asked about, `--fail-on` where it ran under another rule
    than Prove's own default, then `--json` and the store, as the comparison's `diff` command names it.
    Prove refuses `check` with no `--event`, so a document that names none gives no line. The runs are the document's
    own `runs` (Prove 0.6.0 prints them); an earlier document has none, and they are read from
    the comparison's `diff` command, which is over the same two runs."""
    if not isinstance(check, dict):
        return None
    events = check.get("events")
    if not isinstance(events, list) or not events or not all(isinstance(event, str) and event for event in events):
        return None
    try:
        said = shlex.split(compared) if isinstance(compared, str) else []
    except ValueError:
        said = []
    pair = check.get("runs")
    if isinstance(pair, dict) and isinstance(pair.get("a"), str) and isinstance(pair.get("b"), str):
        a, b = pair["a"], pair["b"]
    else:
        if len(said) < 4 or said[0] != "poisson-prove" or said[1] != "diff" or said[2].startswith("-") or said[3].startswith("-"):
            return None
        a, b = said[2], said[3]
    store = next((said[at:at + 2] if word == "--store" else [word] for at, word in enumerate(said) if word.split("=")[0] == "--store"), [])
    return shlex.join(["poisson-prove", "check", a, b, *(f"--event={event}" for event in events),
                       *(["--fail-on", check["fail_on"]] if check.get("fail_on") in ("any", "higher", "lower") else []), "--json", *store])


def _int(value: str) -> int | str:
    return int(value) if str(value).isdigit() else value
