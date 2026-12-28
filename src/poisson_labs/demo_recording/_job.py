"""The demo recording job: one job, two recorded sides on one salt, then the replays and Prove's
comparisons at $0, and `demo.json` when every gate passed.

In order: gate 1, before anything is spent; the two trees, the source commit exported twice and
the planted change applied to the second; the base side, recorded and sealed; gate 2, the change
library's reach of the changed file on that baseline; the change side, paired with the base run
under what is left of the cap, recorded and sealed; the four replays and Prove's two `diff`s,
which are gates 3 and 4; `demo.json`. A pilot records its two sides, replays its base side,
makes one `diff`, and writes no `demo.json`.

Nothing is recorded twice, whatever a gate says. A gate that does not pass is a result, not a
failure of the lab: the job ends `done`, with every document kept and no `demo.json`.

Everything is written in the job's own folder: the trees, the sweep files, Prove's store, the
tapes. The registered checkout is only read (`git archive`, `rev-parse`, `status --porcelain`).
Each side's model calls pass the lab's gateway in record mode, through the recorder at the seam,
and each side is sealed through the recorder once its session is closed, on every end. The
replays' gateways hold no upstream address.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _spec as specs
from poisson_labs.runs import _store as stores
from poisson_labs.server import _files as files
from poisson_labs.server import _jobs as jobs
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire
from poisson_labs.server import engines
from poisson_labs.words import _demo as said

from . import _manifest as manifests
from . import _plan as plans
from . import _reach as reach
from . import _trees as trees

KIND = plans.KIND
STORE_NAME = "store"
SWEEP_NAME = {"base": "sweep_base.json", "change": "sweep_change.json"}
DIFF_ALL, DIFF_FIRST = "diff_all.json", "diff_first.json"
REPLAY_NAME = "replay.json"
#: The four replays, in the order they run, each under its side word.
REPLAY_SMOKE, REPLAY_BASE, REPLAY_FIRST, REPLAY_ALL = "replay-smoke", "replay-base", "replay-first", "replay-all"
REPLAY_SIDES = (REPLAY_SMOKE, REPLAY_BASE, REPLAY_FIRST, REPLAY_ALL)
DIFF_SCHEMA = "poisson-prove.diff/1"
#: The variable that names where the rollout's own interpreter writes down its packages.
PACKAGES_VARIABLE = "POISSON_LABS_PACKAGES"
#: The variable that names where the rollout writes down what its first conversation captured,
#: the file's name in the job's folder, the reason a job fails for when that conversation
#: called the agent's model and captured no step of the agent, and how often the job looks for
#: the file while the base side's sweep runs. They are every paid job's, and so is the rule
#: that reads the file (`jobs.uncaptured`).
FIRST_VARIABLE = jobs.FIRST_VARIABLE
FIRST_NAME = jobs.FIRST_NAME
NO_AGENT_STEP = jobs.NO_AGENT_STEP
#: What Prove's own document says of a sweep it stopped at a cap of its own.
STOPPED_BY_COST = "max_cost"
FIRST_LOOK = jobs.FIRST_LOOK
#: The first release of Prove a demo is recorded on, and what a final release's version is.
PROVE_FLOOR = (0, 5, 0)
_FINAL = re.compile(r"[0-9]+(\.[0-9]+)*")
WORSE = "worse"

Ending = tuple[str, dict[str, Any], str | None]


class _Stop(Exception):
    """The job's end, raised from wherever it was found."""

    def __init__(self, ending: Ending) -> None:
        super().__init__(ending[0])
        self.ending = ending


def gate_entry(passed: bool | None = None, read: list[str] | None = None, sentence: str | None = None) -> dict[str, Any]:
    return {"passed": passed, "read": list(read or []), "sentence": sentence}


def run(worker: Any, name: str, held: dict[str, Any]) -> None:
    """Run a demo recording job to its end in the worker's thread, and end it. The trees are
    gone before the job is served as ended, whatever its end, and the job's block is in its file."""
    lab = worker.lab
    into = lab.job_folder(name) / trees.TREES
    block: dict[str, Any] = {"pilot": None, "salt": None, "design_sha256": None, "sides": {"base": None, "change": None},
                             "gates": {number: gate_entry() for number in ("1", "2", "3", "4")}, "demo_json": None}
    with lab.lock:
        held[KIND] = block
    try:
        try:
            status, fields, line = _work(worker, name, held, block, into)
        except _Stop as stop:
            status, fields, line = stop.ending
    finally:
        trees.remove(into)
        with worker.wake:
            worker.earlier.pop(name, None)
    worker._end(name, status, line=line, **fields)


