"""The one stand-in for the `poisson-prove` command that the action loop's three test folders
share: F15's (`tests/f15_fix/`), F16's (`tests/f16_experiment/`) and F17's (`tests/f17_pinned/`).
It runs no model, reads no key and spends nothing.

Every verb but `sweep` is the loader's own stand-in's (`tests/contract/standins/prove_cli.py`),
`sweep` is answered here, and everything a build sees of it is done here once, the same for
the three folders:

- the options it takes (Prove at 00daf79: `--store`, `--json`, `--dry-run`, `--yes`,
  `--max-cost`, `--max-mde`, `--pair-with`, `--replicates`, `--name`), and `--seed` (STAND-IN,
  until Prove documents its own way to fix a sweep's seed);
- which scenarios a sweep runs (STAND-IN: Prove has no option that picks scenarios): the ids on
  its command line or quoted in a file it names, in the setup's order, every scenario when none is
  found;
- a refusal, printed as Prove prints it: what goes to standard output, what goes to standard
  error, and the exit code, from one set of files, `documents/prove/` beside this one:
  `refusal_underpowered.json` (the power gate), `refusal_baseline.json` (an earlier run too
  short to pair with), `refusal_text_only.json` (a refusal that carries its number only in a
  command's text; never changes) and `run_extra.json` (what a run's document carries beyond
  today's). Each holds what Prove at 00daf79 prints; when Prove releases, the file is
  replaced by what it then prints, and the tests that wait go green with no other change;
- `--yes`: a sweep that runs needs it;
- pairing: `--pair-with` names an earlier run by its id or its name; a run not in the store is
  refused; the new run takes the earlier run's `run_salt`, so the two share their seeds;
- the cap: `--max-cost` is an amount above nothing; a run whose spend reaches it with
  conversations left stops there, prints its `sweep/1` with `stopped_by: "max_cost"` and exits 3
  (STAND-IN, as the loader's stand-in does: real Prove prints no document then);
- a person's stop: SIGINT or SIGTERM ends the run `partial`, prints the stopped document and
  exits 130; a stop that comes while the stand-in is still starting is held from its first
  statement and ends the run the same way, before any conversation; one that comes after the run's
  last conversation, or after another stop, is ignored, so what the run was is always written down;
- the store: `<store>/<run>/manifest.json`, `events.jsonl` (`planned`, `started`, one
  `progress` for each conversation, then `finished` or `interrupted`), `rows.jsonl`, and
  `entry.json`, whole or absent;
- the run's `sweep/1` document's keys and their order;
- one conversation, `sweep --try SPEC --config
  JSON|@PATH --seed N --yes --json` (Prove 0.6.0, `docs/stability.md`, "One conversation", and its
  `poisson-prove.sweep/1` table and exit codes, read at `v0.6.0`; `trial` below): the spec's
  `target`, `module:function`, imported with the spec's folder first on the import path and called
  once as `function(config, seed)`, what it prints sent to standard error; nothing stored; `ok`
  with its `try` object, or `failed` with its `call` object and exit 1; `--dry-run`, `--max-cost`,
  `--replicates`, `--max-mde`, `--salt` and `--pair-with` beside it are a wrong command line
  (exit 2, nothing on standard output), as are a `--config` that is no JSON object and, with no
  `--yes`, a standard input that is not a terminal; a spec that cannot be read and a target that
  cannot be imported are refused before the call (exit 1, nothing on standard output).

What a folder's tests script (the prices, the outcomes, how long a conversation takes, which
side the gate refuses and at what number, the system's own code a conversation runs, what each
folder writes down of a sweep) is that folder's **fixture**, a module named by
`$POISSON_PROVE_FIXTURE`: `tests/f15_fix/f15_prove.py`, `tests/f16_experiment/f16_prove.py`,
`tests/f17_pinned/f17_prove.py`. A fixture answers the questions listed under `Fixture` below and
holds no Prove behaviour of its own.
"""

from __future__ import annotations

import signal

