"""A system's environment: `/data/envs/<slug>/`, built with `uv`.

The image's Python; Prove and its requirements from the wheelhouse, by their hashes, offline;
then the agent's own requirements from the team's package index (through the edge's proxy,
reached only when the team listed it), read from the checkout's `uv.lock` when present, else
`requirements.txt`, else `pyproject.toml`. With none of the three the system is not registered,
and its line names the three files looked for.

It is built at registration, and again after an upgrade that moves Prove or Python. A plain
restart builds nothing: the environment's own record of what it was built with is read.
`/data/envs/index.json` names every system's folder and environment, for the shim.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from . import _common as common

SCHEMA = "poisson.team.envs/1"
BUILT = ".poisson-team-env.json"
NONE_FOUND = "it holds none of uv.lock, requirements.txt and pyproject.toml, so its own requirements cannot be installed"
LAB_ENV = Path(os.environ.get("POISSON_TEAM_LAB_ENV", "/opt/poisson/lab"))
WHEELS = Path(os.environ.get("POISSON_TEAM_WHEELS", "/opt/poisson/wheels"))
PROVE_REQUIREMENTS = Path(os.environ.get("POISSON_TEAM_PROVE_REQUIREMENTS", "/opt/poisson/prove-requirements.txt"))
PYTHON = os.environ.get("POISSON_TEAM_PYTHON", "/usr/local/bin/python3")


def _uv() -> str:
    return shutil.which("uv") or "/opt/poisson/bin/uv"


def _run(argv: list[str], cwd: str | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "UV_CACHE_DIR": os.environ.get("UV_CACHE_DIR", "/tmp/uv-cache"), "UV_PYTHON_DOWNLOADS": "never",
           "UV_NO_PROGRESS": "1"}
    return subprocess.run(argv, capture_output=True, text=True, timeout=1800, cwd=cwd, env=env, check=False)


def prove_version() -> str | None:
    """The lab environment's Prove, the one every system's environment holds."""
    done = _run([str(LAB_ENV / "bin" / "python"), "-c",
                 "import importlib.metadata as m; print(m.version('poisson-prove'))"])
    return done.stdout.strip() or None if done.returncode == 0 else None


def requirements_of(folder: Path) -> tuple[str, list[str]] | None:
    """Which file names the agent's requirements, and the requirement lines it gives."""
    if (folder / "uv.lock").is_file():
        done = _run([_uv(), "export", "--frozen", "--no-emit-project", "--no-header", "--no-hashes", "--format", "requirements-txt",
                     "--project", str(folder), "--no-dev"])
        if done.returncode != 0:
            raise RuntimeError("uv.lock could not be read: " + (done.stderr.strip().splitlines() or ["uv said nothing"])[-1])
        return "uv.lock", [ln for ln in done.stdout.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if (folder / "requirements.txt").is_file():
        lines = (folder / "requirements.txt").read_text(encoding="utf-8").splitlines()
        return "requirements.txt", [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    if (folder / "pyproject.toml").is_file():
        try:
            held = tomllib.loads((folder / "pyproject.toml").read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as why:
            raise RuntimeError(f"pyproject.toml could not be read: {why}") from None
        deps = (held.get("project") or {}).get("dependencies") or []
        return "pyproject.toml", [str(d) for d in deps if isinstance(d, str)]
    return None


def _python_version() -> str:
    done = _run([PYTHON, "-c", "import sys; print('.'.join(map(str, sys.version_info[:3])))"])
    return done.stdout.strip()


def build(data: Path, folder: Path, slug: str) -> tuple[bool, str | None, Path]:
    """Build (or keep) the environment of one system. Returns (ready, why not, the env)."""
    env = data / "envs" / slug
    prove = prove_version()
    wanted = {"prove": prove, "python": _python_version()}
    try:
        found = requirements_of(folder)
    except RuntimeError as why:
        return False, str(why), env
    if found is None:
        return False, NONE_FOUND, env
    source, lines = found
    try:
        held = json.loads((env / BUILT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = None
    if isinstance(held, dict) and {k: held.get(k) for k in wanted} == wanted and (env / "bin" / "poisson-prove").exists():
        return True, None, env
    if env.exists():
        shutil.rmtree(env)
    env.parent.mkdir(parents=True, exist_ok=True)
    python = str(env / "bin" / "python")
    steps: list[tuple[str, list[str]]] = [
        ("the image's Python", [_uv(), "venv", "--quiet", "--python", PYTHON, str(env)]),
        ("the wheelhouse", [_uv(), "pip", "install", "--quiet", "--python", python, "--offline", "--no-index",
                            "--find-links", str(WHEELS), "--require-hashes", "-r", str(PROVE_REQUIREMENTS)])]
    if lines:
        listed = env.parent / f".{slug}-requirements.txt"
        listed.write_text("\n".join(lines) + "\n", encoding="utf-8")
        steps.append((source, [_uv(), "pip", "install", "--quiet", "--python", python, "-r", str(listed)]))
    for label, step in steps:
        done = _run(step)
        if done.returncode != 0:
            last = (done.stderr.strip().splitlines() or ["it said nothing"])[-1]
            shutil.rmtree(env, ignore_errors=True)
            return False, f"its environment could not be built from {label}: {last}", env
    (env / BUILT).write_text(json.dumps({**wanted, "from": source,
                                         "requirements_sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest()}) + "\n",
                             encoding="utf-8")
    return True, None, env


def write_index(data: Path, rows: list[dict[str, str]]) -> None:
    common.write_atomic(data / "envs" / "index.json", common.dumps({"schema": SCHEMA, "systems": rows}), 0o644)


def write_status(data: Path, rows: list[dict[str, Any]]) -> None:
    common.write_atomic(data / "envs" / "status.json", common.dumps({"schema": "poisson.team.status/1", "systems": rows}), 0o644)
