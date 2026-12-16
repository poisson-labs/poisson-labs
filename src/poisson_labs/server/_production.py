"""Production reads and cases: the five calls under `/production`.

A read points the lab at trace files on this machine: Trace's `import` reads them into a store of
the lab's own, and the conversations Trace wrote as `missed` can be listed. A case is one of those
conversations, picked: its customer turns and tool calls, masked, kept for a pin job to play
again. Nothing of either is ever sent, and no text of a conversation is in any answer.

    <home>/production/reads/<read>/import.json          Trace's `poisson-trace.import/1`, as printed
    <home>/production/reads/<read>/read.json            `poisson.lab.production_read/1`: the paths as given, each
                                                        file's digest and size, the two counts
    <home>/production/reads/<read>/conversations.json   `poisson.lab.production_conversations/1`: each conversation's
                                                        number, source id and facts
    <home>/production/reads/<read>/store/               Trace's own store for the read, never the system's
    <home>/production/cases/<case>/case.json            `poisson.lab.production_case/1`
    <home>/production/cases/<case>/script.json          the turns and tool calls, as masked
    <home>/production/cases/<case>/script.txt           the same, for a person to read
    <home>/production/cases/<case>/made.json            `poisson.lab.made/1`: the key that made the case

The 10 newest reads and the 10 newest cases are kept; making an eleventh removes the oldest's
folder. The one place an id of a trace is held is the read's own folder.

How it reaches the tools, as the rest of the local server does: `poisson-trace` by name on
`PATH`, run as a child process, and Prove's reader for the rows Trace wrote. One thing is the
pinned tests module's own and is reached through `poisson_labs.server.engines`: `case_masker`,
which masks a conversation in memory before anything is written. `POST /production/{read}/cases`
makes no case without it, so that call is served once it has landed.
"""

from __future__ import annotations

import hashlib
import importlib
import os
import re
import shutil
from pathlib import Path
from typing import Any

from .. import _released
from . import _calls as calls
from . import _contract as contract
from . import _files as files
from . import _lab as labs
from . import _mask as masks
from . import _setup as setups
from . import _tools as tools
from . import _wire as wire
from . import engines

READ_SCHEMA = "poisson.api.production_read/1"
CASE_SCHEMA = "poisson.api.production_case/1"
READ_FILE_SCHEMA = "poisson.lab.production_read/1"
CONVERSATIONS_SCHEMA = "poisson.lab.production_conversations/1"
CASE_FILE_SCHEMA = "poisson.lab.production_case/1"
IMPORT_SCHEMA = "poisson-trace.import/1"
CONVERSATION_SCHEMA = "poisson-trace.conversation/1"
READ_KIND = "production_read"
KEPT = 10
#: The outcome Trace writes for a conversation that did not resolve.
MISSED = "missed"
_READER = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
#: The options of Trace's commands that are the lab's own to give: where a read is written, what
#: it is called, how it is printed, and which conversation a case is. A read's flags name none.
OWN_FLAGS = ("--store", "--run", "--json", "--with-text", "--conversation")
_CASE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
#: The fixed sentence of each reason word of these calls the server answers. Each is the lab's own.
SENTENCES = {
    "not_a_file": ("Poisson reads trace files on this machine and never pulls from a service. Pull them with Trace's own "
                   "command and your key, then give Poisson the folder it saved."),
    "no_failures": "Every conversation of this read resolved, so there is none to pick.",
    "trace_changed": "A trace file has changed since this read was made. Read the files again.",
    "no_customer_text": "Trace found no customer turn in that conversation, so there is nothing to play again.",
    "conversation": "That read lists no conversation of that number.",
    "reader": "A reader is named by Trace's own word for it.",
    "flags": "A read's flags are the reader's own. Where Trace writes and what it prints are the lab's to say.",
}
NOT_A_READER = "Trace has no conversation reader of that name. Its readers: {readers}."


def refuse(reason: str, *, next: str | None = None) -> wire.Refuse:
    return wire.Refuse("refused", reason, sentence=SENTENCES[reason], next=next)


