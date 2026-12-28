"""A stand-in for the `poisson-trace` command: `where RUN` and `compare A B`, with `--json`, and, since
contract 1.2, `import` and `conversation` for a production read and a production case (below).

It prints documents the loader filed under `$POISSON_STANDIN_HOME/data`, and records its own
command line and working folder. It has two layouts, picked by the file `data/trace_layout`:

- `fixture`: the contract tests' own documents, as found (underscore keys, no `steps`). This
  is what the shared tests hold (OT46). When `--timings-of` names conversations the stand-in
  holds timings for, `timings` is added in the named form, as Trace adds it; otherwise the
  document is printed as found.
- `steps`: Trace's layout at `7ce655c`: `steps` always, and
  `timings` in the named form when `--timings-of HASH:REPLICATE` is given.

`--timings-of` is read by Trace's own rule (`api.py`, `_timings_of`): split at the last colon,
a non-empty hash, a replicate of ASCII digits. A badly formed value exits 2 and prints nothing
on standard output. On `where`, a name the run does not hold exits 1.

`--scenario NAME` is read by Trace's own rule too (poisson-trace 0.3.0 and later): a name that is
empty, longer than 80 characters or not one line of text with no control character but the tab
exits 2; given twice it exits 2. The run's stored rows are read from `--store`: a name the run
(for `compare`, either run) does not hold exits 1 with Trace's line and nothing on standard
output. Otherwise the stand-in prints its stored document with Trace's `scenario` key added
where Trace puts it: `{name, rows, run_rows}` after `run` on `where`, `{name, a, b}` after
`runs` on `compare`, each count read from the store. Every other figure of the document is the
whole run's: the stand-in keeps no document per scenario, and no test reads one as if it did.
Under `--scenario`, a `--timings-of` name outside that scenario's conversations exits 1.

**`import` and `conversation`** (contract 1.2's O55 and O58; provisional until Trace ships its
conversation command):

- `import READER PATH... --store ROOT --run NAME --json FLAGS...`, Trace's own form. It reads the contract
  fixture's exports (`new_calls/production/*.jsonl`, a made-up format: one conversation a line, with
  `source_id`, `outcome`, `failure_kind`, `steps`, `tool_calls`, `ended`, `started`, `case` and `turns`),
  writes a run of rows into the store it was given in the form the stand-in reader reads (each row's
  outcome `met` or `missed`, its facts under `meta`, and no text), and prints `poisson-trace.import/1` with
  `rows`, `outcomes` and Trace's own `files` block, one `{name, sha256}` a file.
- `conversation --readers --json` prints the readers alone. `conversation READER PATH... FLAGS...
  --conversation ID --with-text --json` prints `poisson-trace.conversation/1` for the conversation of that
  source id: its customer's turns as text, and no reply of production's own.

A file that is not such an export, a reader it does not know, and a conversation the files do not hold each
exit 1 with one line on standard error and nothing on standard output, as a refusal of Trace's does.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import unicodedata
from pathlib import Path

HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
DATA = HOME / "data"
TAKES = {"--store", "--event", "--config", "--by", "--at", "--boot", "--seed", "--svg", "--out", "--max-mde-hr",
         "--alpha", "--verdicts", "--timings-of", "--scenario"}
SCENARIO_MOST = 80


def _fail(code: int, line: str, verb: str) -> int:
    sys.stderr.write(f"error: {line}\n  next: poisson-trace {verb} --help\n")
    return code


def parse_name(text: str) -> tuple[str, int]:
    config_hash, colon, replicate = text.rpartition(":")
    if not colon or not config_hash or not (replicate.isascii() and replicate.isdigit()):
        raise ValueError(f'"{text}" is not HASH:REPLICATE, such as 3f9c0a1b2d4e5f60:0')
    return config_hash, int(replicate)


def _timings(run: str, asked: list[tuple[str, int]], other: str | None = None) -> dict | None:
    """One side's `timings` in the named form, or None when a name is in neither run."""
    file = DATA / "trace_steps" / "timings" / f"{run}.json"
    held = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {"conversations": 0, "items": {}}
    other_file = DATA / "trace_steps" / "timings" / f"{other}.json" if other else None
    other_held = json.loads(other_file.read_text(encoding="utf-8"))["items"] if other_file and other_file.is_file() else {}
    items, not_listed = [], []
    for config_hash, replicate in asked:
        key = f"{config_hash}:{replicate}"
        if key in held["items"]:
            items.append(held["items"][key])
        elif key in other_held:
            not_listed.append({"config_hash": config_hash, "replicate_index": replicate, "why": "not in the run"})
        else:
            return None
    return {"most_steps": None, "conversations": held["conversations"], "listed": len(items), "no_end": 0,
            "parents_no_end": 0, "no_tree": 0,
            "asked": [{"config_hash": h, "replicate_index": r} for h, r in asked], "not_listed": not_listed, "items": items}


