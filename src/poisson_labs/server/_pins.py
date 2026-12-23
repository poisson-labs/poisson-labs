"""Pinned tests: making a pin, listing pins, reading one, and verifying a copy.

A pin is a test file and a folder a developer copies into their repo. The server makes it from a
recording a job already holds, keeps it under the lab's own home, lists it, and starts the job
that verifies a copy. It never writes under the system's folder and never runs the copy command.

    <home>/pins/<pin>/<to>/test_pinned_<scenario>_seed_<n>.py     the test file
    <home>/pins/<pin>/<to>/pinned/<pin>/pin.json                  `poisson.lab.pin/1`
    <home>/pins/<pin>/<to>/pinned/<pin>/conversation.jsonl.gz     the recording, as its job kept it
    <home>/pins/<pin>/<to>/pinned/<pin>/before.jsonl.gz           the old side's recording, when it did not resolve
    <home>/pins/<pin>/<to>/pinned/<pin>/before.json               `poisson.lab.pin_before/1`: what is known of the
                                                                  old side when its recording is not kept
    <home>/pins/<pin>/<to>/pinned/<pin>/finding.toml              Break's finding, for a pin made from one
    <home>/pins/<pin>/<to>/pinned/<pin>/production.json           the production case's facts, for a pin made from one
    <home>/pins/<pin>/made.json                                   `poisson.lab.made/1`: the key that made the pin

`<to>` is the repo folder the files are meant for, so the folder mirrors where they go, and
`made.json` lies beside it, so it is never copied. A pin has no other file: its record is read
from `pin.json` and from where that file lies. Of the old side a pin holds one of
`before.jsonl.gz` and `before.json`, or neither.

The lab's copy is the person's alone to read: every folder 0700 and every file 0600, as a
production case's are, since a recording may hold a customer's words.

A source is read only through its job's `job.json`, `tapes.json` (`poisson.lab.tapes/1`) and
`tapes/`, and through Prove's own reader for the conversation's outcome and the `outcome_by` of
its root span.

Two things belong to the pinned tests package and are reached through
`poisson_labs.server.engines`:

- `pin_source(pin)`, the text of the test file. No pin is made without it, so making a pin is
  served once it has landed.
- `pin_check(...)`, which runs a pin on the developer's code and on the code before. Verifying a
  copy is served either way: a copy that is not there, or that differs, is said by the server
  itself and nothing is run; a copy that is there needs the engine, and without it the job ends
  `failed`.
"""

from __future__ import annotations

import gzip
import importlib
import json
import shlex
import os
import re
import shutil
from pathlib import Path
from typing import Any

from . import _calls as calls
from . import _files as files
from . import _fixes as fixes
from . import _lab as labs
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

PIN_SCHEMA = "poisson.api.pin/1"
PIN_FILE_SCHEMA = "poisson.lab.pin/1"
PIN_NAME = "pin.json"
PINNED = "pinned"
TAPE_NAME = "conversation.jsonl.gz"
BEFORE_NAME = "before.jsonl.gz"
FACTS_NAME = "before.json"
FINDING_NAME = "finding.toml"
PRODUCTION_NAME = "production.json"
BEFORE_FACTS_SCHEMA = "poisson.lab.pin_before/1"
DEFAULT_TO = "tests/poisson"
#: The kinds of job a pin is made from: a fix, and a pin job.
SOURCE_KINDS = ("fix", "pin")
CHECK_KIND = "pin_check"
#: A part of `to`: a folder's name in the repo, written into the copy command as it is. It never
#: starts with a dash, which `mkdir` and `cp` would read as an option.
_TO_PART = re.compile(r"[A-Za-z0-9 ._][A-Za-z0-9 ._-]{0,99}")
#: The mode of every file of the lab's copy of a pin, and of every folder that holds one.
FILE_MODE, FOLDER_MODE = 0o600, 0o700
_SHOWN_SCENARIO = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
CHECKER_ABSENT = "The pinned test checker is not in this version."

#: The fixed sentence of each reason a pin is not made, and of a `to` that is no folder
#: of a repo. Each is the lab's own.
SENTENCES = {
    "no_recording": "That job holds no recording of that conversation. A pin job can record it.",
    "not_resolved_here": "That conversation did not resolve in its recording, so it is not pinned.",
    "decided_by_model": "A model decided how that conversation ended, so a replay cannot decide it again.",
    "tape_damaged": "That recording's bytes are not the ones its job kept, so no pin is made from it.",
    "to": "A pin's folder is a path inside the repo: folder names joined by /, with no .., no leading / and no name that starts with a dash.",
    "scenario_and_seed": "A fix holds many conversations: name the one to pin by its scenario and its seed.",
}


def refuse(reason: str, *, next: str | None = None) -> wire.Refuse:
    return wire.Refuse("refused", reason, sentence=SENTENCES[reason], next=next)


# --- the lab's own copy of a pin ------------------------------------------------------------------


def pins_folder(lab: labs.Lab) -> Path:
    return lab.home / "pins"


