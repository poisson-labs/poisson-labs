"""Jobs: one runs at a time, in a thread of the server; the rest wait, oldest first.

A `smoke` or `baseline` job runs Prove's sweep as a child process, on a spec the lab writes into
the job's own folder, with the system's model calls sent through the lab's gateway for the life
of the job. A `compare` job runs the arm's sweep the same way, paired with the baseline's run,
then Prove's `diff` and `check` against the baseline, and keeps every document as printed.
Progress is read from Prove's own event log, never counted here.

The cap is held by the gateway: when the job's spend reaches it the gateway answers no further
request and the job interrupts Prove, as a person's stop does. No exit code and no document of
Prove's is read as a cap stop. Stopping interrupts the child as Ctrl-C would, and Prove keeps
what finished. When a job ends `done` or `stopped`, the runs file is written through the
downstream layer from Prove's own rows, with the time the core last changed.
"""

from __future__ import annotations

import importlib
import json
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from . import _approved as approved
from . import _edits as edits
from . import _ended as endings
from . import _files as files
from . import _imports as imports
from . import _measured as measured
from . import _new as new
from . import _runs as runs
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

PROPOSER_ABSENT = "The setup proposer is not in this version."
PROPOSAL_SCHEMA = "poisson.lab.proposal/1"
PROPOSAL_NAME = "proposal.json"
READER_ABSENT = "The result file reader is not in this version."
ROLE = {"smoke": "smoke", "baseline": "baseline", "compare": "arm"}
#: How long a child is given to end after an interrupt, before it is ended for it.
PATIENCE = 15.0
#: What Prove's own `sweep/1` says of a sweep it stopped at a cap of its own. No sweep is given
#: one; a sweep Prove still says it stopped for cost is read as a cap stop, never as a failure
#: (the fix job and the demo recording read the same).
STOPPED_BY_COST = "max_cost"
#: A paid job's look at its first conversation. The rollout writes down what that conversation
#: captured, and how many times the gateway counted it calling the agent's model, in the file
#: this variable names, in the job's own folder. When it called that model and no step of the
#: agent is in it, the job is stopped, `no_agent_step`, before another conversation is paid for.
#: One rule (`uncaptured`) for every kind of paid job, the demo recording among them.
FIRST_VARIABLE = "POISSON_LABS_FIRST_CONVERSATION"
FIRST_NAME = "first_conversation.json"
#: The model a run on another model puts the agent on, for the rollout to import the agent under
#: (`harness/generic.py`). The gateway puts the same model on each of the agent's calls.
AGENT_MODEL_VARIABLE = "POISSON_LABS_AGENT_MODEL"
NO_AGENT_STEP = "no_agent_step"


def _made_since(created_at: Any, since: float | None) -> bool:
    """Whether a record was made at or after a moment of the server's own time. With no moment,
    or no time on the record, it counts."""
    at = wire.parse_utc(created_at)
    return since is None or at is None or at.timestamp() >= int(since)


def first_name(side: str) -> str:
    """The file a later side of a two-sided job writes its first conversation down in. The
    job's first side keeps `first_conversation.json`; each side runs its own code, so each
    side's first conversation is looked at."""
    return f"first_conversation.{side}.json"
#: How often a job looks for that file while its sweep runs, in seconds.
FIRST_LOOK = 0.1
#: The longest a job that stops at its first conversation waits for Prove to keep it, in seconds.
#: The outcome rules are judged after the file is written, and one of them may be slow.
FIRST_KEPT = 60.0


def capture_of(doc: Any) -> tuple[list[str], list[str]]:
    """The setup's `[capture]` table: what it instruments, and the packages it names for that."""
    capture = doc.get("capture") if isinstance(doc, dict) and isinstance(doc.get("capture"), dict) else {}

    def names(key: str) -> list[str]:
        held = capture.get(key)
        return [one for one in held if isinstance(one, str) and one] if isinstance(held, list) else []

    return names("instrument"), names("packages")


def uncaptured(path: Path) -> bool | None:
    """Whether a job's first conversation lost its agent's steps, as the rollout wrote it down:
    it called the agent's model through the gateway (`agent_calls`, the gateway's own count for
    that conversation) and captured no step of the agent (`agent_steps`). `None` while no
    conversation has ended, and for a job that was not looked at. A conversation that called no
    model lost nothing a capture could have seen, and one whose calls were not written down is
    not known to have called any: neither stops a job."""
    try:
        held = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

    def count(key: str) -> int | None:
        value = held.get(key) if isinstance(held, dict) else None
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    steps, calls = count("agent_steps"), count("agent_calls")
    if steps is None:
        return None
    return steps == 0 and calls is not None and calls > 0


def no_agent_step_line(doc: Any, spent_usd: Any) -> str:
    """The last line of a paid job stopped at its first conversation: the recording's sentence,
    said of a run."""
    return _no_agent_step(doc, spent_usd, "run")


def _no_agent_step(doc: Any, spent_usd: Any, what: str) -> str:
    """The sentence, with the instrumentors that are not installed here and the command that
    installs them."""
    instrument, packages = capture_of(doc)
    missing, install = importlib.import_module("poisson_labs.harness.frameworks").missing_capture(instrument, packages)
    try:
        command = importlib.import_module("poisson_labs._tools").Commands().with_packages(install) if install else None
    except Exception:  # noqa: BLE001 - the sentence falls back to pip's form
        command = None
    return str(importlib.import_module("poisson_labs.words._demo").no_agent_step(
        instrument, packages, spent_usd, what=what, missing=missing, install=install, command=command))


def recording_no_agent_step_line(doc: Any, spent_usd: Any) -> str:
    """The same line, said of a demo recording."""
    return _no_agent_step(doc, spent_usd, "recording")


def check_events(doc: Any) -> list[str]:
    """The `--event=NAME` words of Prove's `check` over two runs: one for each outcome the runs declare a
    failure or a success, in the order `diff` reads them. `diff` compares all of those, so the
    comparison's word and whether the check passes answer one question. An outcome that no
    conversation ended with is compared at a rate of 0, from Prove 0.7.5 on. The option and the
    name are one word, so a name that begins with a dash is read as a name."""
    from poisson_labs.runs import _spec as specs

    declare = specs.build(doc if isinstance(doc, dict) else {}, scenarios=None, replicates_=1, cost=None)["declare"]
    named = dict.fromkeys([*declare["failures"], *declare["successes"]])
    return [f"--event={event}" for event in named]


def check_rule(doc: Any) -> list[str]:
    """The `--fail-on` words of Prove's `check`: the one word the setup's `[check] fail_on` lists, or
    none, and Prove's own default stands."""
    from poisson_labs.harness.setup import FAIL_ON

    table = doc.get("check") if isinstance(doc, dict) else None
    listed = table.get("fail_on") if isinstance(table, dict) else None
    return ["--fail-on", listed[0]] if isinstance(listed, list) and len(listed) == 1 and listed[0] in FAIL_ON else []


def sweep_words(plan: dict[str, Any], run_name: str) -> list[str]:
    """Prove's sweep for a plan's job, as its words before the spec's path, `--json` and
    `--store`.

    No cap is ever a word of the command: the gateway holds the job's cap while the sweep runs,
    and the plan was held against the cap before it could start. The scenarios are the spec's
    own axis values: none is ever a word of the command."""
    return ["sweep", "--yes", "--name", run_name]


def replicates_of(lab: Any, folder: Path, baseline: dict[str, Any] | None, *, live: bool = False) -> int:
    """The replicates a plan's sweep runs: for a comparison the baseline's own, read
    back from the spec the baseline's job ran on; for any other run, and for a baseline made
    before jobs wrote a spec, the setup's `[sweep] replicates`; on a demo system, the count its
    recording holds."""
    from poisson_labs.runs import _spec as specs

    if baseline is not None:
        ran = ran_replicates(folder, baseline)
        if ran is not None:
            return ran
        written = specs.written_replicates(runs.spec_folder(lab, baseline["job"]["name"]))
        if written is not None:
            return written
    demo = runs.demo_of(folder, None, live=live)
    if demo is not None and demo.replicates is not None:
        # A demo system runs the conversations its recording holds: the demo's own count a
        # scenario a side, whatever the laid-down setup file's `[sweep] replicates` says.
        return int(demo.replicates)
    return specs.replicates(specs.read(folder / files.SETUP_NAME) or {})


def run_scenarios(plan: dict[str, Any]) -> list[str] | None:
    """The scenarios a plan's job runs: those it names, else for a comparison those it covers
    (the working tree's reach), else every scenario of the setup."""
    scenarios = plan.get("scenarios")
    if scenarios is None and plan.get("kind") in ("compare", "smoke") and isinstance(plan.get("covers"), list):
        return list(plan["covers"])
    return scenarios


