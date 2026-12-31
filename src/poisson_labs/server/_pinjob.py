"""The pin plan and the `pin` job, and the engine that runs a pin's check on both codes (`pin_check`).

    make_plan(lab, req, slug, folder, spec)   the plan call with `kind: "pin"`: one conversation planned, nothing started
    run(worker, name, held)                   the `pin` job: one conversation recorded through the lab's recorder
    pin_check(*, pin, copy, folder, work)     `check` on the working tree and on `before.commit`, each in a child

The pin job runs its conversation as Prove's one-conversation call
(`poisson_labs.pinned._record.one_conversation`), under the recorder's session at
`poisson_labs.server.engines.recorder`, which holds the cap, and seals the side from the row Prove
printed, which writes `tapes.json`. A job whose plan names a `recording`, and any pin job on the
installed demo, runs on recorded replies instead: it calls no model and writes `replay.json` and no tape. Every file it
writes is under the job's own folder in the lab's home.
"""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
import threading
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..pinned._record import one_conversation
from . import _files as files
from . import _jobs as jobs
from . import _measured as measured
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

KIND = "pin"
SOURCES = ("run", "comparison", "fix")
FINDING_SCHEMA = "poisson_break.finding/1"
BREAK = "poisson-break"
MODEL_JUDGES = ("your check", "llm")
SHA = re.compile(r"^[0-9a-f]{40,64}$")
BEFORE_NAME = "before.json"
FINDING_NAME = "finding.toml"
PRODUCTION_NAME = "production.json"
CHILD_TIMEOUT = 900

#: The lab's own sentence for each reason a pin plan is not ready.
SENTENCES = {
    "decided_by_model": "A model decided how that conversation ended, so a replay cannot decide it again.",
    "no_scenario": "Name the scenario whose outcome rule decides this conversation, with --scenario.",
    "trace_changed": "A trace file has changed since it was read. Read it again before you pick a conversation.",
    "not_pinnable": "Break will not pin this finding, so no pinned test is made from it.",
    "no_estimate": "Prove's dry run of this conversation did not finish, so the plan has no estimate to hold to its cap.",
    "no_estimate_line": ("Prove's dry run of this conversation stopped with an error, so the plan has no estimate to hold to "
                         "its cap. Its last line: {line}"),
    "no_estimate_unpriced": "Prove's dry run of this conversation printed no cost, so the plan has no estimate to hold to its cap.",
}
#: The reasons a setup file itself gives, said in the plan call's own words.
SETUP_STATES = ("setup_invalid", "no_cap", "setup_unaccepted")


def sentence(reason: str, name: str | None = None) -> str:
    """A reason's sentence: the pin plan's own, else the one every plan gives for it."""
    from . import _calls as calls

    return SENTENCES.get(reason) or calls.not_ready_sentence(reason, name)


# --- the request ----------------------------------------------------------------------------------


def read_pin_of(given: Any) -> dict[str, Any]:
    """`pin_of`, which names one source. Any other shape is 400 `bad_request`."""
    if not isinstance(given, dict):
        raise wire.Refuse("bad_request", "pin_of")
    kinds = [key for key in (*SOURCES, "finding", "pin", "production") if key in given]
    if len(kinds) != 1 or not isinstance(given[kinds[0]], str) or not given[kinds[0]]:
        raise wire.Refuse("bad_request", "pin_of")
    kind = kinds[0]
    allowed = {"finding": (), "pin": (), "production": ("scenario", "base")}.get(kind, ("scenario", "seed"))
    if any(key not in (kind, *allowed) for key in given):
        raise wire.Refuse("bad_request", "pin_of")
    if kind in SOURCES:
        scenario, seed = given.get("scenario"), given.get("seed")
        if not isinstance(scenario, str) or not scenario or isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise wire.Refuse("bad_request", "pin_of")
    if kind == "production" and any(given.get(key) is not None and not isinstance(given.get(key), str) for key in ("scenario", "base")):
        raise wire.Refuse("bad_request", "pin_of")
    return {"kind": kind, **given}


def selecting_run(lab: Any, slug: str, kind: str, key: str) -> dict[str, Any]:
    """The run a conversation was found in: its name, Prove's id for it, and its commit."""
    if kind == "comparison":
        found_slug, held = lab.comparison(key)
        if found_slug != slug:
            raise wire.Refuse("not_found")
        _, _, record = lab.run(str(held["comparison"]["after"]))
    elif kind == "fix":
        held = next((h for n, h in list(lab.jobs.items()) if key in (n, h["job"].get("id")) and h["job"].get("system") == slug
                     and h["job"].get("kind") == "fix"), None)
        if held is None:
            raise wire.Refuse("not_found")
        old = next((r for r in held.get("runs") or [] if isinstance(r, dict) and r.get("role") == "old"), None)
        if old is None:
            raise wire.Refuse("not_found")
        commit = old.get("commit") if isinstance(old.get("commit"), dict) else {}
        return {"run": old.get("name"), "prove_run": old.get("prove_run"), "commit": commit.get("sha")}
    else:
        found_slug, _, record = lab.run(key)
        if found_slug != slug:
            raise wire.Refuse("not_found")
    commit = record.get("commit") if isinstance(record.get("commit"), dict) else {}
    prove = record.get("prove") if isinstance(record.get("prove"), dict) else {}
    return {"run": record.get("name"), "prove_run": prove.get("run_id"), "commit": commit.get("sha")}


#: The sentence of a plan refused because the conversation it names still fails here.
STILL_FAILS = ("That conversation did not resolve: it ended as {outcome}, and this folder still holds the code it ran on. A pinned test is "
               "made only from a conversation that resolved, so nothing was planned. Change the code so that it resolves, then ask again.")


def still_fails(lab: Any, slug: str, folder: Path, kind: str, key: str, scenario: Any, seed: Any) -> str | None:
    """How a conversation that did not resolve ended, when the folder still holds the code it ran
    on: a recording of it made now has nothing to pin. `None` when it resolved, when the code has
    changed since (a failure is pinned after its fix), and whenever either is not known: a run
    whose record does not say all of what it measured (`_measured.stands`), one of another model, on
    this machine or not, or one whose rows cannot be read."""
    from . import _fixes as fixes
    from . import _pins as pins

    made = lab.run_names(slug)
    if kind == "fix":
        # A fix is pinned from its new side, the code that is meant to have fixed it.
        run = next((r for r in made.values() if r.get("role") == "new" and key in (r["held"]["job"]["name"], r["held"]["job"].get("id"))), None)
    else:
        run = made.get(selecting_run(lab, slug, kind, key)["prove_run"])
    if run is None or run.get("arm") in ("model", "local") or not measured.stands(run, folder):
        return None
    good = pins.resolved_outcomes(setups.read(folder))
    for (_, held), row in fixes.conversation_rows(folder, run["prove_run"]).items():
        config = row.get("config") if isinstance(row.get("config"), dict) else {}
        if held == seed and config.get("scenario") == scenario and isinstance(row.get("outcome"), str):
            return None if row["outcome"] in good else str(row["outcome"])
    return None