def prove_version() -> str | None:
    """The version word `poisson-prove --version` prints, without the Python it names."""
    try:
        done = subprocess.run([tools.find(tools.PROVE), "--version"], stdin=subprocess.DEVNULL, capture_output=True,  # noqa: S603
                              timeout=tools.TOOL_TIMEOUT, env=tools.without_keys(os.environ))
    except (OSError, subprocess.SubprocessError, wire.Refuse):
        return None
    words = done.stdout.decode("utf-8", "replace").split()
    if done.returncode != 0 or len(words) < 2 or words[0] != tools.PROVE:
        return None
    return words[1]


def final_at_or_above(version: str | None) -> bool:
    """Whether a version is a final release at or above the floor: digits and dots only."""
    if version is None or _FINAL.fullmatch(version) is None:
        return False
    parts = tuple(int(part) for part in version.split("."))
    return (parts + (0, 0, 0))[:max(3, len(parts))] >= PROVE_FLOOR


def side_cost(plan: Any, side: str) -> Any:
    """What a rollout of one side is declared to cost in its sweep file: the side's measured
    figure as the plan carries it, so the job runs the file the plan was approved on."""
    measure = plan.get("measure") if isinstance(plan, dict) and isinstance(plan.get("measure"), dict) else {}
    return runs.measured_cost(measure.get(side))


def capture_of(doc: Any) -> tuple[list[str], list[str]]:
    """The setup's `[capture]` table: what it instruments, and the packages it names for that."""
    capture = doc.get("capture") if isinstance(doc, dict) and isinstance(doc.get("capture"), dict) else {}

    def names(key: str) -> list[str]:
        held = capture.get(key)
        return [one for one in held if isinstance(one, str) and one] if isinstance(held, list) else []

    return names("instrument"), names("packages")


def no_agent_step_line(doc: Any, spent_usd: Any) -> str:
    """The last line of a recording stopped at its first conversation: what was not captured,
    the package to install when an instrumentor is missing, and what was spent."""
    return jobs.recording_no_agent_step_line(doc, spent_usd)


def session_close(session: Any) -> None:
    if session is None:
        return
    try:
        session.close()
    except Exception:  # noqa: BLE001, S110 - a gateway that will not close twice
        pass


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def worse_scenarios(diff: Any) -> set[str]:
    """The scenarios with a cell that Prove's `diff/1` reads as worse."""
    found: set[str] = set()
    events = diff.get("by_event") if isinstance(diff, dict) else None
    for held in events.values() if isinstance(events, dict) else []:
        for cell in held.get("cells") or [] if isinstance(held, dict) else []:
            config = cell.get("config") if isinstance(cell, dict) else None
            if isinstance(cell, dict) and cell.get("verdict") == WORSE and isinstance(config, dict) and isinstance(config.get("scenario"), str):
                found.add(config["scenario"])
    return found