#: A person's stop (SIGINT or SIGTERM) that came before a run set its own handler. Run as a
#: command, the stand-in takes both signals from here, before it imports or reads anything: a
#: stop sent while it is still starting is held, not lost, and the run takes it as a person's stop
#: the moment it begins. A stop that came before this point, while a launcher held the two signals
#: blocked, is taken here too, when they are unblocked. A command that runs no sweep ends by the held signal once it is done.
#: Loaded by a fixture inside another process, it leaves that process's handlers as they are.
HELD: list[int] = []
if __name__ == "__main__":
    def _hold(signum: int, _frame: object) -> None:
        HELD.append(signum)

    signal.signal(signal.SIGINT, _hold)
    signal.signal(signal.SIGTERM, _hold)
    # A launcher may have blocked the two before starting this command, so that a stop sent while
    # it started stays pending; with the handlers set, it is taken here.
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT, signal.SIGTERM})

import hashlib  # noqa: E402 - after the stop is held
import importlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from decimal import Decimal, InvalidOperation  # noqa: E402
from pathlib import Path  # noqa: E402
from types import ModuleType  # noqa: E402
from typing import Any  # noqa: E402

#: The name the shared stand-in is known by, run as a command or loaded by a fixture, so that a
#: fixture reaches the one that is running.
NAME = "action_loop_prove_cli"
sys.modules.setdefault(NAME, sys.modules[__name__])
HERE = Path(__file__).resolve().parent
#: The loader's own stand-in, which answers every verb but `sweep`.
LOADER = HERE.parent / "contract" / "standins" / "prove_cli.py"
FIXTURE = "POISSON_PROVE_FIXTURE"
#: Prove's documents as it prints them today:
#: `documents/prove/` beside this file, or the folder this variable names (a private copy of the
#: files as they will read after a release, kept outside the repo, proves a waiting test's logic).
DOCUMENTS = "POISSON_PROVE_DOCUMENTS"
SCHEMA = "poisson-prove.sweep/1"
TAKES = {"--store", "--max-cost", "--name", "--pair-with", "--replicates", "--event", "--fail-on", "--method", "--q",
         "--target", "--note", "--backend", "--salt", "--max-rollouts", "--max-mde", "--seed", "--try", "--config"}
#: What Prove 0.6.0 takes in no one-conversation call (`sweep --try`): its parser has no such
#: option there, so each is "unrecognized" (exit 2), and `--dry-run` has a sentence of its own.
NOT_WITH_TRY = ("--max-cost", "--replicates", "--max-mde", "--salt", "--pair-with")
NO_YES = "this sweep spends, and nobody is at the keyboard to agree; pass --yes"