def read_pins(lab: labs.Lab) -> list[dict[str, Any]]:
    """Every pin made on this machine, read from its own files: `{name, folder, to, pin}`. A
    folder that holds no `pin.json` this version reads is passed over."""
    found = []
    try:
        names = sorted(os.listdir(pins_folder(lab)))
    except OSError:
        return found
    for name in names:
        folder = pins_folder(lab) / name
        if name.startswith(".") or not folder.is_dir():
            continue
        for file in sorted(folder.rglob(PIN_NAME)):
            inner = file.parent
            if inner.name != name or inner.parent.name != PINNED:
                continue
            try:
                pin = files.read_json(file)
            except (OSError, ValueError):
                continue
            if not isinstance(pin, dict) or pin.get("schema") != PIN_FILE_SCHEMA or pin.get("name") != name:
                continue
            found.append({"name": name, "folder": folder, "to": inner.parent.parent.relative_to(folder).as_posix(), "pin": pin})
            break
    return found


def find_pin(lab: labs.Lab, key: str) -> dict[str, Any]:
    """A pin by its name or its id."""
    for held in read_pins(lab):
        if key in (held["name"], pin_id(lab, held["name"])):
            return held
    raise wire.Refuse("not_found")


def pin_id(lab: labs.Lab, name: str) -> str:
    return wire.derived_id(lab.install, "pin", name)


def copy_command(folder: Path, to: str) -> str:
    """The command that copies a pin into the repo. It is printed and returned, and
    the lab never runs it. The lab's own path is the one quoted part. Each program is told
    where its options end (`--`) before any name, so no name is ever read as one."""
    source = str(folder / to).replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    there = shlex.quote(to)        # a folder with a space is quoted
    return f'mkdir -p -- {there} && cp -R -- "{source}/." {there}/'


def in_repo(lab: labs.Lab, held: dict[str, Any]) -> bool | None:
    """Whether `pin.json` is found at `to` in the system's folder and equals the lab's copy:
    `false` when it is not found there, `None` when the system's folder cannot be read."""
    system = held["pin"].get("system")
    folder = lab.folders().get(system) if isinstance(system, str) else None
    if folder is None or not folder.is_dir():
        return None
    # A folder this process may not read is not known (`null`), not `false`.
    if not os.access(folder, os.R_OK | os.X_OK):
        return None
    try:
        theirs = (folder / held["to"] / PINNED / held["name"] / PIN_NAME).read_bytes()
        return theirs == (held["folder"] / held["to"] / PINNED / held["name"] / PIN_NAME).read_bytes()
    except PermissionError:
        return None
    except OSError:
        return False


def verified(lab: labs.Lab, name: str) -> str | None:
    """The lead word of the pin's last check that ended, or `None`."""
    checks = [h["job"] for h in list(lab.jobs.values()) if h["job"].get("kind") == CHECK_KIND and h["job"].get("status") == "done"
              and isinstance(h["job"].get("check"), dict) and h["job"]["check"].get("pin") == name]
    if not checks:
        return None
    newest = max(checks, key=lambda job: (job.get("ended_at") or "", job.get("created_at") or "", job.get("id") or ""))
    lead = newest["check"].get("lead")
    return lead if isinstance(lead, str) else None