def scenario_word(text: str) -> str:
    """`--scenario NAME` as Trace's parser reads it; a `ValueError` with its words otherwise."""
    if not text:
        raise ValueError('"" is not a scenario name; give the name as the run stores it, such as on_time_complaint')
    if len(text) > SCENARIO_MOST:
        raise ValueError(f"a scenario name is at most {SCENARIO_MOST} characters; this one has {len(text)}")
    if any(c in "\u2028\u2029" or (c != "\t" and unicodedata.category(c) in ("Cc", "Cs")) for c in text):
        raise ValueError("a scenario name is one line of text with no control character")
    return text


def _stored(store: str | None, run: str) -> list[dict]:
    """The run's rows in the stand-in store the command names, or none."""
    file = Path(store or "") / run / "rows.jsonl"
    if not store or not file.is_file():
        return []
    return [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip()]


def _scenario(row: dict) -> str | None:
    config = row.get("config")
    name = config.get("scenario") if isinstance(config, dict) else None
    return name if isinstance(name, str) else None


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _held(rows: list[dict], scenario: str) -> set[tuple[str, int]]:
    return {(str(r.get("config_hash")), int(r.get("replicate_index") or 0)) for r in rows if _scenario(r) == scenario}


def _after(doc: dict, key: str, value: object, after: str) -> dict:
    out = {}
    for k, v in doc.items():
        out[k] = v
        if k == after:
            out[key] = value
    if key not in out:
        out[key] = value
    return out


def _with(doc: dict, key: str, value: object, before: str) -> dict:
    out = {}
    for k, v in doc.items():
        if k == before:
            out[key] = value
        out[k] = v
    return out


READERS = ["langsmith", "otel"]
ROW_COLUMNS = ("run_id", "config_hash", "config", "seed", "replicate_index", "outcome", "t", "horizon", "confidence", "meta",
               "error", "wall_time", "backend_meta", "case_id")
IMPORT_TAKES = {"--store", "--run", "--config", "--started", "--verdicts", "--episode-from", "--case-from", "--outcome-from",
                "--never-ended", "--select", "--conversation"}


def _refused(line: str, code: int = 1) -> int:
    sys.stderr.write(f"error: {line}\n")
    return code


def _words(argv: list[str]) -> tuple[list[str], dict[str, list[str]], set[str]]:
    """The bare words before the first option, each option's values, and the flags that take none."""
    words, options, flags = [], {}, set()
    i = 0
    while i < len(argv) and not argv[i].startswith("--"):
        words.append(argv[i])
        i += 1
    while i < len(argv):
        name, eq, value = argv[i].partition("=")
        if name in IMPORT_TAKES:
            if not eq:
                i += 1
                value = argv[i] if i < len(argv) else ""
            options.setdefault(name, []).append(value)
        else:
            flags.add(argv[i])
        i += 1
    return words, options, flags