def _work(worker: Any, name: str, held: dict[str, Any], block: dict[str, Any], into: Path) -> Ending:  # noqa: C901
    lab = worker.lab
    job = held["job"]
    plan = wire.plain(lab.plans[held["plan"]]["plan"])
    asked = plan.get(KIND) if isinstance(plan.get(KIND), dict) else {}
    slug = job["system"]
    folder = lab.folders().get(slug)
    job_folder = lab.job_folder(name)
    store = job_folder / STORE_NAME
    gates = block["gates"]
    pilot = asked.get("pilot") is True
    block.update(pilot=pilot, salt=asked.get("salt"), design_sha256=asked.get("design_sha256"))

    def failed(reason: str, line: str, count: int | None = None) -> _Stop:
        return _Stop(worker._failed(held, reason, line, count))

    def gate_1_failed(reason: str, line: str | None = None) -> _Stop:
        gates["1"] = gate_entry(False, [], said.GATE_1_FAILED)
        return failed(reason, line or said.REASONS.get(reason) or said.GATE_1_FAILED)

    # ---- gate 1, before anything is spent: what the plan checked, checked again
    commit, patch, file, salt = asked.get("commit"), plan.get("patch"), asked.get("file"), asked.get("salt")
    scenarios, replicates, max_mde, design = asked.get("scenarios"), asked.get("replicates"), asked.get("max_mde"), asked.get("design")
    if folder is None or not all(isinstance(one, str) and one for one in (commit, patch, file, salt, max_mde)) \
            or not isinstance(scenarios, list) or not scenarios or not isinstance(replicates, int) or not isinstance(design, dict):
        raise gate_1_failed("not_ready", "This plan does not say what a demo recording records.")
    if plans.design_digest(design) != asked.get("design_sha256") or design.get("scenarios") != scenarios \
            or design.get("replicates") != replicates or design.get("max_mde") != max_mde:
        raise gate_1_failed("plan_changed")
    made, started = wire.parse_utc(plan.get("created_at")), wire.parse_utc(job.get("created_at"))
    if made is None or started is None or started < made or files.read_text(job_folder / "ledger.jsonl"):
        raise gate_1_failed("plan_made_later")
    if not plans.clean(folder):
        raise gate_1_failed("not_a_clean_checkout")
    if arms.resolve(folder, commit) != commit:
        raise gate_1_failed("old_commit_unknown")
    version = prove_version()
    if not final_at_or_above(version):
        raise gate_1_failed("prove_version")
    if not pilot:
        earlier = plans.recorded_by(lab, slug, str(asked.get("design_sha256")), but=name)
        if earlier is not None:
            raise gate_1_failed("design_recorded")

    # ---- the two trees
    try:
        trees.export(folder, commit, into)
        planted = trees.plant(into, patch)
    except trees.Refused as refused:
        if refused.reason != "patch_refused":
            raise gate_1_failed("tool_failed", arms.why_not(folder, "The commit could not be exported from git.", commit)) from refused
        raise gate_1_failed("patch_refused") from refused
    if planted != file:
        raise gate_1_failed("patch_refused")
    base_tree, change_tree = into / trees.BASE, into / trees.CHANGE
    tree_of = {"base": base_tree, "change": change_tree}
    setup = setups.read(base_tree)
    doc = specs.read(base_tree / files.SETUP_NAME) or {}
    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    if setup is None or setup.problems(slug):
        raise gate_1_failed("setup_invalid", "The setup file at the source commit does not validate.")
    if setups.is_unaccepted(setup, registration):
        raise gate_1_failed("setup_unaccepted", "The setup file at the source commit is not the one a person accepted.")
    look = runs.look(lab, slug, base_tree, kind="baseline", arm=None, record=True, recording=None, scenarios=list(scenarios),
                     replicates=replicates, environ=os.environ)
    if look.reason is not None:
        raise gate_1_failed(str(look.reason), look.sentence)
    if not pilot and scenarios != setup.scenarios:
        raise gate_1_failed("not_every_scenario")
    recorder = engines.recorder
    if recorder is None:
        raise gate_1_failed("cannot_record", "This version of the lab has no recorder.")
    gates["1"] = gate_entry(True, [], said.GATE_1_PASSED)
    lab.log(name, said.GATE_1_PASSED)

    names = [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
    pinned = jobs.pin_date(doc, lab.now())
    cap = Decimal(str(plan["cap_usd"]))
    progress = dict(job["progress"])
    spent_all = Decimal(0)
    ran: dict[str, dict[str, Any]] = {}
    tape = importlib.import_module("poisson_labs.tape")

    def child(code: Path, env: dict[str, str], words: list[str], *, counted: bool) -> tuple[int, bytes, bytes, set[str]]:
        """Prove's sweep as a child process in one tree, interruptible as any job's is. A
        recorded side's conversations are counted in the job's progress as they finish; a
        replay's are not: the plan's conversations are the two sides'."""
        try:
            before = set(os.listdir(store))
        except OSError:
            before = set()
        if name in worker.stopping:
            raise _Stop(("stopped", {"stop_reason": "cap" if worker.stopping.get(name) == "cap" else "person"}, "Stopped before Prove started."))
        try:
            # The gateway keeps `env`, keys and all; Prove and the agent's processes get none.
            process = subprocess.Popen([tools.find(tools.PROVE), *plans.with_store(words, store)], preexec_fn=tools.own_group,  # noqa: S603
                                       cwd=str(code), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=jobs.child_environment(env, setup))
        except (OSError, wire.Refuse) as error:
            raise failed("tool_failed", "poisson-prove could not be started.") from error
        with worker.wake:
            worker.child, worker.before, worker.store = process, before, store if counted else None
            worker.earlier[name] = {"done": int(progress.get("episodes_done") or 0), "errored": int(progress.get("failed_not_agent") or 0)}
            stop_now = name in worker.stopping
        if job.get("status") == "queued":
            worker._begin(name)
        if stop_now:
            worker._interrupt(process)
        out, err, left_running = tools.read_to_end(process)
        if left_running:
            lab.log(name, left_running)
        return process.returncode, out, err, before

    def environment(code: Path, live: bool) -> dict[str, str]:
        env = worker._environment(folder, setup, names) if live else dict(os.environ)
        env["POISSON_LABS_SETUP"] = str(code / files.SETUP_NAME)
        env["POISSON_LABS_JOB"] = str(job_folder)
        env["POISSON_PROVE_STORE"] = str(store)
        env.pop(PACKAGES_VARIABLE, None)
        env.pop(FIRST_VARIABLE, None)
        env.pop(jobs.AGENT_MODEL_VARIABLE, None)
        return env

    def watch_the_first(path: Path, ended: threading.Event) -> None:
        """While a side's sweep runs: once its first conversation is written down, one
        that called the agent's model and captured no step of the agent interrupts Prove, as a
        call that cannot be priced does. The rollout itself runs no later conversation, so
        nothing more is spent while Prove winds down."""
        while not ended.wait(FIRST_LOOK):
            lost = jobs.uncaptured(path)
            if lost is None:
                continue
            if lost:
                worker._on_fault(name, NO_AGENT_STEP, None)
            return

    def read_run(out: bytes, before: set[str], *, counted: bool) -> tuple[dict[str, Any], str | None]:
        """What a sweep printed, and the run it made in the job's store: named by its document,
        else by its own event log, else by the folder it made."""
        try:
            made = [store / one for one in os.listdir(store) if one not in before and (store / one / "events.jsonl").is_file()]
        except OSError:
            made = []
        run_folder = max(made, key=lambda p: (p / "events.jsonl").stat().st_mtime_ns) if made else None
        seen = worker.events(run_folder)
        try:
            printed = wire.loads_exact(out.decode("utf-8", "replace"))
        except ValueError:
            printed = None
        printed = printed if isinstance(printed, dict) else {}
        run_id = printed.get("run_id") if isinstance(printed.get("run_id"), str) else (seen["run_id"] or (run_folder.name if run_folder else None))
        with worker.wake:
            earlier = dict(worker.earlier.get(name) or {"done": 0, "errored": 0})
            worker.child = None
        if counted and seen["done"] is not None:
            progress["episodes_done"] = earlier["done"] + seen["done"]
        if counted and seen["errored"] is not None:
            progress["failed_not_agent"] = earlier["errored"] + seen["errored"]
        return printed, None if run_id is None else str(run_id)

    def rows_of(run_id: str | None) -> list[dict[str, Any]] | None:
        if run_id is None:
            return None
        try:
            return stores.rows(store, run_id)
        except Exception:  # noqa: BLE001 - Prove not importable, or a run its reader cannot read
            return None

    def record_side(side: str, cap_text: str, *, pair_with: str | None) -> None:
        """One side, from its sweep file to its sealed tapes. Raises the job's end
        when the side did not end `done`."""
        nonlocal spent_all
        code = tree_of[side]
        cost = side_cost(plan, side)
        spec = specs.write(job_folder / plans.SPEC[side], setup=code / files.SETUP_NAME, code=code, scenarios=list(scenarios),
                           replicates_=replicates, cost=cost)
        if spec is None:
            raise failed("setup_invalid", "The setup file could not be read.")
        env = environment(code, live=True)
        # Each side runs its own code, so each side's first conversation is looked at: the
        # rollout writes down what it captured, the base side's in `first_conversation.json`
        # and the change side's in a file of its own.
        first = job_folder / (FIRST_NAME if side == "base" else jobs.first_name(side))
        env[FIRST_VARIABLE] = str(first)
        ended = threading.Event()
        if side == "base":
            env[PACKAGES_VARIABLE] = str(job_folder / manifests.PACKAGES_NAME)
        tapes = job_folder / "tapes" / side
        with lab.lock:
            block["sides"][side] = {"run": None, "spent_usd": "0", "tapes": 0, "removed": 0}
        try:
            session = recorder.record(tapes=tapes, scenarios=list(scenarios), environ=env, cap_usd=cap_text, commit=commit, pinned_date=pinned,
                                      # Each conversation's line says what scenario it ran, as this side's tree has it.
                                      scenario_sha256=runs.digests(code),
                                      on_cap=lambda: worker._on_cap(name),
                                      on_fault=lambda reason, model=None: worker._on_fault(name, str(reason), model))
        except Exception as refused:  # noqa: BLE001 - a setup the gateway cannot start on
            raise failed("setup_invalid", f"The gateway could not start on this setup file: {runs._plain(str(refused), code)}") from refused
        # The job's spend is read from this side's gateway while it runs, and a stop reaches it.
        worker.follow(name, session, spent_all)
        try:
            env.update({key: str(value) for key, value in dict(session.environ).items()})
            words = plans.sweep_words(dry_run=False, spec=spec, replicates=replicates, max_mde=max_mde, salt=None if pair_with else salt,
                                      pair_with=pair_with, name=f"{name}-{side}")
            lab.log(name, f"Prove's sweep of the {side} side started.")
            threading.Thread(target=watch_the_first, args=(first, ended), daemon=True).start()
            code_, out, err, before = child(code, env, words, counted=True)
        finally:
            ended.set()
            session_close(session)
        printed, run_id = read_run(out, before, counted=True)
        with worker.wake:
            why = worker.stopping.get(name)
            unpriced = worker.unpriced.get(name)
        side_spent = Decimal(wire.money(getattr(session, "spent_usd", None)) or "0")
        spent_all += side_spent
        progress["spent_usd"] = plans.money(spent_all)
        if out.strip():
            files.write_atomic(job_folder / SWEEP_NAME[side], out)          # as printed, whatever comes of it
        ran[side] = {"run_id": run_id, "spent": side_spent, "doc": printed}

        # The side's tapes are sealed through the recorder, from the side's own Prove rows and the
        # salt read back from its run, on every end of the side.
        rows = rows_of(run_id)
        for host in stores.refused_hosts(rows or []):
            lab.log(name, f"A conversation called a host no [[hosts]] row names: {host}")
        for line in stores.left_out(rows or [], side):
            lab.log(name, line)
        if (limited := jobs.call_limit(rows)) is not None:
            lab.log(name, limited)
        read_back: str | None = None
        removed = 0
        if run_id is not None:
            try:
                read_back = stores.salt(store, run_id)
            except Exception:  # noqa: BLE001 - a manifest Prove's reader cannot give
                read_back = None
            try:
                sealed = recorder.seal(tapes=tapes, rows=rows, run=run_id, salt=read_back)
                removed = int(sealed.get("removed") or 0) if isinstance(sealed, dict) else 0
            except Exception:  # noqa: BLE001 - tapes that cannot be sealed are left as the gateway closed them
                lab.log(name, f"The {side} side's recording could not be sealed.")
            if rows is None:
                lab.log(name, f"The {side} side's tapes keep no outcome: Prove's rows could not be read.")
        ran[side]["salt"] = read_back
        with lab.lock:
            job["progress"] = dict(progress)
            block["sides"][side] = {"run": run_id, "spent_usd": plans.money(side_spent), "tapes": len(tape.tapes_in(tapes)), "removed": removed}

        if why == NO_AGENT_STEP or (why is None and jobs.uncaptured(first)):
            # The first conversation is kept and sealed as it came out; nothing after it was paid for.
            raise failed(NO_AGENT_STEP, no_agent_step_line(doc, progress["spent_usd"]), 1)
        if why == "person":
            raise _Stop(("stopped", {"stop_reason": "person"}, "Stopped. What had finished is sealed."))
        if why == "cap" or (why is None and printed.get("stopped_by") == STOPPED_BY_COST):
            # The gateway's tally reached the side's cap. The sweep is given no cap of Prove's own:
            # Prove would hold one against its figure for the whole side before the side starts,
            # and refuse a side the gateway's cap lets run. A sweep Prove still says it stopped at
            # a cap is read the same way.
            raise _Stop(jobs.refused_stop(session, cap_text, "What had finished is sealed, and nothing was compared.")
                        or ("stopped", {"stop_reason": "cap"}, "Stopped at the cap. What had finished is sealed, and nothing was compared."))
        if why is not None:
            raise failed("cannot_price", f"A call to the model {unpriced} could not be priced, so the recording was stopped.", 1)
        if code_ == 130:
            raise _Stop(("stopped", {"stop_reason": "person"}, "Stopped. What had finished is sealed."))
        if code_ != 0 or run_id is None:
            raise failed("prove_failed" if code_ in (1, 3) else "tool_failed", worker._last_line(err, setup, folder=folder, names=names))
        if printed.get("schema") != runs.SWEEP_SCHEMA:
            raise failed("schema", "Prove printed a sweep document this version of the lab does not know.")
        # One salt: the base run's is the plan's, the change run's is the base run's.
        if read_back != salt:
            raise failed("salt_differs", said.REASONS["salt_differs"])
        lab.log(name, f"Prove's sweep of the {side} side finished, and its tapes are sealed.")

    # ---- the base side
    record_side("base", str(plan["cap_usd"]), pair_with=None)
    base_run = str(ran["base"]["run_id"])

    # ---- gate 2, at $0: the change library's reach of the changed file on the sealed baseline
    ran_at = wire.parse_utc(job.get("started_at")) or lab.now()
    outcomes = reach.read(base_tree, file, store=store, run=base_run, ran_at=ran_at, registration=registration, scenarios=list(scenarios))
    passed_2, why_2 = reach.gate(outcomes)
    sentence_2 = {"passed": said.GATE_2_PASSED, "none_not_seen": said.GATE_2_NONE_NOT_SEEN, "none_reached": said.GATE_2_NONE_REACHED,
                  "not_asked": said.GATE_2_NOT_ASKED}[why_2] + (said.GATE_2_PILOT if pilot and not passed_2 else "")
    gates["2"] = gate_entry(passed_2, ["tapes/base/manifest.json", "tapes.json"], sentence_2)
    lab.log(name, sentence_2)
    if not passed_2 and not pilot:
        # No change side: the base side is kept and reported as it came out, and nothing more is spent.
        return "done", {}, "The baseline is recorded and sealed. Gate 2 did not pass, so the change side was not recorded."

    # ---- the change side, paired with the base run, under what is left of the cap
    left = cap - ran["base"]["spent"]
    if left <= 0:
        return "stopped", {"stop_reason": "cap"}, "Stopped at the cap: nothing was left of it for the change side."
    record_side("change", plans.money(left), pair_with=base_run)
    change_run = str(ran["change"]["run_id"])
    if not pilot:
        manifests.write_change(job_folder, file, patch, str(asked.get("label")))

    # ---- the replays, at $0: each from one side's tapes, in the tree that side was recorded on
    unfaithful = 0

    def replay(side_word: str, source: str, picked: list[str], *, count: int, gate_mde: str, pair_with: str | None) -> str:
        """One replay: a sweep in replay mode from a recorded side's tapes. Gives the run it
        made. A reply that is not on the tape ends the job `failed`, `tape_miss`."""
        nonlocal unfaithful
        code = tree_of[source]
        spec = specs.write(job_folder / f"spec-{side_word}", setup=code / files.SETUP_NAME, code=code, scenarios=list(picked),
                           replicates_=count, cost=specs.Cost(Decimal(0)))
        if spec is None:
            raise failed("setup_invalid", "The setup file could not be read.")
        env = environment(code, live=False)
        tapes = job_folder / "tapes" / source
        try:
            session = tape.gateway(mode="replay", folder=job_folder, side=side_word, environ=env, tapes=tapes, commit=commit,
                                   pinned_date=runs.manifest_date(tapes) or pinned)
        except Exception as refused:  # noqa: BLE001 - a setup the gateway cannot start on
            raise failed("setup_invalid", f"The gateway could not start on this setup file: {runs._plain(str(refused), code)}") from refused
        try:
            env.update({key: str(value) for key, value in dict(session.environ).items()})
            words = plans.sweep_words(dry_run=False, spec=spec, replicates=count, max_mde=gate_mde, salt=None if pair_with else salt,
                                      pair_with=pair_with, name=f"{name}-{side_word}")
            code_, out, err, before = child(code, env, words, counted=False)
        finally:
            session_close(session)
        _, run_id = read_run(out, before, counted=False)
        rows = rows_of(run_id)
        report = read_json(job_folder / REPLAY_NAME)
        if rows is not None:
            try:
                unfaithful += int(tape.faithful(folder=job_folder, tapes=tapes, rows=rows) or 0)
            except Exception:  # noqa: BLE001, S110 - a report that cannot be completed keeps its count as written
                pass
        missed = [one for one in (report.get("misses") or []) if isinstance(one, dict) and one.get("side") == side_word] \
            if isinstance(report, dict) else []
        with worker.wake:
            why = worker.stopping.get(name)
        if why is not None or code_ == 130:
            raise _Stop(("stopped", {"stop_reason": "person"}, "Stopped during the replays. Both sides are sealed."))
        if missed:
            errored = [row for row in rows or [] if row.get("outcome") is None
                       and str(row.get("error") or "").startswith(("ReplayMiss", "EpisodeNotRecorded"))]
            count_missed = len(errored) or len(missed)
            gates["4"] = gate_entry(False, [REPLAY_NAME], said.GATE_4_FAILED)
            raise failed("tape_miss", f"{count_missed} conversation{'s' if count_missed != 1 else ''} asked for a reply that is not on the tape.",
                         count_missed)
        if code_ != 0 or run_id is None:
            raise failed("prove_failed" if code_ in (1, 3) else "tool_failed",
                         worker._last_line(err, setup, "Prove's replay stopped with an error.", folder=folder, names=names, replay=True))
        lab.log(name, f"The replay {side_word} finished.")
        return run_id

    def diff(before: str, after: str, kept_as: str) -> Any:
        """Prove's `diff` of two runs of the job's store, kept byte for byte as printed."""
        try:
            done = tools.run(tools.PROVE, ["diff", before, after, "--json", "--store", str(store)], job_folder)
        except wire.Refuse as error:
            raise failed("tool_failed", "poisson-prove diff could not be run.") from error
        if done.code != 0:
            raise failed("prove_failed" if done.code == 1 else "tool_failed",
                         worker._last_line(done.err.encode("utf-8"), setup, "Prove's diff stopped with an error.", folder=folder, names=names))
        files.write_atomic(job_folder / kept_as, done.out.encode("utf-8"))
        try:
            printed = wire.plain(wire.loads_exact(done.out))
        except ValueError as error:
            raise failed("tool_failed", "poisson-prove diff printed no document.") from error
        if not isinstance(printed, dict) or printed.get("schema") != DIFF_SCHEMA:
            raise failed("schema", "Prove printed a diff document this version of the lab does not know.")
        lab.log(name, f"Prove's diff finished: {kept_as}.")
        return printed

    def write_unfaithful() -> None:
        """The count of replayed conversations whose trace changed shape, over every replay of
        the job, in `replay.json`. It is reported and fails nothing."""
        held_ = read_json(job_folder / REPLAY_NAME)
        if isinstance(held_, dict):
            files.write_json(job_folder / REPLAY_NAME, {"schema": held_.get("schema"), "misses": held_.get("misses", []),
                                                        "unconsumed": held_.get("unconsumed", []),
                                                        "judge_served": bool(held_.get("judge_served", False)), "unfaithful": unfaithful})

    smoke_scenario = str((asked.get("smoke") if isinstance(asked.get("smoke"), dict) else {}).get("scenario"))
    smoke_at: int | None = 0

    def smoke_replicate(scenario: str) -> int | None:
        """The lowest replicate of the scenario whose base conversation has a tape, read from the
        base run's rows and the sealed tapes; `None` when the scenario has no base tape. With the
        rows or the tape list unreadable it is the plan's, 0."""
        listed = read_json(job_folder / "tapes.json")
        rows = rows_of(base_run)
        if not isinstance(listed, dict) or not isinstance(listed.get("tapes"), list) or rows is None:
            return 0
        taped = {entry.get("seed") for entry in listed["tapes"]
                 if isinstance(entry, dict) and entry.get("side") == "base" and entry.get("scenario") == scenario}
        if not taped:
            return None
        held = [row.get("replicate_index") for row in rows
                if stores.scenario_of(row) == scenario and row.get("seed") in taped and isinstance(row.get("replicate_index"), int)]
        return min(held) if held else 0

    try:
        if pilot:
            # A pilot replays its base side and makes its own one comparison: no judgement of
            # gate 3 or gate 4, and nothing shipped.
            replay(REPLAY_BASE, "base", list(scenarios), count=replicates, gate_mde=max_mde, pair_with=None)
            diff(base_run, change_run, DIFF_ALL)
            return "done", {}, "The pilot finished. Nothing is shipped from a pilot."
        # The smoke conversation is the plan's, replicate 0, unless a provider's failure left it
        # out of the base side: then it is the lowest replicate of the scenario that has a base
        # tape. Prove runs replicates 0 to N - 1, so the replay asks for one more than that
        # replicate; the ones before it have no tape and are not played.
        smoke_at = smoke_replicate(smoke_scenario)
        if smoke_at is None:
            raise failed("no_smoke_tape", said.NO_SMOKE_TAPE.format(scenario=smoke_scenario))
        if smoke_at != 0:
            lab.log(name, said.SMOKE_MOVED.format(scenario=smoke_scenario, replicate=smoke_at))
        # One conversation has no verdict to size: Prove's own setting that admits every design.
        replay(REPLAY_SMOKE, "base", [smoke_scenario], count=smoke_at + 1, gate_mde="1", pair_with=None)
        replayed_base = replay(REPLAY_BASE, "base", list(scenarios), count=replicates, gate_mde=max_mde, pair_with=None)
        replayed_first = replay(REPLAY_FIRST, "change", reach.first_comparison(outcomes, list(scenarios)), count=replicates,
                                gate_mde=max_mde, pair_with=replayed_base)
        replay(REPLAY_ALL, "change", list(scenarios), count=replicates, gate_mde=max_mde, pair_with=replayed_base)
    finally:
        write_unfaithful()

    # ---- Prove's two comparisons, and gates 3 and 4
    every = diff(base_run, change_run, DIFF_ALL)
    first = diff(replayed_base, replayed_first, DIFF_FIRST)
    passed_3 = (every.get("verdict") == WORSE and first.get("verdict") == WORSE and every.get("seed_identity_match") is True
                and first.get("seed_identity_match") is True and bool(worse_scenarios(every) & worse_scenarios(first)))
    gates["3"] = gate_entry(passed_3, [DIFF_FIRST, DIFF_ALL], said.GATE_3_PASSED if passed_3 else said.GATE_3_FAILED)
    lab.log(name, gates["3"]["sentence"])
    for printed in (every, first):
        # Beside the comparison: Prove's default, and what this recording's design was let through at.
        line = said.let_through(printed.get("threshold"), replicates) if printed.get("threshold_source") == "recorded" else None
        if line is not None:
            lab.log(name, line)
            break
    report = read_json(job_folder / REPLAY_NAME) or {}
    of_ours = [one for key in ("misses", "unconsumed") for one in (report.get(key) or [])
               if isinstance(one, dict) and one.get("side") in REPLAY_SIDES]
    passed_4 = isinstance(report, dict) and bool(report) and not of_ours and report.get("judge_served") is False
    gates["4"] = gate_entry(passed_4, [REPLAY_NAME], said.GATE_4_PASSED if passed_4 else said.GATE_4_FAILED)
    lab.log(name, gates["4"]["sentence"])
    if not (passed_3 and passed_4):
        return "done", {}, "Both sides are recorded and sealed. A gate did not pass, so no demo.json was written."

    # ---- demo.json, written from the job's own documents and read back against them
    models = {"agent": setup.get("model", "requested"), "user": setup.get("conversation", "simuser_model")}
    # `smoke` names the conversation the smoke replay played, which is the plan's unless that one was left out.
    played = {**asked, "smoke": {"scenario": smoke_scenario, "replicate": smoke_at}}
    digest = manifests.write_demo(job_folder, block=played, system=setup.get("system", "id"), models=models,
                                  prove_version=str(version), by=f"poisson-labs {runs.lab_version()}")
    if digest is None:
        raise failed("manifest_differs", said.REASONS["manifest_differs"])
    with lab.lock:
        block["demo_json"] = digest
    return "done", {}, "Every gate passed. demo.json is written."
