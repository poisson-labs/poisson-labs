"""The runs tests' stand-in Prove (`tests/f11_runs/standins/prove_cli.py`), which writes down first
what each sweep that runs was given.

One JSON line for each sweep that is not a dry run, in the file `F22_STARTS` names: the setup file
its rollout loads and that file's digest, the folder its code is imported from, the folder it was
started in, and, when the code is an export in a job's own folder, every path of the export with
the digest of its bytes. Then the stand-in runs the sweep as it always does.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

RUNS = Path(__file__).resolve().parents[2] / "f11_runs" / "standins" / "prove_cli.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files_of(top: Path) -> dict[str, str]:
    """Every file under a folder, by its path from there: its bytes' digest, or `-> target` for a
    link."""
    held: dict[str, str] = {}
    for folder, folders, names in os.walk(top):
        for name in [*names, *[one for one in folders if os.path.islink(os.path.join(folder, one))]]:
            path = Path(folder, name)
            held[path.relative_to(top).as_posix()] = f"-> {os.readlink(path)}" if path.is_symlink() else sha256(path)
    return held


def given(spec: Path) -> tuple[Path, Path]:
    """The setup file and the code folder a job's `rollout.py` names, both written in it as
    literals."""
    for node in ast.walk(ast.parse((spec.parent / "rollout.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "build_rollout":
            code = next(word.value for word in node.keywords if word.arg == "repo")
            return Path(ast.literal_eval(node.args[0])), Path(ast.literal_eval(code))
    raise SystemExit("the job's rollout.py names no setup file")


def write_down(argv: list[str]) -> None:
    spec = next(Path(word) for word in argv if word.endswith("prove.toml"))
    setup, code = given(spec)
    job = Path(os.path.realpath(spec.parent.parent))
    inside = Path(os.path.realpath(code))
    export = None
    if job in inside.parents:
        export = job / inside.relative_to(job).parts[0]
    line = {"job": job.name, "setup": os.path.realpath(setup), "setup_sha256": sha256(setup), "code": str(inside),
            "cwd": os.path.realpath(os.getcwd()), "export": None if export is None else str(export),
            "files": None if export is None else files_of(export)}
    with open(os.environ["F22_STARTS"], "a", encoding="utf-8") as out:
        out.write(json.dumps(line) + "\n")


def main(argv: list[str]) -> int:
    if "sweep" in argv and "--dry-run" not in argv:
        write_down(argv)
    # The size of drop a fix check or an experiment must be able to see is Prove's to size a sweep
    # by; the runs tests' stand-in runs every sweep it is given and does not take the words.
    while "--max-mde" in argv:
        at = argv.index("--max-mde")
        argv = [*argv[:at], *argv[at + 2:]]
    spec = importlib.util.spec_from_file_location("runs_prove_cli", RUNS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return int(module.main(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