#: Asks Break, in a child of the lab's own Python, what `chosen(path)` reads of a finding, and
#: prints one JSON line: the fields, or which of Break's refusals it met. Break is never loaded
#: into the server's process: the server reaches it as it reaches every tool but Prove's and
#: Trace's packages, from a child.
FINDING_SCRIPT = r'''
import dataclasses, json, os, sys
sys.dont_write_bytecode = True
said_out, sys.stdout = sys.stdout, sys.stderr
try:
    from poisson_break import reapply
except ImportError:
    said = {"refused": "no_break"}
else:
    if not os.path.isfile(sys.argv[1]):
        said = {"refused": "missing"}
    else:
        try:
            said = {"chosen": dataclasses.asdict(reapply.chosen(sys.argv[1]))}
        except (reapply.ReapplyError, OSError, UnicodeError):
            said = {"refused": "unreadable"}
said_out.write("\n" + json.dumps(said, default=list) + "\n")
said_out.flush()
'''

#: The fields of Break's `Chosen` the plan reads, as `chosen(path)` gives them.
CHOSEN_FIELDS = ("finding", "hunt", "condition", "cases", "judged_by", "case", "seed", "seed_from", "pinnable", "why_not")


class Chosen:
    """Break's reading of one finding file, as its child printed it: `chosen(path)`'s fields, with
    `cases` a tuple as Break gives it."""

    def __init__(self, fields: dict[str, Any]) -> None:
        for name in CHOSEN_FIELDS:
            value = fields.get(name)
            setattr(self, name, tuple(value) if name == "cases" and isinstance(value, list) else value)


def inside(folder: Path, path: str) -> bool:
    """Whether `path` lies in `folder`, with every link followed."""
    root = os.path.realpath(folder)
    return os.path.realpath(path).startswith(root + os.sep)


def read_finding(path: str, folder: Path | None = None) -> Any:
    """What `poisson_break.reapply.chosen(path)` reads of Break's finding file: its case and seed,
    whether Break will pin it and why not. It runs nothing, loads no
    agent and writes nothing. A finding is one of the system's own files: Break writes a hunt
    under the folder it is run in, which is the system's folder `folder`. A path that leads
    outside that folder, with every link followed, is 400 before anything opens it, so the
    answer is the same whether a finding, another file or nothing is there, and the call tells
    nothing of which files the machine holds. Inside the folder, a file Break cannot read is 400
    and one that is not there is 404. With no folder given, the path is read wherever it is.
    Break is asked in a child process (`FINDING_SCRIPT`), never imported here."""
    if not os.path.isabs(path):
        raise wire.Refuse("bad_request", "finding")
    if folder is not None and not inside(folder, path):
        raise wire.Refuse("bad_request", "finding")
    try:
        done = subprocess.run([sys.executable, "-c", FINDING_SCRIPT, path], stdin=subprocess.DEVNULL,  # noqa: S603
                              capture_output=True, timeout=120, env=tools.without_keys({**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}))
        lines = done.stdout.decode("utf-8", "replace").strip().splitlines()
        said = json.loads(lines[-1]) if done.returncode == 0 and lines else None
    except (OSError, subprocess.SubprocessError, ValueError):
        said = None
    if not isinstance(said, dict):
        raise RuntimeError("Break did not answer what it reads of the finding")
    if said.get("refused") == "no_break":
        raise wire.Refuse("not_in_this_version")
    if said.get("refused") == "missing":
        raise wire.Refuse("not_found")
    if said.get("refused") == "unreadable" or not isinstance(said.get("chosen"), dict):
        raise wire.Refuse("bad_request", "finding")
    return Chosen(said["chosen"])


def unknown_scenario(field: str) -> wire.Refuse:
    """A scenario the setup does not hold is 400, naming the field."""
    return wire.Refuse("bad_request", "unknown_scenario",
                       sentence=f"{field} names a scenario your setup file does not hold. Name one of its scenarios.")


def resolve_base(folder: Path, base: Any) -> str | None:
    if base is None:
        return None
    from poisson_labs.runs import _arms as arms

    sha = arms.resolve(folder, str(base))
    if sha is None:
        raise wire.Refuse("bad_request", "bad_value")
    return sha


def dry_run(lab: Any, name: str, folder: Path, scenario: str, seed: Any, cost: Any,
            failed: list[dict[str, Any]] | None = None) -> tuple[Any, str | None]:
    """Prove's dry run of one side's one conversation, on the spec its job would run, declaring
    `cost` as a rollout's cost (`None` declares none). The spec is written under the job's name
    and taken away once Prove has read it. A dry run that gave no document adds to `failed`
    why the plan is then not ready: `{reason, sentence, next, names}`, with Prove's own line
    under `line` when it refused."""
    from poisson_labs.runs import _spec as specs
    from . import _runs as runs

    spec_folder = lab.job_folder(name) / "spec"
    try:
        spec = specs.write(spec_folder, setup=folder / files.SETUP_NAME, code=folder, scenarios=[scenario], replicates_=1, cost=cost)
        if spec is None:
            _no_estimate(failed, None)
            return None, None
        # One conversation is below any power gate, so the gate is set wide open. Prove is
        # never given a cap: the job's gateway holds it.
        # Prove takes a seed only with its one-conversation call, so the dry run is given none.
        args = tools.prove(folder, "sweep", "--dry-run", "--replicates", "1", "--max-mde", "1", str(spec))
        try:
            ran = tools.run(tools.PROVE, args, folder)
        except wire.Refuse:
            _no_estimate(failed, None)
            return None, None
        if ran.code == 1 and failed is not None:
            # Prove's refusal, said as every plan says it: its own `error:` line.
            line, said = runs.refused(ran.err)
            failed.append({"reason": "prove_refused", "sentence": said, "next": None, "names": None, "line": line})
        elif ran.code != 0:
            _no_estimate(failed, runs.last_line(ran.err))
        if ran.code != 0:
            return None, runs.shown(args, spec)
        try:
            doc = wire.loads_exact(ran.out)
        except ValueError:
            doc = None
        if not isinstance(doc, dict):
            _no_estimate(failed, None)
        return doc, runs.shown(args, spec)
    finally:
        import shutil

        shutil.rmtree(spec_folder, ignore_errors=True)
        try:
            lab.job_folder(name).rmdir()
        except OSError:
            pass


