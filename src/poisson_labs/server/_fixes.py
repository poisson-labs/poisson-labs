"""Fixes and experiments, read from their jobs' files: the list and fetch calls of each.

A fix record and an experiment record are not files of their own. Each is read, when a call asks,
from what its job kept (the `jobs` kind of file): the job's `job.json` and its plan, and
the tool's document exactly as printed when the job ended, `fix_check.json` (Trace's) for a fix
and `diff.json` (Prove's) for an experiment. From a tool's document the server reads `schema`,
the verdict word and, for a fix, `direction` and Trace's own count of the inputs left out by the
person's choice; everything else is carried inside the document, unchanged.

The `fix` job is the fix plans module's (`poisson_labs.fix`) and the `experiment` job is the
experiments module's (`poisson_labs.experiment`), each reached from here by its kind. The four
calls answer from the lab's own files.

    <home>/jobs/<job>/job.json        kind `fix` or `experiment`; `runs[]` by role (`old`, `new`; `a`, `b`)
    <home>/jobs/<job>/fix_check.json  Trace's `poisson-trace.fix-check/2`, as printed
    <home>/jobs/<job>/diff.json       Prove's `poisson-prove.diff/1`, as printed
    <home>/jobs/<job>/tapes.json      `poisson.lab.tapes/1`, when the job recorded
    <home>/plans/<plan>.json          the plan, with its `fix` or `experiment` block
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from . import _calls as calls
from . import _files as files
from . import _lab as labs
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire

FIX_SCHEMA = "poisson.api.fix/1"
EXPERIMENT_SCHEMA = "poisson.api.experiment/1"
FIX_CHECK_SCHEMA = "poisson-trace.fix-check/2"
TAPES_SCHEMA = "poisson.lab.tapes/1"
TAPES_NAME = "tapes.json"
#: The two closed lists of a fix record. They are Trace's words.
FIX_VERDICTS = ("different", "no significant difference", "too small to tell")
FIX_DIRECTIONS = ("failed less in new", "failed more in new", "no direction")
#: Trace's own name, inside `inputs.left_out`, for the inputs the old side did not run.
LEFT_OUT_BY_CHOICE = "not re-run on the old version"


# --- which jobs are records -----------------------------------------------------------------------


def record_jobs(lab: labs.Lab, slug: str, kind: str) -> list[dict[str, Any]]:
    """The jobs of one kind that left a record, newest first: each that ended `done`, and each
    the cap stopped. A job a person stopped, or that failed, left none. Nor did an
    experiment the cap stopped before its second side ran: it has nothing to compare."""
    made = [held for held in lab.jobs_of(slug) if held["job"].get("kind") == kind
            and (held["job"].get("status") == "done" or (held["job"].get("status") == "stopped" and held["job"].get("stop_reason") == "cap"
                                                         and (kind != "experiment" or prove_run(held, "b") is not None)))]
    return sorted(made, key=lambda held: (held["job"].get("created_at") or "", held["job"].get("id") or ""), reverse=True)


def listed(lab: labs.Lab, slug: str, kind: str) -> list[dict[str, Any]]:
    """The 10 newest: the ones the local server lists and fetches."""
    return record_jobs(lab, slug, kind)[:labs.LISTED]


def record_id(kind: str, held: dict[str, Any]) -> str:
    """A record's id: its kind word and the 26 characters of its job's id, so it is made with the
    job, sorts by the time the job was made, and needs no file of its own."""
    job_id = str(held["job"].get("id") or "")
    tail = job_id.partition("_")[2]
    return f"{kind}_{tail}" if wire.ID.match(f"{kind}_{tail}") else wire.derived_id("", kind, str(held["job"].get("name")))


def find(lab: labs.Lab, kind: str, word: str, key: str) -> tuple[str, dict[str, Any]]:
    """A listed record by its name or its id. One past the 10 newest is not found."""
    for slug in lab.folders():
        for held in listed(lab, slug, kind):
            if key in (held["job"]["name"], record_id(word, held)):
                return slug, held
    raise wire.Refuse("not_found")


def plan_of(lab: labs.Lab, held: dict[str, Any]) -> dict[str, Any]:
    plan = (lab.plans.get(held.get("plan") or "") or {}).get("plan")
    return plan if isinstance(plan, dict) else {}


def run_of(held: dict[str, Any], role: str) -> dict[str, Any] | None:
    """One side's run as the record names it: `{run, commit}`, from the job's own `runs`."""
    for run in held.get("runs") or []:
        if isinstance(run, dict) and run.get("role") == role:
            return {"run": run.get("name"), "commit": run.get("commit")}
    return None


def prove_run(held: dict[str, Any], role: str) -> str | None:
    for run in held.get("runs") or []:
        if isinstance(run, dict) and run.get("role") == role and isinstance(run.get("prove_run"), str):
            return run["prove_run"]
    return None


def count(value: Any) -> int | None:
    """A count a tool wrote, as a whole number, or `None`."""
    if isinstance(value, bool):
        return None
    if isinstance(value, wire.Num):
        return int(value) if value.isascii() and value.isdigit() else None
    return value if isinstance(value, int) and value >= 0 else None


# --- fixes: the list and one fix ------------------------------------------------------------------


def read_fix_check(lab: labs.Lab, held: dict[str, Any]) -> dict[str, Any]:
    """`verdict`, `direction`, `left_out_by_choice`, `trace` and `not_read` of a fix, from the
    document its job kept. The schema is checked first; a word outside Trace's lists is not read
    out. A key that starts with an underscore is never read."""
    out: dict[str, Any] = {"verdict": None, "direction": None, "left_out_by_choice": None, "trace": None, "not_read": None}
    kept = lab.kept(held, "fix_check.json")
    if kept is None:
        return out
    doc = kept[1]
    out["trace"] = doc
    schema = doc.get("schema") if isinstance(doc, dict) else None
    if schema != FIX_CHECK_SCHEMA:
        # Trace's own fix-check family at a higher major is newer than this lab reads; any other id is `schema`.
        newer = importlib.import_module("poisson_labs.words._too_new").newer(schema, FIX_CHECK_SCHEMA)
        out["not_read"] = {"reason": "tool_too_new" if newer else "schema", "found": schema if isinstance(schema, str) else None}
        return out
    verdict, direction = doc.get("verdict"), doc.get("direction")
    if verdict not in FIX_VERDICTS:
        out["not_read"] = {"reason": "verdict_word", "found": verdict if isinstance(verdict, str) else None}
        return out
    if direction not in FIX_DIRECTIONS:
        out["not_read"] = {"reason": "verdict_word", "found": direction if isinstance(direction, str) else None}
        return out
    inputs = doc.get("inputs")
    left_out = inputs.get("left_out") if isinstance(inputs, dict) else None
    out.update(verdict=str(verdict), direction=str(direction),
               left_out_by_choice=count(left_out.get(LEFT_OUT_BY_CHOICE)) if isinstance(left_out, dict) else None)
    return out


def read_tapes(lab: labs.Lab, job: str) -> list[dict[str, Any]] | None:
    """A job's `tapes.json` (`poisson.lab.tapes/1`): its entries, or `None` when
    the job kept none or the file cannot be read."""
    try:
        held = files.read_json(lab.job_folder(job) / TAPES_NAME)
    except (OSError, ValueError):
        return None
    tapes = held.get("tapes") if isinstance(held, dict) and held.get("schema") == TAPES_SCHEMA else None
    return [wire.plain(t) for t in tapes if isinstance(t, dict)] if isinstance(tapes, list) else None


def conversation_rows(folder: Path, run_id: Any) -> dict[tuple[Any, Any], dict[str, Any]]:
    """One Prove run's conversations by `config_hash` and `seed`, read through Prove's own
    reader. A run that cannot be read holds none here: the outcome is then not known."""
    if not isinstance(run_id, str):
        return {}
    try:
        return {(row.get("config_hash"), row.get("seed")): row for row in tools.rows(folder, run_id)}
    except wire.Refuse:
        return {}


def recorded(lab: labs.Lab, slug: str, held: dict[str, Any]) -> list[dict[str, Any]]:
    """`[{scenario, seed, side, outcome}]` for the tapes the job holds. The outcome is
    Prove's, read from that side's run; `null` where Prove's store no longer holds it."""
    tapes = read_tapes(lab, held["job"]["name"])
    if not tapes:
        return []
    folder = lab.folders().get(slug)
    rows: dict[Any, dict[tuple[Any, Any], dict[str, Any]]] = {}
    out = []
    for tape in tapes:
        run = tape.get("run")
        if folder is not None and run not in rows:
            rows[run] = conversation_rows(folder, run)
        row = rows.get(run, {}).get((tape.get("config_hash"), tape.get("seed")))
        outcome = row.get("outcome") if isinstance(row, dict) and isinstance(row.get("outcome"), str) else None
        out.append({"scenario": tape.get("scenario"), "seed": tape.get("seed"), "side": tape.get("side"), "outcome": outcome})
    return out