def ran_replicates(folder: Path, baseline: dict[str, Any]) -> int | None:
    """The replicates the baseline's run ran, as its own conversations in Prove's store count
    them: the most of any one scenario. A comparison is paired with the baseline at the size the
    baseline was, whatever its spec asked. `None` when the rows cannot be read."""
    from collections import Counter

    from poisson_labs.runs import _store as stores

    run_id = (baseline.get("runs") or [{}])[0].get("prove_run") if baseline.get("runs") else None
    if not isinstance(run_id, str):
        return None
    try:
        held = Counter(stores.scenario_of(row) for row in stores.rows(Path(tools.store_of(folder)), run_id))
    except Exception:  # noqa: BLE001 - a store Prove's reader cannot read gives no count
        return None
    held.pop(None, None)
    return max(held.values()) if held else None


def demo_smoke(folder: Path, kind: Any, scenarios: Any, *, live: bool = False) -> str | None:
    """The scenario of a demo system's one conversation at setup, as the demo's manifest names
    it; `None` for any other system, any other kind of run, a plan that names its own, and a
    demo folder's run that is made live."""
    if kind != "smoke" or scenarios is not None:
        return None
    demo = runs.demo_of(folder, None, live=live)
    return demo.smoke if demo is not None else None


def made_comparison(held: dict[str, Any], job: dict[str, Any]) -> bool:
    """Whether a job made a comparison the lab counts: a compare or a fix job that holds one and
    ended `done` or at the cap; and a fix job whose comparison of its new side against the
    baseline was made before Trace refused and the job ended `failed`. `job` is the job as it
    ended, which `held` may not hold yet."""
    kind, status = job.get("kind"), job.get("status")
    return (kind in ("compare", "fix") and isinstance(held.get("comparison"), dict)
            and (status == "done" or (status == "stopped" and job.get("stop_reason") == "cap")
                 or (kind == "fix" and status == "failed")))


def pairing(baseline: dict[str, Any] | None, replicates: int) -> list[str]:
    """Prove's own flags that give a comparison the baseline's seeds and replicates."""
    if baseline is None or not baseline.get("runs"):
        return []
    return ["--pair-with", str(baseline["runs"][0]["prove_run"]), "--replicates", str(replicates)]


def plan_dry_run(lab: Any, folder: Path, name: str, *, cost: Any, scenarios: list[str] | None, replicates: int,
                 baseline: dict[str, Any] | None, quiet: bool, more: list[str] | None = None) -> runs.Dry:
    """Prove's dry run for a plan, on the spec its job would run, with the cost the plan
    declares for a rollout (`None` declares none). The spec is written under the name the job
    will have and taken away again once Prove has read it. `quiet` is for a plan already found
    not ready: a dry run that cannot be made then leaves it without figures."""
    try:
        spec = runs.write_spec(lab, name, setup=folder / files.SETUP_NAME, code=folder, scenarios=scenarios,
                               replicates=replicates, cost=cost)
        if spec is None:
            if quiet:
                return runs.Dry()
            raise wire.Refuse("unavailable", "tool_failed")
        try:
            dry = runs.dry_run(folder, spec, [*pairing(baseline, replicates), *(more or [])])
        except wire.Refuse:
            if not quiet:
                raise
            return runs.Dry()
        return runs.Dry() if quiet and dry.reason is not None else dry
    except (OSError, TypeError, ValueError):
        if not quiet:
            raise
        return runs.Dry()       # a file the plan already refuses may give no spec to dry-run
    finally:
        runs.remove_spec(lab, name)


def sweep_environment(setup: setups.Setup) -> dict[str, str] | None:
    """The environment of the one child that runs the system, Prove's sweep. A key kept as a
    file in the keys folder (`POISSON_LAB_KEYS_DIR`, a team container's) is read here and set for
    that child alone: it is never put in this process's own environment, so no other child
    (Prove's dry run, diff and check, Trace, git, the engines) is given it. With no key file
    the child takes this process's environment, as it always did."""
    name = setup.model_key
    value = files.read_key(name) if name else None
    if name is None or value is None:
        return None
    return {**os.environ, name: value}


key_shaped = tools.key_shaped
#: The variable a job's gateway reads the agreed `[[hosts]]` rows from (`poisson_labs.tape`).
AGREED_VARIABLE = "POISSON_LABS_HOSTS_AGREED"
#: How many attributes OpenTelemetry's SDK keeps of one span. An instrumentor writes a model call
#: as one span, with an attribute or more for each message of its prompt, and the SDK's own limit
#: is 128: past it a call late in a long conversation loses its reply and its token counts, or,
#: before the SDK's 1.46, what says it is a model call at all. A run's process is given a limit
#: no conversation reaches, whatever limit the person's own environment sets.
SPAN_LIMIT_VARIABLE, SPAN_LIMIT = "OTEL_SPAN_ATTRIBUTE_COUNT_LIMIT", "1000000"


def child_environment(env: dict[str, str], setup: Any, declared: Any = ()) -> dict[str, str]:
    """The environment of a job's Prove, and so of every process of the agent: the job's own
    without any key. The gateway holds the keys and puts each on the request it belongs to; the
    child needs none. Dropped are every variable a `[[hosts]]` row names, the model client's
    and the cloud's key variables, and every other variable whose name is shaped like a key or
    a token, but for the names the setup file declares its agent needs (`[agent] env`) and
    those in `declared`. A provider's key is never let through: the setup reader keeps it out
    of the declared names, and the model client's and the cloud's stay dropped here. One
    variable is added: the limit on a recorded model call's attributes (`SPAN_LIMIT_VARIABLE`)."""
    never = {name for name in (getattr(setup, "model_key", None), (getattr(setup, "cloud", None) or {}).get("key_env")) if name}
    wanted = getattr(setup, "agent_env", None)
    kept = [name for name in [*(wanted() if callable(wanted) else ()), *(declared or ())] if name not in never]
    return {**tools.without_keys(env, [*never, *host_keys(setup), AGREED_VARIABLE], kept), SPAN_LIMIT_VARIABLE: SPAN_LIMIT}


def ledger_spent(job_folder: Path, side: str | None = None) -> str:
    """What a job has spent as its own ledger says: the sum of every line the job's gateways
    wrote, `"0"` with none. It is the figure for a job that ended with no tally handed over: one
    the server stopped or crashed under, or one that ended on an error nobody expected. Given a
    `side`, the sum of that side's lines alone: what one side of a job of two sides spent."""
    total = Decimal(0)
    text = files.read_text(Path(job_folder) / "ledger.jsonl") or ""
    for line in text.splitlines():
        try:
            held = json.loads(line)
            if side is not None and not (isinstance(held, dict) and held.get("side") == side):
                continue
            cost = Decimal(str(held["cost_usd"])) if isinstance(held, dict) and held.get("cost_usd") is not None else Decimal(0)
        except (ValueError, KeyError, ArithmeticError):
            continue
        if cost.is_finite() and cost > 0:
            total += cost
    return importlib.import_module("poisson_labs.tape").money(total)


def key_values(setup: Any, folder: Path | None = None, more: Any = (), *, keychain: bool = True) -> list[str]:
    """The value of every key a job of this setup may have read, from every place one is read:
    the keys folder, the environment, the system's `.env` and the keychain; and the value of every variable
    of the environment shaped like a key. Read to keep them out of a log line, and kept nowhere.
    With `keychain` false that one place is not asked: a run on recorded replies read no key from
    it, so nothing the run printed can hold one."""
    names = {name for name in (getattr(setup, "model_key", None), (getattr(setup, "cloud", None) or {}).get("key_env"),
                               *host_keys(setup), *(more or ())) if name}
    values: set[str] = set()
    for name in names:
        held = [os.environ.get(name), files.read_key(name), setups.env_file_value(folder, name) if folder is not None else None]
        if keychain and not any(held):
            held.append(files.read_keychain(name))       # read by the job only when found nowhere else
        values.update(value for value in held if value)
    values.update(value for name, value in os.environ.items() if value and key_shaped(name))
    return sorted(values, key=len, reverse=True)


def key_values_in_reach(setup: Any, folder: Path) -> list[str]:
    """The value of every key of this setup the environment, the keys folder or the system's
    `.env` holds. The keychain is not asked: this is read for every comparison, and one that
    replays a recording needs no key."""
    names = {name for name in (getattr(setup, "model_key", None), (getattr(setup, "cloud", None) or {}).get("key_env"), *host_keys(setup)) if name}
    held = [value for name in names for value in (os.environ.get(name), files.read_key(name), setups.env_file_value(folder, name))]
    held += [value for name, value in os.environ.items() if key_shaped(name)]
    return sorted({value for value in held if value}, key=len, reverse=True)