# --- the folders ----------------------------------------------------------------------------------


def reads_folder(lab: labs.Lab) -> Path:
    return lab.home / "production" / "reads"


def cases_folder(lab: labs.Lab) -> Path:
    return lab.home / "production" / "cases"


def held_in(folder: Path, file: str, schema: str) -> list[dict[str, Any]]:
    """Every record of one kind kept on this machine, read from its own file, newest first."""
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for name in names:
        if name.startswith("."):
            continue
        try:
            held = files.read_json(folder / name / file)
        except (OSError, ValueError):
            continue
        if isinstance(held, dict) and held.get("schema") == schema and held.get("name") == name:
            found.append(wire.plain(held))
    return sorted(found, key=lambda held: (wire.utc_text(held.get("made_at")) or "", number_of(held["name"])), reverse=True)


def number_of(name: str) -> int:
    tail = name.rsplit("-", 1)[-1]
    return int(tail) if tail.isascii() and tail.isdigit() else 0


def next_name(lab: labs.Lab, slug: str, word: str, folder: Path) -> str:
    """`<system>-read-<n>` or `<system>-case-<n>`, `n` one more than the highest used: by a folder
    here, and for a read by a job, so a name is never used twice while its record is there."""
    pattern = re.compile(re.escape(f"{slug}-{word}-") + r"([0-9]+)")
    names: set[str] = set(lab.jobs)
    for where in (folder, lab.home / "jobs"):
        try:
            names |= set(os.listdir(where))
        except OSError:
            pass
    used = [int(found.group(1)) for found in (pattern.fullmatch(name) for name in names) if found]
    return f"{slug}-{word}-{max(used, default=0) + 1}"


def remove_oldest(folder: Path, file: str, schema: str, keep: str) -> str | None:
    """Hold a kind to its 10 newest: when there are more, the oldest's folder is
    removed, and its name is given back. The record just made is never the one removed."""
    held = [one for one in held_in(folder, file, schema) if one["name"] != keep]
    if len(held) < KEPT:
        return None
    oldest = held[-1]["name"]
    shutil.rmtree(folder / oldest, ignore_errors=True)
    return oldest


# --- a read: `POST /systems/{system}/production` --------------------------------------------------


def checked_paths(value: Any) -> list[str]:
    """The paths of a read: files and folders on this machine, each by its full path. A service's
    address, and a path that is not there, is 400 `bad_request`, `not_a_file`."""
    if not isinstance(value, list) or not value:
        raise wire.Refuse("bad_request", "missing_field" if value is None else "bad_value")
    for path in value:
        if not isinstance(path, str) or not path or "\x00" in path:
            raise wire.Refuse("bad_request", "bad_value")
        if not os.path.isabs(path) or not os.path.exists(path):
            raise wire.Refuse("bad_request", "not_a_file", sentence=SENTENCES["not_a_file"])
    return list(value)