def fix_ran(lab: labs.Lab, slug: str, held: dict[str, Any], fix: dict[str, Any]) -> list[str] | None:
    """The two commands a fix job ran for its answer, Trace's fix-check and Prove's diff, each as
    a person would type it in the system's folder, naming the store it read so it runs as printed.
    A fix this server did not run has none, and neither has one whose runs are not all known."""
    if held["job"].get("started") is None:
        return None
    old, new = prove_run(held, "old"), prove_run(held, "new")
    selecting = (fix.get("failing_from") or {}).get("run") if isinstance(fix.get("failing_from"), dict) else None
    names = {run["name"]: prove_id for prove_id, run in lab.run_names(slug).items()}
    folder = lab.folders().get(slug)
    setup = None if folder is None else setups.read(folder)
    # The events the job gave Trace: each outcome the setup declares other than its success.
    events = importlib.import_module("poisson_labs.fix._plan").did_not_resolve(setup.table or {}) if setup is not None else []
    if old is None or new is None or selecting not in names or not events or not isinstance(fix.get("max_mde"), str):
        return None
    store = tools.store_of(folder)
    words = ["fix-check", old, new, "--store", store]
    for event in events:
        words += ["--event", event]
    words += ["--failing-from", names[selecting], "--max-mde", fix["max_mde"], "--json"]
    lines = [tools.shown(tools.TRACE, words, folder)]
    baseline = (fix.get("baseline") or {}).get("name") if isinstance(fix.get("baseline"), dict) else None
    if lab.kept(held, "diff.json") is not None and baseline in names:
        lines.append(tools.shown(tools.PROVE, ["diff", names[baseline], new, "--json", "--store", store], folder))
    return lines


