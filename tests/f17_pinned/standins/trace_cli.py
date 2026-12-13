"""F17's stand-in for the `poisson-trace` command: `import` and `conversation`. Every other
verb is the loader's own stand-in's. It reads no trace format, calls no model and opens no
connection.

`import READER PATH... --store ROOT --run NAME --json FLAGS...` is Trace's own form. What it prints and stores comes from the
control file a test writes, `data/f17/trace.json`:

    {"import": {"exit": 0, "stderr": "", "document": {...}, "rows": [...]},
     "conversations": {SOURCE_ID: <a conversation document>}, "readers": [...]}

- With exit 0 it writes a run of `rows` into the store it was given, in the form the loader's
  stand-in reader reads, and prints `document` as `poisson-trace.import/1` with `run`, `store`
  and `files` filled in. `files` is Trace's own shape at 7ce655c: one `{name, sha256}` for each
  file read, a folder's files each on their own, the name a basename.
- With another exit it prints `stderr` on standard error, nothing on standard output, and
  writes nothing, as a refusal of Trace's does.
- What it printed is kept byte for byte in `data/f17/import.stdout`.

Two things are read from the documents folder, which in this repo holds what Trace prints
today (README, "What waits"):

- `documents/trace/conversation.json`: the conversation command (provisional). Today Trace
  has no such command. When the file's `stdout` is `@DOCUMENT@`, this stand-in prints the
  provisional `poisson-trace.conversation/1` document of the control file instead.
- `documents/trace/import_otel.json`: `import otel`, Trace's OpenTelemetry reader.

Each command line is written down in `data/f17/trace.jsonl`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DATA = HOME / "data"
F17 = DATA / "f17"
COLUMNS = ("run_id", "config_hash", "config", "seed", "replicate_index", "outcome", "t", "horizon", "confidence", "meta",
           "error", "wall_time", "backend_meta", "case_id")
OWN = {"--store", "--run", "--config", "--started", "--verdicts"}


def documents() -> Path:
    return Path(os.environ.get("POISSON_F17_DOCUMENTS") or Path(__file__).resolve().parents[1] / "documents")


def control() -> dict:
    file = F17 / "trace.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def note(entry: dict) -> None:
    F17.mkdir(parents=True, exist_ok=True)
    with open(F17 / "trace.jsonl", "a", encoding="utf-8") as out:
        out.write(json.dumps({**entry, "cwd": os.getcwd()}) + "\n")


def today(name: str) -> dict:
    return json.loads((documents() / "trace" / name).read_text(encoding="utf-8"))


def as_printed(held: dict) -> int:
    sys.stdout.write(held.get("stdout", ""))
    sys.stderr.write(held.get("stderr", ""))
    return int(held.get("exit", 0))


def value(argv: list[str], option: str) -> str | None:
    for i, a in enumerate(argv):
        if a == option and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(option + "="):
            return a.split("=", 1)[1]
    return None


def paths_of(argv: list[str]) -> list[str]:
    """The bare words after the reader and before the first option: the files, or one folder."""
    out = []
    for a in argv:
        if a.startswith("--"):
            break
        out.append(a)
    return out


def files_block(paths: list[str]) -> list[dict]:
    found: list[Path] = []
    for p in paths:
        path = Path(p)
        found += sorted(f for f in path.rglob("*") if f.is_file()) if path.is_dir() else [path]
    return [{"name": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in found]


def do_import(argv: list[str]) -> int:
    reader, rest = argv[0], argv[1:]
    paths = paths_of(rest)
    note({"verb": "import", "reader": reader, "argv": argv, "paths": paths})
    if reader == "otel":
        held = today("import_otel.json")
        if held.get("stdout") != "@DOCUMENT@":
            return as_printed(held)
    told = control().get("import", {})
    if int(told.get("exit", 0)) != 0:
        sys.stderr.write(told.get("stderr", "error: the import was refused\n"))
        return int(told["exit"])
    if "--json" not in rest:
        sys.stderr.write("error: the stand-in prints the summary as JSON only\n")
        return 2
    store, run = value(rest, "--store"), value(rest, "--run")
    if not store or not run:
        sys.stderr.write("usage: poisson-trace import TOOL FILE... --store ROOT --run NAME\n")
        return 2
    if any(not Path(p).exists() for p in paths) or not paths:
        sys.stderr.write("error: a file to read is not there\n")
        return 1
    folder = Path(store) / run
    if folder.exists():
        sys.stderr.write(f'error: the store already holds a run named "{run}"\n')
        return 1
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"run_id": run, "run_name": run, "created_at": "2026-11-24T15:00:00Z"}))
    rows = []
    for i, given in enumerate(told.get("rows", [])):
        row = {"run_id": run, "config_hash": f"{i:016x}", "config": {"case": given.get("meta", {}).get("case")}, "seed": 0,
               "replicate_index": 0, "outcome": None, "t": None, "horizon": None, "confidence": None, "meta": {}, "error": None,
               "wall_time": None, "backend_meta": {}, "case_id": None}
        row.update(given)
        rows.append({k: row[k] for k in COLUMNS})
    (folder / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    doc = {"schema": "poisson-trace.import/1"}
    doc.update(told.get("document") or {})
    doc.update(run=run, store=str(store), tool=reader, files=files_block(paths))
    printed = json.dumps(doc, indent=2) + "\n"
    (F17 / "import.stdout").write_bytes(printed.encode("utf-8"))
    sys.stdout.write(printed)
    return 0


def do_conversation(argv: list[str]) -> int:
    note({"verb": "conversation", "argv": argv})
    held = today("conversation.json")
    if held.get("stdout") != "@DOCUMENT@":
        return as_printed(held)
    told = control()
    readers = told.get("readers", ["langsmith", "otel"])
    if "--readers" in argv:
        sys.stdout.write(json.dumps({"schema": "poisson-trace.conversation/1", "readers": readers}, indent=2) + "\n")
        return 0
    if "--with-text" not in argv:
        sys.stderr.write("error: this command prints a conversation's text; pass --with-text to agree\n")
        return 1
    if "--json" not in argv:
        sys.stderr.write("error: the stand-in prints the conversation as JSON only\n")
        return 2
    wanted = value(argv, "--conversation")
    doc = told.get("conversations", {}).get(str(wanted))
    if doc is None:
        sys.stderr.write("error: the files hold no such conversation\n")
        return 1
    out = {"schema": "poisson-trace.conversation/1", "reader": argv[0], "versions": {"trace": "0.9.0+standin", "reader": "1"},
           "id": wanted, "case": None, "turns": [], "tool_calls": [], "ended": True, "not_held": [],
           "capture_setting": told.get("capture_setting"), "readers": readers}
    out.update(doc)
    sys.stdout.write(json.dumps(out, indent=2) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if argv and argv[0] in ("import", "conversation"):
        with open(HOME / "commands.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": "poisson-trace", "argv": argv, "cwd": os.getcwd()}) + "\n")
        if len(argv) < 2:
            sys.stderr.write("usage: poisson-trace import TOOL FILE...\n")
            return 2
        return do_import(argv[1:]) if argv[0] == "import" else do_conversation(argv[1:])
    spec = importlib.util.spec_from_file_location("loader_trace_cli", os.environ["POISSON_F17_TRACE_STANDIN"])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