def _no_estimate(failed: list[dict[str, Any]] | None, line: str | None) -> None:
    """Why a pin plan whose dry run gave no document is not ready, added to `failed`."""
    if failed is not None:
        said = SENTENCES["no_estimate"] if line is None else SENTENCES["no_estimate_line"].format(line=line)
        failed.append({"reason": "no_estimate", "sentence": said, "next": None, "names": None})


def replayed_tape(tapes: Path | None, scenario: Any, seed: Any) -> Path | None:
    """The tape of one conversation in a recording's side folder, found by the scenario and
    seed its header names; `None` when the folder holds none."""
    if tapes is None:
        return None
    tape = importlib.import_module("poisson_labs.tape")
    for path in tape.tapes_in(tapes):
        try:
            header, _ = tape.read_tape(path)
        except ValueError:
            continue
        if header.get("scenario") == scenario and header.get("seed") == seed:
            return Path(path)
    return None


def recording_side(lab: Any, slug: str, recording: Any, side: str) -> Path | None:
    """The side folder of the job a plan names as its recording, when that job is this
    system's."""
    held = lab.jobs.get(recording) if isinstance(recording, str) else None
    if held is None or held["job"].get("system") != slug:
        return None
    return Path(lab.job_folder(recording)) / "tapes" / side


def demo_side(folder: Path) -> tuple[Any, str | None]:
    """The installed demo a folder is a system of, and the side of it whose recorded replies the
    folder's tree runs on: `(None, None)` for any other folder, and no side for a demo tree the
    tapes were not made for."""
    from . import _runs as runs

    demo = runs.demo_of(folder, None)
    if demo is None:
        return None, None
    return demo, importlib.import_module("poisson_labs.demo").side_of(folder, demo)


def replayed_side(lab: Any, slug: str, folder: Path, recording: Any, side: str) -> Path | None:
    """The folder a side's recorded replies are read from: the named job's, or with no job
    named the installed demo's side for the folder's tree."""
    if recording is not None:
        return recording_side(lab, slug, recording, side)
    demo, of_demo = demo_side(folder)
    return demo.tapes(of_demo) if demo is not None and of_demo is not None else None


# --- the plan -------------------------------------------------------------------------------------


def held_back_now(lab: Any, plan: dict[str, Any], folder: Path) -> dict[str, Any] | None:
    """What holds a stored pin plan back that is this kind's own to look at again: a folder whose
    calls cannot be recorded, and a tape its replay needs that is no longer there."""
    from . import _runs as runs

    unrecorded = runs.cannot_record(folder, recorded=True)
    if unrecorded is not None:
        return {"reason": "cannot_record", "sentence": unrecorded[0], "next": None, "names": None, **unrecorded[1]}
    if not runs.planned_replay(plan):
        return None
    does, recording = wire.plain(plan.get("does") or {}), plan.get("recording")
    if recording is None and plan.get("ready"):
        return None         # a folder that is the demo no longer: the job says so, and sends nothing
    sides = ["old", "new"] if (does.get("production") or {}).get("base") is not None else ["new"]
    missing = sum(1 for side in sides if replayed_tape(replayed_side(lab, plan["system"], folder, recording, side), does.get("scenario"), does.get("seed")) is None)
    if not missing:
        return None
    word = "no_recording_named" if replayed_side(lab, plan["system"], folder, recording, "new") is None else "no_recording"
    return {"reason": "no_recording", "sentence": runs.SENTENCES[word].format(count=missing), "next": None, "names": None}