def o55(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    """Starts a `production_read` job. It spends nothing and needs no plan."""
    data = req.fields(("reader", "paths", "flags", "by"), ("reader", "paths"))
    slug, _ = lab.system(system)
    reader, flags = data["reader"], data.get("flags", [])
    if not isinstance(reader, str) or not _READER.match(reader):
        raise wire.Refuse("bad_request", "bad_value", sentence=SENTENCES["reader"])
    if flags is None:
        flags = []
    if not isinstance(flags, list) or not all(isinstance(flag, str) and "\x00" not in flag for flag in flags):
        raise wire.Refuse("bad_request", "bad_value")
    if any(own_flag(flag) for flag in flags):
        raise wire.Refuse("bad_request", "bad_value", sentence=SENTENCES["flags"])
    paths = checked_paths(data["paths"])
    name = next_name(lab, slug, "read", reads_folder(lab))
    asks = {"reader": reader, "paths": paths, "flags": list(flags), "client": req.client}
    return 202, calls.engine_job(lab, req, READ_KIND, slug, asks, calls.by_name(data), name=name)


def own_flag(flag: str) -> bool:
    """Whether a flag of a read is one of the lab's own options, written whole, cut short as an
    option parser lets a long option be, or with its value after `=`."""
    name = flag.partition("=")[0]
    return len(name) > 2 and name.startswith("--") and any(own.startswith(name) for own in OWN_FLAGS)


def key_values(folder: Path | None) -> list[str]:
    """The value of every key this machine holds for the system in `folder`, from each place a
    job reads one. Read to keep them out of what is kept, and kept nowhere."""
    from . import _jobs as jobs      # at the call: `_jobs` reads this module through `_new`

    setup = setups.read(folder) if folder is not None and folder.is_dir() else None
    return jobs.key_values(setup, folder)


def trace_lines(worker: Any, name: str, ran: tools.Ran, folder: Path | None = None) -> None:
    """A failed read's last log lines: every line Trace wrote to standard error, in order, and
    nothing after. Trace may name the line of a trace file it could not take, and a job's log is
    read by every client, so each line is masked as a case's text is: a key's value, an address,
    a number are stand-ins, and Trace's own words are as written."""
    masker = masks.Masker(key_values(folder))
    for line in ran.err.splitlines():
        if line.strip():
            worker.lab.log(name, masker.text(line))
    worker._end(name, "failed")


def files_under(paths: list[str]) -> list[Path]:
    """Every file the paths name: a file itself, a folder's files each on their own."""
    found: list[Path] = []
    for path in paths:
        where = Path(path)
        found += sorted(p for p in where.rglob("*") if p.is_file()) if where.is_dir() else [where]
    return found


def read_store(store: Path, run: str) -> list[dict[str, Any]]:
    """The rows Trace wrote for a read, through Prove's own reader: facts only."""
    try:
        reader = importlib.import_module("poisson_prove.store")
        records = reader.Store(str(store)).read(run, trace="full").to_dict("records")
    except Exception as error:  # noqa: BLE001 - whatever stops the reader, the rows cannot be read
        raise wire.Refuse("unavailable", "tool_failed") from error
    return [row for row in records if isinstance(row, dict)]


def conversations_of(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each conversation of a read with its number and its facts. A read's
    conversations are numbered from 1, newest first by start; one with no start comes last."""
    held = []
    for place, row in enumerate(rows):
        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
        held.append({"source_id": meta.get("source_id"), "outcome": row.get("outcome") if isinstance(row.get("outcome"), str) else None,
                     "failure_kind": meta.get("failure_kind"), "steps": meta.get("steps"), "tool_calls": meta.get("tool_calls"),
                     "ended": meta.get("ended"), "started": wire.utc_text(meta.get("started_at")), "case": meta.get("case"),
                     "_place": place})
    known = sorted((one for one in held if one["started"] is not None), key=lambda one: (one["started"], -one["_place"]), reverse=True)
    ordered = known + [one for one in held if one["started"] is None]
    return [{"n": n, **{key: value for key, value in one.items() if key != "_place"}} for n, one in enumerate(ordered, start=1)]


def run_read(worker: Any, name: str, held: dict[str, Any]) -> None:
    """A `production_read` job. Trace's refusal ends it `failed` with Trace's own
    lines, and no read is kept."""
    lab = worker.lab
    asks = held.get("asks") or {}
    reader, paths, flags = str(asks.get("reader")), list(asks.get("paths") or []), list(asks.get("flags") or [])
    slug = held["job"].get("system")
    folder = lab.folders().get(slug) if isinstance(slug, str) else None
    if folder is None:
        worker._end(name, "failed", line="The system is no longer registered on this machine.")
        return
    worker._begin(name)
    # 1. The reader is one of the readers Trace's conversation command takes.
    try:
        asked = tools.run(tools.TRACE, ["conversation", "--readers", "--json"], folder)
    except wire.Refuse:
        worker._end(name, "failed", line="poisson-trace could not be started.")
        return
    if asked.code != 0:
        trace_lines(worker, name, asked, folder)
        return
    try:
        listed = wire.plain(wire.loads_exact(asked.out))
        readers = [one for one in listed.get("readers") or [] if isinstance(one, str)]
    except (ValueError, AttributeError):
        worker._end(name, "failed", line="poisson-trace printed no list of its conversation readers.")
        return
    if reader not in readers:
        worker._end(name, "failed", stop_reason=None,
                    line=NOT_A_READER.format(readers=", ".join(one for one in readers if _READER.match(one)) or "none"))
        return
    # 2. Trace's import, into the read's own store; its document is kept as printed.
    home = reads_folder(lab) / name
    store = home / "store"
    try:
        store.mkdir(parents=True, mode=0o700)
    except OSError:
        worker._end(name, "failed", line="The read's folder could not be made.")
        return
    try:
        ran = tools.run(tools.TRACE, ["import", reader, *paths, "--store", str(store), "--run", name, "--json", *flags], folder)
    except wire.Refuse:
        shutil.rmtree(home, ignore_errors=True)
        worker._end(name, "failed", line="poisson-trace could not be started.")
        return
    if ran.code != 0:
        shutil.rmtree(home, ignore_errors=True)
        trace_lines(worker, name, ran, folder)
        return
    try:
        doc = wire.plain(wire.loads_exact(ran.out))
        if not isinstance(doc, dict) or doc.get("schema") != IMPORT_SCHEMA:
            raise ValueError("not an import document")
        rows = read_store(store, name)
    except (ValueError, wire.Refuse):
        shutil.rmtree(home, ignore_errors=True)
        worker._end(name, "failed", line="poisson-trace printed no document the lab reads.")
        return
    # 3. Each file's digest and size, as its own bytes are now, and the paths as given.
    kept = []
    for file in files_under(paths):
        try:
            data = file.read_bytes()
        except OSError:
            continue
        kept.append({"path": str(file), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    outcomes = doc.get("outcomes") if isinstance(doc.get("outcomes"), dict) else {}
    conversations = conversations_of(rows)
    stamp = lab.stamp()
    read = {"schema": READ_FILE_SCHEMA, "name": name, "system": slug, "reader": reader, "paths": paths, "flags": flags,
            "files": kept, "conversations": count(doc.get("rows")), "did_not_resolve": count(outcomes.get(MISSED)) or 0,
            "job": name, "made_by": asks.get("client"), "made_at": stamp}
    try:
        files.write_atomic(home / "import.json", ran.out.encode("utf-8"))
        files.write_json(home / "conversations.json", {"schema": CONVERSATIONS_SCHEMA, "read": name, "conversations": conversations})
        files.write_json(home / "read.json", read)          # last: a folder with no read.json is no read
    except OSError:
        shutil.rmtree(home, ignore_errors=True)
        worker._end(name, "failed", line="The read could not be written.")
        return
    removed = remove_oldest(reads_folder(lab), "read.json", READ_FILE_SCHEMA, name)
    if removed is not None:
        lab.log(name, f"The 10 newest reads are kept: {removed} was removed.")
    worker._end(name, "done", line="Trace read the files. Nothing was sent and no model was called.",
                result={"kind": READ_KIND, "id": read_id(lab, name), "name": name})


def count(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


# --- the reads: the list and one read -------------------------------------------------------------


def read_id(lab: labs.Lab, name: str) -> str:
    return wire.derived_id(lab.install, "prd", name)


def reads(lab: labs.Lab, slug: str | None = None) -> list[dict[str, Any]]:
    held = held_in(reads_folder(lab), "read.json", READ_FILE_SCHEMA)
    return [one for one in held if slug is None or one.get("system") == slug][:KEPT]


def find_read(lab: labs.Lab, key: str) -> dict[str, Any]:
    for held in reads(lab):
        if key in (held["name"], read_id(lab, held["name"])):
            return held
    raise wire.Refuse("not_found")


def conversations(lab: labs.Lab, name: str) -> list[dict[str, Any]]:
    try:
        held = files.read_json(reads_folder(lab) / name / "conversations.json")
    except (OSError, ValueError):
        return []
    listed = held.get("conversations") if isinstance(held, dict) and held.get("schema") == CONVERSATIONS_SCHEMA else None
    return [wire.plain(one) for one in listed if isinstance(one, dict)] if isinstance(listed, list) else []


def shown_case(value: Any) -> str | None:
    """A case as a list shows it: its own value when that is a plain name, else
    `sha256:` and the first 12 hexadecimal characters of its digest."""
    if not isinstance(value, str):
        return None
    return value if _CASE.match(value) else "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def failures(lab: labs.Lab, name: str) -> list[dict[str, Any]]:
    """The conversations Trace wrote as `missed`, newest first by start: each exactly
    `{n, started, ended, steps, tool_calls, kind, case}`. No id and no text of a conversation."""
    missed = [one for one in conversations(lab, name) if one.get("outcome") == MISSED]
    return [{"n": one.get("n"), "started": one.get("started"), "ended": one.get("ended"), "steps": one.get("steps"),
             "tool_calls": one.get("tool_calls"), "kind": one.get("failure_kind"), "case": shown_case(one.get("case"))}
            for one in sorted(missed, key=lambda one: one.get("n") or 0)]


def o56(lab: labs.Lab, req: calls.Request, system: str) -> Any:
    """The 10 newest reads. An item holds exactly these five keys."""
    slug, _ = lab.system(system)
    items = [{"name": held["name"], "reader": held.get("reader"), "made_at": wire.utc_text(held.get("made_at")),
              "conversations": held.get("conversations"), "did_not_resolve": held.get("did_not_resolve")} for held in reads(lab, slug)]
    return 200, calls.paged(lab, req, "production_read", items, records=False)


def o57(lab: labs.Lab, req: calls.Request, read: str) -> Any:
    held = find_read(lab, read)
    name = held["name"]
    listed = failures(lab, name)
    if not listed:
        raise refuse("no_failures")
    record = lab.record(READ_SCHEMA, read_id(lab, name), name, wire.utc_text(held.get("made_at")))
    record.update(system=held.get("system"), reader=held.get("reader"),
                  files=[{"sha256": f.get("sha256"), "bytes": f.get("bytes")} for f in held.get("files") or [] if isinstance(f, dict)],
                  conversations=held.get("conversations"), did_not_resolve=held.get("did_not_resolve"), failures=listed)
    return 200, record


# --- a case: picking one and reading one ----------------------------------------------------------


def case_id(lab: labs.Lab, name: str) -> str:
    return wire.derived_id(lab.install, "pcs", name)


def cases(lab: labs.Lab) -> list[dict[str, Any]]:
    return held_in(cases_folder(lab), "case.json", CASE_FILE_SCHEMA)[:KEPT]


def case_record(lab: labs.Lab, case: dict[str, Any]) -> dict[str, Any]:
    """`poisson.api.production_case/1`: the record keys, then `system`, `case`
    (`case.json` whole), `script`, the path of `script.txt` inside the lab's own home, and
    `removed`, the case the pick removed to keep 10, or `null`."""
    name = case["name"]
    record = lab.record(CASE_SCHEMA, case_id(lab, name), name, wire.utc_text(case.get("made_at")))
    record.update(system=case.get("system"), case=case, script=str(cases_folder(lab) / name / "script.txt"),
                  removed=getattr(lab, "_cases_removed", {}).get(name))
    return record


def find_case(lab: labs.Lab, key: str) -> dict[str, Any]:
    for held in cases(lab):
        if key in (held["name"], case_id(lab, held["name"])):
            return held
    raise wire.Refuse("not_found")


def script_text(name: str, turns: list[Any], tool_calls: list[dict[str, Any]]) -> str:
    """A case's script for a person to read: the customer's turns in order, then production's
    tool calls. It is read from the person's own disk and is in no answer."""
    lines = [f"{name}: the customer's turns and production's tool calls, as kept on this machine.", ""]
    for n, turn in enumerate(turns, start=1):
        lines += [f"customer turn {n}", str(turn), ""]
    for call in tool_calls:
        lines += [f"tool call {call.get('name')} (occurrence {call.get('occurrence')})",
                  "arguments  " + wire.dumps(call.get("arguments")), "result     " + wire.dumps(call.get("result")), ""]
    return "\n".join(lines).rstrip("\n") + "\n"


def o58(lab: labs.Lab, req: calls.Request, read: str) -> Any:
    """Picks one conversation into a production case. It starts no job, spends
    nothing, and writes only under the case's folder."""
    data = req.fields(("conversation", "keep_customer_text", "by"), ("conversation",))
    keep, number = data.get("keep_customer_text", False), data["conversation"]
    if keep is None:
        keep = False
    if not isinstance(keep, bool) or not isinstance(number, int) or isinstance(number, bool):
        raise wire.Refuse("bad_request", "bad_value")
    if keep and req.client == "mcp":
        # Customer text is kept only when a person asks. Refused before anything is read or
        # written.
        raise wire.Refuse("not_allowed", sentence="Customer text is kept only when a person asks for it, never through the MCP client.")
    calls.by_name(data)
    masker = engines.case_masker
    if masker is None:               # reached only once served; the engine is read at each call
        raise wire.Refuse("not_in_this_version")
    held = find_read(lab, read)
    name = held["name"]
    picked = next((one for one in conversations(lab, name) if one.get("n") == number and one.get("outcome") == MISSED), None)
    if picked is None or not isinstance(picked.get("source_id"), str):
        raise wire.Refuse("bad_request", "conversation", sentence=SENTENCES["conversation"])
    # 1. The files are the ones the read was made from.
    for file in held.get("files") or []:
        try:
            data_now = Path(str(file.get("path"))).read_bytes()
        except OSError:
            data_now = None
        if data_now is None or hashlib.sha256(data_now).hexdigest() != file.get("sha256"):
            raise refuse("trace_changed")
    # 2. Trace's conversation command, once; what it prints is held in memory and never written.
    slug = held.get("system")
    folder = lab.folders().get(slug) if isinstance(slug, str) else None
    cwd = folder if folder is not None and folder.is_dir() else reads_folder(lab) / name
    args = ["conversation", str(held.get("reader")), *[str(p) for p in held.get("paths") or []], *[str(f) for f in held.get("flags") or []],
            "--conversation", picked["source_id"], "--with-text", "--json"]
    _, printed = tools.document(tools.TRACE, args, cwd)
    doc = wire.plain(printed)
    if not isinstance(doc, dict) or doc.get("schema") != CONVERSATION_SCHEMA:
        raise wire.Refuse("unavailable", "tool_failed")
    # 3. No customer turn: nothing to play again.
    if not [turn for turn in doc.get("turns") or [] if isinstance(turn, str) and turn]:
        setting = doc.get("capture_setting")
        raise refuse("no_customer_text", next=setting if isinstance(setting, str) and setting.isprintable() else None)
    # 4. Masked in memory, before anything is written.
    try:
        # The masker takes key values by the variables that hold them: the environment's, and
        # under names of the lab's own the keys the system reads from a key file or its `.env`.
        held_keys = {f"POISSON_LAB_HELD_KEY_{n}": value for n, value in enumerate(key_values(folder))}
        masked = masker(doc, keep_customer_text=keep, environ={**os.environ, **held_keys})
        turns, tool_calls, counts = list(masked["turns"]), list(masked["tool_calls"]), dict(masked["masked"])
    except Exception as error:  # noqa: BLE001 - without the masker's answer nothing is kept
        raise wire.Refuse("unavailable", "tool_failed") from error
    # 5. The case's three files.
    case_name = next_name(lab, str(slug), "case", cases_folder(lab))
    declared = files_declared(lab, name)
    case = {
        "schema": CASE_FILE_SCHEMA, "name": case_name, "system": slug, "read": name, "conversation": number,
        "reader": held.get("reader"),
        "files": [{"sha256": f.get("sha256"), "bytes": f.get("bytes")} for f in held.get("files") or [] if isinstance(f, dict)],
        "production": {"outcome": picked.get("outcome"), "outcome_from": declared, "failure_kind": picked.get("failure_kind"),
                       "steps": picked.get("steps"), "ended": picked.get("ended"),
                       "started_on": picked["started"][:10] if isinstance(picked.get("started"), str) else None},
        "turns": len(turns), "tool_calls": len(tool_calls), "masked": counts,
        "customer_text": "kept" if keep else "masked", "made_by": req.client, "made_at": lab.stamp(),
    }
    home = cases_folder(lab) / case_name
    try:
        home.mkdir(parents=True, mode=0o700)
        files.write_json(home / "script.json", {"turns": turns, "tool_calls": tool_calls}, mode=0o600)
        files.write_atomic(home / "script.txt", script_text(case_name, turns, tool_calls).encode("utf-8"), mode=0o600)
        files.write_json(home / "case.json", case, mode=0o600)     # last: a folder with no case.json is no case
        lab.keep_made(home, "production_case", case_name, req)
    except BaseException:
        shutil.rmtree(home, ignore_errors=True)
        raise
    removed = remove_oldest(cases_folder(lab), "case.json", CASE_FILE_SCHEMA, case_name)
    if not hasattr(lab, "_cases_removed"):
        lab._cases_removed = {}                 # type: ignore[attr-defined]  # what each pick removed, while the server runs
    lab._cases_removed[case_name] = removed     # type: ignore[attr-defined]
    return 201, case_record(lab, find_case(lab, case_name))


def files_declared(lab: labs.Lab, read: str) -> str | None:
    """How production's outcome was read, as Trace's own document declares it (`--outcome-from`)."""
    try:
        doc = wire.plain(files.read_json(reads_folder(lab) / read / "import.json"))
    except (OSError, ValueError):
        return None
    declared = doc.get("declared") if isinstance(doc, dict) and isinstance(doc.get("declared"), dict) else {}
    word = declared.get("outcome_from")
    return word.split(":", 1)[0] if isinstance(word, str) and word else None


def o59(lab: labs.Lab, req: calls.Request, case: str) -> Any:
    return 200, case_record(lab, find_case(lab, case))


# --- what `_new` reads ----------------------------------------------------------------------------

LIST_QUERY = ("limit", "cursor")
ROUTES: dict[tuple[str, str], tuple[Any, str | None, bool, tuple[str, ...]]] = {
    ("O55", "/systems/{system}/production"): (o55, "write", True, ()),
    ("O56", "/systems/{system}/production"): (o56, "read", False, LIST_QUERY),
    ("O57", "/production/{read}"): (o57, "read", False, ()),
    ("O58", "/production/{read}/cases"): (o58, "plan", True, ()),
    ("O59", "/production-cases/{case}"): (o59, "read", False, ()),
}
JOBS: dict[str, Any] = {READ_KIND: run_read}
CHANGES: tuple[str, ...] = ()


#: Whether this version reads production traces. It does not: while this is False none of the
#: five calls is served, `GET /contract` lists each as not served, and each path answers
#: `NOT_YET` (`not_yet`), so no read job and no Trace command is started. The code below is kept
#: as it is for the version that turns this on. Its value is `poisson_labs._released`'s, which the
#: chat, the commands and the MCP server read too.
AVAILABLE = _released.PRODUCTION_READS
#: The one line every way in gives while `AVAILABLE` is False: these paths, `poisson production`
#: and the chat's `/production`.
NOT_YET = "Reading production traces is not available yet."


def not_yet(method: str, parts: list[str]) -> str | None:
    """`NOT_YET` when this method and path is one of the five calls and none is available."""
    if AVAILABLE:
        return None
    for id, verb, pattern in contract.NEW_OPEN:
        if verb == method and (id, pattern) in ROUTES and contract.matches(pattern, parts) is not None:
            return NOT_YET
    return None


def served() -> tuple[str, ...]:
    """Starting a read, the list of reads, one read and one case need the lab's own files and
    Trace's command. Picking a case keeps a conversation's text only as the pinned tests' masker
    leaves it, so that call is served once `engines.case_masker` has landed. None is served while
    `AVAILABLE` is False."""
    if not AVAILABLE:
        return ()
    return ("O55", "O56", "O57", "O58", "O59") if engines.case_masker is not None else ("O55", "O56", "O57", "O59")