def load(name: str, path: str | Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_loader: ModuleType | None = None


def loader() -> ModuleType:
    """The loader's stand-in, loaded once, under a name of its own."""
    global _loader
    if _loader is None:
        _loader = load("loader_prove_cli", LOADER)
    return _loader


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def options(argv: list[str]) -> tuple[dict[str, str | bool], list[str]]:
    """Options and bare words. `--name=value` and `--name value` are both read."""
    opts: dict[str, str | bool] = {}
    words: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--") and "=" in a:
            k, _, v = a.partition("=")
            opts[k] = v
        elif a in TAKES and i + 1 < len(argv):
            opts[a] = argv[i + 1]
            i += 1
        elif a.startswith("--"):
            opts[a] = True
        else:
            words.append(a)
        i += 1
    return opts, words


def value(opts: dict[str, str | bool], name: str) -> str | None:
    """An option's value, or None when it is absent or given with no value."""
    held = opts.get(name)
    return held if isinstance(held, str) else None


def config_hash(scenario: str) -> str:
    return loader().config_hash(scenario)


def files_named(argv: list[str], store: str) -> dict[str, str]:
    """Every file the command line names, but the store, with its text, by its absolute path: an
    argument, or a part of one split at `=`, that is a file under 1 MB. A path is read against the
    working folder, as the real command would read it."""
    found: dict[str, str] = {}
    for a in argv:
        for part in dict.fromkeys((a, a.partition("=")[2], *a.split("="))):
            if not part or part == store or part.startswith("--"):
                continue
            path = Path(part)
            try:
                if path.is_file() and path.stat().st_size < 1_000_000:
                    found.setdefault(str(path.resolve()), path.read_text(encoding="utf-8", errors="replace"))
            except (OSError, ValueError):
                pass
    return found


def known_scenarios() -> list[str]:
    return json.loads((loader().DATA / "scenarios.json").read_text())


# ---------------------------------------------------------------- Prove's documents

def documents() -> Path:
    return Path(os.environ.get(DOCUMENTS) or HERE / "documents" / "prove")


def fill(template: str, **values: object) -> str:
    for key, held in values.items():
        template = template.replace(f"@{key.upper()}@", str(held))
    return template


def document(name: str, **values: object) -> Any:
    """One of Prove's documents as the file holds it, `@KEY@` filled in. A refusal's file holds
    `{stdout, stderr, exit}`: what Prove prints today, until its release replaces the file."""
    return json.loads(fill((documents() / name).read_text(encoding="utf-8"), **values))


# ---------------------------------------------------------------- which scenarios a sweep runs

def scenarios(sweep: "Sweep") -> list[str]:
    """STAND-IN (real Prove has no option that picks scenarios). One rule for the three
    folders: every scenario id on the command line (an argument of its own, in a comma list or a
    `name=value` pair), or quoted in the text of a file the command line names (a sweep file, or
    the Prove run spec the lab writes into the job's folder), in the setup's order. With none
    found, every scenario of the setup."""
    known = known_scenarios()
    found: set[str] = set()
    for a in sweep.argv:
        found |= {part for part in a.replace("=", ",").split(",") if part in known}
    for text in sweep.files.values():
        found |= {one for one in known if f'"{one}"' in text or f"'{one}'" in text}
    return [one for one in known if one in found] or list(known)


# ---------------------------------------------------------------- one sweep

@dataclass
class Sweep:
    """What one `sweep` was asked, and what came of it. A fixture reads it and writes it down."""

    argv: list[str]
    opts: dict[str, str | bool]
    words: list[str]
    store: Path
    cwd: str
    tool: str = "poisson-prove"
    at: str = field(default_factory=stamp)
    dry: bool = False
    files: dict[str, str] = field(default_factory=dict)
    scenarios: list[str] = field(default_factory=list)
    replicates: int = 0
    seed: int | None = None
    name: str | None = None
    cap: str | None = None
    cap_value: Decimal | None = None
    pair_with: str | None = None            # as the command line gave it
    paired: str | None = None               # the earlier run's id
    end: str | None = None                  # dry, refused, no_yes, no_pair, bad_command, refused_run, done, stopped, interrupted,
    #                                         tried, failed (a one-conversation call)
    printed: str = ""
    stderr: str = ""
    exit: int | None = None
    run_id: str | None = None
    run_name: str | None = None
    folder: Path | None = None
    created: str | None = None
    salt: str | None = None
    total: int = 0
    done: int = 0
    errored: int = 0
    spent: Decimal = Decimal(0)
    stop: str | None = None
    status: str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    began_ns: int | None = None
    ended_ns: int | None = None
    conversations: list[dict[str, Any]] = field(default_factory=list)
    mine: dict[str, Any] = field(default_factory=dict)  # the fixture's own notes


class Fixture:
    """What a folder's fixture answers, each from what its tests scripted. Every function takes
    the `Sweep` as it stands. The defaults here are the loader's."""

    def replicates(self, sweep: Sweep) -> int: ...                       # with no --replicates
    def refusal(self, sweep: Sweep) -> dict[str, Any] | None: ...        # {stdout, stderr, exit} or None
    def dry_document(self, sweep: Sweep) -> str: ...                     # what a dry run prints
    def before_run(self, sweep: Sweep) -> None: ...                      # not a dry run: before --yes
    def refuse_run(self, sweep: Sweep) -> str | None: ...                # an error line, exit 1
    def run_label(self, sweep: Sweep) -> str: ...                        # in the run's id
    def manifest(self, sweep: Sweep) -> dict[str, Any]: ...              # more keys of the manifest
    def planned_cost(self, sweep: Sweep) -> str | None: ...              # the `planned` event's cost
    def conversation(self, sweep: Sweep, k: int, scenario: str, replicate: int, seed: int) -> dict[str, Any]: ...
    def plan(self, sweep: Sweep) -> dict[str, Any]: ...
    def cost(self, sweep: Sweep) -> dict[str, Any]: ...
    def design(self, sweep: Sweep) -> Any: ...
    def extra(self, sweep: Sweep) -> dict[str, Any]: ...                 # keys before `next`
    def entry(self, sweep: Sweep) -> dict[str, Any]: ...                 # entry.json's own facts
    def printed(self, sweep: Sweep, doc: dict[str, Any]) -> str: ...
    def note(self, sweep: Sweep) -> None: ...                            # once, at the sweep's end


def fixture() -> ModuleType:
    path = os.environ.get(FIXTURE)
    if not path:
        raise SystemExit(f"error: {FIXTURE} names no fixture for the shared stand-in Prove")
    return load("prove_fixture", path)


def _end(fx: Any, sweep: Sweep, end: str, code: int, out: str = "", err: str = "") -> int:
    sweep.end, sweep.exit = end, code
    sweep.printed, sweep.stderr = sweep.printed or out, sweep.stderr or err
    if err:
        sys.stderr.write(err)
    if out:
        sys.stdout.write(out)
        sys.stdout.flush()
    fx.note(sweep)
    return code


def new_sweep(argv: list[str], tool: str = "poisson-prove") -> Sweep:
    opts, words = options(argv)
    store = Path(str(value(opts, "--store") or os.environ.get("POISSON_PROVE_STORE") or "prove-runs"))
    sweep = Sweep(argv=list(argv), opts=opts, words=words, store=store, cwd=os.getcwd(), tool=tool,
                  dry=bool(opts.get("--dry-run")))
    sweep.files = files_named(sweep.argv, str(store))
    sweep.name = value(opts, "--name")
    sweep.cap = value(opts, "--max-cost")
    sweep.pair_with = value(opts, "--pair-with")
    return sweep


def sweep(fx: Any, argv: list[str]) -> int:
    if "--try" in argv or any(a.startswith("--try=") for a in argv):
        return trial(fx, argv)
    s = new_sweep(argv)
    s.scenarios = scenarios(s)
    try:
        s.replicates = int(value(s.opts, "--replicates") or fx.replicates(s))
        s.seed = int(value(s.opts, "--seed")) if value(s.opts, "--seed") is not None else None
    except ValueError:
        line = "--replicates takes a whole number" if s.dry else "--replicates takes a whole number and --max-cost an amount"
        return _end(fx, s, "bad_command", 2, err=f"error: {line}\n")
    refused = fx.refusal(s)
    if refused is not None:
        out = refused["stdout"] if isinstance(refused["stdout"], str) else json.dumps(refused["stdout"], indent=2) + "\n"
        return _end(fx, s, "refused", int(refused["exit"]), out=out, err=refused.get("stderr") or "")
    if s.dry:
        return _end(fx, s, "dry", 0, out=fx.dry_document(s))
    fx.before_run(s)
    if not s.opts.get("--yes"):
        return _end(fx, s, "no_yes", 1, err=f"error: {NO_YES}\n")
    if s.pair_with is not None:
        s.paired = find_run(s.store, s.pair_with)
        if s.paired is None:
            return _end(fx, s, "no_pair", 1, err=f'error: no run "{s.pair_with}" in the store to pair with\n')
    if s.cap is not None:
        try:
            s.cap_value = Decimal(s.cap)
        except InvalidOperation:
            return _end(fx, s, "bad_command", 2, err="error: --replicates takes a whole number and --max-cost an amount\n")
        if s.cap_value <= 0:
            return _end(fx, s, "refused_run", 1, err="error: --max-cost leaves nothing to spend\n")
    line = fx.refuse_run(s)
    if line:
        return _end(fx, s, "refused_run", 1, err=f"error: {line}\n")
    return run(fx, s)


# ---------------------------------------------------------------- one conversation (Prove 0.6.0)

def _refuse_trial(fx: Any, s: Sweep, code: int, line: str, more: str = "") -> int:
    return _end(fx, s, "bad_command" if code == 2 else "refused", code, err=f"error: {line}\n{more}")


def trial(fx: Any, argv: list[str]) -> int:
    """`sweep --try SPEC --config JSON|@PATH --seed N --yes --json`: one call of the spec's target,
    stored nowhere. Its `Sweep` is marked `mine["trial"]`; the fixture writes it down (`note`) and
    may refuse it first (`refusal`)."""
    s = new_sweep(argv)
    s.mine["trial"] = True
    s.replicates = 1
    spec_path = value(s.opts, "--try") or next((w for w in s.words if w.endswith(".toml")), None)
    for flag in NOT_WITH_TRY:
        if flag in s.opts:
            return _refuse_trial(fx, s, 2, f"unrecognized arguments: {flag} {value(s.opts, flag) or ''}".rstrip(),
                                 "  next: poisson-prove --help\n")
    if s.dry:
        return _refuse_trial(fx, s, 2, "--try calls the rollout once and stores nothing; it takes no --dry-run",
                             "  next: poisson-prove sweep --try\n  next: poisson-prove sweep --help\n")
    given = value(s.opts, "--config")
    try:
        s.seed = int(value(s.opts, "--seed")) if value(s.opts, "--seed") is not None else None
    except ValueError:
        return _refuse_trial(fx, s, 2, "--seed takes a whole number")
    config: Any = None
    if given is not None:
        try:
            text = Path(given[1:]).read_text(encoding="utf-8") if given.startswith("@") else given
        except OSError:
            return _refuse_trial(fx, s, 2, f"--config {given}: the file {given[1:]} cannot be read (no such file or "
                                           "directory); --config takes a JSON object, or @PATH to read one from a file")
        try:
            config = json.loads(text)
        except ValueError:
            config = None
        if not isinstance(config, dict):
            return _refuse_trial(fx, s, 2, f"--config {given}: not a JSON object; --config takes a JSON object, or @PATH to "
                                           "read one from a file")
    if not s.opts.get("--yes") and not sys.stdin.isatty():
        return _refuse_trial(fx, s, 2, "stdin is not a terminal, so the question before the call cannot be asked; --yes "
                                       "makes the call without it")
    s.mine["config"] = config
    s.scenarios = [str(config.get("scenario"))] if isinstance(config, dict) and "scenario" in config else []
    refused = fx.refusal(s)
    if refused is not None:
        out = refused["stdout"] if isinstance(refused["stdout"], str) else json.dumps(refused["stdout"], indent=2) + "\n"
        return _end(fx, s, "refused", int(refused["exit"]), out=out, err=refused.get("stderr") or "")
    try:
        import tomllib

        spec = tomllib.loads(Path(str(spec_path)).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        return _refuse_trial(fx, s, 1, f"cannot read sweep file {spec_path}: {exc}")
    target = str(spec.get("target") or "")
    module_name, _, function_name = target.partition(":")
    folder = str(Path(str(spec_path)).resolve().parent)
    declared = list((spec.get("declare") or {}).get("outcomes") or [])
    values = ((spec.get("axes") or {}).get("scenario") or {}).get("values") or []
    in_spec = isinstance(config, dict) and set(config) == {"scenario"} and config.get("scenario") in values
    s.mine.update(target=target, spec=str(spec_path), in_spec=in_spec)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    try:
        function = getattr(importlib.import_module(module_name), function_name)
    except Exception as exc:  # noqa: BLE001 - as Prove refuses a target it cannot import
        return _refuse_trial(fx, s, 1, f'the target "{target}" could not be imported ({type(exc).__name__}: {exc})',
                             "  next: the traceback is in ~/.cache/poisson-prove/errors.log\n")
    if s.seed is None:
        s.seed = 0
    began = time.monotonic()
    printed = _Counted()
    ended, raised, episode = None, None, None
    try:
        held_out, sys.stdout = sys.stdout, printed
        try:
            episode = function(config, s.seed)
        finally:
            sys.stdout = held_out
    except KeyboardInterrupt:
        raise
    except BaseException as exc:  # noqa: BLE001 - every way the call ends is a document
        ended, raised = "raised", exc
    seconds = time.monotonic() - began
    outcome = getattr(episode, "outcome", None)
    if ended is None and not all(hasattr(episode, k) for k in ("outcome", "t", "horizon", "meta")):
        ended = "not_an_episode"
    elif ended is None and declared and outcome not in declared:
        ended = "undeclared_outcome"
    if ended is not None:
        sentence = {"raised": f"the rollout raised {type(raised).__name__}: {raised}",
                    "not_an_episode": "the rollout returned something that is not an Episode",
                    "undeclared_outcome": f'the rollout returned the outcome "{outcome}", which [declare] does not list; '
                                          f"it lists {' and '.join(sorted(declared))}"}[ended]
        s.mine.update(ended=ended, error=(f"{type(raised).__name__}: {raised}" if raised is not None else None))
        doc = {"schema": SCHEMA, "verdict": "failed", "sentence": sentence,
               "call": {"condition": config, "seed": s.seed, "in_spec": in_spec, "ended": ended,
                        "during": "call" if ended == "raised" else None,
                        "outcome": outcome if ended == "undeclared_outcome" else None, "seconds": seconds,
                        "printed": printed.lines},
               "next": [f"poisson-prove sweep --try {spec_path} --store {s.store} --config {json.dumps(json.dumps(config))} "
                        f"--seed {s.seed}"]}
        return _end(fx, s, "failed", 1, out=json.dumps(doc, indent=2) + "\n", err=f"error: {sentence}\n")
    s.mine.update(outcome=outcome, meta=episode.meta)
    s.done = 1
    doc = {"schema": SCHEMA, "verdict": "ok", "sentence": f'the rollout ran once and returned "{outcome}" in {seconds:.1f} s',
           "try": {"condition": config, "seed": s.seed, "outcome": outcome, "t": episode.t, "horizon": episode.horizon,
                   "meta": episode.meta, "seconds": seconds, "printed": printed.lines, "model_calls": None, "tokens": None,
                   "in_spec": in_spec},
           "next": [f"poisson-prove sweep --dry-run {spec_path} --store {s.store}"]}
    return _end(fx, s, "tried", 0, out=json.dumps(doc, indent=2, default=str) + "\n")


class _Counted:
    """Standard output while the rollout runs: sent to standard error, its lines counted."""

    def __init__(self) -> None:
        self.lines = 0

    def write(self, text: str) -> int:
        self.lines += text.count("\n")
        return sys.stderr.write(text)

    def flush(self) -> None:
        sys.stderr.flush()


def find_run(store: Path, named: str) -> str | None:
    """The run a name or an id names, as `--pair-with` takes it."""
    if (store / named / "manifest.json").is_file():
        return named
    for file in store.glob("*/manifest.json"):
        try:
            if json.loads(file.read_text(encoding="utf-8")).get("run_name") == named:
                return file.parent.name
        except ValueError:
            continue
    return None


def _write_manifest(fx: Any, s: Sweep) -> None:
    assert s.folder is not None
    (s.folder / "manifest.json").write_text(json.dumps({"run_id": s.run_id, "run_name": s.run_name, "created_at": s.created,
                                                        "run_salt": s.salt, "pair_with": s.paired, **fx.manifest(s)}))


def _write_entry(fx: Any, s: Sweep) -> None:
    """`entry.json`, whole or absent: a `runs` asked while it is written never reads half a file."""
    assert s.folder is not None
    # Prove 0.5.0's eleven keys, in its order; `number` is set when the list is printed.
    entry = {"number": 0, "run_id": s.run_id, "run_name": s.run_name, "status": s.status, "backend": "local",
             "target_id": "agent", "t_unit": "turns", "rows": s.done, "no_outcome": s.errored, "created_at": s.created,
             "poisson_prove_version": "0.5.0"}
    entry.update(fx.entry(s))
    part = s.folder / "entry.json.part"
    part.write_text(json.dumps(entry, indent=2), encoding="utf-8")
    os.replace(part, s.folder / "entry.json")


def _hear_no_more() -> None:
    """The conversations are over, and what is left is to write the run down."""
    for one in (signal.SIGINT, signal.SIGTERM):
        signal.signal(one, signal.SIG_IGN)


def make_run(fx: Any, s: Sweep) -> dict[str, Any]:
    """Run the sweep's conversations into the store and return its `sweep/1` document, or the
    stopped document of a person's stop (`s.end` says which). Nothing is printed here."""
    s.total = len(s.scenarios) * s.replicates
    s.began_ns = time.time_ns()
    s.store.mkdir(parents=True, exist_ok=True)
    n = len([p for p in s.store.iterdir() if p.is_dir()]) + 1
    s.run_id = f"prove-run-{fx.run_label(s)}-{n}-{os.urandom(2).hex()}"
    s.run_name = s.name or f"run-{n}"
    s.folder = s.store / s.run_id
    s.folder.mkdir()
    s.created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    s.salt = os.urandom(8).hex()
    if s.paired:
        earlier = json.loads((s.store / s.paired / "manifest.json").read_text(encoding="utf-8"))
        s.salt = earlier.get("run_salt") or s.salt
    _write_manifest(fx, s)
    events = s.folder / "events.jsonl"

    def event(kind: str, detail: dict[str, Any]) -> str:
        at = stamp()
        with open(events, "a", encoding="utf-8") as f:
            f.write(json.dumps({"schema": "poisson.run-event/1", "at": at, "kind": kind, "detail": detail}) + "\n")
        return at

    cost = fx.planned_cost(s)
    event("planned", {"run_id": s.run_id, "rollouts": s.total, "backend": "local", **({"cost": cost} if cost is not None else {})})
    s.started_at = event("started", {"run_id": s.run_id})

    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    rows = s.folder / "rows.jsonl"
    try:
        signal.signal(signal.SIGINT, interrupted)
        signal.signal(signal.SIGTERM, interrupted)
        if HELD:
            # a stop that came while the stand-in was starting: the run ends as it would had it
            # come once the run had begun, before any conversation
            HELD.clear()
            raise KeyboardInterrupt
        k = 0
        for scenario in s.scenarios:
            for replicate in range(s.replicates):
                k += 1
                seed = s.seed if s.seed is not None else 101 + replicate
                one = fx.conversation(s, k, scenario, replicate, seed)
                row = {"run_id": s.run_id, "config_hash": config_hash(scenario), "config": {"scenario": scenario}, "seed": seed,
                       "replicate_index": replicate, "outcome": one["outcome"], "t": one["t"], "horizon": one["horizon"],
                       "confidence": None, "meta": one["meta"], "error": one["error"], "wall_time": one["wall_time"],
                       "backend_meta": {}, "case_id": None}
                with open(rows, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                s.done += 1
                s.errored += 1 if one["error"] else 0
                s.spent += one["price"] if one["price"] is not None else Decimal(0)
                event("progress", {"done": s.done, "kept": s.done - s.errored, "errored": s.errored, "total": s.total})
                if s.cap_value is not None and s.spent >= s.cap_value and s.done < s.total:
                    s.stop = "max_cost"
                    break
            if s.stop:
                break
        _hear_no_more()
    except KeyboardInterrupt:
        _hear_no_more()
        s.ended_at = event("interrupted", {"kept": s.done - s.errored, "status": "partial"})
        s.status, s.end, s.ended_ns = "partial", "interrupted", time.time_ns()
        _write_entry(fx, s)
        _write_manifest(fx, s)
        return {"schema": SCHEMA, "verdict": "stopped",
                "sentence": f'interrupted: {s.done} of {s.total} rollouts kept in run "{s.run_name}" (partial)',
                "next": [f"poisson-prove sweep --resume {s.run_id}"]}
    s.status = "partial" if s.stop else "complete"
    s.ended_at = event("finished", {"status": s.status, "kept": s.done - s.errored, **({"why": s.stop} if s.stop else {})})
    s.end, s.ended_ns = ("stopped" if s.stop else "done"), time.time_ns()
    _write_entry(fx, s)
    _write_manifest(fx, s)
    return {"schema": SCHEMA, "verdict": "stopped" if s.stop else "done", "sentence": f"{s.done} of {s.total} rollouts ran.",
            "run_id": s.run_id, "run_name": s.run_name, "plan": fx.plan(s), "cost": fx.cost(s), "design_mde": fx.design(s),
            "status": s.status, "rows": s.done, "with_outcome": s.done - s.errored, "no_outcome": s.errored, "timed_out": 0,
            "wall_time_s": 0.0, "stopped_by": s.stop, **fx.extra(s), "next": []}


def run(fx: Any, s: Sweep) -> int:
    doc = make_run(fx, s)
    if s.end == "interrupted":
        return _end(fx, s, "interrupted", 130, out=json.dumps(doc, indent=2) + "\n")
    return _end(fx, s, s.end or "done", 3 if s.stop else 0, out=fx.printed(s, doc))


def main(argv: list[str], fx: Any | None = None) -> int:
    argv = list(argv)
    rest = list(argv)
    lead: list[str] = []
    while rest and rest[0].startswith("--"):          # --store PATH may come before the verb
        lead.append(rest.pop(0))
        if lead[-1] == "--store" and rest:
            lead.append(rest.pop(0))
    if rest and rest[0] == "sweep":
        loader()._record("poisson-prove")
        return sweep(fx or fixture(), lead + rest[1:])
    return loader().main(argv)


if __name__ == "__main__":
    code = main(sys.argv[1:])
    if HELD:
        # a stop that no run took ends the command by its own signal, as it would have where it came
        signal.signal(HELD[0], signal.SIG_DFL)
        os.kill(os.getpid(), HELD[0])
    sys.exit(code)