def fix_record(lab: labs.Lab, slug: str, held: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.fix/1`, from the files the fix's job kept."""
    job, plan = held["job"], plan_of(lab, held)
    fix = plan.get("fix") if isinstance(plan.get("fix"), dict) else {}
    said = read_fix_check(lab, held)
    comparison = held.get("comparison")
    record = lab.record(FIX_SCHEMA, record_id("fix", held), job["name"], job["created_at"], job["by"])
    record.update(
        system=slug, plan=held.get("plan"), started=job.get("started"),
        failing_from=fix.get("failing_from"), scenarios=fix.get("scenarios", plan.get("scenarios")),
        old=run_of(held, "old"), new=run_of(held, "new"), baseline=fix.get("baseline"),
        max_mde=fix.get("max_mde"), same_seeds=fix.get("same_seeds"),
        left_out_by_choice=said["left_out_by_choice"], verdict=said["verdict"], direction=said["direction"],
        trace=said["trace"], comparison=comparison.get("name") if isinstance(comparison, dict) else None,
        recorded=recorded(lab, slug, held), stopped="cap" if job.get("stop_reason") == "cap" else None,
        ran=fix_ran(lab, slug, held, fix), not_read=said["not_read"],
    )
    return record


def o47(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    slug, _ = lab.system(system)
    items = []
    for held in listed(lab, slug, "fix"):
        job, said = held["job"], read_fix_check(lab, held)
        record = lab.record("", record_id("fix", held), job["name"], job["created_at"], job["by"])
        del record["schema"]
        items.append({**record, "verdict": said["verdict"], "direction": said["direction"],
                      "stopped": "cap" if job.get("stop_reason") == "cap" else None})
    return 200, calls.paged(lab, req, "fix", items)


def o48(lab: labs.Lab, req: calls.Request, fix: str) -> Any:
    slug, held = find(lab, "fix", "fix", fix)
    return 200, fix_record(lab, slug, held)


# --- experiments: the list and one experiment ----------------------------------------------------


def experiment_ran(lab: labs.Lab, held: dict[str, Any], folder: Path | None) -> str | None:
    """Prove's diff of the two sides, as a person would type it in the system's folder, naming
    the store it read so it runs as printed. An experiment this server did not run has none,
    and neither has one whose system's folder is not known: its store cannot be named."""
    a, b = prove_run(held, "a"), prove_run(held, "b")
    if held["job"].get("started") is None or a is None or b is None or lab.kept(held, "diff.json") is None or folder is None:
        return None
    return tools.shown(tools.PROVE, ["diff", a, b, "--json", "--store", tools.store_of(folder)], folder)


def experiment_record(lab: labs.Lab, slug: str, held: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.experiment/1`, from the files the job kept. `verdict`
    and `sentence` are read from Prove's document by the rule every comparison is read by."""
    job, plan = held["job"], plan_of(lab, held)
    asked = plan.get("experiment") if isinstance(plan.get("experiment"), dict) else {}
    said = lab.verdict_of(held)
    scenarios = asked.get("scenarios", plan.get("scenarios"))
    progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
    a, b = run_of(held, "a"), run_of(held, "b")
    record = lab.record(EXPERIMENT_SCHEMA, record_id("exp", held), job["name"], job["created_at"], job["by"])
    record.update(
        system=slug, plan=held.get("plan"), started=job.get("started"),
        question=asked.get("question"), arms=asked.get("arms"),
        runs=None if a is None and b is None else {"a": a, "b": b},
        scenarios=scenarios, max_mde=asked.get("max_mde"), replicates=asked.get("replicates"),
        verdict=said["verdict"], sentence=said["sentence"], prove=said["prove"],
        tested={"scenarios": len(scenarios) if isinstance(scenarios, list) else None,
                "conversations": count(progress.get("episodes_done")),
                "cost_usd": progress.get("spent_usd") if wire.is_money(progress.get("spent_usd")) else None,
                "not_run": calls.not_run(plan.get("leaves_out"))},
        stopped="cap" if job.get("stop_reason") == "cap" else None,
        ran=experiment_ran(lab, held, lab.folders().get(slug)), not_read=said["not_read"],
    )
    if any(isinstance(run, dict) and run.get("any_answer") is True for run in held.get("runs") or []):
        # As a run's own record: only runs made while any answer at all was a success say it.
        record["any_answer"] = True
    return record


def o49(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    slug, _ = lab.system(system)
    items = []
    for held in listed(lab, slug, "experiment"):
        job, said = held["job"], lab.verdict_of(held)
        record = lab.record("", record_id("exp", held), job["name"], job["created_at"], job["by"])
        del record["schema"]
        asked = plan_of(lab, held).get("experiment")
        items.append({**record, "question": asked.get("question") if isinstance(asked, dict) else None,
                      "verdict": said["verdict"], "sentence": said["sentence"],
                      "stopped": "cap" if job.get("stop_reason") == "cap" else None})
    return 200, calls.paged(lab, req, "experiment", items)


def o50(lab: labs.Lab, req: calls.Request, experiment: str) -> Any:
    slug, held = find(lab, "experiment", "exp", experiment)
    return 200, experiment_record(lab, slug, held)


# --- what `_new` reads ----------------------------------------------------------------------------

LIST_QUERY = ("limit", "cursor")
ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {
    ("O47", "/systems/{system}/fixes"): (o47, "read", False, LIST_QUERY),
    ("O48", "/fixes/{fix}"): (o48, "read", False, ()),
    ("O49", "/systems/{system}/experiments"): (o49, "read", False, LIST_QUERY),
    ("O50", "/experiments/{experiment}"): (o50, "read", False, ()),
}
def run_fix(worker: Any, name: str, held: dict[str, Any]) -> None:
    """The `fix` job: `poisson_labs.fix` runs and ends it, in the worker's thread."""
    importlib.import_module("poisson_labs.fix").run(worker, name, held)


def run_experiment(worker: Any, name: str, held: dict[str, Any]) -> None:
    """The `experiment` job: `poisson_labs.experiment` runs and ends it, in the worker's thread."""
    importlib.import_module("poisson_labs.experiment").run(worker, name, held)


JOBS: dict[str, Any] = {"fix": run_fix, "experiment": run_experiment}
CHANGES: tuple[str, ...] = ()


def served() -> tuple[str, ...]:
    """All four answer from the lab's own files, so all four are served."""
    return ("O47", "O48", "O49", "O50")
