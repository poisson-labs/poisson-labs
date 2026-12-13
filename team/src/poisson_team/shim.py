"""The Prove shim: `/opt/poisson/bin/poisson-prove`.

The lab's local server runs `poisson-prove` by name, in the system's folder. The shim reads
`/data/envs/index.json` (`{"schema": "poisson.team.envs/1", "systems": [{"folder", "slug",
"env"}]}`), finds the system whose folder holds the working directory, and runs that
environment's `poisson-prove` with the same arguments, standard input and output. Outside any
system's folder it runs the lab environment's. So the local server is used exactly as built.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

SCHEMA = "poisson.team.envs/1"


def _inside(folder: str, here: str) -> bool:
    return here == folder or here.startswith(folder.rstrip(os.sep) + os.sep)


def pick(data: Path, here: str) -> str | None:
    """The environment of the system whose folder holds `here`: the deepest such folder."""
    try:
        index = json.loads((data / "envs" / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(index, dict) or index.get("schema") != SCHEMA:
        return None
    real = os.path.realpath(here)
    best: tuple[int, str] | None = None
    for row in index.get("systems") or []:
        if not isinstance(row, dict) or not isinstance(row.get("folder"), str) or not isinstance(row.get("env"), str):
            continue
        folder = os.path.realpath(row["folder"])
        if _inside(folder, real) or _inside(row["folder"], here):
            if best is None or len(folder) > best[0]:
                best = (len(folder), row["env"])
    return best[1] if best else None


def main(argv: list[str]) -> int:
    data = Path(os.environ.get("POISSON_TEAM_DATA", "/data"))
    lab = os.environ.get("POISSON_TEAM_LAB_ENV", "/opt/poisson/lab")
    env = pick(data, os.getcwd()) or lab
    program = os.path.join(env, "bin", "poisson-prove")
    if not os.access(program, os.X_OK):
        sys.stderr.write(f"poisson-prove: no Prove in {env}.\n")
        return 127
    os.execv(program, [program, *argv])
    return 127                                   # not reached


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