def pin_record(lab: labs.Lab, held: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.pin/1`: the record keys, then `system`, `pin` (`pin.json`
    whole), `folder`, `to`, `copy`, `verify_with`, `in_repo`, `verified`. `folder` and `copy`
    are paths inside the lab's own home, shown to the person who asked."""
    pin, name = held["pin"], held["name"]
    made_at = wire.utc_text(pin.get("made_at"))
    record = lab.record(PIN_SCHEMA, pin_id(lab, name), name, made_at)
    record.update(system=pin.get("system"), pin=pin, folder=str(held["folder"]), to=held["to"],
                  copy=copy_command(held["folder"], held["to"]), verify_with=f"poisson pin verify {name}",
                  in_repo=in_repo(lab, held), verified=verified(lab, name))
    return record


# --- a source: a job's recording ------------------------------------------------------------------


def source_job(lab: labs.Lab, slug: str, key: Any) -> dict[str, Any]:
    """The fix or the pin job a pin is asked from, by its name or its id."""
    if isinstance(key, str):
        for held in lab.jobs_of(slug):
            job = held["job"]
            # Any job of the system is a source; one that holds no recording answers
            # `no_recording` with the plan that would record it.
            if key in (job.get("name"), job.get("id"), fixes.record_id("fix", held)):
                return held
    raise wire.Refuse("not_found")


def read_tape(data: bytes) -> list[dict[str, Any]] | None:
    """A tape's lines: the header, then one line an exchange. `None` when the bytes are
    not a tape this version reads."""
    try:
        lines = [json.loads(line) for line in gzip.decompress(data).decode("utf-8").splitlines() if line.strip()]
    except (OSError, EOFError, ValueError, UnicodeDecodeError):
        return None
    return lines if lines and all(isinstance(line, dict) for line in lines) else None


def root_span(row: dict[str, Any]) -> dict[str, Any] | None:
    spans = tools.spans_of(row) or []
    return next((span for span in spans if span.get("parent_id") is None), None)


def resolved_outcomes(setup: setups.Setup | None) -> list[str]:
    """The outcomes that count as resolved for this system: `[outcomes] success`."""
    held = setup.get("outcomes", "success") if setup is not None else None
    if isinstance(held, str):
        return [held]
    return [one for one in held if isinstance(one, str)] if isinstance(held, list) else []


def target_of(plan: dict[str, Any]) -> dict[str, Any] | None:
    """`{module, function}` from `plan.target` of Prove's sweep document (`FILE.py:FUNCTION`);
    `None` where the source's plan holds no such document."""
    sides = plan.get("sides") if isinstance(plan.get("sides"), dict) else {}
    for doc in (sides.get("new"), plan.get("sweep")):
        target = doc.get("plan", {}).get("target") if isinstance(doc, dict) and isinstance(doc.get("plan"), dict) else None
        if isinstance(target, str) and ":" in target:
            where, _, function = target.rpartition(":")
            module = where[:-3].replace("/", ".") if where.endswith(".py") else where
            return {"module": module, "function": function}
    return None


def entry_target(folder: Path) -> dict[str, Any] | None:
    """Where the source's plan holds no sweep document (a fix laid
    with no plan), the setup's `[entry] target`, `module:function`, as the target."""
    setup = setups.read(folder)
    held = setup.get("entry", "target") if setup is not None else None
    if isinstance(held, str) and ":" in held:
        module, _, function = held.rpartition(":")
        return {"module": module[:-3].replace("/", ".") if module.endswith(".py") else module, "function": function}
    return None


def file_name_of(scenario: str, seed: Any, number: str) -> str:
    """The name of the file the test is in, made from its scenario and seed."""
    made = re.sub(r"[^a-z0-9]+", "_", scenario.lower()).strip("_")[:60]
    if not made or made[0].isdigit():
        made = f"pin_{number}"
    return f"test_pinned_{made}_seed_{seed}.py"


def next_pin_name(lab: labs.Lab, slug: str) -> str:
    """`<system>-pin-<n>`, `n` one more than the highest a pin's folder here uses."""
    pattern = re.compile(re.escape(f"{slug}-pin-") + r"([0-9]+)")
    used = [0]
    try:
        for name in os.listdir(pins_folder(lab)):
            found = pattern.fullmatch(name)
            if found:
                used.append(int(found.group(1)))
    except OSError:
        pass
    return f"{slug}-pin-{max(used) + 1}"


def checked_to(value: Any) -> str:
    """`to`: the repo folder the files are meant for, relative to the system's folder. Anything
    else is 400 `bad_request`."""
    if value is None:
        return DEFAULT_TO
    if not isinstance(value, str) or not value or value.startswith("/") or value.endswith("/"):
        raise wire.Refuse("bad_request", "to", sentence=SENTENCES["to"])
    parts = value.split("/")
    # A folder named `pinned` is a folder like any other (`spec/pinned`).
    if any(not _TO_PART.fullmatch(part) or part in (".", "..") or part != part.strip() for part in parts):
        raise wire.Refuse("bad_request", "to", sentence=SENTENCES["to"])
    return value


# --- making a pin: POST /systems/{system}/pins ----------------------------------------------------


def o51(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    # This reads a pin job's recording as well as a fix's, finds each tape under
    # `tapes/<side>/`, and writes through one writer whose root is the lab's home.
    data = req.fields(("from", "scenario", "seed", "to"), ("from",))
    slug, folder = lab.system(system)
    to = checked_to(data.get("to"))
    scenario, seed = data.get("scenario"), data.get("seed")
    if not (scenario is None or isinstance(scenario, str)) or not (seed is None or (isinstance(seed, int) and not isinstance(seed, bool))):
        raise wire.Refuse("bad_request", "bad_value")
    source = source_job(lab, slug, data["from"])
    job = source["job"]
    plan = fixes.plan_of(lab, source)
    does = wire.plain(plan.get("does")) if isinstance(plan.get("does"), dict) else {}
    # A source that ran on recorded replies wrote no tape: its recording is the tape it
    # replayed, which the recording job's own manifest lists.
    replayed = replayed_from(lab, source, plan)
    if replayed is not None:
        tapes = replayed_tapes(lab, job, does, replayed)
    else:
        tapes = [t for t in fixes.read_tapes(lab, job["name"]) or [] if t.get("side") in (None, "new")]
    if scenario is None or seed is None:
        # A pin job holds one conversation; a fix holds many, and must be told which.
        if job.get("kind") == "fix":
            raise wire.Refuse("bad_request", "missing_field", sentence=SENTENCES["scenario_and_seed"])
        if len(tapes) == 1:
            scenario, seed = tapes[0].get("scenario"), tapes[0].get("seed")
        elif job.get("kind") == "pin":
            scenario, seed = does.get("scenario"), does.get("seed")
        if scenario is None or seed is None:
            raise wire.Refuse("bad_request", "missing_field", sentence=SENTENCES["scenario_and_seed"])
    tape = next((t for t in tapes if t.get("scenario") == scenario and t.get("seed") == seed), None)
    if tape is None or not isinstance(tape.get("file"), str) or job.get("kind") not in SOURCE_KINDS:
        raise unrecorded(lab, slug, folder, job, does, scenario, seed)
    job_folder = lab.job_folder(job["name"])
    recording = tape_bytes(job_folder, tape) if replayed is None else file_bytes(replayed["tapes"] / str(tape["file"]))
    if replayed is not None and (recording is None or not followed(job_folder, tape)):
        # No tape where the manifest lists one, or a replay that did not follow its recording.
        raise refuse("no_recording", next=plan_again(job, does, scenario, seed))
    lines = read_tape(recording) if recording is not None else None
    # Only a sealed tape, read by its header, that `tapes.json` lists. A header with no outcome is no recording a pin is made from.
    if recording is not None and wire.sha256_hex(recording) == tape.get("sha256") and \
            (lines is None or not isinstance(lines[0].get("outcome"), str)):
        raise refuse("no_recording", next=plan_again(job, does, scenario, seed))
    if job.get("kind") == "pin":
        # A pin job's conversation is read from the document Prove printed, never from a
        # stored run.
        tried = printed_try(job_folder, tape)
        if tried is None:
            raise refuse("no_recording", next=plan_again(job, does, scenario, seed))
        row = {"config": tried.get("condition"), "config_hash": importlib.import_module("poisson_labs.server._pinjob").config_hash(tried.get("condition")),
               "replicate_index": None, "outcome": tried.get("outcome"), "meta": tried.get("meta")}
    else:
        row = fixes.conversation_rows(folder, tape.get("run")).get((tape.get("config_hash"), tape.get("seed")))
    outcome = row.get("outcome") if isinstance(row, dict) else None
    if not isinstance(outcome, str) or outcome not in resolved_outcomes(setups.read(folder)):
        raise refuse("not_resolved_here")
    root = root_span(row) if isinstance(row, dict) else None
    decided_by = root.get("outcome_by") if isinstance(root, dict) and isinstance(root.get("outcome_by"), str) else None
    if decided_by in ("llm", "your check"):
        raise refuse("decided_by_model")
    if recording is None or wire.sha256_hex(recording) != tape.get("sha256"):
        raise refuse("tape_damaged")
    if lines is not None and any(line.get("namespace") == "judge" for line in lines[1:]):
        raise refuse("decided_by_model")
    source_engine = engines.pin_source
    if source_engine is None:        # not reached while pins are not made; the engine is read at each call
        raise wire.Refuse("not_in_this_version")

    name = next_pin_name(lab, slug)
    stamp = lab.stamp()
    if job.get("kind") == "pin":
        new_run = next((r for r in source.get("sides") or [] if isinstance(r, dict) and r.get("role") == (tape.get("side") or "new")), None)
    else:
        new_run = next((r for r in source.get("runs") or [] if isinstance(r, dict) and r.get("prove_run") == tape.get("run")), None)
    commit = new_run.get("commit") if isinstance(new_run, dict) and isinstance(new_run.get("commit"), dict) else None
    if job.get("kind") == "pin" and does.get("finding") is not None and \
            not importlib.import_module("poisson_labs.server._pinjob").inside(folder, str(does["finding"])):
        # A finding is the system's own file. A job whose finding leads outside the system's
        # folder gives no pin, so no pin holds a file from outside it.
        raise refuse("no_recording", next=plan_again(job, does, scenario, seed))
    if job.get("kind") == "pin":
        before, before_bytes, before_reason = before_of_pin_job(lab, folder, source, does, tape)
    else:
        before, before_bytes, before_reason = before_of(lab, folder, source, tape)
    recorder = engines.recorder
    by_demo = replayed.get("demo") if replayed is not None else None
    pin = {
        "schema": PIN_FILE_SCHEMA, "name": name, "system": slug, "scenario": scenario,
        "config_hash": row.get("config_hash") if job.get("kind") == "pin" else tape.get("config_hash"),
        "config": row.get("config"), "seed": seed, "replicate_index": row.get("replicate_index"),
        "expected_outcome": outcome, "decided_by": decided_by or "not recorded", "target": entry_target(folder) if job.get("kind") == "pin" else (target_of(plan) or entry_target(folder)),
        "recorded": {"commit": None if commit is None else {"sha": commit.get("sha"), "dirty": commit.get("dirty")},
                     "job": job["name"], "side": tape.get("side") or "new", "at": job.get("ended_at")},
        "tape": {"file": TAPE_NAME, "sha256": wire.sha256_hex(recording), "bytes": len(recording),
                 "exchanges": None if lines is None else len(lines) - 1},
        "before": before, "before_reason": before_reason, "fault": does.get("fault") if job.get("kind") == "pin" else None,
        # A pin of the demo's recording names the demo, whose recording it is.
        "recorder": {"name": DEMO_NAME, "version": by_demo} if by_demo is not None else
                    None if recorder is None else {"name": getattr(recorder, "name", None), "version": getattr(recorder, "version", None)},
        "made_by": req.client, "made_at": stamp,
    }
    text = source_engine(wire.plain(pin))
    if not isinstance(text, str) or not text:
        raise wire.Refuse("unavailable", "tool_failed")
    home = pins_folder(lab) / name
    inner = home / to / PINNED / name
    under_home(lab, pins_folder(lab))
    try:
        make_folder(lab, inner)
        pinned = importlib.import_module("poisson_labs.pinned")
        write_file(lab, home / to / pinned.file_name(wire.plain(pin)), text.encode("utf-8"))
        write_file(lab, inner / TAPE_NAME, recording)
        if before_bytes is not None and before is not None:
            write_file(lab, inner / str(before["file"]), before_bytes)
        files.write_json(under_home(lab, inner / PIN_NAME), pin, mode=FILE_MODE)     # last: a folder with no pin.json is no pin
        lab.keep_made(under_home(lab, home), "pin", name, req)
    except BaseException:
        if os.path.realpath(home).startswith(os.path.realpath(lab.home) + os.sep):
            shutil.rmtree(home, ignore_errors=True)
        raise
    return 201, pin_record(lab, find_pin(lab, name))


# --- the one writer: its root the lab's home -----------------------------------------------------


def under_home(lab: labs.Lab, path: Path) -> Path:
    """`path`, when it is inside the lab's home with every link followed. Anything else is
    refused, and nothing is written."""
    home = os.path.realpath(lab.home)
    if not os.path.realpath(path).startswith(home + os.sep):
        raise wire.Refuse("unavailable", "write_failed")
    return Path(path)


def make_folder(lab: labs.Lab, folder: Path) -> None:
    """Make a folder one level at a time, each level's root checked before it is made."""
    parts: list[Path] = []
    at = Path(folder)
    while not at.exists():
        parts.append(at)
        at = at.parent
    under_home(lab, at) if at != Path(lab.home) else None
    for part in reversed(parts):
        under_home(lab, part.parent) if part.parent != Path(lab.home) else None
        under_home(lab, part)
        part.mkdir(mode=FOLDER_MODE)
        os.chmod(part, FOLDER_MODE)      # whatever the process's umask


def write_file(lab: labs.Lab, path: Path, data: bytes) -> None:
    make_folder(lab, Path(path).parent)
    files.write_atomic(under_home(lab, path), data, mode=FILE_MODE)


#: The demo's distribution, named as what recorded a pin made from its recording.
DEMO_NAME = "poisson-labs-demo"


def replayed_from(lab: labs.Lab, source: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any] | None:
    """Where a source that ran on recorded replies read them: `tapes`, the side folder that holds
    the tape and the manifest that lists it, and `demo`, the installed demo's version when the
    replies were the demo's. `None` for a source that recorded."""
    named = plan.get("recording")
    if isinstance(named, str) and named:
        return {"tapes": Path(lab.job_folder(named)) / "tapes" / "new", "demo": None}
    side = next((s for s in source.get("sides") or [] if isinstance(s, dict) and s.get("role") == "new"), None)
    ran_on = side.get("replayed") if side is not None else None
    if not isinstance(ran_on, dict) or not isinstance(ran_on.get("side"), str):
        return None
    demo = importlib.import_module("poisson_labs.demo").installed()
    if demo is None or demo.version != ran_on.get("demo"):
        return {"tapes": None, "demo": ran_on.get("demo")}
    return {"tapes": demo.tapes(ran_on["side"]), "demo": demo.version}


def file_bytes(path: Path) -> bytes | None:
    try:
        return Path(path).read_bytes()
    except OSError:
        return None


def replayed_tapes(lab: labs.Lab, job: dict[str, Any], does: dict[str, Any], replayed: dict[str, Any]) -> list[dict[str, Any]]:
    """The one conversation of a pin job that ran on recorded replies, as an entry like those
    of a recording job's own list: the tape the manifest of the side it replayed lists for it
    (`<home>/jobs/<recording>/tapes/new/manifest.json`, or the installed demo's
    `tapes/<side>/manifest.json`), named by the cell and seed of the conversation the job ran,
    with the manifest's digest. Empty when the job printed no conversation, or no manifest
    lists its tape."""
    if job.get("kind") != "pin":
        return []
    side = "new"
    tried = printed_try(lab.job_folder(job["name"]), {"side": side})
    if tried is None or not isinstance(tried.get("seed"), int):
        return []
    tape = importlib.import_module("poisson_labs.tape")
    cell = importlib.import_module("poisson_labs.server._pinjob").config_hash(tried.get("condition"))
    name = tape.tape_name(str(cell), tried["seed"])
    if replayed.get("tapes") is None:
        return []
    held = plain_json(Path(replayed["tapes"]) / "manifest.json")
    listed = held.get("tapes") if isinstance(held, dict) and isinstance(held.get("tapes"), list) else []
    entry = next((e for e in listed if isinstance(e, dict) and e.get("file") == name and isinstance(e.get("sha256"), str)), None)
    if entry is None:
        return []
    return [{"side": side, "file": name, "scenario": does.get("scenario"), "seed": tried["seed"], "config_hash": cell,
             "sha256": entry["sha256"], "bytes": entry.get("bytes"), "run": None}]


def plain_json(path: Path) -> Any:
    """A JSON file's value, or `None` when it is not there or does not parse."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def followed(job_folder: Path, tape: dict[str, Any]) -> bool:
    """Whether a job's replay followed its recording on a side: its `replay.json` lists no
    request the tape did not hold and no exchange of the tape left unserved."""
    held = plain_json(job_folder / "replay.json")
    if not isinstance(held, dict):
        return False
    side = tape.get("side") or "new"
    return not any(isinstance(entry, dict) and entry.get("side") in (None, side)
                   for key in ("misses", "unconsumed") for entry in held.get(key) or [])


def printed_try(job_folder: Path, tape: dict[str, Any]) -> dict[str, Any] | None:
    """The `try` object of the document Prove printed for a pin job's side (`sweep.json`, or
    `sweep_old.json` for a base side), verdict `ok`; `None` when there is none."""
    name = "sweep_old.json" if tape.get("side") == "old" else "sweep.json"
    try:
        held = files.read_json(job_folder / name)
    except (OSError, ValueError):
        return None
    if not isinstance(held, dict) or held.get("verdict") != "ok" or not isinstance(held.get("try"), dict):
        return None
    return wire.plain(held["try"])


def tape_bytes(job_folder: Path, tape: dict[str, Any]) -> bytes | None:
    """A tape's bytes: under `tapes/<side>/` as the seal names it, else at the path given."""
    for path in (job_folder / "tapes" / str(tape.get("side") or "new") / str(tape.get("file")), job_folder / str(tape.get("file"))):
        try:
            return path.read_bytes()
        except OSError:
            continue
    return None


def plan_again(job: dict[str, Any], does: dict[str, Any], scenario: Any, seed: Any) -> str:
    """The plan for a conversation with no recording, as the chat's line."""
    if does.get("production") is not None:
        return f"/plan pin --production {does['production'].get('case')} --scenario {scenario}"
    if does.get("finding") is not None:
        return f"/plan pin --finding {does['finding']}"
    return f"/plan pin {job['name']} --scenario {scenario} --seed {seed}"


def unrecorded(lab: labs.Lab, slug: str, folder: Path, job: dict[str, Any], does: dict[str, Any], scenario: Any, seed: Any) -> wire.Refuse:
    """What is said of a conversation with no recording: the plan that records it, unless that
    plan would itself be refused, because the conversation failed on the code the folder still
    holds. Then that is said, and no plan is named."""
    from . import _pinjob as pinjob

    source = {"compare": "comparison", "fix": "fix"}.get(str(job.get("kind")))
    if source is not None:
        try:
            ended = pinjob.still_fails(lab, slug, folder, source, str(job["name"]), scenario, seed)
        except wire.Refuse:
            ended = None
        if ended is not None:
            return wire.Refuse("refused", "not_resolved_here", sentence=pinjob.STILL_FAILS.format(outcome=ended))
    return refuse("no_recording", next=plan_again(job, does, scenario, seed))


def before_of_pin_job(lab: labs.Lab, folder: Path, source: dict[str, Any], does: dict[str, Any],
                      tape: dict[str, Any]) -> tuple[dict[str, Any] | None, bytes | None, str | None]:
    """For a pin job: the selecting run's facts for the conversation (`before.json`), a
    finding's file, the production case's facts, or the earlier pin's `before` when recorded again."""
    job_folder = lab.job_folder(source["job"]["name"])
    if does.get("production") is not None:
        try:
            data = (job_folder / PRODUCTION_NAME).read_bytes()
        except OSError:
            return None, None, "not_recorded"
        doc = json.loads(data)
        reproduced = doc.get("reproduced") if isinstance(doc.get("reproduced"), dict) else None
        outcome = (reproduced or {}).get("outcome") if reproduced else (doc.get("production") or {}).get("outcome")
        return {"file": PRODUCTION_NAME, "sha256": wire.sha256_hex(data), "kind": "production", "outcome": outcome,
                "commit": (does["production"] or {}).get("base")}, data, None
    if does.get("finding") is not None:
        try:
            data = (job_folder / FINDING_NAME).read_bytes()
        except OSError:
            return None, None, "not_recorded"
        return {"file": FINDING_NAME, "sha256": wire.sha256_hex(data), "kind": "finding", "outcome": None, "commit": None}, data, None
    if does.get("again_of"):
        try:
            old = find_pin(lab, str(does["again_of"]))
        except wire.Refuse:
            return None, None, "not_kept"
        before = old["pin"].get("before") if isinstance(old["pin"].get("before"), dict) else None
        if before is None:
            return None, None, str(old["pin"].get("before_reason") or "not_kept")
        try:
            data = (old["folder"] / old["to"] / PINNED / old["name"] / str(before.get("file"))).read_bytes()
        except OSError:
            return None, None, "not_kept"
        return wire.plain(before), data, None
    selecting = does.get("selecting") if isinstance(does.get("selecting"), dict) else None
    if selecting is None or not isinstance(selecting.get("prove_run"), str):
        return None, None, "not_recorded"
    rows = fixes.conversation_rows(folder, selecting["prove_run"])
    row = rows.get((tape.get("config_hash"), tape.get("seed")))
    if row is None:
        row = next((r for r in rows.values() if tools.scenario_of(r) == tape.get("scenario") and r.get("seed") == tape.get("seed")), None)
    if row is None:
        return None, None, "not_recorded"
    served = lab.row_record(selecting["prove_run"], row)
    facts = {"schema": BEFORE_FACTS_SCHEMA, "run": selecting.get("run"), "scenario": tape.get("scenario"), "seed": tape.get("seed"),
             "outcome": served.get("outcome"), "ended_at": served.get("ended_at"), "steps": served.get("steps"),
             "tools_called": served.get("tools_called"), "error_type": served.get("error_type"), "commit": selecting.get("commit")}
    data = (json.dumps(facts, indent=2) + "\n").encode("utf-8")
    return {"file": FACTS_NAME, "sha256": wire.sha256_hex(data), "kind": "facts", "outcome": served.get("outcome"),
            "commit": selecting.get("commit")}, data, None


def before_of(lab: labs.Lab, folder: Path, source: dict[str, Any], tape: dict[str, Any]) -> tuple[dict[str, Any] | None, bytes | None, str | None]:
    """What a pin keeps of the same conversation before the change: from a fix, the
    old side's recording of that scenario and seed when it did not resolve there. Its `before`
    block, the bytes, and, when there is none, one word saying why."""
    old = next((t for t in fixes.read_tapes(lab, source["job"]["name"]) or [] if t.get("side") == "old"
                and t.get("config_hash") == tape.get("config_hash") and t.get("seed") == tape.get("seed")), None)
    if old is None or not isinstance(old.get("file"), str):
        return None, None, "not_recorded"
    row = fixes.conversation_rows(folder, old.get("run")).get((old.get("config_hash"), old.get("seed")))
    outcome = row.get("outcome") if isinstance(row, dict) and isinstance(row.get("outcome"), str) else None
    if outcome is None or outcome in resolved_outcomes(setups.read(folder)):
        return None, None, "resolved_before" if outcome is not None else "not_recorded"
    data = tape_bytes(lab.job_folder(source["job"]["name"]), old)
    if data is None:
        return None, None, "not_recorded"
    if wire.sha256_hex(data) != old.get("sha256"):
        return None, None, "tape_damaged"
    run = next((r for r in source.get("runs") or [] if isinstance(r, dict) and r.get("prove_run") == old.get("run")), None)
    commit = run.get("commit") if isinstance(run, dict) and isinstance(run.get("commit"), dict) else {}
    return {"file": BEFORE_NAME, "sha256": wire.sha256_hex(data), "kind": "tape", "outcome": outcome, "commit": commit.get("sha")}, data, None


# --- the list, and one: GET /systems/{system}/pins, GET /pins/{pin} -------------------------------


def o52(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    """Every pin made on this machine for the system, newest first; the list is not held to 10.
    An item holds exactly eight keys."""
    slug, _ = lab.system(system)
    held = [h for h in read_pins(lab) if h["pin"].get("system") == slug]
    held.sort(key=lambda h: (wire.utc_text(h["pin"].get("made_at")) or "", h["name"]), reverse=True)
    items = [{"name": h["name"], "scenario": h["pin"].get("scenario"), "seed": h["pin"].get("seed"),
              "source": (h["pin"].get("recorded") or {}).get("job") if isinstance(h["pin"].get("recorded"), dict) else None,
              "made_at": wire.utc_text(h["pin"].get("made_at")), "to": h["to"], "in_repo": in_repo(lab, h),
              "verified": verified(lab, h["name"])} for h in held]
    return 200, calls.paged(lab, req, "pin", items, records=False)


def o53(lab: labs.Lab, req: calls.Request, pin: str) -> Any:
    return 200, pin_record(lab, find_pin(lab, pin))


# --- verifying a copy: POST /pins/{pin}/verify ----------------------------------------------------


def next_check_name(lab: labs.Lab, slug: str) -> str:
    pattern = re.compile(re.escape(f"{slug}-pin-check-") + r"([0-9]+)")
    used = [0]
    names = set(lab.jobs)
    try:
        names |= set(os.listdir(lab.home / "jobs"))
    except OSError:
        pass
    for name in names:
        found = pattern.fullmatch(name)
        if found:
            used.append(int(found.group(1)))
    return f"{slug}-pin-check-{max(used) + 1}"


def o54(lab: labs.Lab, req: calls.Request, pin: str) -> Any:
    """Starts a `pin_check` job whenever the pin exists. It spends nothing
    and needs no plan. It starts something, so it takes an `Idempotency-Key`: the job keeps the
    key and the call, and the same key and body answer that job again."""
    data = req.fields(("path", "by"))
    held = find_pin(lab, pin)
    path = held["to"] if data.get("path") is None else checked_to(data.get("path"))
    slug = held["pin"].get("system")
    slug = slug if isinstance(slug, str) and slug in lab.folders() else None
    asks = {"pin": held["name"], "path": path}
    name = next_check_name(lab, slug or "system")
    return 202, calls.engine_job(lab, req, CHECK_KIND, slug, asks, calls.by_name(data), name=name)


def copy_state(ours: Path, theirs: Path, path: str, name: str) -> dict[str, Any] | None:
    """Why a copy is not run, or `None` when it is the lab's own, byte for byte:
    `not_there` with the folder looked in, or `differs` with the file that differs. Both are
    written relative to the system's folder."""
    if not (theirs / PIN_NAME).is_file():
        return {"reason": "not_there", "file": path}
    try:
        for file in sorted(p for p in ours.iterdir() if p.is_file()):
            try:
                same = (theirs / file.name).read_bytes() == file.read_bytes()
            except OSError:
                same = False
            if not same:
                return {"reason": "differs", "file": f"{path}/{PINNED}/{name}/{file.name}"}
    except OSError:
        return None             # this machine no longer holds the lab's copy: the repo's is what there is
    return None


#: The lead of a check whose code before could not be run.
BEFORE_NOT_RUN = "code before could not run"


def lead_of(here: Any, before: Any) -> str | None:
    """The lead word of a check: whether the pin holds here, and whether it tells the code here
    apart from the code before. A before side that names a commit and has no `holds` could not
    be run: that is its own lead, and never "tells them apart", which is only for a before
    side that ran and did not hold."""
    holds = here.get("holds") if isinstance(here, dict) else None
    if holds is False:
        return "does not hold here"
    if holds is not True:
        return None
    if not isinstance(before, dict) or before.get("commit") is None:
        return "no code before"
    if before.get("holds") is True:
        return "does not tell them apart"
    return "tells them apart" if before.get("holds") is False else BEFORE_NOT_RUN


def run_check(worker: Any, name: str, held: dict[str, Any]) -> None:
    """A `pin_check` job. The copy is looked at first; only one that is the lab's own is run."""
    lab = worker.lab
    asks = held.get("asks") or {}
    pin_name, path = str(asks.get("pin")), str(asks.get("path"))
    worker._begin(name)
    try:
        pin = find_pin(lab, pin_name)
    except wire.Refuse:
        worker._end(name, "failed", line="The pin is no longer on this machine.")
        return
    # `here` is null until the pin is run.
    check: dict[str, Any] = {"pin": pin_name, "lead": None, "here": None, "before": None, "not_run": None}
    system = pin["pin"].get("system")
    folder = lab.folders().get(system) if isinstance(system, str) else None
    if folder is None or not folder.is_dir():
        check["not_run"] = {"reason": "not_there", "file": path}
        worker._end(name, "done", line="The system's folder is not on this machine, so nothing was run.", check=check, result=result_of(check))
        return
    theirs = folder / path / PINNED / pin_name
    check["not_run"] = copy_state(pin["folder"] / pin["to"] / PINNED / pin_name, theirs, path, pin_name)
    if check["not_run"] is not None:
        line = "The pin is not in the repo at that path, so nothing was run." if check["not_run"]["reason"] == "not_there" \
            else "The repo's copy differs from the lab's, so nothing was run."
        worker._end(name, "done", line=line, check=check, result=result_of(check))
        return
    engine = engines.pin_check
    if engine is None:
        worker._end(name, "failed", line=CHECKER_ABSENT)
        return
    try:
        said = engine(pin=wire.plain(pin["pin"]), copy=theirs, folder=folder, work=lab.job_folder(name))
    except Exception:  # noqa: BLE001 - the engine's own failure is the job's
        worker._end(name, "failed", line="The pinned test could not be run.")
        return
    here = said.get("here") if isinstance(said, dict) else None
    before = said.get("before") if isinstance(said, dict) else None
    check["here"] = {"holds": here.get("holds") if isinstance(here, dict) else None,
                     "message": here.get("message") if isinstance(here, dict) else None}
    if isinstance(before, dict):
        check["before"] = {"commit": before.get("commit"), "holds": before.get("holds"), "message": before.get("message")}
    check["lead"] = lead_of(check["here"], check["before"])
    worker._end(name, "done", line="The pinned test was run.", check=check, result=result_of(check))


def result_of(check: dict[str, Any]) -> dict[str, Any]:
    return {"kind": CHECK_KIND, "name": check["pin"], "lead": check["lead"]}


# --- what `_new` reads ----------------------------------------------------------------------------

LIST_QUERY = ("limit", "cursor")
ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {
    ("O51", "/systems/{system}/pins"): (o51, "plan", True, ()),
    ("O52", "/systems/{system}/pins"): (o52, "read", False, LIST_QUERY),
    ("O53", "/pins/{pin}"): (o53, "read", False, ()),
    ("O54", "/pins/{pin}/verify"): (o54, "write", True, ()),
}
def _run_pin_job(worker: Any, name: str, held: dict[str, Any]) -> None:
    from . import _pinjob

    _pinjob.run(worker, name, held)


JOBS: dict[str, Any] = {CHECK_KIND: run_check, "pin": _run_pin_job}
#: Verifying a copy starts a job, so it is answered one at a time, as every call that makes or
#: starts something is.
CHANGES: tuple[str, ...] = ("O54",)


def served() -> tuple[str, ...]:
    """Listing pins, reading one and verifying a copy answer from the lab's own files. Making a
    pin writes a test file whose text the pinned tests package gives, so it is served once
    `engines.pin_source` has landed."""
    return ("O51", "O52", "O53", "O54") if engines.pin_source is not None else ("O52", "O53", "O54")
