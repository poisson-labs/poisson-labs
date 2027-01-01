"""The fix job: one job, two sweeps, then Trace's fix-check and Prove's comparison.

In order: the old commit exported with `git archive` into the job's own folder; the old side,
Prove's sweep of the plan's scenarios in the export; the new side straight after it, Prove's sweep
of every scenario in the system's folder; Trace's fix-check of the two fresh sides, with the run
that found the failures as the selecting run; Prove's `diff` and `check` of the baseline against
the new side. The export is removed when the job ends, whatever its end.

The developer's folder is only read: the git commands run in it are `archive`, `rev-parse`,
`diff --name-only`, `status --porcelain` and `ls-files`, and what is written is written in the
lab's own folder, in the system's Prove store and in `.poisson/` (the run layer).

Each side's model calls pass the lab's gateway: in record mode, through the recorder at the seam,
when the system can be recorded, and its tapes are then sealed through the recorder; in live mode
when it cannot. The new side is given the cap less what the old side spent.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _core as core
from poisson_labs.runs import _spec as specs
from poisson_labs.runs import _store as stores
from poisson_labs.server import _approved as approved
from poisson_labs.server import _edits as edits
from poisson_labs.server import _ended as endings
from poisson_labs.server import _files as files
from poisson_labs.server import _jobs as jobs
from poisson_labs.server import _measured as measured
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire
from poisson_labs.server import engines

from . import _plan as plans

EXPORT_NAME = "old"
FIX_CHECK_NAME = "fix_check.json"
SWEEP_NAME = {"old": "sweep_old.json", "new": "sweep.json"}
#: What Prove's own document says of a sweep it stopped at a cap of its own. No sweep is given
#: one; a sweep Prove still says it stopped for cost is read as a cap stop, never as a failure.
STOPPED_BY_COST = "max_cost"

Ending = tuple[str, dict[str, Any], str | None]


def run(worker: Any, name: str, held: dict[str, Any]) -> None:
    """Run a fix job to its end in the worker's thread, and end it. The export is gone before
    the job is served as ended, whatever its end."""
    lab = worker.lab
    export = lab.job_folder(name) / EXPORT_NAME
    try:
        status, fields, line = _work(worker, name, held, export)
    finally:
        arms.remove(export)
        with worker.wake:
            worker.earlier.pop(name, None)
    worker._end(name, status, line=line, **fields)


def _failed(worker: Any, held: dict[str, Any], reason: str, line: str) -> Ending:
    return worker._failed(held, reason, line)  # type: ignore[no-any-return]


def side_cost(plan: dict[str, Any], side: str) -> Any:
    """What a rollout of one side is declared to cost in its sweep file: the side's measured
    figure as the plan carries it, so the job runs the file the plan was approved on."""
    measure = plan.get("measure") if isinstance(plan.get("measure"), dict) else {}
    return runs.measured_cost(measure.get(side))


def _inside(path: str | Path, folder: Path) -> bool:
    here, there = os.path.realpath(path), os.path.realpath(folder)
    return here == there or here.startswith(there + os.sep)


def target_outside(sweep: dict[str, Any], export: Path) -> bool:
    """Whether the old side's target is code from outside the exported commit.

    Prove's document names the file it imported its target from, `target_file`. A Prove that
    runs the lab's rollout names the rollout's own file, in the job's folder beside the export:
    that says nothing of the agent's code, and the setup's own entry point is read in its place,
    as the export resolves it (`plans.entry_outside`). Any other file Prove names is the
    target's own and is held to the export. With no such key the job goes on."""
    held = sweep.get("target_file")
    if not isinstance(held, str) or not held:
        return False
    if _inside(held, export):
        return False
    if _inside(held, Path(export).parent):
        return plans.entry_outside(export)
    return True


def trace_line(err: bytes, worker: Any, setup: setups.Setup, *, folder: Path | None = None, names: Any = ()) -> str:
    """Trace's own sentence for a refusal, for the job's last log line: the last line it wrote
    that starts `error:`, else its last line. A line that holds a key's value is never kept."""
    text = err.decode("utf-8", "replace")
    said = runs.error_line(text) or runs.last_line(text)
    fixed = "Trace's fix-check stopped with an error."
    if said is None:
        return fixed
    kept = worker._last_line(said.encode("utf-8"), setup, fixed, folder=folder, names=names)
    return kept if kept == fixed else f"Trace refused the fix check: {said}"