def make_plan(lab: Any, req: Any, slug: str, folder: Path, spec: dict[str, Any]) -> dict[str, Any]:
    """The plan call with `kind: "pin"`: one conversation on the working tree, recorded (two with a
    production case's base), or run on the recorded replies of the job `recording` names. It
    makes a plan and starts nothing."""
    from poisson_labs.runs import _spec as specs
    from . import _calls as calls
    from . import _lab as labs
    from . import _production as production
    from . import _pins as pins
    from . import _caps as caps
    from . import _holds as holds
    from . import _runs as runs

    for key in ("arm", "from_node", "scenarios", "record", "all"):
        if spec.get(key) is not None:
            raise wire.Refuse("bad_request", "wrong_field")
    recording = spec.get("recording")
    if not (recording is None or isinstance(recording, str)):
        raise wire.Refuse("bad_request", "bad_value")
    where = spec.get("where") or "this_machine"
    if where != "this_machine":
        raise wire.Refuse("bad_request", "where")
    of = read_pin_of(spec.get("pin_of"))
    if of["kind"] == "production" and not production.AVAILABLE:
        # A production case is made only by the production calls, which this version does not
        # serve: a plan that names one is answered as they are.
        raise wire.Refuse("not_in_this_version", sentence=production.NOT_YET)
    setup = lab.setup_of(folder)
    # The cap as sent, else the setup file's. With neither the plan has no cap: it is still
    # built and priced, and it is not ready.
    # A coding agent's is held to the file's.
    if "cap_usd" in spec and not wire.is_money(spec["cap_usd"]):
        raise wire.Refuse("bad_request", "cap_usd")
    cap, cap_from, held_to = caps.settle(req.client, spec.get("cap_usd"), setup.cap_usd)
    try:
        registration = lab.registration(folder)
    except wire.Refuse:
        registration = None
    setup_state = "setup_invalid" if setup.problems(slug) else "no_cap" if cap is None else \
        "setup_unaccepted" if setups.is_unaccepted(setup, registration) else None

    kind = of["kind"]
    does: dict[str, Any] = {"kind": KIND, "against": None, "scenario": None, "seed": None, "selecting": None, "finding": None,
                            "fault": None, "hunt": None, "again_of": None, "production": None}
    not_ready: str | None = None
    names: list[str] | None = None
    sides = ["new"]
    if kind == "pin":
        old = pins.find_pin(lab, of["pin"])
        doc = wire.plain(old["pin"])
        if doc.get("system") != slug:
            # Another system's pin is not this system's to pin again, as another system's run
            # is not found when a plan names it.
            raise wire.Refuse("not_found")
        does.update(scenario=doc.get("scenario"), seed=doc.get("seed"), again_of=old["name"], fault=doc.get("fault"),
                    hunt=pin_hunt(old) if doc.get("fault") is not None else None)
    elif kind == "finding":
        chosen = read_finding(of["finding"], folder)
        # The case and the seed are always Break's own choice, never the lab's.
        does.update(scenario=chosen.case, seed=chosen.seed, finding=of["finding"], fault=chosen.condition, hunt=chosen.hunt)
        if chosen.judged_by in MODEL_JUDGES:
            not_ready = "decided_by_model"
        elif setup.table is not None and chosen.case not in setup.scenarios:
            raise unknown_scenario("pin_of.finding")
        elif not chosen.pinnable:
            not_ready, names = "not_pinnable", [str(chosen.why_not)]
        elif chosen.seed is None:
            not_ready, names = "not_pinnable", ["no seed"]
    elif kind == "production":
        case = production.find_case(lab, of["production"], slug)
        base = resolve_base(folder, of.get("base"))
        doc = wire.plain(case["case"])
        does.update(scenario=of.get("scenario"), seed=0,
                    production={"case": case["name"], "turns": doc.get("turns"), "customer_text": doc.get("customer_text"), "base": base})
        sides = ["old", "new"] if base is not None else ["new"]
        if of.get("scenario") is None:
            not_ready = "no_scenario"
    else:
        does.update(scenario=of["scenario"], seed=of["seed"], selecting=selecting_run(lab, slug, kind, of[kind]))

    scenario = does["scenario"]
    if kind != "finding" and scenario is not None and setup.table is not None and scenario not in setup.scenarios:
        raise unknown_scenario("pin_of.scenario")
    if kind in SOURCES and (ended := still_fails(lab, slug, folder, kind, of[kind], scenario, does["seed"])) is not None:
        raise wire.Refuse("refused", "not_resolved_here", sentence=STILL_FAILS.format(outcome=ended))
    told: dict[str, Any] | None = None
    if not_ready is None:
        # A pin's job records, so it is held back as every other plan is: by the lab's own read
        # of the folder's model clients, then by the recorder, with the line and the word.
        unrecorded = runs.cannot_record(folder, recorded=True)
        if unrecorded is not None:
            not_ready, told = "cannot_record", {"reason": "cannot_record", "sentence": unrecorded[0], "next": None, "names": None,
                                                **unrecorded[1]}
    if not_ready is None and kind == "production" and production.case_changed(lab, wire.plain(production.find_case(lab, of["production"], slug)["case"])):
        not_ready = "trace_changed"
    # A demo system's own tree runs on the demo's recorded replies, as its other jobs do.
    demo, of_demo = demo_side(folder) if recording is None else (None, None)
    replay = recording is not None or demo is not None
    if not_ready is None and demo is not None and of_demo is None:
        not_ready, told = "no_recording", {"reason": "no_recording", "sentence": importlib.import_module("poisson_labs.demo").EDITED,
                                           "next": None, "names": None}
    if not_ready is None and replay:
        # Every side runs on the tape the named job, or the demo, holds for this conversation.
        missing = sum(1 for side in sides if replayed_tape(replayed_side(lab, slug, folder, recording, side), scenario, does["seed"]) is None)
        if missing:
            word = "no_recording_named" if replayed_side(lab, slug, folder, recording, "new") is None else "no_recording"
            not_ready, told = "no_recording", {"reason": "no_recording", "sentence": runs.SENTENCES[word].format(count=missing),
                                               "next": None, "names": None}
    if setup_state is not None:
        not_ready, names, told = setup_state, None, None

    name = lab.next_name(slug, KIND)
    if not_ready is None and not replay and (asked := calls.hosts_held_back(lab, folder, setup, name)) is not None:
        # A live pin run would send a key where no person has agreed it may go.
        not_ready, names, told = "hosts_unagreed", asked["names"], asked
    # A run on recorded replies uses no key.
    keys = calls.key_report(folder, setup, [] if replay else None)
    stamp = lab.stamp()
    measure: dict[str, Any] | None = None
    dry: dict[str, Any] | None = None
    ran: list[str] | None = None
    estimate, source = None, None
    unpriced: list[dict[str, Any]] = []
    if scenario is not None:
        if not replay:
            # Each live side is measured on its own, by the one scenario its job runs; a side
            # that runs a commit reads the scenario as that commit holds it.
            base = (does["production"] or {}).get("base")
            measure = {side: runs.measured(lab, slug, folder, scenarios=[scenario], made_at=stamp, models=runs.side_models(folder, None),
                                           held=runs.digests(folder, commit=base) if side == "old" and isinstance(base, str) else None)
                       for side in sides}
        dry, ran = {}, []
        for side in sides:
            cost = specs.Cost(Decimal(0)) if replay else runs.measured_cost(measure[side]) if measure is not None else None
            dry[side], shown = dry_run(lab, name, folder, scenario, does["seed"], cost, unpriced)
            if shown is not None:
                ran.append(shown)
        printed = [doc.get("cost") if isinstance(doc, dict) and isinstance(doc.get("cost"), dict) else {} for doc in dry.values()]
        totals = [wire.money(cost.get("total_usd")) for cost in printed]
        # A side with no measured figure has no estimate, and then neither has the plan.
        if all(total is not None for total in totals) and (replay or all(block["usd_per_rollout"] is not None for block in measure.values())):
            estimate = pins_money(sum((Decimal(total) for total in totals), Decimal(0)))
            source = next((cost.get("agent_basis") for cost in printed if isinstance(cost.get("agent_basis"), str)), None)
    # A plan of two sides (a production case with its base) says every side's basis, in the
    # order of its sides, and its one line is the side's with the costliest measured conversation.
    sources: dict[str, Any] = {}
    if len(sides) > 1:
        source, each = runs.side_sources(dry, measure, estimate)
        sources = {"estimate_sources": each}
    missing_key = next((key["name"] for key in keys if not key["found"]), None)
    if not_ready is None and measure is not None and any(block["unmeasured"] for block in measure.values()):
        # No finished conversation prices this scenario: a smoke of it comes first.
        unmeasured = [scenario]
        not_ready, told = "not_measured", {
            "reason": "not_measured", "sentence": runs.NOT_MEASURED.format(u=1, k=1),
            "next": runs.measuring_smoke(unmeasured), "names": unmeasured}
    if not_ready is None and unpriced:
        # A side's dry run gave no document: nothing priced the plan, and nothing starts on it.
        not_ready, told = unpriced[0]["reason"], unpriced[0]
    elif not_ready is None and scenario is not None and estimate is None:
        # Every dry run ran and none gave a cost: a plan with no estimate is held to no cap.
        not_ready, told = "no_estimate", {"reason": "no_estimate", "sentence": SENTENCES["no_estimate_unpriced"], "next": None,
                                          "names": None}
    if not_ready is None and missing_key is not None:
        not_ready, told = "key_missing", calls.key_missing(missing_key, name, req.client)
    if not_ready is None and calls.over_cap(estimate, cap):
        not_ready, told = "over_cap", {"reason": "over_cap", "sentence": calls.over_cap_sentence(estimate, cap),
                                       "next": f"poisson approve {name} --cap <amount>", "names": None}
    if not_ready is None and not replay and scenario is not None:
        # A live side under a cap that cannot hold one call stops before its first call.
        agent = [runs.side_models(folder, None)[0]]
        held_under = calls.cap_under_hold(cap, estimate, agent, runs.named_limits(lab, slug, agent, stamp), name,
                                          runs.request_sizes(lab, slug, agent, stamp),
                                          holds.others(lab, slug, [(folder, None)], stamp, [scenario], customer=kind != "production"),
                                          rows=runs.price_rows(folder))
        if held_under is not None:
            not_ready, told = "cap_under_hold", held_under

    record = lab.record("poisson.api.plan/1", wire.new_id("pln", lab.clock()), name, stamp, lab.by(None, req.client))
    record.update(
        system=slug, kind=KIND, arm=None, from_node=None, scenarios=None if scenario is None else [scenario], where=where,
        does=does, calls={"client": setup.get("model", "client"), "model": setup.get("model", "requested")},
        episodes=len(sides), estimate_usd=estimate, estimate_source=source, **sources, cap_usd=cap, measure=measure,
        covers=[] if scenario is None else [scenario], leaves_out=[], sweep=None if dry is None else dry["new"], keys=keys,
        ready=not_ready is None,
        not_ready=None if not_ready is None else told if told is not None else {
            "reason": not_ready, "sentence": sentence(not_ready),
            "next": calls.not_ready_next(not_ready, name) if not_ready in SETUP_STATES else None, "names": names},
        approve_with={"command": f"poisson approve {name}", "url": f"{lab.origin()}/{slug}/runs/{name}"},
        expires_at=labs.expires(stamp), made_by=req.client, replaced_by=None, job=None, ran=ran or None,
        made_by_name=spec.get("made_by_name"), setup_behind=None, same_conversations=None,
        pin_of={key: value for key, value in of.items() if key != "kind"},
        sides=dry, says=[*held_to, *([runs.REPLAY_LINE] if replay else calls.live_lines(lab, folder, setup, keys))], recording=recording,
    )
    # Where the cap came from is kept beside the plan: a revise of a plan that took the file's
    # cap takes the file's cap as it stands then.
    lab.plans[name] = {"plan": record, "idempotency_key": req.key, "body_sha256": req.digest, "call": req.call,
                       "cap_from": cap_from}
    lab.save_plan(name)
    if req.key is not None:
        lab.keys[req.key] = {"digest": req.digest, "kind": "plan", "name": name, "made": lab.clock(), "call": req.call}
    return record


