"""The look's tests' own `poisson-prove`: this folder's stand-in (`../prove_cli.py`), with what the
look's tests need to see and script round it. It runs no model, reads no key, spends nothing.

`$KD_LOOK_CONTROL` names a folder of the test's:

- while a file `hold` is there, a sweep (a dry run too) waits before it does anything, having
  first left a file `arrived-<n>`: a test looks at the look's temporary folder while it waits;
- `look.json` scripts a dry run's document, each key optional: `{"price_per_rollout": 0.04}` gives
  the `cost` object a price, as a spec that declares `[cost]` would (STAND-IN: the lab writes none
  on a repo nothing ever ran on); `{"no_limit": true}` leaves `design_mde` null; `{"garbage":
  true}` prints what is no document; `{"check_import": true}` makes the dry run import the
  spec's target first, in a process of its own, as Prove's own dry run does (Prove at 00daf79,
  `core/_ops.py`, `_checked_import`: the target is imported and never called; a target that
  cannot be imported is refused, exit 1), leaving a file `checked-import` when it passed;
- every dry-run document is kept, as printed, in `printed/<n>-dry.json`, and every command line
  in `prove.jsonl`.

`check` is answered here, since the loader that lays the base stand-in's own `check` document is
not part of the look's world: a `check/1` as Prove prints it, `failed` with exit 4 when the
stand-in's `diff` for the same two runs ended `worse`, and `passed` with exit 0 otherwise.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "prove_cli.py"
CONTROL = Path(os.environ.get("KD_LOOK_CONTROL", "."))


def _script() -> dict:
    try:
        return json.loads((CONTROL / "look.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


CHECK = ("import importlib, sys\nsys.path.insert(0, sys.argv[1])\n"
         "getattr(importlib.import_module(sys.argv[2]), sys.argv[3])\n")


def check_import(argv: list[str]) -> str | None:
    """Import the spec's target as Prove's dry run does. Gives the refusal's line, or `None`."""
    spec = next((Path(a) for a in argv if not a.startswith("--") and a.endswith(".toml") and Path(a).is_file()), None)
    if spec is None:
        return None
    module, _, attr = str(tomllib.loads(spec.read_text(encoding="utf-8")).get("target", "")).partition(":")
    done = subprocess.run([sys.executable, "-B", "-c", CHECK, str(spec.resolve().parent), module, attr], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=120)
    if done.returncode == 0:
        (CONTROL / "checked-import").write_text(module, encoding="utf-8")
        return None
    last = [line for line in done.stderr.splitlines() if line.strip()]
    return f'the target "{module}:{attr}" could not be imported: {last[-1] if last else "its import ended the process"}'


def check(argv: list[str]) -> int:
    runs = [a for a in argv[argv.index("check") + 1:] if not a.startswith("--")][:2]
    home = Path(os.environ.get("POISSON_STANDIN_HOME", "."))
    diffs = sorted((home / "printed").glob("*-diff.txt")) if (home / "printed").is_dir() else []
    if not any(one == "--event" or one.startswith("--event=") for one in argv):
        sys.stderr.write("error: check needs --event NAME\n")
        return 1
    if not diffs or len(runs) != 2:
        sys.stderr.write("error: no comparison of these two runs\n")
        return 1
    diff = json.loads(diffs[-1].read_text(encoding="utf-8"))
    failed = diff["verdict"] == "worse"
    # Prove's `check/1`: the gate's head, then the comparison's own body.
    body = {k: v for k, v in diff.items() if k not in ("schema", "verdict", "sentence", "left_out", "omnibus", "tree", "next")}
    doc = {"schema": "poisson-prove.check/1", "verdict": "failed" if failed else "passed", "sentence": diff["sentence"],
           "passed": not failed, "fail_on": "worse", **body, "next": []}
    sys.stdout.write(json.dumps(doc, indent=2) + "\n")
    return 4 if failed else 0


def main(argv: list[str]) -> int:
    with open(CONTROL / "prove.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "pid": os.getpid()}) + "\n")
    sweep = "sweep" in argv
    dry = sweep and "--dry-run" in argv
    if sweep:
        n = len(list(CONTROL.glob("arrived-*"))) + 1
        (CONTROL / f"arrived-{n}").write_text(str(os.getpid()), encoding="utf-8")
        while (CONTROL / "hold").exists():
            time.sleep(0.05)
    if "check" in argv and not sweep:
        return check(argv)
    spec = importlib.util.spec_from_file_location("kd_prove_cli", BASE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not dry:
        return module.main(argv)
    how = _script()
    if how.get("check_import"):
        refused = check_import(argv)
        if refused is not None:
            sys.stderr.write(f"error: {refused}\n")
            return 1
    if how.get("garbage"):
        sys.stdout.write("this is no document\n")
        return 0
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = module.main(argv)
    text = printed.getvalue()
    if code == 0 and text.strip():
        doc = json.loads(text)
        rollouts = int(doc["plan"]["rollouts"])
        if "price_per_rollout" in how:
            per = float(how["price_per_rollout"])
            doc["cost"] = {"compute_usd": 0.0, "agent_usd_per_rollout": per, "agent_usd": round(per * rollouts, 6),
                           "agent_basis": "spec", "total_usd": round(per * rollouts, 6), "cap_usd": None}
            doc["plan"]["cost"] = "about $%.2f" % (per * rollouts)
        if how.get("no_limit"):
            doc["design_mde"] = None
        text = json.dumps(doc, indent=2) + "\n"
        folder = CONTROL / "printed"
        folder.mkdir(exist_ok=True)
        (folder / f"{len(list(folder.iterdir())) + 1:04d}-dry.json").write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
