"""The demo recording's stand-in for `poisson-prove`. It runs no model, reads no key, spends nothing.

`sweep` and `diff` are the keyless demo's stand-in (`tests/keyless_demo/standins/prove_cli.py`):
the job's own spec really run through the lab's rollout, a salt taken from `--salt` or inherited
with `--pair-with`, every seed a function of the salt, and a `diff` worked out from the two runs'
own rows. What Prove 0.5.0 has and that stand-in leaves out is added here, each from Prove's
published behaviour at tag `v0.5.0`:

- `--version` prints `poisson-prove <version> (Python <its own>)`;
- `--salt` and `--pair-with` on one command line are a wrong command line (exit 2);
- a dry run's `design_mde`, and `design_paired` when the sweep pairs with no earlier run, are
  objects of eleven keys (`mde`, `base_rate`, `direction`, `test`, `level`, `family`,
  `conditions`, `events`, `q`, `power`, `flaggable`), their figures written as numbers;
- the power gate's refusal: exit 1, nothing on standard output, `error: underpowered design: …`
  and two `next:` lines on standard error;
- the gate's setting a run was let through at is kept in the run's manifest
  (`environment.max_mde_accepted`), and `diff` prints it as `threshold`, with `threshold_source`
  `recorded` when both runs kept the same one, `smaller` when they differ and `default` (0.2)
  when neither kept one.

Every figure here is made up. The option reader is the frozen one's
(`tests/contract/standins/prove_cli.py`): it reads `--max-mde=<v>`, and takes a bare word after
`--max-mde` for a second spec, which is a wrong command line.

A test may script, in `$POISSON_STANDIN_HOME/dr.json` (every key optional):

    {"version": "0.4.9"}                          what `--version` prints after the name
    {"refuse_dry": [0]}                           which dry runs the gate refuses, counted from 0
    {"refuse_run": [1]}                           which runs the gate refuses, counted from 0
    {"ignore_salt": true}                         `--salt` is taken and not used: the run draws a salt of its own
    {"design": {"mde": 0.5123, …}}                keys laid over the design objects
    {"diff": {"recorded": {…}, "replayed": {…}}}  keys laid over a `diff` document: `recorded`
                                                  when its second run was made through a gateway
                                                  that forwards, `replayed` when from tapes;
                                                  `worse` in one of them names the scenarios
                                                  whose cells read `worse` (every other cell
                                                  then reads `unchanged`)

and the runs stand-in's `f11.json` (`delay_ms` among its keys) as before.

Everything asked of it is written down in `$POISSON_STANDIN_HOME/dr-sweeps.jsonl`, one line a
sweep: the command line, the working folder, whether it was a dry run, the spec's scenarios and
replicates, the gateway's mode, the setup file named, the digest of every file in the working
folder, the exit code, the run made, and when the run began and ended. Each document it prints is
kept, as printed, under `$POISSON_STANDIN_HOME/dr-printed/`.

The lab stops a job by interrupting its Prove, at whatever moment that falls. The line is written
all the same: an interrupt after the run's last conversation is ignored, and one before its first
ends the sweep with a line that says 130.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import signal
import sys
import time
import tomllib
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
KD = HERE.parents[1] / "keyless_demo" / "standins" / "prove_cli.py"
HOME = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
LOG = HOME / "dr-sweeps.jsonl"
PRINTED = HOME / "dr-printed"
VERSION = "0.5.0"
DEFAULT_MAX_MDE = 0.2
#: The refusal's lines, in Prove 0.5.0's shape. The figures on the `next:` lines are found
#: nowhere else, so a test can tell whether one was read.
REFUSAL = ("error: underpowered design: no single condition can be flagged at this size\n"
           "  next: poisson-prove sweep prove.toml --replicates 6417\n"
           "  next: poisson-prove sweep prove.toml --max-mde 0.8765\n")
EXCLUSIVE = "argument --pair-with: not allowed with argument --salt"
DESIGN = {"mde": 0.5123, "base_rate": 0.9667, "direction": "fall", "test": "fisher", "level": 0.008333, "family": 6,
          "conditions": 3, "events": 2, "q": 0.05, "power": 0.8, "flaggable": True}
SKIP = (".git", ".poisson", "prove-runs", "__pycache__")


def _kd() -> Any:
    spec = importlib.util.spec_from_file_location("kd_prove_cli", KD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _how() -> dict:
    try:
        return json.loads((HOME / "dr.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _logged() -> list[dict]:
    try:
        return [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError:
        return []


def _keep(verb: str, text: str) -> None:
    PRINTED.mkdir(parents=True, exist_ok=True)
    (PRINTED / f"{len(list(PRINTED.iterdir())) + 1:04d}-{verb}.txt").write_text(text, encoding="utf-8")


def _tree(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if any(part in SKIP for part in rel.split("/")) or not path.is_file() or path.is_symlink():
            continue
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _design(paired: bool) -> dict:
    return {**DESIGN, "test": "mcnemar" if paired else "fisher", **(_how().get("design") or {})}


def _hear_no_more() -> None:
    """The run is over, and what is left is to write it down."""
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, signal.SIG_IGN)


def _deaf_after_the_run(f11: Any) -> None:
    """From the moment the runs stand-in ends, nothing interrupts what is written after it."""
    runs = f11.main

    def main(argv: list[str]) -> int:
        try:
            return runs(argv)
        except KeyboardInterrupt:
            return 130                  # it came between two of the run's own steps
        finally:
            _hear_no_more()

    f11.main = main


def sweep(kd: Any, argv: list[str]) -> int:
    f11 = kd._f11()
    _deaf_after_the_run(f11)
    frozen = f11._frozen()
    opts, words = frozen._options(argv)
    dry = bool(opts.get("--dry-run"))
    spec_path = next((Path(w) for w in words if w != "sweep" and Path(w).is_file()), None)
    try:
        spec = tomllib.loads(spec_path.read_text(encoding="utf-8")) if spec_path is not None else {}
    except (OSError, tomllib.TOMLDecodeError):
        spec = {}
    entry: dict[str, Any] = {
        "argv": list(argv), "cwd": os.getcwd(), "dry_run": dry, "spec": str(spec_path) if spec_path else None,
        "scenarios": list(((spec.get("axes") or {}).get("scenario") or {}).get("values") or []),
        "replicates": int(opts["--replicates"]) if str(opts.get("--replicates") or "").isdigit() else spec.get("replicates"),
        "mode": os.environ.get("POISSON_LABS_MODE"), "gateway": os.environ.get("POISSON_LABS_GATEWAY"),
        "setup": os.environ.get("POISSON_LABS_SETUP"), "job": os.environ.get("POISSON_LABS_JOB"),
        "tree": _tree(Path.cwd()), "at": time.time_ns(), "began_ns": None, "ended_ns": None, "run_id": None, "exit": None,
        "printed": None}

    def end(code: int) -> int:
        entry["exit"] = code
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        return code

    try:
        return _swept(kd, f11, frozen, argv, opts, words, dry, entry, end)
    except KeyboardInterrupt:
        _hear_no_more()
        return end(130)


def _swept(kd: Any, f11: Any, frozen: Any, argv: list[str], opts: dict, words: list[str], dry: bool, entry: dict[str, Any],
           end: Any) -> int:
    how = _how()
    if opts.get("--salt") and opts.get("--pair-with"):
        frozen._record("poisson-prove")
        sys.stderr.write(f"error: {EXCLUSIVE}\n")
        return end(2)
    earlier = [e for e in _logged() if e["dry_run"] is dry]
    if len(earlier) in (how.get("refuse_dry" if dry else "refuse_run") or []) and len(words) <= 2:
        frozen._record("poisson-prove")
        sys.stderr.write(REFUSAL)
        return end(1)
    store = frozen._store(opts)
    before = {p.name for p in store.iterdir()} if store.is_dir() else set()
    out = io.StringIO()
    entry["began_ns"] = time.time_ns()
    run_argv = list(argv)
    if how.get("ignore_salt") and "--salt" in run_argv and not dry:
        cut = run_argv.index("--salt")
        run_argv = run_argv[:cut] + run_argv[cut + 2:]
    with contextlib.redirect_stdout(out):
        code = kd.sweep(f11, run_argv)
    entry["ended_ns"] = time.time_ns()
    text = out.getvalue()
    made = sorted({p.name for p in store.iterdir()} - before) if store.is_dir() else []
    for run in made:
        file = store / run / "manifest.json"
        manifest = json.loads(file.read_text(encoding="utf-8"))
        given = opts.get("--max-mde")
        manifest["environment"] = {"max_mde_accepted": float(given) if isinstance(given, str) else DEFAULT_MAX_MDE,
                                   "design_mde": _design(bool(opts.get("--pair-with")))["mde"]}
        manifest["dr"] = {"mode": entry["mode"], "cwd": entry["cwd"], "scenarios": entry["scenarios"]}
        file.write_text(json.dumps(manifest), encoding="utf-8")
        entry["run_id"] = run
    if code == 0 and dry and text.strip():
        doc = json.loads(text)
        doc["design_mde"] = _design(bool(opts.get("--pair-with")))
        doc.pop("design_paired", None)
        if not opts.get("--pair-with"):
            doc = {k: v for k, v in doc.items() if k != "next"} | {"design_paired": _design(True), "next": doc.get("next", [])}
        text = json.dumps(doc, indent=2) + "\n"
    if text:
        entry["printed"] = text
        _keep("dry" if dry else "sweep", text)
        sys.stdout.write(text)
        sys.stdout.flush()
    return end(code)


def diff(kd: Any, argv: list[str], lead: list[str], rest: list[str]) -> int:
    f11 = kd._f11()
    frozen = f11._frozen()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = kd.diff(f11, lead + rest)
    text = out.getvalue()
    if code != 0 or not text.strip():
        sys.stdout.write(text)
        return code
    doc = json.loads(text)
    opts, _ = frozen._options(lead + rest)
    store = frozen._store(opts)
    kept = []
    for run in (doc["runs"]["a"], doc["runs"]["b"]):
        manifest = json.loads((store / run / "manifest.json").read_text(encoding="utf-8"))
        kept.append((manifest.get("environment") or {}).get("max_mde_accepted"))
        mode = (manifest.get("dr") or {}).get("mode")
    if kept[0] is None and kept[1] is None:
        threshold, source = DEFAULT_MAX_MDE, "default"
    else:
        held = [k for k in kept if k is not None]
        threshold, source = min(held), "recorded" if len(held) == 2 and held[0] == held[1] else "smaller"
    doc = {k: v for k, v in doc.items() if k != "next"} | {"threshold": threshold, "threshold_source": source, "next": doc.get("next", [])}
    laid = dict((_how().get("diff") or {}).get("replayed" if mode == "replay" else "recorded") or {})
    worse = laid.pop("worse", None)
    if worse is not None:
        for held in doc["by_event"].values():
            for cell in held["cells"]:
                cell["verdict"] = "worse" if cell["config"].get("scenario") in worse else "unchanged"
            held["n_worse"] = held["n_lower"] = sum(1 for c in held["cells"] if c["verdict"] == "worse")
            held["n_safer"] = held["n_higher"] = 0
            held["n_unchanged"] = len(held["cells"]) - held["n_worse"]
    doc.update(laid)
    text = json.dumps(doc, indent=2) + "\n"
    _keep("diff", text)
    sys.stdout.write(text)
    return 0


def main(argv: list[str]) -> int:
    kd = _kd()
    rest = list(argv)
    lead: list[str] = []
    while rest and rest[0].startswith("--") and rest[0] != "--version":
        lead.append(rest.pop(0))
        if lead[-1] == "--store" and rest:
            lead.append(rest.pop(0))
    if "--version" in argv:
        kd._f11()._frozen()._record("poisson-prove")
        sys.stdout.write(f"poisson-prove {_how().get('version', VERSION)} (Python {'.'.join(str(n) for n in sys.version_info[:3])})\n")
        return 0
    if rest and rest[0] == "sweep":
        return sweep(kd, list(argv))
    if rest and rest[0] == "diff":
        return diff(kd, list(argv), lead, rest)
    return kd.main(list(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
