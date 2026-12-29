"""The experiment job: one job, two sweeps, then Prove's comparison of the two.

In order: side `a`, Prove's sweep of the plan's scenarios, fresh; side `b` straight after it,
Prove's sweep of the same scenarios at the same replicates, paired with side `a`'s run; Prove's
`diff` and `check` of side `a`'s run against side `b`'s, each kept as printed.

A side that runs a commit runs it in an export made by `git archive` into the job's own folder,
removed when the job ends, whatever its end. The developer's folder is only read: what is
written is written in the lab's own folder, in the system's Prove store and in `.poisson/`.

Each side's model calls pass the lab's gateway, which prices each call and holds the cap. No
sweep is given a cap of its own. Side `a` runs under the plan's cap; side `b` under the cap less
what the gateway counted for side `a`. A side that spent its whole cap ends the job at the cap:
on side `a` nothing is compared and no record is left; on side `b` the record says the cap
stopped it and carries no verdict.
"""

from __future__ import annotations

import importlib
import os
import subprocess
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

from poisson_labs.fix import _plan as sizing
from poisson_labs.runs import _arms as arms
from poisson_labs.runs import _core as core
from poisson_labs.runs import _spec as specs
from poisson_labs.runs import _store as stores
from poisson_labs.server import _ended as endings
from poisson_labs.server import _files as files
from poisson_labs.server import _jobs as jobs
from poisson_labs.server import _measured as measured
from poisson_labs.server import _runs as runs
from poisson_labs.server import _setup as setups
from poisson_labs.server import _tools as tools
from poisson_labs.server import _wire as wire

from . import _plan as plans

#: Where a side's commit is exported, in the job's folder.
EXPORT_NAME = {"a": "export-a", "b": "export-b"}
SWEEP_NAME = {"a": "sweep.json", "b": "sweep_b.json"}
#: What Prove's own document says of a sweep it stopped at a cap of its own. No sweep is given
#: one; a sweep Prove still says it stopped for cost is read as a cap stop, never as a failure.
STOPPED_BY_COST = "max_cost"
AT_THE_CAP = "Stopped at the cap, with no verdict."

Ending = tuple[str, dict[str, Any], str | None]


def exports(lab: Any, name: str) -> list[Path]:
    """The folders a job's exported commits are in, whether or not it made any."""
    return [lab.job_folder(name) / held for held in EXPORT_NAME.values()]


def run(worker: Any, name: str, held: dict[str, Any]) -> None:
    """Run an experiment job to its end in the worker's thread, and end it. Every export is gone
    before the job is served as ended, whatever its end."""
    try:
        status, fields, line = _work(worker, name, held)
    finally:
        for export in exports(worker.lab, name):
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