def pin_hunt(held: dict[str, Any]) -> str | None:
    """The hunt of a pin's kept `finding.toml`, for a pin with a fault recorded again."""
    from . import _pins as pins

    try:
        doc = tomllib.loads((held["folder"] / held["to"] / pins.PINNED / held["name"] / FINDING_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return doc.get("hunt") if isinstance(doc.get("hunt"), str) else None


def pins_money(amount: Decimal) -> str | None:
    text = format(amount.normalize(), "f") if amount != 0 else "0"
    return text if wire.MONEY.match(text) else wire.money(text)


# --- the `pin` job --------------------------------------------------------------------------------


def _record_session(recorder: Any, **asked: Any) -> Any:
    """`record(...)` with `on_cap` and `on_fault` when the recorder takes them, else with the five
    every recorder takes alone."""
    try:
        return recorder.record(**asked)
    except TypeError:
        return recorder.record(**{k: asked[k] for k in ("tapes", "scenarios", "environ", "cap_usd", "script") if k in asked})


def _close(session: Any) -> Any:
    if session is None:
        return None
    try:
        return session.close()
    except Exception:  # noqa: BLE001 - a gateway that will not close twice
        return None


def run(worker: Any, name: str, held: dict[str, Any]) -> None:
    """Record one conversation on the working tree; for a finding, under its condition; for a
    production case, the customer's turns played, and the base commit first when one was named."""
    from poisson_labs.runs import _arms as arms

    lab = worker.lab
    export = lab.job_folder(name) / "export"
    try:
        status, fields, line = _work(worker, name, held, export)
    finally:
        arms.remove(export)
    worker._end(name, status, line=line, **fields)


def rollout_text(setup: Path, code: Path, does: dict[str, Any]) -> str:
    """The job's `rollout.py`: one statement, or for a condition two: the setup's rollout under
    Break's `conditioned`, every value a literal."""
    from poisson_labs.runs import _spec as specs

    if does.get("fault") is None:
        return specs.rollout_text(setup, code)
    return ("from poisson_labs.harness import build_rollout\n"
            "from poisson_break.reapply import conditioned\n\n"
            f"inner = build_rollout({str(setup)!r}, repo={str(code)!r})\n"
            f"rollout = conditioned(inner, {str(does['fault'])!r}, settings={str(Path(code) / 'break.toml')!r}, "
            f"hunt={does.get('hunt')!r}, case={str(does.get('scenario'))!r}, prepare=inner.prepare)\n")


HASH_SCRIPT = ("import json, sys\nfrom poisson_prove.store import config_hash\n"
               "print(json.dumps(config_hash(json.loads(sys.argv[1]))))\n")


def config_hash(condition: Any) -> Any:
    """Prove's name for a condition's cell, `poisson_prove.store.config_hash`, asked of the Prove
    the lab's children run, in a child of its own so nothing Prove loads stays
    in the lab's process."""
    try:
        done = subprocess.run([sys.executable, "-c", HASH_SCRIPT, json.dumps(condition)], stdin=subprocess.DEVNULL,  # noqa: S603
                              capture_output=True, timeout=120, env=tools.without_keys({**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}))
        if done.returncode == 0 and done.stdout.strip():
            return json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return importlib.import_module("poisson_prove.store").config_hash(condition)


def printed_row(tried: dict[str, Any]) -> dict[str, Any]:
    """The side's one row, from the document Prove printed."""
    return {"config_hash": config_hash(tried.get("condition")), "seed": tried.get("seed"), "outcome": tried.get("outcome"),
            "t": tried.get("t"), "meta": tried.get("meta") if isinstance(tried.get("meta"), dict) else {}}


def _work(worker: Any, name: str, held: dict[str, Any], export: Path) -> tuple[str, dict[str, Any], str | None]:
    from poisson_labs.runs import _arms as arms
    from poisson_labs.runs import _spec as specs
    from . import _production as production
    from . import _runs as runs

    lab = worker.lab
    job = held["job"]
    plan = lab.plans[held["plan"]]["plan"]
    does = wire.plain(plan.get("does") or {})
    slug = job["system"]
    folder = lab.folders().get(slug)
    setup = setups.read(folder) if folder is not None else None
    if folder is None or setup is None:
        return "failed", {}, "The system's folder holds no poisson.toml."
    recorder = engines.recorder
    if recorder is None:
        return "failed", {}, "This system's calls cannot be recorded on this machine."
    lost = runs.lost_recording(plan, folder)
    if lost is not None:
        return worker._failed(held, "no_recording", lost)  # type: ignore[no-any-return]
    job_folder = lab.job_folder(name)
    job_folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    scenario, seed, cap = does.get("scenario"), does.get("seed"), str(plan["cap_usd"])
    if not isinstance(seed, int) or isinstance(seed, bool):
        return "failed", {}, "This conversation has no seed to run it on."
    doc = specs.read(folder / files.SETUP_NAME) or {}
    store = Path(tools.store_of(folder))
    script, base = None, None
    if does.get("production") is not None:
        try:
            case = production.find_case(lab, does["production"]["case"], slug)
        except wire.Refuse:
            return "failed", {}, "The production case is no longer on this machine."
        kept = files.read_json(Path(case["folder"]) / "script.json") if case.get("folder") else None
        kept = wire.plain(kept) if isinstance(kept, dict) else {}
        script = {"turns": kept.get("turns") or [], "tool_calls": kept.get("tool_calls") or []}
        base = does["production"].get("base")
    if does.get("finding") is not None:
        # The path is followed again now: what was the system's own file when the plan was
        # made may since lead out of its folder, and nothing from outside it is kept.
        real = os.path.realpath(does["finding"])
        if not inside(folder, real):
            return "failed", {}, "The finding's file is no longer in the system's folder."
        try:
            data = Path(real).read_bytes()
        except OSError:
            return "failed", {}, "The finding's file is no longer there."
        files.write_atomic(job_folder / FINDING_NAME, data)

    names = [key["name"] for key in plan.get("keys") or [] if isinstance(key, dict) and isinstance(key.get("name"), str)]
    here = tools.commit(folder)
    progress = dict(job["progress"])
    spent_all = Decimal(0)
    reports: dict[str, Any] = {}
    # A job whose plan names a recording runs on that job's recorded replies: it calls no
    # model, records nothing and writes no tape of its own.
    recording = plan.get("recording") if isinstance(plan.get("recording"), str) else None
    demo, of_demo = demo_side(folder) if recording is None else (None, None)
    if demo is not None and of_demo is None:
        return "failed", {}, importlib.import_module("poisson_labs.demo").EDITED
    replay = recording is not None or demo is not None
    #: What the job's sides say they ran on: the job named, or the demo and its side.
    replayed: Any = recording if demo is None else {"demo": demo.version, "side": of_demo}
    measure = plan.get("measure") if isinstance(plan.get("measure"), dict) else {}
    # A paid run whose setup asks for a capture looks at its first conversation; a replay does not.
    looked_at = not replay and bool(jobs.capture_of(doc)[0])
    worker._begin(name)
    sides = ([("old", base)] if base is not None else []) + [("new", None)]
    for index, (side, at) in enumerate(sides):
        if name in worker.stopping:
            return "stopped", {"stop_reason": "person"}, "Stopped. What was recorded is kept."
        if (moved := worker.no_longer_approved(held)) is not None:
            return moved  # type: ignore[no-any-return]
        code, setup_file, commit = folder, folder / files.SETUP_NAME, here
        if at is not None:
            code = arms.code_in(folder, export)
            if not arms.export(folder, at, export) or not arms.place_setup(code, folder / files.SETUP_NAME):
                return "failed", {}, arms.why_not(folder, "The code before could not be exported with git archive.", at)
            if does.get("fault") is not None and (folder / "break.toml").is_file():
                arms.place_setup(code, folder / "break.toml")
            setup_file, commit = code / files.SETUP_NAME, {"sha": at, "branch": None, "dirty": False}
        spec_folder = job_folder / ("spec-old" if side == "old" else "spec")
        # The spec declares what the plan was approved on: nothing for recorded replies, else
        # this side's measured figure.
        spec = specs.write(spec_folder, setup=setup_file, code=code, scenarios=[scenario], replicates_=1,
                           cost=specs.Cost(Decimal(0)) if replay else runs.measured_cost(measure.get(side)))
        if spec is None:
            return "failed", {}, "The setup file could not be read."
        files.write_atomic(spec_folder / specs.ROLLOUT_NAME, rollout_text(setup_file, code, does).encode("utf-8"))
        condition = spec_folder / "condition.json"
        files.write_atomic(condition, (json.dumps({"scenario": scenario}) + "\n").encode("utf-8"))
        env = worker._environment(folder, setup, names, replay=replay)
        env["POISSON_LABS_SETUP"] = str(setup_file)
        env["POISSON_LABS_JOB"] = str(job_folder)
        # The capture look, by the one rule every paid job has.
        first = job_folder / (jobs.FIRST_NAME if index == 0 else jobs.first_name(side))
        if looked_at:
            env[jobs.FIRST_VARIABLE] = str(first)
        else:
            env.pop(jobs.FIRST_VARIABLE, None)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        left = Decimal(cap) - spent_all
        if left <= 0:
            return "stopped", {"stop_reason": "cap"}, "Stopped at the cap, with no recording."
        cap_text = pins_money(left) or cap
        # Prove's one-conversation call, which stores no run. The gateway holds the cap, so
        # Prove is given none, and the call is given no run name.
        argv = tools.prove(folder, *one_conversation(spec, condition, seed))
        try:
            command = [tools.find(tools.PROVE), *argv]
        except wire.Refuse:
            return "failed", {}, "Prove could not be started."
        tapes = replayed_side(lab, slug, folder, recording, side) if replay else None
        try:
            if replay:
                session = importlib.import_module("poisson_labs.tape").gateway(
                    mode="replay", folder=job_folder, side=side, environ=env, cap_usd=cap_text, tapes=tapes,
                    commit=commit["sha"] if isinstance(commit, dict) else None, pinned_date=runs.manifest_date(tapes),
                    scenario_sha256=runs.digests(folder, setup_file, at), on_cap=lambda: worker._on_cap(name),
                    on_fault=lambda reason, model=None: worker._on_fault(name, str(reason), model))
            else:
                session = _record_session(recorder, tapes=job_folder / "tapes" / side, scenarios=[scenario], environ=env,
                                          cap_usd=cap_text, script=script, on_cap=lambda: worker._on_cap(name),
                                          on_fault=lambda reason, model=None: worker._on_fault(name, str(reason), model))
        except Exception:  # noqa: BLE001 - a setup the gateway cannot start on
            return "failed", {}, "The recorder could not start on this setup file."
        if replay:
            lab.log(name, "The conversation on the code before started, on recorded replies." if side == "old"
                    else "The conversation on your working tree started, on recorded replies.")
        else:
            lab.log(name, "The conversation on the code before started, recorded." if side == "old"
                    else "The conversation on your working tree started, recorded.")
        out, err, code_, started = b"", b"", None, False
        # The job's spend is read from this side's gateway while it runs, and a stop reaches it.
        worker.follow(name, session, spent_all)
        try:
            env.update({key: str(value) for key, value in dict(session.environ).items()})
            try:
                # The gateway keeps `env`, keys and all; Prove and the agent's processes get none.
                child = subprocess.Popen(command, cwd=str(code), preexec_fn=tools.own_group,  # noqa: S603
                                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         env=jobs.child_environment(env, setup))
            except OSError:
                child = None
            if child is not None:
                started = True
                with worker.wake:
                    worker.child = child
                    stop_now = name in worker.stopping
                if stop_now:
                    worker._interrupt(child)
                out, err, left_running = tools.read_to_end(child)
                code_ = child.returncode
                if left_running:
                    lab.log(name, left_running)
        finally:
            report = _close(session)
            with worker.wake:
                worker.child = None
            if not replay and not started:
                # Whatever stopped the side before its conversation ran, its folder is sealed:
                # no tape is left as the gateway closed it.
                seal(worker, name, recorder, job_folder / "tapes" / side, [])
        if not started:
            return "failed", {}, "Prove could not be started."
        reports[side] = report
        try:
            printed = wire.loads_exact(out.decode("utf-8", "replace")) if out.strip() else None
        except ValueError:
            printed = None
        printed = printed if isinstance(printed, dict) else {}
        if out.strip():
            files.write_atomic(job_folder / ("sweep_old.json" if side == "old" else "sweep.json"), out)
        # A side's spend is its gateway's tally; what Prove printed as its cost is never read in its place.
        side_spent = jobs.spent(session)
        if side_spent is not None:
            spent_all += Decimal(side_spent)
        tried = wire.plain(printed["try"]) if printed.get("verdict") == "ok" and isinstance(printed.get("try"), dict) else None
        reapplied = (tried or {}).get("meta", {}).get("poisson_break_reapplied") if isinstance((tried or {}).get("meta"), dict) else None
        landed = not (does.get("fault") is not None and (not isinstance(reapplied, dict) or reapplied.get("landed") is not True))
        rows = [printed_row(tried)] if tried is not None and landed else []
        if not replay:
            # Sealed from the row Prove printed, with no run and no salt; a call that failed, or
            # a condition that did not land, is sealed with no row, which removes its tape.
            seal(worker, name, recorder, job_folder / "tapes" / side, rows)
        with lab.lock:
            progress["spent_usd"] = pins_money(spent_all)
            progress["episodes_done"] = int(progress.get("episodes_done") or 0) + (1 if tried is not None else 0)
            job["progress"] = dict(progress)
            held["sides"] = [*(held.get("sides") or []), {"name": f"{name}-{side}", "role": side, "commit": commit,
                                                           "arm": "working_tree" if side == "new" else "ref",
                                                           "replayed": replayed}]
            # Kept as each side ends: what the job has spent so far is on disk before the next side starts.
            lab.save_job(name)
        with worker.wake:
            why = worker.stopping.get(name)
            unpriced = worker.unpriced.get(name)
        if why == "person" or code_ == 130:
            return "stopped", {"stop_reason": "person"}, "Stopped. What was recorded is kept."
        if why == "cap" or printed.get("stopped_by") == "max_cost":
            return jobs.refused_stop(session, cap_text, "") or ("stopped", {"stop_reason": "cap"}, "Stopped at the cap.")
        if why == jobs.NO_AGENT_STEP or (looked_at and why is None and jobs.uncaptured(first)):
            return "failed", {}, jobs.no_agent_step_line(doc, progress.get("spent_usd"))
        if why is not None:
            return "failed", {}, f"A call to the model {unpriced} could not be priced, so the run was stopped."
        if printed.get("verdict") == "failed" and code_ == 1:
            call = printed.get("call") if isinstance(printed.get("call"), dict) else {}
            ended = call.get("ended") if isinstance(call.get("ended"), str) else "did not end"
            return "failed", {}, f"The recorded conversation did not end: the call {ended}. Nothing was recorded to pin."
        if code_ != 0 or tried is None:
            return "failed", {}, worker._last_line(err, setup, folder=folder, names=names, replay=replay).replace("Prove's sweep", "The recorded conversation")
        if not landed:
            limits = reapplied.get("limits") if isinstance(reapplied, dict) and isinstance(reapplied.get("limits"), list) else []
            said = ", ".join(str(one) for one in limits) if limits else "none"
            return "failed", {}, (f"The condition {does.get('fault')} did not apply to this conversation (it did not land; Break's "
                                  f"limits: {said}). Nothing was recorded to pin.")
    if reports.get("new") is not None or reports.get("old") is not None:
        files.write_json(job_folder / "reports.json", {"schema": "poisson.lab.pin_reports/1", "reports": reports})
    fields: dict[str, Any] = {"result": {"kind": "recording", "name": name}, "ended_at": lab.stamp()}
    line = "The replay finished. It wrote no recording of its own." if replay else "The recording finished."
    unwritten = worker._layer(slug, folder, doc, store, wire.parse_utc(fields["ended_at"]) or lab.now())
    if unwritten is not None:
        line = f"{line} {unwritten}"
    return "done", fields, line


def seal(worker: Any, name: str, recorder: Any, tapes: Path, rows: list[dict[str, Any]]) -> None:
    """Seal one side's tapes through the recorder, from the row Prove printed: this writes
    `tapes.json`, its entries' `run` null."""
    sealer = getattr(recorder, "seal", None)
    if sealer is None:
        sealer = importlib.import_module("poisson_labs.tape").recorder.seal
    try:
        sealed = sealer(tapes=tapes, rows=rows, run=None, salt=None)
    except Exception:  # noqa: BLE001 - tapes that cannot be sealed are left as the gateway closed them
        worker.lab.log(name, "The recording could not be sealed.")
        return
    removed = sealed.get("removed") if isinstance(sealed, dict) else 0
    if removed:
        worker.lab.log(name, f"{removed} recording{'s were' if removed != 1 else ' was'} removed: the conversation did not end.")


# --- the engine behind a `pin_check` job ----------------------------------------------------------

CHECK_SCRIPT = r'''
import json, sys
from pathlib import Path
sys.dont_write_bytecode = True
try:
    from poisson_labs.pinned import check
except Exception as exc:
    print("POISSON-PIN-CHECK " + json.dumps({"ran": False}))
    sys.exit(0)
try:
    check(Path(sys.argv[1]))
except AssertionError as exc:
    print("POISSON-PIN-CHECK " + json.dumps({"ran": True, "holds": False, "message": str(exc),
                                             "could_not_run": bool(getattr(exc, "could_not_run", False))}))
except Exception as exc:
    print("POISSON-PIN-CHECK " + json.dumps({"ran": False}))
else:
    print("POISSON-PIN-CHECK " + json.dumps({"ran": True, "holds": True, "message": None}))
'''
COULD_NOT_RUN = "The pinned test could not be run on this code."


def check_environment(cwd: Path, folder: Path | None = None) -> dict[str, str]:
    """What a pin's check is started with: the server's environment without any key. Dropped
    are every variable shaped like a key or a token, the keys folder's, and every variable the
    folder's setup file names for a host, its model client or the cloud. A check replays a
    recording and calls no host, so it needs none of them. Of `PYTHONPATH` only the absolute
    folders are kept, and of those none that is the folder or inside it. The code before is
    checked in an export outside the system's `folder`: then the entries of both are dropped,
    and the variables both setups name. It is the environment a developer's own call of `check`
    starts its child with (`check_environ`)."""
    from ..pinned._check import check_environ

    return check_environ(cwd, also=() if folder is None else (folder,))


def check_in(pin_folder: Path, cwd: Path, folder: Path | None = None) -> dict[str, Any]:
    """`check` on the code in `cwd`, in a child Python started there with no key in its
    environment (`check_environment`). The child is started with `-P`, so the folder it runs
    in is not put on its import path: a file of the checkout named like a module of the
    standard library, or of the lab, is not imported in its place. The agent's own code runs
    one process further down, which `check` starts itself. The child writes no bytecode beside
    the developer's code.

    `ran` is false when the test could not be run on this code at all (the child did not
    start or gave no answer, or `check` itself said the conversation could not be run), and
    `holds` is then false too: on the developer's own code a test that cannot run does not
    hold. `pin_check` reads `ran` for the code before, where it decides nothing."""
    try:
        done = subprocess.run([sys.executable, "-P", "-c", CHECK_SCRIPT, str(pin_folder)], cwd=str(cwd),  # noqa: S603
                              env=check_environment(cwd, folder), stdin=subprocess.DEVNULL, capture_output=True, timeout=CHILD_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return {"holds": False, "message": COULD_NOT_RUN, "ran": False}
    for line in reversed(done.stdout.decode("utf-8", "replace").splitlines()):
        if line.startswith("POISSON-PIN-CHECK "):
            try:
                said = json.loads(line[len("POISSON-PIN-CHECK "):])
            except ValueError:
                break
            if said.get("ran"):
                return {"holds": bool(said.get("holds")), "message": said.get("message"), "ran": not said.get("could_not_run")}
            break
    return {"holds": False, "message": COULD_NOT_RUN, "ran": False}


def pin_check(*, pin: dict[str, Any], copy: Path, folder: Path, work: Path) -> dict[str, Any]:
    """`check` on the working tree, then on `before.commit` exported with `git
    archive` into the job's own folder; the export is removed after, whatever came of it.

    The folder's `poisson.toml` is laid in the export first, as the job that recorded the pin
    lays it: the code before is run by the setup the pin was recorded on, and a commit that
    holds no setup file (one never committed) can still be run. A before side that could not
    be run has `holds` null, so it is not read as a side on which the pin does not hold."""
    from poisson_labs.runs import _arms as arms

    here = check_in(Path(copy), Path(folder))
    here = {"holds": here["holds"], "message": here["message"]}
    before = pin.get("before") if isinstance(pin.get("before"), dict) else {}
    commit = before.get("commit")
    if not isinstance(commit, str) or not SHA.match(commit):
        return {"here": here, "before": None}
    export = Path(work) / "export"
    try:
        if not arms.export(Path(folder), commit, export):
            # There is code before, and it could not be copied. The test has run here by now.
            reason = arms.in_the_way(Path(folder), commit)
            message = arms.why_not(Path(folder), COULD_NOT_RUN) if reason is None else arms.IN_THE_WAY[reason]
            return {"here": here, "before": {"commit": commit, "holds": None, "message": message}}
        code = arms.code_in(Path(folder), export)
        if pin.get("fault") is not None and (Path(folder) / "break.toml").is_file():
            arms.place_setup(code, Path(folder) / "break.toml")
        setup = Path(folder) / files.SETUP_NAME
        if setup.is_file() and not arms.place_setup(code, setup):
            there = {"holds": False, "message": COULD_NOT_RUN, "ran": False}
        else:
            there = check_in(Path(copy), code, Path(folder))
    finally:
        arms.remove(export)
    return {"here": here, "before": {"commit": commit, "holds": there["holds"] if there["ran"] else None,
                                     "message": there["message"]}}


_lock = threading.Lock()