def _work(worker: Any, name: str, held: dict[str, Any], export: Path) -> Ending:
    lab = worker.lab
    job = held["job"]
    plan = lab.plans[held["plan"]]["plan"]
    fix = plan.get("fix") if isinstance(plan.get("fix"), dict) else {}
    slug = job["system"]
    folder = lab.folders().get(slug)
    setup = setups.read(folder) if folder is not None else None
    if folder is None or setup is None:
        return _failed(worker, held, "setup_invalid", "The system's folder holds no poisson.toml.")
    baseline = approved.baseline(lab, plan)
    if baseline is None or not baseline.get("runs"):
        return _failed(worker, held, "no_baseline", "This system has no baseline to compare against.")
    base = baseline["runs"][0]
    sides = plan.get("sides") if isinstance(plan.get("sides"), dict) else {}
    old_commit = fix.get("old_commit") if isinstance(fix.get("old_commit"), dict) else {}
    sha, max_mde, scenarios = old_commit.get("sha"), fix.get("max_mde"), fix.get("scenarios")
    selecting = fix.get("failing_from") if isinstance(fix.get("failing_from"), dict) else {}
    if not isinstance(sha, str) or not isinstance(max_mde, str) or not isinstance(scenarios, list) or not scenarios:
        return _failed(worker, held, "not_ready", "This plan does not say what a fix check runs.")
    made = {run["name"]: prove_id for prove_id, run in lab.run_names(slug).items()}
    selecting_id = made.get(selecting.get("run"))
    if selecting_id is None:
        # A run the lab did not make is named from Prove's own list.
        try:
            selecting_id = str(lab.run(str(selecting.get("run")))[2]["prove"]["run_id"])
        except (wire.Refuse, KeyError, TypeError):
            return _failed(worker, held, "not_ready", "The run that found these conversations is no longer in the store.")

    job_folder = lab.job_folder(name)
    store = Path(tools.store_of(folder))
    doc = specs.read(folder / files.SETUP_NAME) or {}
    cap = Decimal(str(plan["cap_usd"]))
    changed = tools.changed_files(folder) if tools.is_checkout(folder) else None
    # The new side's edit against the baseline's commit, read before anything runs, which the
    # comparison keeps as its own.
    edit = edits.taken(folder, base.get("commit"), None, changed, jobs.key_values_in_reach(setup, folder))

    # 1. The old code, read only: `git archive` of the old commit, and nothing else.
    if not arms.export(folder, sha, export):
        return _failed(worker, held, "tool_failed", arms.why_not(folder, "The old commit could not be exported from git.", sha))
    old_code = arms.code_in(folder, export)
    for rel in plans.declared_files(folder, old_code):
        try:
            same = (folder / rel).read_bytes() == (old_code / rel).read_bytes()
        except OSError:
            same = False
        if not same:
            return _failed(worker, held, "setup_changed", "poisson.toml or a scenario file changed since this plan was made, "
                                                           "so the two sides would not simulate the same scenarios.")

    names = [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
    pinned = jobs.pin_date(doc, lab.now())
    recorder = engines.recorder
    record = bool(fix.get("records")) and recorder is not None
    events = plans.did_not_resolve(doc)
    progress = dict(job["progress"])
    spent_all = Decimal(0)
    ran: dict[str, dict[str, Any]] = {}
    limits: list[str] = []            # what a side's conversations stopped at their limit say
    unread: list[str | None] = []     # and what each says of a rule on a tool that it could not read

    def sweep(side: str, code: Path, exported: str | None, picked: list[str] | None, cap_text: str) -> Ending | None:
        """One side's sweep, from its sweep file to its sealed tapes: on the commit `exported`, or
        on the system's folder as it stands when it is `None`. Returns the job's end when the side did not end `done`, else `None`."""
        nonlocal spent_all
        setup_file = code / files.SETUP_NAME
        side_doc = sides.get(side)
        replicates = plans.side_replicates(side_doc) or specs.replicates(doc)
        spec = specs.write(job_folder / plans.SPEC[side], setup=setup_file, code=code, scenarios=picked, replicates_=replicates,
                           cost=side_cost(plan, side))
        if spec is None:
            return _failed(worker, held, "setup_invalid", "The setup file could not be read.")
        core_sha = core.digest(code, setup.data, store=store, repo=setups.checkout_repo(folder),
                               export=exported is not None, top=export if exported is not None else None)
        run_name = f"{name}-{side}"
        env = worker._environment(folder, setup, names)
        env["POISSON_LABS_SETUP"] = str(setup_file)
        env["POISSON_LABS_JOB"] = str(job_folder)
        # Each side's first conversation is looked at, in a file of its own: a fix job is paid
        # for on both sides, and the new side runs other code, which may have lost the capture.
        # It is looked at as every paid job's is, when the setup names a `[capture] instrument`.
        first = job_folder / (jobs.FIRST_NAME if side == "old" else jobs.first_name(side))
        looked_at = bool(jobs.capture_of(doc)[0])
        if looked_at:
            env[jobs.FIRST_VARIABLE] = str(first)
        else:
            env.pop(jobs.FIRST_VARIABLE, None)
        start = measured.at_start(folder, setup_file, exported=exported, pinned=pinned, job=job_folder, side=side, spec=spec, export=export)
        env.update(start.version.environ())
        watched = threading.Event()
        tapes = job_folder / "tapes" / side
        gateway = {"environ": env, "cap_usd": cap_text, "commit": start.commit["sha"] if start.commit is not None else None,
                   "pinned_date": pinned,
                   # Each conversation's line says what scenario it ran, as the code it ran on had it.
                   "scenario_sha256": runs.digests(folder, setup_file, exported),
                   "on_cap": lambda: worker._on_cap(name), "on_fault": lambda reason, model=None: worker._on_fault(name, str(reason), model)}
        session: Any = None
        try:
            if record:
                # Only the plan's scenarios are taped; the gateway decides, the job tells it which.
                session = recorder.record(tapes=tapes, scenarios=list(scenarios), **gateway)
            elif recorder is not None:
                # A system that cannot be recorded runs anyway, through the gateway all the same:
                # it is the gateway that prices each call and holds the cap.
                session = importlib.import_module("poisson_labs.tape").gateway(mode="live", folder=job_folder, side=side, **gateway)
        except Exception as refused:  # noqa: BLE001 - a setup the gateway cannot start on
            return _failed(worker, held, "setup_invalid", f"The gateway could not start on this setup file: {runs._plain(str(refused), folder)}")
        closed = False
        worker.follow(name, session)
        try:
            if session is not None:
                env.update({key: str(value) for key, value in dict(session.environ).items()})
            words = plans.words_of(dry_run=False, spec=spec, base_run=str(base["prove_run"]), replicates=replicates, max_mde=max_mde,
                                   name=run_name)
            args = tools.prove(folder, *words)
            try:
                before = set(os.listdir(store))
            except OSError:
                before = set()
            if name in worker.stopping:
                return "stopped", {"stop_reason": "person"}, "Stopped before Prove started."
            if (moved := worker.no_longer_approved(held)) is not None:
                return moved  # type: ignore[no-any-return]
            try:
                # The gateway keeps `env`, keys and all; Prove and the agent's processes get none.
                child = subprocess.Popen([tools.find(tools.PROVE), *args], cwd=str(code), preexec_fn=tools.own_group,  # noqa: S603
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         env=jobs.child_environment(env, setup))
            except (OSError, wire.Refuse):
                return _failed(worker, held, "tool_failed", "poisson-prove could not be started.")
            with worker.wake:
                worker.child, worker.before, worker.store = child, before, store
                worker.earlier[name] = {"done": int(progress.get("episodes_done") or 0), "errored": int(progress.get("failed_not_agent") or 0)}
                stop_now = name in worker.stopping
            if side == "old":
                worker._begin(name)
            lab.log(name, f"Prove's sweep of the {side} side started.")
            if stop_now:
                worker._interrupt(child)
            if looked_at:
                threading.Thread(target=worker.watch_the_first, args=(name, first, watched), daemon=True).start()
            out, err, left_running = tools.read_to_end(child)
            code_ = child.returncode
            session_close(session)
            closed = True
            if left_running:
                lab.log(name, left_running)
        finally:
            watched.set()
            if not closed:
                session_close(session)

        run_folder = worker.run_folder()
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
            why = worker.stopping.get(name)
            unpriced = worker.unpriced.get(name)
        if seen["done"] is not None:
            progress["episodes_done"] = earlier["done"] + seen["done"]
        if seen["errored"] is not None:
            progress["failed_not_agent"] = earlier["errored"] + seen["errored"]
        # A side's spend is its gateway's tally, and what Prove printed as its cost is never read
        # in its place. Only a side that ran with no gateway at all is counted as Prove printed it.
        side_spent = jobs.spent(session) if session is not None else wire.money(
            (printed.get("cost") or {}).get("total_usd") if isinstance(printed.get("cost"), dict) else None)
        if side_spent is not None:
            spent_all += Decimal(side_spent)
            progress["spent_usd"] = plans.money(spent_all)
        rows: list[dict[str, Any]] | None = None
        if run_id is not None:
            try:
                rows = stores.rows(store, str(run_id))
            except Exception:  # noqa: BLE001 - Prove not importable, or a run its reader cannot read
                rows = None
        # Its files are read a second time here, which nobody else's call has to wait for.
        ended = measured.at_end(start, rows, spec)
        with lab.lock:
            job["progress"] = dict(progress)
            if run_id is not None:
                held["runs"] = [*(held.get("runs") or []),
                                # The run is listed at what this side's own gateway tallied.
                                measured.kept(ended, name=run_name, role=side, prove_run=str(run_id), core_sha256=core_sha, arm="ref" if side == "old" else "working_tree",
                                              spent_usd=side_spent)]
        if out.strip():
            files.write_atomic(job_folder / SWEEP_NAME[side], out)          # as printed, whatever comes of it
        ran[side] = {"run_id": run_id, "spent": Decimal(side_spent) if side_spent is not None else Decimal(0), "doc": printed}

        for host in stores.refused_hosts(rows or []):
            lab.log(name, f"A conversation called a host no [[hosts]] row names: {host}")
        for line in stores.left_out(rows or [], side):
            lab.log(name, line)
        if (limited := jobs.call_limit(rows)) is not None:
            lab.log(name, limited)
            limits.append(limited)
        unread.append(endings.unread_rules(rows, doc))
        # The side's tapes are sealed through the recorder, from the side's own Prove rows.
        if record and run_id is not None:
            seal(worker, name, recorder, tapes, store, str(run_id), rows)

        if why == jobs.NO_AGENT_STEP or (looked_at and why is None and jobs.uncaptured(first)):
            # The first conversation is kept as it came out; nothing after it was paid for.
            failed = _failed(worker, held, jobs.NO_AGENT_STEP, jobs.no_agent_step_line(doc, progress.get("spent_usd")))
            with lab.lock:
                held["failed"] = {"reason": jobs.NO_AGENT_STEP, "count": 1}
            return failed
        if why == "person":
            return "stopped", {"stop_reason": "person"}, "Stopped. Prove kept the conversations that had finished."
        if why == "cap" or printed.get("stopped_by") == STOPPED_BY_COST:
            return jobs.refused_stop(session, cap_text) or ("stopped", {"stop_reason": "cap"}, "Stopped at the cap, with no verdict.")
        if why is not None:
            failed = _failed(worker, held, "cannot_price", f"A call to the model {unpriced} could not be priced, so the run was stopped.")
            with lab.lock:
                held["failed"] = {"reason": "cannot_price", "count": 1}
            return failed
        if code_ == 130:
            return "stopped", {"stop_reason": "person"}, "Stopped. Prove kept the conversations that had finished."
        if code_ == 0 and run_id is not None and printed.get("schema") != runs.SWEEP_SCHEMA:
            return _failed(worker, held, "schema", "Prove printed a sweep document this version of the lab does not know.")
        if code_ == 0 and run_id is not None:
            lab.log(name, f"Prove's sweep of the {side} side finished.")
            return None
        return _failed(worker, held, "prove_failed" if code_ in (1, 3) else "tool_failed", worker._last_line(err, setup, folder=folder, names=names))

    def ended(ending: Ending) -> Ending:
        """A job's end, with the run layer written when it ends `done` or `stopped`."""
        status, fields, line = ending
        fields = {**fields, "ended_at": lab.stamp()}
        if status in ("done", "stopped"):
            unwritten = worker._layer(slug, folder, doc, store, wire.parse_utc(fields["ended_at"]) or lab.now())
            if unwritten is not None:
                line = f"{line} {unwritten}" if line else unwritten
        return status, fields, line

    comparison = {"name": name, "before": base["name"], "after": f"{name}-new", "label": None,
                  "files": [one["path"] for one in edit], "arm": dict(plans.ARM), "left_out": [], edits.FIELD: edit,
                  "demo_side": None}

    # The old side runs the old code or nothing runs: the entry point is looked for in the
    # export before anything is spent.
    if plans.entry_outside(old_code):
        return _failed(worker, held, "old_side_not_old_code",
                       "The old side would not run the old code: the exported commit does not hold this setup's entry point.")

    # 2. The old side: the plan's scenarios, in the export, on the old code.
    old_end = sweep("old", old_code, sha, list(scenarios), str(plan["cap_usd"]))
    if old_end is not None:
        # The cap, on the old side: the record says so, and no comparison is made.
        return ended(old_end)
    if target_outside(ran["old"]["doc"], export):
        return _failed(worker, held, "old_side_not_old_code",
                       "The old side did not run the old code: Prove loaded its target from outside the exported commit.")

    # 3. The new side, straight after: every scenario, in the system's folder, under what is left.
    left = plans.money(cap - ran["old"]["spent"]) if cap > ran["old"]["spent"] else None
    if left is None or Decimal(left) <= 0:
        return ended(("stopped", {"stop_reason": "cap"}, "Stopped at the cap, with no verdict."))
    # What the comparison's own side planned and the cap it ran under: the new side's, so a
    # comparison the cap stopped says how far that side got.
    comparison.update(planned=plans.rollouts(sides.get("new")), cap_usd=left)
    new_end = sweep("new", folder, None, None, left)
    new_id = ran.get("new", {}).get("run_id")
    if new_end is not None:
        if new_end[1].get("stop_reason") == "cap" and new_id is not None:
            # The cap, on the new side: the comparison is made as any the cap stopped.
            with lab.lock:
                held["comparison"] = comparison
        return ended(new_end)
    assert new_id is not None

    # 4. Trace's fix-check of old against new, the selecting run named as such.
    #    It is asked about the outcomes one of the two runs carries: it refuses any other.
    words = ["fix-check", str(ran["old"]["run_id"]), str(new_id), "--store", str(store)]
    for event in plans.occurred(events, worker._outcomes(folder, str(ran["old"]["run_id"]), str(new_id))):
        words.append(f"--event={event}")              # one word: a name may begin with a dash
    words += ["--failing-from", str(selecting_id), "--max-mde", max_mde, "--json"]
    refused: str | None = None
    try:
        done = subprocess.run([tools.find(tools.TRACE), *words], cwd=str(folder), stdin=subprocess.DEVNULL, capture_output=True,  # noqa: S603
                              timeout=tools.TOOL_TIMEOUT, env=tools.without_keys(os.environ))
    except (OSError, subprocess.SubprocessError, wire.Refuse):
        done = None
        refused = "poisson-trace could not be run."
    if done is not None and done.returncode == 0:
        # Every answer of Trace's exits 0, *too small to tell* among them: kept as printed.
        files.write_atomic(job_folder / FIX_CHECK_NAME, done.stdout)
        lab.log(name, "Trace's fix-check finished.")
    elif done is not None:
        refused = trace_line(done.stderr, worker, setup, folder=folder, names=names)

    # 5. Prove's comparison of the baseline against the new side: made whether Trace answered or
    #    refused, since the new side ran.
    failed = worker._diff_and_check(name, held, folder, doc, str(base["prove_run"]), str(new_id), comparison, setup, names=names)
    if failed is not None:
        return failed  # type: ignore[no-any-return]
    with lab.lock:
        held["comparison"] = comparison
    if refused is not None:
        return _failed(worker, held, "trace_refused", refused)

    from poisson_labs.server import _fixes

    return ended(("done", {"result": {"kind": plans.KIND, "id": _fixes.record_id("fix", held), "name": name,
                                      **jobs.notes(held, limits[0] if limits else None, endings.of_both(unread))}}, "The fix check finished."))


def session_close(session: Any) -> None:
    """Close a side's gateway: on every end of the side, and never twice with an error."""
    if session is None:
        return
    try:
        session.close()
    except Exception:  # noqa: BLE001, S110 - a gateway that will not close twice
        pass


def seal(worker: Any, name: str, recorder: Any, tapes: Path, store: Path, run_id: str, rows: list[dict[str, Any]] | None) -> None:
    """Seal one side's tapes through the recorder, from the side's rows and its run's salt, both
    read through Prove's reader: this is what writes `tapes.json` and the tapes' outcomes. The
    job writes neither itself."""
    salt = None
    if rows is not None:
        try:
            salt = stores.salt(store, run_id)
        except Exception:  # noqa: BLE001 - a manifest Prove's reader cannot give
            salt = None
    try:
        sealed = recorder.seal(tapes=tapes, rows=rows, run=run_id, salt=salt)
    except Exception:  # noqa: BLE001 - tapes that cannot be sealed are left as the gateway closed them
        worker.lab.log(name, "The recording could not be sealed.")
        return
    if rows is None:
        worker.lab.log(name, "The recording's tapes keep no outcome: Prove's rows could not be read.")
    removed = sealed.get("removed") if isinstance(sealed, dict) else 0
    if removed:
        worker.lab.log(name, f"{removed} recording{'s were' if removed != 1 else ' was'} removed: the conversation did not end.")