def _work(worker: Any, name: str, held: dict[str, Any]) -> Ending:
    lab = worker.lab
    job = held["job"]
    plan = lab.plans[held["plan"]]["plan"]
    asked = plan.get("experiment") if isinstance(plan.get("experiment"), dict) else {}
    slug = job["system"]
    folder = lab.folders().get(slug)
    setup = setups.read(folder) if folder is not None else None
    if folder is None or setup is None:
        return _failed(worker, held, "setup_invalid", "The system's folder holds no poisson.toml.")
    sides = plan.get("sides") if isinstance(plan.get("sides"), dict) else {}
    side_arms = asked.get("arms") if isinstance(asked.get("arms"), dict) else {}
    commits = asked.get("commits") if isinstance(asked.get("commits"), dict) else {}
    max_mde, scenarios = asked.get("max_mde"), asked.get("scenarios")
    if (not isinstance(max_mde, str) or not isinstance(scenarios, list) or not scenarios
            or not all(isinstance(side_arms.get(side), dict) for side in plans.SIDES)):
        return _failed(worker, held, "not_ready", "This plan does not say what an experiment runs.")

    job_folder = lab.job_folder(name)
    store = Path(tools.store_of(folder))
    doc = specs.read(folder / files.SETUP_NAME) or {}
    cap = Decimal(str(plan["cap_usd"]))
    replicates = (sizing.whole_number(asked.get("replicates")) or sizing.side_replicates(sides.get("a")) or specs.replicates(doc))
    names = [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
    pinned = jobs.pin_date(doc, lab.now())
    tape = importlib.import_module("poisson_labs.tape")
    progress = dict(job["progress"])
    spent_all = Decimal(0)
    ran: dict[str, dict[str, Any]] = {}
    limits: list[str] = []            # what a side's conversations stopped at their limit say
    unread: list[str | None] = []     # and what each says of a rule on a tool that it could not read

    # The code of each side that runs a commit, exported into the job's own folder before either
    # side runs: a side that could not be made after the other ran would have been paid for, with
    # nothing to compare it with.
    code_of: dict[str, Path] = {}
    for one in plans.SIDES:
        if side_arms[one].get("kind") != "ref":
            continue
        sha, export = commits.get(one), job_folder / EXPORT_NAME[one]
        if not isinstance(sha, str) or not arms.export(folder, sha, export):
            return _failed(worker, held, "tool_failed", arms.why_not(folder, "The commit could not be exported from git.", sha))
        code_of[one] = arms.code_in(folder, export)
        if not code_of[one].is_dir():
            return _failed(worker, held, "tool_failed", "The setup file could not be put beside the exported commit.")

    def sweep(side: str, cap_text: str, pair_with: str | None) -> Ending | None:
        """One side's sweep, from its sweep file to its end. Returns the job's end when the side
        did not end `done`, else `None`."""
        nonlocal spent_all
        arm = side_arms[side]
        kind = arm.get("kind")
        code, setup_file = folder, folder / files.SETUP_NAME
        if kind == "ref":
            # The setup is the person's file as it stands now; the code beside it is the export's.
            code = code_of[side]
            if not arms.place_setup(code, setup_file):
                return _failed(worker, held, "tool_failed", "The setup file could not be put beside the exported commit.")
            setup_file = code / setup_file.name
        spec = specs.write(job_folder / plans.SPEC[side], setup=setup_file, code=code, scenarios=list(scenarios), replicates_=replicates,
                           cost=side_cost(plan, side))
        if spec is None:
            return _failed(worker, held, "setup_invalid", "The setup file could not be read.")
        core_sha = core.digest(code, setup.data, store=store, repo=setups.checkout_repo(folder),
                               export=kind == "ref", top=job_folder / EXPORT_NAME[side] if kind == "ref" else None)
        run_name = f"{name}-{side}"
        env = worker._environment(folder, setup, names)
        env["POISSON_LABS_SETUP"] = str(setup_file)
        env["POISSON_LABS_JOB"] = str(job_folder)
        arm_model = arm.get("model") if kind in ("model", "local") else None
        if arm_model:
            env[jobs.AGENT_MODEL_VARIABLE] = str(arm_model)
        # Each side's first conversation is looked at, in a file of its own: both sides are paid
        # for, and they run other code or another model, either of which may lose the capture.
        first = job_folder / (jobs.FIRST_NAME if side == "a" else jobs.first_name(side))
        looked_at = bool(jobs.capture_of(doc)[0])
        if looked_at:
            env[jobs.FIRST_VARIABLE] = str(first)
        else:
            env.pop(jobs.FIRST_VARIABLE, None)
        start = measured.at_start(folder, setup_file, exported=commits[side] if kind == "ref" else None, pinned=pinned, job=job_folder, side=side,
                                  spec=spec, export=job_folder / EXPORT_NAME[side] if kind == "ref" else None, model=measured.model_of(arm))
        env.update(start.version.environ())
        watched = threading.Event()
        session: Any = None
        try:
            # The gateway, for the life of this side: it prices each call and holds the side's
            # cap. A side on another model has that model put in at the gateway, never on
            # Prove's command line.
            session = tape.gateway(
                mode="live", folder=job_folder, side=side, environ=env, cap_usd=cap_text,
                commit=start.commit["sha"] if start.commit is not None else None,
                model=arm_model,
                local=tape.local_address(os.environ) if kind == "local" else None, pinned_date=pinned,
                # Each conversation's line says what scenario it ran, as the code it ran on had it.
                scenario_sha256=runs.digests(folder, setup_file, commits[side] if kind == "ref" else None),
                on_cap=lambda: worker._on_cap(name), on_fault=lambda reason, model=None: worker._on_fault(name, str(reason), model))
        except Exception as refused:  # noqa: BLE001 - a setup the gateway cannot start on
            return _failed(worker, held, "setup_invalid", f"The gateway could not start on this setup file: {runs._plain(str(refused), folder)}")
        closed = False
        worker.follow(name, session)
        try:
            env.update({key: str(value) for key, value in dict(session.environ).items()})
            words = plans.words_of(dry_run=False, spec=spec, replicates=replicates, max_mde=max_mde, name=run_name, pair_with=pair_with)
            args = tools.prove(folder, *words)
            try:
                before = set(os.listdir(store))
            except OSError:
                before = set()
            if name in worker.stopping:
                return "stopped", {"stop_reason": worker.stopping.get(name) or "person"}, "Stopped before Prove started."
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
            if side == "a":
                worker._begin(name)
            lab.log(name, f"Prove's sweep of side {side} started.")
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
        side_spent = jobs.spent(session)
        if side_spent is not None:
            spent_all += Decimal(side_spent)
            progress["spent_usd"] = sizing.money(spent_all)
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
                                measured.kept(ended, name=run_name, role=side, prove_run=str(run_id), core_sha256=core_sha, arm=kind,
                                              spent_usd=side_spent)]
        if out.strip():
            files.write_atomic(job_folder / SWEEP_NAME[side], out)          # as printed, whatever comes of it
        ran[side] = {"run_id": run_id, "spent": Decimal(side_spent) if side_spent is not None else Decimal(0)}
        # A side none of whose calls passed the gateway has no tally to hold its cap against;
        # there the total Prove printed stands in, for the cap alone. The job's spend stays the
        # gateway's.
        if ran[side]["spent"] == 0:
            told = wire.money((printed.get("cost") if isinstance(printed.get("cost"), dict) else {}).get("total_usd"))
            ran[side]["spent"] = Decimal(told) if told is not None else Decimal(0)

        for host in stores.refused_hosts(rows or []):
            lab.log(name, f"A conversation called a host no [[hosts]] row names: {host}")
        for line in stores.left_out(rows or [], side):
            lab.log(name, line)
        if (limited := jobs.call_limit(rows)) is not None:
            lab.log(name, limited)
            limits.append(limited)
        unread.append(endings.unread_rules(rows, doc))

        if why == jobs.NO_AGENT_STEP or (looked_at and why is None and jobs.uncaptured(first)):
            # The first conversation is kept as it came out; nothing after it was paid for.
            failed = _failed(worker, held, jobs.NO_AGENT_STEP, jobs.no_agent_step_line(doc, progress.get("spent_usd")))
            with lab.lock:
                held["failed"] = {"reason": jobs.NO_AGENT_STEP, "count": 1}
            return failed
        if why == "person":
            return "stopped", {"stop_reason": "person"}, "Stopped. Prove kept the conversations that had finished."
        # The side's whole cap spent is the cap reached, whoever noticed it first.
        if why == "cap" or printed.get("stopped_by") == STOPPED_BY_COST or ran[side]["spent"] >= Decimal(cap_text):
            return jobs.refused_stop(session, cap_text) or ("stopped", {"stop_reason": "cap"}, AT_THE_CAP)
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
            lab.log(name, f"Prove's sweep of side {side} finished.")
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

    # 1. Side `a`: fresh, paired with no run, under the plan's cap.
    a_end = sweep("a", str(plan["cap_usd"]), None)
    if a_end is not None:
        return ended(a_end)
    a_id = ran["a"]["run_id"]
    assert a_id is not None

    # 2. Side `b`, straight after: paired with side `a`'s run, under what the gateway left.
    left = plans.left(cap, ran["a"]["spent"])
    if left is None or Decimal(left) <= 0:
        return ended(("stopped", {"stop_reason": "cap"}, AT_THE_CAP))
    b_end = sweep("b", left, str(a_id))
    if b_end is not None:
        return ended(b_end)
    b_id = ran["b"]["run_id"]
    assert b_id is not None

    # 3. Prove's comparison of the two sides, side `a` first. It is no comparison against the
    #    baseline, so the job holds none: what `diff` left out is read from its document.
    failed = worker._diff_and_check(name, held, folder, doc, str(a_id), str(b_id), {}, setup, names=names)
    if failed is not None:
        return failed  # type: ignore[no-any-return]

    from poisson_labs.server import _fixes

    said = lab.verdict_of(held)
    return ended(("done", {"result": {"kind": plans.KIND, "id": _fixes.record_id("exp", held), "name": name,
                                      "verdict": said["verdict"], "sentence": said["sentence"],
                                      **jobs.notes(held, limits[0] if limits else None, endings.of_both(unread))}}, "The experiment finished."))


def session_close(session: Any) -> None:
    """Close a side's gateway: on every end of the side, and never twice with an error."""
    if session is None:
        return
    try:
        session.close()
    except Exception:  # noqa: BLE001, S110 - a gateway that will not close twice
        pass