def _exports(paths: list[str]) -> tuple[list[Path], list[dict]] | None:
    """The files the paths name, a folder's files each on their own, and the conversations they hold in order;
    `None` when a file is not there or is not one of the fixture's exports."""
    found: list[Path] = []
    for p in paths:
        path = Path(p)
        if not path.exists():
            return None
        found += sorted(f for f in path.rglob("*") if f.is_file()) if path.is_dir() else [path]
    conversations = []
    for file in found:
        try:
            for line in file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    held = json.loads(line)
                    if not isinstance(held, dict) or "source_id" not in held:
                        return None
                    conversations.append(held)
        except (OSError, ValueError):
            return None
    return found, conversations


def do_import(argv: list[str]) -> int:
    if not argv:
        return _refused("usage: poisson-trace import TOOL FILE... --store ROOT --run NAME", 2)
    reader = argv[0]
    paths, options, flags = _words(argv[1:])
    if reader not in READERS:
        return _refused(f'no reader "{reader}"', 2)
    if "--json" not in flags:
        return _refused("the stand-in prints the summary as JSON only: pass --json", 2)
    store, run = (options.get("--store") or [""])[-1], (options.get("--run") or [""])[-1]
    if not store or not run or not paths:
        return _refused("usage: poisson-trace import TOOL FILE... --store ROOT --run NAME", 2)
    read = _exports(paths)
    if read is None:
        return _refused("a file to read is not there, or is not a trace export this reader takes")
    files, conversations = read
    folder = Path(store) / run
    if folder.exists():
        return _refused(f'the store already holds a run named "{run}"')
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"run_id": run, "run_name": run, "created_at": "2026-11-16T12:00:00Z"}))
    rows, outcomes, no_outcome = [], {"met": 0, "missed": 0}, 0
    for i, held in enumerate(conversations):
        case = held.get("case")
        outcome = None if held.get("outcome") is None else ("missed" if held["outcome"] == "missed" else "met")
        if outcome is None:
            no_outcome += 1
        else:
            outcomes[outcome] += 1
        row = {"run_id": run, "config_hash": hashlib.sha256(f"{case}:{i}".encode()).hexdigest()[:16], "config": {"case": case},
               "seed": 0, "replicate_index": i, "outcome": outcome, "t": None, "horizon": None, "confidence": None,
               "meta": {"source_id": held.get("source_id"), "failure_kind": held.get("failure_kind"), "steps": held.get("steps"),
                        "tool_calls": held.get("tool_calls"), "ended": held.get("ended"), "started_at": held.get("started"),
                        "case": case},
               "error": None, "wall_time": None, "backend_meta": {}, "case_id": None}
        rows.append({k: row[k] for k in ROW_COLUMNS})
    (folder / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    declared = {name.lstrip("-").replace("-", "_"): values[-1] for name, values in options.items()
                if name in ("--episode-from", "--case-from", "--outcome-from", "--never-ended")}
    doc = {"schema": "poisson-trace.import/1", "verdict": "ok", "sentence": f"{len(rows)} conversations were read into the run.",
           "declared": {**declared, "select": options.get("--select", [])},
           "started": min((str(c.get("started")) for c in conversations if c.get("started")), default=None),
           "rows": len(rows), "cases": len({c.get("case") for c in conversations}), "repeats": 1, "outcomes": outcomes,
           "no_outcome": no_outcome, "run": run, "store": str(store), "tool": reader,
           "files": [{"name": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files],
           "next": f"poisson-trace where {run}"}
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 0


def do_conversation(argv: list[str]) -> int:
    if "--readers" in argv:
        sys.stdout.write(json.dumps({"schema": "poisson-trace.conversation/1", "readers": READERS}, indent=2) + "\n")
        return 0
    if not argv:
        return _refused("usage: poisson-trace conversation TOOL FILE... --conversation ID --with-text", 2)
    reader = argv[0]
    paths, options, flags = _words(argv[1:])
    if reader not in READERS:
        return _refused(f'no reader "{reader}"', 2)
    if "--with-text" not in flags:
        return _refused("this command prints a conversation's text; pass --with-text to agree")
    if "--json" not in flags:
        return _refused("the stand-in prints the conversation as JSON only: pass --json", 2)
    wanted = (options.get("--conversation") or [None])[-1]
    read = _exports(paths)
    held = None if read is None else next((c for c in read[1] if str(c.get("source_id")) == str(wanted)), None)
    if held is None:
        return _refused("the files hold no such conversation")
    turns = [str(t.get("text")) for t in held.get("turns") or [] if isinstance(t, dict) and t.get("role") == "customer"]
    doc = {"schema": "poisson-trace.conversation/1", "reader": reader, "versions": {"trace": "0.0.0+standin", "reader": "1"},
           "id": wanted, "case": held.get("case"), "turns": turns, "tool_calls": list(held.get("calls") or []),
           "ended": held.get("ended"), "not_held": [], "capture_setting": None, "readers": READERS}
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 0


def main(argv: list[str]) -> int:
    if "POISSON_STANDIN_HOME" in os.environ:        # else there is nowhere to keep it
        with open(HOME / "commands.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": "poisson-trace", "argv": argv, "cwd": os.getcwd()}) + "\n")
    if argv and argv[0] in ("import", "conversation"):
        return do_import(argv[1:]) if argv[0] == "import" else do_conversation(argv[1:])
    words, names, flags = [], [], set()
    scenario, store = None, None
    verb = next((a for a in argv if a in ("where", "compare")), None)
    if verb is None:
        return _fail(2, "a verb is needed: where or compare", "")
    i = 0
    while i < len(argv):
        a = argv[i]
        name, eq, value = a.partition("=")
        if name in TAKES:
            if not eq:
                i += 1
                value = argv[i] if i < len(argv) else ""
            if name == "--timings-of":
                try:
                    names.append(parse_name(value))
                except ValueError as e:
                    return _fail(2, f"argument --timings-of: {e}", verb)
            if name == "--store":
                store = value
            if name == "--scenario":
                if scenario is not None:
                    return _fail(2, f"argument --scenario: given twice; {verb} reads one scenario at a time", verb)
                try:
                    scenario = scenario_word(value)
                except ValueError as e:
                    return _fail(2, f"argument --scenario: {e}", verb)
            if name == "--by" and value not in ("kind", "step"):
                return _fail(2, f'argument --by: invalid choice: "{value}" (choose from kind, step)', verb)
        elif a.startswith("--"):
            flags.add(a)
        elif a != verb:
            words.append(a)
        i += 1
    if "--json" not in flags:
        return _fail(2, "the stand-in prints JSON only: pass --json", verb)
    asked = sorted(set(names))
    layout = (DATA / "trace_layout").read_text(encoding="utf-8").strip() if (DATA / "trace_layout").is_file() else "fixture"
    folder = DATA / ("trace_steps" if layout == "steps" else "trace")
    if verb == "where":
        if len(words) != 1:
            return _fail(2, "where takes one run", verb)
        file = folder / "where" / f"{words[0]}.json"
        if not file.is_file():
            return _fail(1, f'the run "{words[0]}" has no traces', verb)
        block = None
        if scenario is not None:
            rows = _stored(store, words[0])
            held = sorted({n for n in map(_scenario, rows) if n is not None})
            if not held:
                return _fail(1, f"the run {words[0]} has no scenarios: none of its conversations was stored with a scenario value, "
                                "so --scenario has nothing to choose", verb)
            if scenario not in held:
                return _fail(1, f"the run {words[0]} has no scenario {scenario}; its scenarios are {_listed(held)}", verb)
            if [n for n in asked if n not in _held(rows, scenario)]:
                return _fail(1, f"--timings-of names a conversation that is not one of the scenario {scenario} of the run {words[0]}", verb)
            block = {"name": scenario, "rows": sum(1 for r in rows if _scenario(r) == scenario), "run_rows": len(rows)}
        # In the fixture's layout, timings asked by name are added when the stand-in holds every
        # one of them; with any it does not hold, the document is printed as found.
        found = _timings(words[0], asked) if layout != "steps" and asked else None
        if block is None and found is None and (layout != "steps" or not ("--timings" in flags or asked)):
            sys.stdout.write(file.read_text(encoding="utf-8"))
            return 0
        doc = json.loads(file.read_text(encoding="utf-8"))
        if block is not None:
            doc = _after(doc, "scenario", block, "run")
        if found is not None and found["items"]:
            doc = _with(doc, "timings", found, "cannot_say")
        if layout == "steps" and ("--timings" in flags or asked):
            timings = _timings(words[0], asked)
            if timings is None:
                return _fail(1, f"--timings-of names a conversation that is not one of the run {words[0]}", verb)
            doc = _with(doc, "timings", timings, "cannot_say")
        sys.stdout.write(json.dumps(doc, indent=2, allow_nan=False) + "\n")
        return 0
    if len(words) != 2:
        return _fail(2, "compare takes two runs", verb)
    file = folder / "compare" / f"{words[0]}__{words[1]}.json"
    if not file.is_file():
        return _fail(1, f'no comparison of "{words[0]}" and "{words[1]}" can be made: no traces', verb)
    block = None
    if scenario is not None:
        sides = [_stored(store, run) for run in words]
        held = [sorted({n for n in map(_scenario, rows) if n is not None}) for rows in sides]
        if scenario not in held[0] and scenario not in held[1]:
            return _fail(1, f"the runs {words[0]} and {words[1]} have no scenario {scenario}; their scenarios are "
                            f"{_listed(sorted(set(held[0]) | set(held[1])) or ['none'])}", verb)
        for mine, other, names_held in ((words[0], words[1], held[0]), (words[1], words[0], held[1])):
            if scenario not in names_held:
                return _fail(1, f"the run {mine} has no scenario {scenario}, which {other} has; {mine}'s scenarios are "
                                f"{_listed(names_held or ['none'])}", verb)
        if [n for n in asked if n not in _held(sides[0], scenario) | _held(sides[1], scenario)]:
            return _fail(1, f"--timings-of names a conversation that is not one of the scenario {scenario} of {words[0]} (before) "
                            f"or of {words[1]} (after)", verb)
        block = {"name": scenario, **{side: {"rows": sum(1 for r in rows if _scenario(r) == scenario), "run_rows": len(rows)}
                                      for side, rows in zip(("a", "b"), sides, strict=True)}}
    pair = (_timings(words[0], asked, words[1]), _timings(words[1], asked, words[0])) if layout != "steps" and asked else (None, None)
    found_pair = pair if None not in pair and (pair[0]["items"] or pair[1]["items"]) else None
    if block is None and found_pair is None and (layout != "steps" or not ("--timings" in flags or asked)):
        sys.stdout.write(file.read_text(encoding="utf-8"))
        return 0
    doc = json.loads(file.read_text(encoding="utf-8"))
    if block is not None:
        doc = _after(doc, "scenario", block, "runs")
    if found_pair is not None:
        doc = _with(doc, "timings", {"a": found_pair[0], "b": found_pair[1]}, "cannot_say")
    if layout == "steps" and ("--timings" in flags or asked):
        a, b = _timings(words[0], asked, words[1]), _timings(words[1], asked, words[0])
        if a is None or b is None:
            return _fail(1, f"--timings-of names a conversation that is not one of {words[0]} (before) or of {words[1]} (after)", verb)
        doc = _with(doc, "timings", {"a": a, "b": b}, "cannot_say")
    sys.stdout.write(json.dumps(doc, indent=2, allow_nan=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