def refuse_calls(session: Any) -> None:
    """Have a job's gateway answer no further call, whatever process of the run asks. A session
    that cannot be stopped is left as it is."""
    refuse = getattr(session, "stop", None)
    if callable(refuse):
        refuse()


class Worker:
    """The one place jobs run."""

    def __init__(self, lab: Any) -> None:
        self.lab = lab
        self.wake = threading.Condition(lab.lock)
        self.queue: list[str] = []
        self.thread: threading.Thread | None = None
        self.closing = False
        self.now: str | None = None          # the job in hand
        self.child: subprocess.Popen[bytes] | None = None
        self.before: set[str] = set()         # the store's folders before this job's sweep began
        self.store: Path | None = None
        self.stopping: dict[str, str] = {}    # job name -> why it is being stopped: person, cap, cannot_price
        self.unpriced: dict[str, str] = {}    # job name -> the model of the call that could not be priced
        #: job name -> what the job's earlier sweeps finished, for a job of more than one sweep:
        #: `{done, errored}`, added to what the sweep in hand has finished.
        self.earlier: dict[str, dict[str, int]] = {}
        #: The running job's gateway, and what the job had spent before this sweep: its spend is
        #: read from them as it goes.
        self.spending: dict[str, tuple[Any, Decimal]] = {}

    # ---- in and out of the queue

    def takes_jobs(self) -> None:
        """Refuse a job once the server has begun to stop. Asked before a job is made, under the
        lab's lock, which the stop takes too: a job is made and will run, or it is refused, and
        none is taken by a server that ends without it."""
        with self.wake:
            if self.closing:
                raise wire.Refuse("unavailable", "stopping")

    def submit(self, name: str) -> None:
        with self.wake:
            self.queue.append(name)
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._loop, name="poisson-lab-jobs", daemon=True)
                self.thread.start()
            self.wake.notify_all()

    def stop(self, name: str) -> None:
        """Stop a job as a person: one that waits ends at once; one that runs is interrupted as
        Ctrl-C would, and ends when Prove has kept what finished."""
        with self.wake:
            job = self.lab.jobs[name]["job"]
            if name in self.queue:
                self.queue.remove(name)
                self._ended(name, job, {"status": "stopped", "stop_reason": "person"}, "Stopped before it started.")
                return
            self.stopping.setdefault(name, "person")
            child = self.child if self.now == name else None
            followed = self.spending.get(name) if self.now == name else None
        if followed is not None:
            # The stop ends the job's spending now, not when Prove has wound down.
            refuse_calls(followed[0])
        if child is not None:
            self._interrupt(child)

    def _interrupt(self, child: subprocess.Popen[bytes]) -> None:
        """Interrupt a job's Prove and every process of its group, as Ctrl-C at a terminal
        would, and see them end: after `PATIENCE` the group is asked to end, and then made to."""
        if not tools.signal_group(child, signal.SIGINT):
            return

        def see_it_end() -> None:
            try:
                child.wait(PATIENCE)
            except subprocess.TimeoutExpired:
                tools.signal_group(child, signal.SIGTERM)
                try:
                    child.wait(5)
                except subprocess.TimeoutExpired:
                    tools.signal_group(child, getattr(signal, "SIGKILL", signal.SIGTERM))

        threading.Thread(target=see_it_end, name="poisson-lab-stop", daemon=True).start()

    def close_if_idle(self) -> bool:
        """Take no further job, when none waits or runs: whether that was so. The look and the
        close are one step, under the lock a job is made with."""
        with self.wake:
            if self.queue or self.now is not None:
                return False
            self.closing = True
            self.wake.notify_all()
            return True

    def close(self) -> int:
        """Stop every job, as `poisson down` does, and wait for the one in hand to end. Returns
        how many were stopped."""
        with self.wake:
            self.closing = True
            waiting = list(self.queue)
            running = self.now
            self.wake.notify_all()
        for name in waiting:
            self.stop(name)
        if running is not None:
            self.stop(running)
        thread = self.thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(PATIENCE + 30)
        return len(waiting) + (1 if running is not None else 0)

    # ---- progress, read from Prove's event log

    def run_folder(self) -> Path | None:
        """The folder Prove made in its store for the sweep in hand: the one that was not there
        before it began and whose run has the name the job gave the sweep. Prove records that name
        when it makes the run, which is when it first lists it, and writes the event log only once
        the first conversation has ended. A sweep a person started beside the job has another
        name, or none. A run whose name cannot be read is the job's when it holds an event log."""
        store, now = self.store, self.now
        if store is None:
            return None
        try:
            new = [store / name for name in os.listdir(store) if name not in self.before]
        except OSError:
            return None
        held = self.lab.jobs.get(now) if now is not None else None
        own = self.lab.sweep_name(now, held) if held is not None else None
        if own is not None:
            names = {p: self.run_name(store, p.name) for p in new}
            mine = next((p for p in new if names[p] == own), None)
            if mine is not None:
                return mine
            new = [p for p in new if names[p] is None]
        made = [p for p in new if (p / "events.jsonl").is_file()]
        return max(made, key=lambda p: (p / "events.jsonl").stat().st_mtime_ns) if made else None

    @staticmethod
    def run_name(store: Path, run_id: str) -> str | None:
        """The name a run was given when it was started, through Prove's own reader: `""` for one
        given none, and `None` when it cannot be read."""
        try:
            return importlib.import_module("poisson_prove.store").Store(str(store)).manifest(run_id).name or ""
        except Exception:  # noqa: BLE001 - a run not written yet, or a store Prove's reader cannot read
            return None

    @staticmethod
    def events(folder: Path | None) -> dict[str, Any]:
        """What Prove's event log says of a run: its id, how many conversations were planned,
        how many are done, and how many failed for a reason that is not the agent's."""
        found: dict[str, Any] = {"run_id": None, "total": None, "done": None, "errored": None}
        text = files.read_text(folder / "events.jsonl") if folder is not None else None
        for line in (text or "").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            detail = event.get("detail") if isinstance(event, dict) else None
            if not isinstance(detail, dict):
                continue
            if isinstance(detail.get("run_id"), str):
                found["run_id"] = detail["run_id"]
            if event.get("kind") == "planned" and isinstance(detail.get("rollouts"), int):
                found["total"] = detail["rollouts"]
            if event.get("kind") == "progress":
                for ours, theirs in (("done", "done"), ("total", "total"), ("errored", "errored")):
                    if isinstance(detail.get(theirs), int) and not isinstance(detail.get(theirs), bool):
                        found[ours] = detail[theirs]
        return found

    def follow(self, name: str, session: Any, before: Any = None) -> None:
        """Read a running job's spend from its gateway as the sweep goes: what the job had spent
        before this sweep (`before`, else what its progress says), and the gateway's tally
        since. A job that was already asked to stop, or has failed, has its gateway stopped here,
        before any call can pass it. At the cap each gateway holds its own."""
        if before is None:
            before = wire.money(self.lab.jobs[name]["job"]["progress"].get("spent_usd"))
        with self.wake:
            self.spending[name] = (session, Decimal(str(before)) if before is not None else Decimal(0))
            stopped = self.stopping.get(name) not in (None, "cap")
        if stopped:
            refuse_calls(session)

    def live_spend(self, name: str) -> str | None:
        """The running job's spend so far, or `None` when it is not followed. It is read with
        no lock, beside the worker: a read that still holds a gateway the worker has just let
        go asks a closed gateway for its tally, which is the job's last, and keeps nothing."""
        held = self.spending.get(name)
        if held is None:
            return None
        if self.now != name:
            self.spending.pop(name, None)
            return None
        session, before = held
        try:
            tally = wire.money(session.spent_usd)
        except Exception:  # noqa: BLE001 - a gateway that cannot say has nothing to add
            return None
        return wire.money(str(before + Decimal(tally))) if tally is not None else None

    def progress(self, name: str) -> dict[str, Any]:
        """A job's progress as it stands: a running job's is read from the event log now, and
        its spend from its gateway's tally."""
        held = dict(self.lab.jobs[name]["job"]["progress"])
        live = self.live_spend(name)
        if live is not None:
            held["spent_usd"] = live
        if self.now == name and self.child is not None:
            seen = self.events(self.run_folder())
            earlier = self.earlier.get(name)
            if earlier is not None:
                # A job of two sweeps counts both against its plan's conversations: the
                # total stays the plan's, and what the sweep in hand finished is added to the first's.
                for ours, theirs in (("episodes_done", "done"), ("failed_not_agent", "errored")):
                    if seen[theirs] is not None:
                        held[ours] = earlier[theirs] + seen[theirs]
                return held
            for ours, theirs in (("episodes_done", "done"), ("episodes_total", "total"), ("failed_not_agent", "errored")):
                if seen[theirs] is not None:
                    held[ours] = seen[theirs]
        return held

    # ---- the loop

    def _loop(self) -> None:
        while True:
            with self.wake:
                while not self.queue and not self.closing:
                    self.wake.wait()
                if not self.queue:
                    return
                name = self.queue.pop(0)
                self.now = name
            try:
                self._run(name)
            except Exception:  # noqa: BLE001 - a job never takes the server down
                self._end(name, "failed", line="The job stopped on a failure the lab did not expect.")
            finally:
                with self.wake:
                    self.now, self.child, self.store = None, None, None
                    self.stopping.pop(name, None)
                    self.unpriced.pop(name, None)
                    self.earlier.pop(name, None)
                    # The job's gateway, and with it the environment its keys were read into,
                    # is let go here, when the job ends, whether or not anyone read the job.
                    self.spending.pop(name, None)

    def _end(self, name: str, status: str, *, line: str | None = None, **fields: Any) -> None:
        with self.lab.lock:
            held = self.lab.jobs[name]
            job = held["job"]
            if job["status"] in ("done", "stopped", "failed"):
                return
            self._ended(name, job, {"status": status, **fields}, line)

    def _ended(self, name: str, job: dict[str, Any], fields: dict[str, Any], line: str | None) -> None:
        """End a job, under the lab's lock: the one place a job's end is written, whoever ends
        it. Its last line and its file are written first, and
        only then is it served as ended: a read takes no lock, so whoever sees a job ended must
        find its log line there and no write of its folder still under way."""
        if line:
            self.lab.log(name, line)
        if self.lab.jobs[name].get("plan") is not None:         # only a plan's job makes runs
            measured.tidy(self.lab.job_folder(name))
        fields = dict(fields)
        progress = fields.get("progress", job.get("progress"))
        if self.lab.jobs[name].get("plan") is not None and isinstance(progress, dict):
            # Every end of a plan's job writes what it spent. One that ends with no tally handed
            # over (stopped while it waited, an error nobody expected, an end before its gateway
            # started) has spent what its ledger says: "0" when it made no call. And the ledger
            # holds a line for every call a gateway of the job billed, so a job never ends at
            # less than its total: a side that failed before its tally reached the progress
            # (the second of two, the first's figure already written) is counted all the same.
            told, billed = wire.money(progress.get("spent_usd")), ledger_spent(self.lab.job_folder(name))
            if told is None or Decimal(billed) > Decimal(told):
                fields["progress"] = {**progress, "spent_usd": billed}
        ended = {**job, "ended_at": fields.pop("ended_at", None) or self.lab.stamp(), **fields}
        ended["record"] = self._record(self.lab.jobs[name], ended)
        self.lab.save_job(name, ended)
        job.update(ended)

    def _record(self, held: dict[str, Any], ended: dict[str, Any]) -> dict[str, Any] | None:
        """The result record an ending job made, `{id, send, system_id}`: the id the preview call
        answers for it when it is asked with the job's system, and the send setting and the
        system's id as `poisson.toml` holds them now, under the lab's lock, which a change of the
        setting takes too. It is written with the job's end and never moves.

        `None` for a job that made no such record: any kind but a comparison, a fix, a baseline
        and a smoke; one that failed or was stopped with no comparison made, though it kept part
        of a run; one of the demo's system; and one whose setup file cannot be read now."""
        lab = self.lab
        compared = made_comparison(held, ended)
        measured = ended.get("kind") in ("baseline", "smoke") and ended.get("status") == "done" and bool(held.get("runs"))
        if not (compared or measured):
            return None
        try:
            slug = ended["system"]
            folder = lab.folders().get(slug)
            if folder is None or importlib.import_module("poisson_labs.demo").record(folder) is not None:
                return None
            setup = setups.read(folder)
            if setup is None or setup.table is None:
                return None
            made = lab.comparison_id(slug, held) if compared else wire.derived_id(lab.install, "run", held["runs"][0]["prove_run"])
            id = setup.get("system", "id")
            return {"id": lab.result_id(made), "send": setup.cloud["send"], "system_id": id if isinstance(id, str) else None}
        except Exception:  # noqa: BLE001 - the job has ended, whatever its record could not be read from
            return None

    def _begin(self, name: str) -> None:
        with self.lab.lock:
            self.lab.jobs[name]["job"].update(status="running", started_at=self.lab.stamp())
            self.lab.save_job(name)

    def _run(self, name: str) -> None:
        held = self.lab.jobs[name]
        kind = held["job"]["kind"]
        moved = self.no_longer_approved(held)
        if moved is not None:
            status, fields, line = moved
            self._end(name, status, line=line, **fields)
            return
        family = new.job_kinds().get(kind)
        if family is not None:
            family(self, name, held)        # a job of a call contract 1.2 added: its family runs and ends it
        elif kind in ("propose", "import"):
            self._engine(name, held)
        else:
            self._sweep(name, held)

    # ---- the two jobs that are other modules' engines

    def _engine(self, name: str, held: dict[str, Any]) -> None:
        propose = held["job"]["kind"] == "propose"
        engine = engines.propose if propose else engines.read_result
        if engine is None:
            self._end(name, "failed", line=PROPOSER_ABSENT if propose else READER_ABSENT)
            return
        self._begin(name)
        try:
            made = engine(held["asks"])
        except Exception as error:  # noqa: BLE001 - the engine's own failure is the job's
            # A reader that refuses a file says why in one fixed line of its own.
            said = getattr(error, "line", None)
            fixed = "The setup proposer stopped with an error." if propose else "The result file could not be read."
            self._end(name, "failed", line=said if not propose and isinstance(said, str) and said.isprintable() and said else fixed)
            return
        result = None
        line = "The setup proposer finished." if propose else "The result file was read."
        if propose and isinstance(made, dict) and made.get("schema") == PROPOSAL_SCHEMA:
            # The proposal is the job's own file, and `GET /jobs/{job}` serves it under
            # `result.proposal` once the job is done.
            files.write_json(self.lab.job_folder(name) / PROPOSAL_NAME, made)
            result = {"proposal": made}
        elif not propose:
            # What the reader gave is kept under the home's imports
            # folder, and the job's result names the comparison it made.
            try:
                result = imports.keep(self.lab, str(held["asks"]), made)
            except imports.Unreadable as unreadable:
                self._end(name, "failed", line=unreadable.line)
                return
            except OSError:
                self._end(name, "failed", line="The result file could not be kept: a file could not be written.")
                return
            if result is None and made:
                line = imports.NAMED_NOTHING
        self._end(name, "done", line=line, result=result)

    # ---- a plan's job: Prove's sweep, and for a comparison its diff and check

    def _sweep(self, name: str, held: dict[str, Any]) -> None:
        from poisson_labs.runs import _arms as arms

        lab = self.lab
        job = held["job"]
        plan = lab.plans[held["plan"]]["plan"]
        slug = job["system"]
        folder = lab.folders().get(slug)
        setup = setups.read(folder) if folder is not None else None
        if folder is None or setup is None:
            self._end(name, "failed", line="The system's folder holds no poisson.toml.")
            return
        kind = job["kind"]
        baseline = approved.baseline(lab, plan) if kind == "compare" else None
        if kind == "compare" and baseline is None:
            self._end(name, "failed", line="This system has no baseline to compare against.")
            return
        arm = (plan.get("arm") or {}) if kind in ("compare", "smoke") else {}
        export = lab.job_folder(name) / arms.EXPORT_NAME if arm.get("kind") == "ref" else None
        try:
            status, fields, line = self._work(name, held, plan, slug, folder, setup, kind, baseline, arm, export)
        finally:
            # The export is gone before the job is served as ended, whatever its end.
            if export is not None:
                arms.remove(export)
        if status == "done" and kind == "baseline":
            self._demo_edit(name, slug, folder)
        self._end(name, status, line=line, **fields)

    def _demo_edit(self, name: str, slug: str, folder: Path) -> None:
        """When a demo system's first baseline is done: the demo's one edit is made in its own
        copy, and the job's log says so; with the tree not clean nothing is applied, and the
        log names the patch and the one command that applies it. No other system is touched."""
        lab = self.lab
        try:
            demos = importlib.import_module("poisson_labs.demo")
            if demos.of(folder) is None:
                return
            # A baseline of a copy of the demo that was deleted and laid again is no baseline of
            # this copy: only those made since this one was registered count.
            since = files.pointer_moment(lab.home, slug)
            earlier = [h for h in lab.jobs_of(slug) if h["job"].get("kind") == "baseline" and h["job"].get("status") == "done"
                       and h["job"].get("name") != name and _made_since(h["job"].get("created_at"), since)]
            said = demos.after_baseline(folder, first=not earlier, stamp=lab.stamp())
        except Exception:  # noqa: BLE001 - the baseline is done whatever became of the edit
            return
        if said is None:
            return
        if said["made"]:
            lab.log(name, demos.MADE_EDIT.format(label=said["label"], file=said["file"]))
        else:
            lab.log(name, demos.NOT_MADE.format(command=said["command"]))

    def _failed(self, held: dict[str, Any], reason: str, line: str, count: int | None = None) -> tuple[str, dict[str, Any], str]:
        """A job's failed end: `failed` in its file says why, `{reason, count}`."""
        with self.lab.lock:
            held["failed"] = {"reason": reason, "count": count}
        return "failed", {}, line

    def no_longer_approved(self, held: dict[str, Any]) -> tuple[str, dict[str, Any], str] | None:
        """The failed end of a job whose plan was made from a file that is another one now, or
        `None` when each is the one a person said yes to. Asked as the job leaves the queue and
        again before each of its sweeps, so nothing is paid for on a file nobody was shown."""
        if held.get("plan") is None:
            return None
        folder = self.lab.folders().get(held["job"]["system"])
        if folder is None or approved.setup_digest(folder) is None:
            return None                 # said by the job in its own words
        with self.lab.lock:
            why = approved.changed(self.lab.plans[held["plan"]], folder)
        return None if why is None else self._failed(held, "setup_changed", why)

    def _environment(self, folder: Path, setup: setups.Setup, names: list[str], *, replay: bool = False) -> dict[str, str]:
        """The environment the job hands its gateway: the server's own, with each key the run
        needs read for this job alone from where the plan found it, in the plan's order: a file
        of the keys folder, the shell, the folder's `.env`, the keychain. Nothing is put in the
        server's own environment, and Prove's child is given none of them (`child_environment`).
        A `replay` answers from recorded replies and sends no request on, so no place is asked
        for a key: the agent's client starts on the harness's placeholder, as in every run."""
        env = dict(os.environ) if replay else dict(sweep_environment(setup) or os.environ)
        wanted = [] if replay else list(dict.fromkeys([*names, *([setup.model_key] if getattr(setup, "model_key", None) else [])]))
        for key in wanted:
            value = files.read_key(key)
            if value is None and not env.get(key):
                value = setups.env_file_value(folder, key)
            if value is None and not env.get(key):
                value = files.read_keychain(key)
            if value is not None:
                env[key] = value
        # The rows a person agreed may be sent a key, for this job's gateway: it starts no run
        # that could send on a file with a row that asks and is not among them.
        env[AGREED_VARIABLE] = setups.agreed_variable(setups.read_hosts_agreed(self.lab.home, folder))
        # Only a job on another model names one, after this: never what the server was started with.
        env.pop(AGENT_MODEL_VARIABLE, None)
        return env

    def watch_the_first(self, name: str, path: Path, ended: threading.Event) -> None:
        """While a paid job's sweep runs: once its first conversation is written down, one that
        called the agent's model and captured no step of the agent (`uncaptured`) interrupts
        Prove, as a call that cannot be priced does. The rollout itself runs no later
        conversation, so nothing more is spent while Prove winds down.

        The file is written while the conversation is still the rollout's, before its outcome is
        judged and Prove has it to keep. It was paid for, so the spending ends at once and the
        interrupt waits until Prove's log counts one more conversation than it did before the
        file was there, until the sweep ends by itself, or for `FIRST_KEPT` seconds."""
        counted = self._counted()
        while not ended.wait(FIRST_LOOK):
            lost = uncaptured(path)
            if lost is None:
                counted = self._counted()
                continue
            if lost:
                self._on_fault(name, NO_AGENT_STEP, None, before_the_interrupt=lambda: self._wait_for_a_row(counted, ended))
            return

    def _counted(self) -> int:
        """How many conversations Prove's log says the sweep in hand has finished."""
        return int(self.events(self.run_folder())["done"] or 0)

    def _wait_for_a_row(self, counted: int, ended: threading.Event) -> None:
        """Until Prove has counted more than `counted` conversations or the sweep has ended, for
        `FIRST_KEPT` seconds at most."""
        until = time.monotonic() + FIRST_KEPT
        while self._counted() <= counted and time.monotonic() < until:
            if ended.wait(FIRST_LOOK):
                return

    def _on_cap(self, name: str) -> None:
        """The gateway's tally reached the plan's cap: the job interrupts Prove, as a person's
        stop does."""
        with self.wake:
            self.stopping.setdefault(name, "cap")
            child = self.child if self.now == name else None
        if child is not None:
            self._interrupt(child)

    def _on_fault(self, name: str, reason: str, model: Any, before_the_interrupt: Callable[[], None] | None = None) -> None:
        """A call the gateway could not price, or a first conversation with no step of the agent
        captured: the job is interrupted and fails. Its spending ends now, as at a person's
        stop: a conversation in flight is cut, and what was finished is kept. What has to be
        waited for before the interrupt is waited for once the spending has ended."""
        with self.wake:
            self.stopping.setdefault(name, reason)
            self.unpriced.setdefault(name, str(model))
            child = self.child if self.now == name else None
            followed = self.spending.get(name) if self.now == name else None
        if followed is not None:
            refuse_calls(followed[0])
        if before_the_interrupt is not None:
            before_the_interrupt()
        if child is not None:
            self._interrupt(child)

    def _work(self, name: str, held: dict[str, Any], plan: dict[str, Any], slug: str, folder: Path, setup: setups.Setup,
              kind: str, baseline: dict[str, Any] | None, arm: dict[str, Any], export: Path | None) -> tuple[str, dict[str, Any], str | None]:
        """Run a plan's job to its end, and say how it ended: its status, the fields of its
        record, and its last log line. It never ends the job itself."""
        from poisson_labs.runs import _arms as arms
        from poisson_labs.runs import _core as core
        from poisson_labs.runs import _spec as specs
        from poisson_labs.runs import _store as stores

        lab = self.lab
        job = held["job"]
        job_folder = lab.job_folder(name)
        lost = runs.lost_recording(plan, folder, arm.get("kind"))
        if lost is not None:
            return self._failed(held, "no_recording", lost)
        doc = specs.read(folder / files.SETUP_NAME) or {}
        changed = tools.changed_files(folder) if tools.is_checkout(folder) else None
        # The change itself, read before anything runs: what the folder holds later is not it.
        edit = edits.taken(folder, baseline["runs"][0].get("commit"), arm.get("commit") if export is not None else None, changed,
                           key_values_in_reach(setup, folder)) if kind == "compare" and baseline is not None and arm.get("kind") in ("working_tree", "ref") else None
        run_name = name if kind != "compare" else f"{slug}-arm-{name.rsplit('-', 1)[1]}"
        store = Path(tools.store_of(folder))
        arm_kind = arm.get("kind")
        # A demo system's own tree runs on the demo's recorded replies: the side its tree is.
        # A job follows its plan: only a plan made live runs a demo folder's tree live.
        live = runs.planned_live(plan)
        demo = runs.demo_of(folder, arm_kind, live=live) if export is None else None
        demo_tapes: Path | None = None
        demo_side: str | None = None
        if demo is not None:
            demos = importlib.import_module("poisson_labs.demo")
            side = demos.side_of(folder, demo)
            if side is None:
                return self._failed(held, "no_recording", demos.EDITED)
            demo_tapes, demo_side = demo.tapes(side), side
        replay = arm_kind == "replay" or demo is not None
        record = bool(plan.get("record")) and not replay

        # The code the run reads: the person's folder, or a commit exported into the job's own.
        code, setup_file, sha = folder, folder / files.SETUP_NAME, None
        if export is not None:
            sha = arm.get("commit")
            if not isinstance(sha, str) or not arms.export(folder, sha, export):
                return self._failed(held, "tool_failed", arms.why_not(folder, "The commit could not be exported from git.", sha))
            # The setup is the person's file as it stands now; the code beside it is the export's.
            code = arms.code_in(folder, export)
            if not arms.place_setup(code, setup_file):
                return self._failed(held, "tool_failed", "The setup file could not be put beside the exported commit.")
            setup_file = code / setup_file.name

        one = demo_smoke(folder, kind, plan.get("scenarios")) if demo is not None else None
        # A smoke is one conversation of each scenario, whatever the setup's replicates. Every other
        # run is the size its plan was priced at; a plan stored before that was kept is sized here.
        planned = lab.plans[held["plan"]]
        size = planned.get("size", planned.get("replicates"))
        replicates = 1 if one is not None or kind == "smoke" else size if size is not None else replicates_of(lab, folder, baseline, live=live)
        cost = plan_cost(plan, replay)
        spec = runs.write_spec(lab, name, setup=setup_file, code=code, scenarios=[one] if one is not None else run_scenarios(plan),
                               replicates=replicates, cost=cost)
        if spec is None:
            return self._failed(held, "setup_invalid", "The setup file could not be read.")
        core_sha = core.digest(code, setup.data, store=store, repo=setups.checkout_repo(folder), export=export is not None,
                               top=export)

        # The gateway, for the life of this job: every model call passes it, recorded or not.
        recording = plan.get("recording")
        tapes = lab.job_folder(recording) / "tapes" / runs.SIDE if replay and isinstance(recording, str) else None
        if demo is not None:
            tapes = demo_tapes
        names = [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
        env = self._environment(folder, setup, names, replay=replay)
        env["POISSON_LABS_SETUP"] = str(setup_file)
        env["POISSON_LABS_JOB"] = str(job_folder)       # an evaluation package's home
        arm_model = arm.get("model") if arm_kind in ("model", "local") else None
        if arm_model:
            env[AGENT_MODEL_VARIABLE] = str(arm_model)
        # A paid run whose setup asks for a capture looks at its first conversation. A replay
        # pays for nothing, a smoke is one conversation, and a setup that names no instrument
        # asked for no capture. A pull request's check is a compare job, and is looked at as one.
        first = job_folder / FIRST_NAME
        looked_at = not replay and kind != "smoke" and bool(capture_of(doc)[0])
        if looked_at:
            env[FIRST_VARIABLE] = str(first)
        else:
            env.pop(FIRST_VARIABLE, None)
        tape = importlib.import_module("poisson_labs.tape")
        pinned = runs.manifest_date(tapes) if replay else pin_date(doc, lab.now())
        # What the run is about to measure: a later plan tells from it whether the code has
        # changed since, and its record which agent ran.
        start = measured.at_start(folder, setup_file, exported=sha, pinned=pinned, job=job_folder, side=runs.SIDE, spec=spec, export=export,
                                  model=measured.model_of(arm))
        env.update(start.version.environ())
        try:
            session = tape.gateway(
                mode="replay" if replay else "record" if record else "live", folder=job_folder, side=runs.SIDE, environ=env,
                cap_usd=str(plan["cap_usd"]), tapes=tapes, commit=start.commit["sha"] if start.commit is not None else None,
                model=arm_model,
                local=tape.local_address(os.environ) if arm_kind == "local" else None, pinned_date=pinned,
                # Each conversation's line says what scenario it ran, as the setup it ran on had it.
                scenario_sha256=runs.digests(folder, setup_file, sha),
                on_cap=lambda: self._on_cap(name), on_fault=lambda reason, model=None: self._on_fault(name, str(reason), model))
        except Exception as refused:  # noqa: BLE001 - a setup the gateway cannot start on
            return self._failed(held, "setup_invalid", f"The gateway could not start on this setup file: {runs._plain(str(refused), folder)}")
        closed = False
        ended = threading.Event()
        self.follow(name, session)
        try:
            env.update({key: str(value) for key, value in dict(session.environ).items()})
            words = [*sweep_words(plan, run_name), str(spec), *pairing(baseline, replicates), *runs.run_words(demo, kind)]
            args = tools.prove(folder, *words)
            if kind == "smoke":
                tools.overlook(folder, make=True)
            try:
                before = set(os.listdir(store))
            except OSError:
                before = set()
            if name in self.stopping:
                return "stopped", {"stop_reason": "person"}, "Stopped before Prove started."
            if (moved := self.no_longer_approved(held)) is not None:
                return moved
            try:
                # The gateway keeps `env`, keys and all; Prove and the agent's processes get none.
                child = subprocess.Popen([tools.find(tools.PROVE), *args], cwd=str(code), preexec_fn=tools.own_group,  # noqa: S603
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         env=child_environment(env, setup))
            except (OSError, wire.Refuse):
                return self._failed(held, "tool_failed", "poisson-prove could not be started.")
            with self.wake:
                self.child, self.before, self.store = child, before, store
                stop_now = name in self.stopping
            self._begin(name)
            lab.log(name, "Prove's sweep started.")
            if stop_now:
                self._interrupt(child)
            if looked_at:
                threading.Thread(target=self.watch_the_first, args=(name, first, ended), daemon=True).start()
            out, err, left_running = tools.read_to_end(child)
            code_ = child.returncode
            session.close()
            closed = True
            if left_running:
                lab.log(name, left_running)
        finally:
            ended.set()
            if not closed:
                try:
                    session.close()
                except Exception:  # noqa: BLE001, S110 - a gateway that will not close twice
                    pass

        run_folder = self.run_folder()
        seen = self.events(run_folder)
        try:
            sweep = wire.loads_exact(out.decode("utf-8", "replace"))
        except ValueError:
            sweep = None
        sweep = sweep if isinstance(sweep, dict) else {}
        run_id = sweep.get("run_id") if isinstance(sweep.get("run_id"), str) else (seen["run_id"] or (run_folder.name if run_folder else None))
        progress = dict(job["progress"])
        for ours, theirs in (("episodes_done", "done"), ("episodes_total", "total"), ("failed_not_agent", "errored")):
            if seen[theirs] is not None:
                progress[ours] = seen[theirs]
        progress["spent_usd"] = spent(session)
        # What the run left: its rows, read once through Prove's own reader.
        rows: list[dict[str, Any]] | None = None
        if run_id is not None:
            try:
                rows = stores.rows(store, str(run_id))
            except Exception:  # noqa: BLE001 - Prove not importable, or a run its reader cannot read
                rows = None
        # Its files are read a second time here, which nobody else's call has to wait for.
        ended = measured.at_end(start, rows, spec)
        with lab.lock:
            job["progress"] = progress
            if run_id is not None:
                held["runs"] = [measured.kept(ended, name=run_name, role=ROLE[kind], prove_run=str(run_id), core_sha256=core_sha, arm=arm_kind,
                                              spent_usd=progress["spent_usd"])]
        with self.wake:
            self.child = None
            why = self.stopping.get(name)
            unpriced = self.unpriced.get(name)
        if out.strip():
            files.write_atomic(job_folder / "sweep.json", out)        # as printed, whatever comes of it

        for host in stores.refused_hosts(rows or []):
            lab.log(name, f"A conversation called a host no [[hosts]] row names: {host}")
        for line in stores.left_out(rows or []):
            lab.log(name, line)
        dropped = getattr(session, "dropped", 0)
        if dropped:
            lab.log(name, f"{dropped} recording{'s were' if dropped != 1 else ' was'} dropped: a tape would have held a key's value.")
        if record and run_id is not None:
            self._seal(name, tape, job_folder, store, str(run_id), rows)
        misses = 0
        if replay:
            misses = self._replayed(tape, job_folder, tapes, rows)
            counted = getattr(session, "conversations_missed", None)
            misses = counted if misses and isinstance(counted, int) and counted > 0 else misses

        if looked_at and (why == NO_AGENT_STEP or (why is None and uncaptured(first))):
            # The first conversation is kept as it came out; nothing after it was paid for.
            status, fields, line = self._failed(held, NO_AGENT_STEP, no_agent_step_line(doc, progress["spent_usd"]), 1)
            refused_by_host = importlib.import_module("poisson_labs.words").host_refused(getattr(session, "rejected", None))
            if refused_by_host is not None:
                line = f"{line} {refused_by_host}"
        elif why == "person":
            status, fields, line = "stopped", {"stop_reason": "person"}, "Stopped. Prove kept the conversations that had finished."
        elif why == "cap" or sweep.get("stopped_by") == STOPPED_BY_COST:
            # The gateway's tally reached the cap. Prove is given no cap of its own.
            status, fields, line = "stopped", {"stop_reason": "cap"}, "Stopped at the cap, with no verdict."
            refused = refused_call(session, plan.get("cap_usd"))
            if refused is not None:
                # The tally was under the cap: a call's hold did not fit what was left. The job
                # says which call, and what to set.
                fields["refused_call"], line = refused
        elif why is not None:
            status, fields, line = self._failed(held, "cannot_price", f"A call to the model {unpriced} could not be priced, so the run was stopped.", 1)
        elif code_ == 130:
            status, fields, line = "stopped", {"stop_reason": "person"}, "Stopped. Prove kept the conversations that had finished."
        elif misses:
            said = (importlib.import_module("poisson_labs.demo").EDITED if demo is not None
                    else f"{misses} conversation{'s' if misses != 1 else ''} asked for a reply that is not on the tape.")
            status, fields, line = self._failed(held, "tape_miss", said, misses)
        elif code_ == 0 and run_id is not None and sweep.get("schema") != runs.SWEEP_SCHEMA:
            reason, said = tools.unread(sweep.get("schema"), runs.SWEEP_SCHEMA)
            status, fields, line = self._failed(held, reason, said or "Prove printed a sweep document this version of the lab does not know.")
        elif code_ == 0 and run_id is not None and kind == "smoke" and not replay and (errored := all_errored(rows)) is not None:
            # A live smoke asks whether the system runs, and it did not: every conversation
            # ended in the system's own error. A replay gives back what its recording holds.
            first_limit = stores.call_limit((rows or [{}])[0])
            said = importlib.import_module("poisson_labs.words").all_errored(errored[0], getattr(session, "rejected", None), errored[1], limit=first_limit)
            if first_limit is None and (later := call_limit(rows)) is not None:
                said = f"{said} {later}"         # the first ended another way, and a later one at the limit
            status, fields, line = self._failed(held, "all_errored", said, errored[0])
        elif code_ == 0 and run_id is not None:
            status, fields, line = "done", {}, "Prove's sweep finished."
            if kind == "baseline" and (errored := all_errored(rows)) is not None:
                # A baseline of a system that errors every time is still a baseline a fix can
                # be measured against: it is done, and its last line says what it holds.
                if stores.call_limit((rows or [{}])[0]) is None:        # else that is the reason, and is said below
                    line = f"{line} {importlib.import_module('poisson_labs.words').all_errored(errored[0], getattr(session, 'rejected', None), errored[1], fix=False)}"
        elif code_ in (1, 3):
            status, fields, line = self._failed(held, "prove_failed", self._last_line(err, setup, folder=folder, names=names, replay=replay))
        else:
            status, fields, line = self._failed(held, "tool_failed", self._last_line(err, setup, folder=folder, names=names, replay=replay))

        if status == "done" and kind == "baseline":
            fields["result"] = {"kind": "baseline", "id": wire.derived_id(lab.install, "run", str(run_id)), "name": run_name}
        elif status == "done" and kind == "smoke":
            fields["result"] = {"kind": "run", "id": wire.derived_id(lab.install, "run", str(run_id)), "name": run_name}
            # A smoke is read for no change, and it still ended some way: how its conversations
            # ended is the result's sentence and the end of the job's last line.
            ended = outcomes_sentence(rows)
            if ended is not None:
                fields["result"]["sentence"] = ended
                line = f"{line} {ended}"
            if each := endings.one_by_one(rows, doc):
                fields["result"]["each"] = each
                for one in each:
                    lab.log(name, one)
        elif kind == "compare" and (status == "done" or fields.get("stop_reason") == "cap") and run_id is not None:
            assert baseline is not None
            comparison = {"name": name, "before": baseline["runs"][0]["name"], "after": run_name,
                          "label": arm.get("model") if arm_kind == "model" else None,
                          "files": [one["path"] for one in edit or []],
                          "arm": plan.get("arm"), "left_out": []}
            # Always kept, `None` for a run that was not on the demo's recorded replies: one an
            # earlier version made holds no such key.
            comparison["demo_side"] = demo_side
            if edit is not None:
                comparison[edits.FIELD] = edit
            if status == "done":
                failed = self._diff_and_check(name, held, folder, doc, baseline["runs"][0]["prove_run"], str(run_id), comparison, setup,
                                              names=names, replay=replay)
                if failed is not None:
                    status, fields, line = failed
            if status != "failed":
                with lab.lock:
                    held["comparison"] = comparison
            if status == "done":
                said = lab.verdict_of(held)
                fields["result"] = {"kind": "comparison", "id": lab.comparison_id(slug, held), "name": name,
                                    "verdict": said["verdict"], "sentence": said["sentence"]}
        limited = call_limit(rows)
        if status in ("done", "stopped") and limited is not None:
            # Some conversations were stopped at the limit on their model calls. The job says so as
            # it ends, and holds the sentence for whoever shows its result.
            line = f"{line} {limited}"
        if status == "done":
            unread = endings.unread_rules(rows, doc, None if baseline is None else lambda: stores.rows(store, str(baseline["runs"][0]["prove_run"])))
            if unread is not None:
                lab.log(name, unread)
            fields["result"].update(notes(held if kind != "smoke" else {}, limited, unread))
        fields["ended_at"] = lab.stamp()
        if status in ("done", "stopped"):
            # What became of the runs file is the end of the job's last line, so a file that was
            # not updated is the last thing the log says.
            unwritten = self._layer(slug, folder, doc, store, wire.parse_utc(fields["ended_at"]) or lab.now())
            if unwritten is not None:
                line = f"{line} {unwritten}" if line else unwritten
        return status, fields, line

    def _seal(self, name: str, tape: Any, job_folder: Path, store: Path, run_id: str, rows: list[dict[str, Any]] | None) -> None:
        """Seal the side this job recorded from its Prove rows:
        each tape's header, the side's manifest, and `tapes.json`."""
        from poisson_labs.runs import _store as stores

        salt = None
        if rows is not None:
            try:
                salt = stores.salt(store, run_id)
            except Exception:  # noqa: BLE001 - a manifest Prove's reader cannot give
                salt = None
        try:
            sealed = tape.seal(folder=job_folder, side=runs.SIDE, rows=rows, run=run_id, salt=salt)
        except Exception:  # noqa: BLE001 - tapes that cannot be sealed are left as the gateway closed them
            self.lab.log(name, "The recording could not be sealed.")
            return
        if rows is None:
            self.lab.log(name, "The recording's tapes keep no outcome: Prove's rows could not be read.")
        removed = sealed.get("removed") if isinstance(sealed, dict) else 0
        if removed:
            self.lab.log(name, f"{removed} recording{'s were' if removed != 1 else ' was'} removed: the conversation did not end.")

    def _replayed(self, tape: Any, job_folder: Path, tapes: Path | None, rows: list[dict[str, Any]] | None) -> int:
        """After a replay: how many conversations missed, and the count whose trace changed
        shape written into `replay.json`."""
        try:
            report = files.read_json(job_folder / "replay.json")
        except (OSError, ValueError):
            report = None
        missed = [m for m in (report.get("misses") or []) if isinstance(m, dict)] if isinstance(report, dict) else []
        if rows is not None and tapes is not None:
            try:
                tape.faithful(folder=job_folder, tapes=tapes, rows=rows)
            except Exception:  # noqa: BLE001, S110 - a report that cannot be completed keeps its count as written
                pass
        if not missed:
            return 0
        errored = [row for row in rows or [] if row.get("outcome") is None and str(row.get("error") or "").startswith(("ReplayMiss", "EpisodeNotRecorded"))]
        return len(errored) or len(missed)

    def _diff_and_check(self, name: str, held: dict[str, Any], folder: Path, doc: dict[str, Any], before: str, after: str,
                        comparison: dict[str, Any], setup: setups.Setup, *, names: Any = (),
                        replay: bool = False) -> tuple[str, dict[str, Any], str] | None:
        """Prove's `diff` and `check` of the baseline's run and the arm's, once each, each kept
        as printed. `check` is asked about every outcome `diff` compares (`check_events`), one
        `--event` each, under the rule the setup lists (`check_rule`). `check`'s exit 4 is an answer. Returns the
        job's failed end when one of them failed, by Prove's documented codes: 1 is
        Prove's refusal, anything else but 0 (and `check`'s 4) is the lab's own wrong command."""
        asked = [*check_events(doc), *check_rule(doc)]
        for verb, extra, fine in (("diff", [], (0,)), ("check", asked, (0, 4))):
            try:
                ran = tools.run(tools.PROVE, tools.prove(folder, verb, before, after, *extra), folder)
            except wire.Refuse:
                return self._failed(held, "tool_failed", f"poisson-prove {verb} could not be run.")
            if ran.code == 1 or ran.code not in fine:
                return self._failed(held, "prove_failed" if ran.code == 1 else "tool_failed",
                                    self._last_line(ran.err.encode("utf-8"), setup, f"Prove's {verb} stopped with an error.",
                                                    folder=folder, names=names, replay=replay))
            try:
                printed = wire.loads_exact(ran.out)
            except ValueError:
                return self._failed(held, "tool_failed", f"poisson-prove {verb} printed no document.")
            files.write_atomic(self.lab.job_folder(name) / f"{verb}.json", ran.out.encode("utf-8"))
            if verb == "diff":
                left_out = printed.get("left_out") if isinstance(printed, dict) else None
                comparison["left_out"] = [wire.plain(one) for one in left_out] if isinstance(left_out, list) else []
            elif not isinstance(printed, dict) or printed.get("schema") != runs.CHECK_SCHEMA:
                reason, said = tools.unread(printed.get("schema") if isinstance(printed, dict) else None, runs.CHECK_SCHEMA)
                return self._failed(held, reason, said or "Prove printed a check document this version of the lab does not know.")
            self.lab.log(name, f"Prove's {verb} finished.")
        return None

    @staticmethod
    def _outcomes(folder: Path, *runs: str) -> set[str] | None:
        """The outcomes the conversations of these Prove runs ended with, from Prove's own
        reader; `None` when a run's rows cannot be read."""
        from poisson_labs.runs import _store as stores

        carried: set[str] = set()
        try:
            for run in runs:
                carried |= {str(row["outcome"]) for row in stores.rows(Path(tools.store_of(folder)), run) if row.get("outcome") is not None}
        except Exception:  # noqa: BLE001 - whatever stops the reader, what the runs carry is not known
            return None
        return carried

    @staticmethod
    def _last_line(err: bytes, setup: setups.Setup, fixed: str = "Prove's sweep stopped with an error.", *,
                   folder: Path | None = None, names: Any = (), replay: bool = False) -> str:
        """What the tool said, for a failed job's log: the last line it wrote that starts
        `error:`, kept as written and said as its error line, never the `next:` step after it.
        With no such line (a crash that ends in a traceback) it is the last line it wrote, said
        as its last line. A line that holds the value of a key is never kept: the fixed line
        stands in its place. The key's value is looked for in the whole line, before the line is
        cut to its length, so a key that lies across the cut leaves no part of itself; the keys
        are those of every place the job read one (`key_values`): a `replay` asks no keychain."""
        lines = [line.strip() for line in err.decode("utf-8", "replace").splitlines() if line.strip()]
        if not lines:
            return fixed
        errors = [line for line in lines if line.startswith("error:")]
        lead, whole = ("Its error line", errors[-1]) if errors else ("Its last line", lines[-1])
        kept = whole[:400]
        if any(value in whole for value in key_values(setup, folder, names, keychain=not replay)) or not kept.isprintable():
            return fixed
        return f"{fixed} {lead}: {kept}"

    def _layer(self, slug: str, folder: Path, doc: dict[str, Any], store: Path, ended: datetime) -> str | None:
        """Write the runs file through the downstream layer's `write_runs`: one fact for each
        conversation that has a scenario and captured steps, from every run of the system's store
        that ran the folder's own code and model, with the time the core last changed. With Prove
        not importable the file is left as it was. Returns the words that say the file was not
        written, for the job's log, or `None` when it was."""
        from poisson_labs.runs import _core as core
        from poisson_labs.runs import _store as stores

        lab = self.lab
        try:
            f7 = importlib.import_module("poisson_labs.downstream")
            made = lab.run_names(slug)
            listed: list[tuple[str, datetime]] = []
            stamped: list[tuple[datetime, str | None]] = []
            for entry in tools.runs_document(folder)["runs"]:
                at = wire.parse_utc(entry.get("created_at")) if isinstance(entry, dict) else None
                if at is None or not isinstance(entry.get("run_id"), str):
                    continue
                known = made.get(entry["run_id"])
                digest = known.get("core_sha256") if known else None
                stamped.append((at, digest if isinstance(digest, str) else None))
                # A `ref`, `model` or `local` arm ran other code or another model than the folder
                # holds: its rows are not the folder's. A replayed run's are.
                if known is not None and known.get("arm") in ("ref", "model", "local"):
                    continue
                listed.append((entry["run_id"], at))
            facts = stores.facts(store, listed, f7.RunFact)
            data = (folder / files.SETUP_NAME).read_bytes()
            changed = core.changed_at(stamped, core.digest(folder, data, store=store, repo=setups.checkout_repo(folder)), ended)
            written = f7.write_runs(folder / files.SETUP_NAME, core_changed_at=changed, runs=facts)
        except stores.ProveMissing:
            return "The runs file was not updated: Prove's reader could not be imported."
        except Exception:  # noqa: BLE001 - the downstream layer's or a tool's; a job still ends
            return "The runs file was not written."
        if not isinstance(written, str):
            return f"The runs file was not written: {getattr(written, 'reason', 'refused')}."
        return None


def host_keys(setup: setups.Setup) -> list[str]:
    """The variables a setup's `[[hosts]]` rows read their keys from. Never a key."""
    hosts = (setup.table or {}).get("hosts") if hasattr(setup, "table") else None
    return [row["env"] for row in hosts if isinstance(row, dict) and isinstance(row.get("env"), str)] if isinstance(hosts, list) else []


def plan_cost(plan: dict[str, Any], replay: bool) -> Any:
    """What a rollout is declared to cost in the job's spec: nothing for a run on recorded
    replies; else the figure the plan was approved on, its measured one with its basis, never
    worked out again when the job starts; else no figure, and the run is not priced."""
    from poisson_labs.runs import _spec as specs

    if replay:
        return specs.Cost(Decimal(0))
    return runs.measured_cost(plan.get("measure"))


def pin_date(doc: dict[str, Any], now: datetime) -> str:
    """The one date every conversation of a job runs on: the setup's `[pin] date`,
    else the job's start date in UTC."""
    pin = doc.get("pin") if isinstance(doc.get("pin"), dict) else {}
    held = pin.get("date")
    if isinstance(held, str) and held:
        return held
    if hasattr(held, "isoformat"):
        return str(held.isoformat())
    return now.astimezone(wire.UTC).date().isoformat()


def refused_call(session: Any, cap: Any, after: str = "There is no verdict.") -> tuple[dict[str, Any], str] | None:
    """The call a job's gateway refused before it was sent while the tally was under the cap,
    and the job's last line for it, ending with `after`; `None` when the tally reached the cap,
    which is then what stopped the job."""
    refused = getattr(session, "refused_call", None)
    if not isinstance(refused, dict):
        return None
    try:
        if Decimal(str(getattr(session, "spent_usd", None) or "0")) >= Decimal(str(cap)):
            return None
    except ArithmeticError:
        return None
    said = importlib.import_module("poisson_labs.words").refused_call(refused, wire.money(cap))
    return None if said is None else (dict(refused), f"{said} {after}".strip())


def refused_stop(session: Any, cap: Any, after: str = "There is no verdict.") -> tuple[str, dict[str, Any], str] | None:
    """A job's stopped end for a call refused before it was sent, as `refused_call` finds it."""
    refused = refused_call(session, cap, after)
    return None if refused is None else ("stopped", {"stop_reason": "cap", "refused_call": refused[0]}, refused[1])


def outcomes_sentence(rows: list[dict[str, Any]] | None) -> str | None:
    """How a run's conversations ended, in one sentence: each outcome with how many of the
    run's conversations ended on it, the most common first ("1 of 1 conversation ended
    forbidden_action."). `None` for a run whose rows could not be read or hold no outcome. An
    outcome's name is the setup's own word, written with its printable characters."""
    ended = [row.get("outcome") for row in rows or [] if isinstance(row, dict) and isinstance(row.get("outcome"), str) and row["outcome"]]
    if not ended:
        return None
    counts: dict[str, int] = {}
    for outcome in ended:
        counts[outcome] = counts.get(outcome, 0) + 1
    total = len(ended)
    said = [f"{n} of {total} conversation{'' if total == 1 else 's'} ended {''.join(ch for ch in outcome if ch.isprintable())}"
            for outcome, n in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))]
    return "; ".join(said) + "."


def all_errored(rows: list[dict[str, Any]] | None) -> tuple[int, str | None] | None:
    """For a run whose every conversation ended in the system's own error: how many there were
    and the kind of the first error; `None` for any other run, and for one with no rows."""
    if not rows or any(row.get("outcome") != runs.APP_ERROR for row in rows):
        return None
    meta = rows[0].get("meta")
    lab = meta.get("lab") if isinstance(meta, dict) else None
    error = lab.get("error") if isinstance(lab, dict) else None
    kind = error.get("type") if isinstance(error, dict) else None
    return len(rows), kind if isinstance(kind, str) else None


def call_limit(rows: list[dict[str, Any]] | None) -> str | None:
    """The sentence of a run in which a conversation was stopped at the limit on its model calls,
    with that limit and the line that sets it; `None` when none was."""
    from poisson_labs.runs import _store as stores

    limit = next((held for row in rows or [] if (held := stores.call_limit(row)) is not None), None)
    said = importlib.import_module("poisson_labs.words").call_limit(limit)
    return said if isinstance(said, str) else None


def notes(held: dict[str, Any], limited: str | None, unread: str | None = None) -> dict[str, str]:
    """What a finished job's result says beside itself, in the words layer's own sentences:
    `call_limit`, that a conversation was stopped at the limit on its model calls,
    `rule_unread`, that a rule on a tool could not be read (`_ended.unread_rules`), and
    `any_answer`, that the runs of `held` were made while any answer at all was a success."""
    said = {name: one for name, one in (("call_limit", limited), ("rule_unread", unread)) if one is not None}
    if any(isinstance(run, dict) and run.get("any_answer") is True for run in held.get("runs") or []):
        said["any_answer"] = importlib.import_module("poisson_labs.words").ANY_ANSWER
    return said


def spent(session: Any, sweep: Any = None) -> str | None:
    """What a job's side has spent: its gateway's tally, the sum of what each call was priced
    at. The cap is held against this figure and no other: what Prove prints as a run's cost is
    its own estimate and is never put in its place. (`sweep` is taken and not read.)"""
    return wire.money(getattr(session, "spent_usd", None))
