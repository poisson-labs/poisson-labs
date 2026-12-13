"""The rollout a job's `spec/rollout.py` builds, imported with no gateway named.

Prove's dry run imports a sweep's target in a process of its own, before any job has started a
gateway. So building the rollout must do nothing that can fail for want of one: the gateway's
address is read when a conversation runs, and the process is prepared then, at the first one.
Until this held, every plan on real Prove was `prove_refused` ("the target "rollout:rollout"
could not be imported (GatewayDown…)").

Each test runs the build in a child process, as Prove's does, with `POISSON_LABS_GATEWAY` taken
out of its environment and every connection the process tries written down.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f11_format as fmt
import f11_support as s

pytestmark = pytest.mark.unit

GATEWAY_VARIABLE = "POISSON_LABS_GATEWAY"

BUILDS = '''
import json, os, socket, sys

assert "POISSON_LABS_GATEWAY" not in os.environ
tried = []
for name in ("connect", "connect_ex"):
    def watched(self, address, _real=getattr(socket.socket, name)):
        tried.append(repr(address))
        return _real(self, address)
    setattr(socket.socket, name, watched)
environ_before = dict(os.environ)
path_before = list(sys.path)
folder = os.path.realpath(sys.argv[2])


def of_the_system():
    found = []
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if file and os.path.realpath(file).startswith(folder + os.sep):
            found.append(name)
    return sorted(found)


said = {"built": None, "ran": None, "line": None}
try:
    from poisson_labs.harness import build_rollout

    rollout = build_rollout(sys.argv[1], repo=sys.argv[2])
except BaseException as exc:
    said["built"] = f"{type(exc).__name__}: {exc}"
said.update(tried_at_build=list(tried), imported_at_build=of_the_system(), path_changed=sys.path != path_before,
            environ_changed=sorted(k for k in set(os.environ) | set(environ_before) if os.environ.get(k) != environ_before.get(k)))
if said["built"] is None and "--run" in sys.argv:
    try:
        rollout({"scenario": sys.argv[sys.argv.index("--run") + 1]}, 11)
        said["ran"] = "returned"
    except BaseException as exc:
        said["ran"], said["line"] = type(exc).__name__, str(exc)
    said.update(tried_at_run=list(tried), imported_at_run=of_the_system())
print(json.dumps(said), flush=True)
'''


def built_in_a_child(bench: Any, tmp_path: Path, *more: str) -> dict:
    """Build the bench's rollout in a child with no gateway named, and give back what it said."""
    script = tmp_path / "builds.py"
    script.write_text(BUILDS, encoding="utf-8")
    env = bench.environ()
    assert GATEWAY_VARIABLE not in env and fmt.SETUP_VAR in env
    found = str(Path(s.lab().__file__).resolve().parents[1])
    env.update({"PYTHONPATH": os.pathsep.join([str(s.SITE), found]), "F11_SEEN": str(bench.seen_file)})
    bench.seen_file.write_text("", encoding="utf-8")
    ran = subprocess.run([sys.executable, str(script), str(bench.setup), str(bench.folder), *more], cwd=str(bench.folder), env=env,
                         capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert ran.returncode == 0, (ran.stdout, ran.stderr[-2000:])
    lines = [json.loads(line) for line in ran.stdout.splitlines() if line.startswith("{")]
    assert len(lines) == 1, ran.stdout
    return lines[0]


def test_f11_the_rollout_is_built_with_no_gateway_named_and_nothing_is_opened(bench: Any, tmp_path: Path) -> None:
    """Building the rollout with `POISSON_LABS_GATEWAY` unset raises nothing, tries no
    connection, imports no module of the system and leaves the process's environment alone."""
    said = built_in_a_child(bench, tmp_path)
    assert said["built"] is None, f"building the rollout with no gateway named raised: {said['built']}"
    assert said["tried_at_build"] == [], f"building the rollout tried a connection: {said['tried_at_build']}"
    assert said["imported_at_build"] == [], f"building the rollout imported the system's own code: {said['imported_at_build']}"
    assert said["environ_changed"] == [], f"building the rollout changed the environment: {said['environ_changed']}"
    assert bench.seen_file.read_text(encoding="utf-8") == "", "the system's code ran when the rollout was built"


def test_f11_a_conversation_with_no_gateway_named_fails_with_the_gateways_own_line(bench: Any, tmp_path: Path) -> None:
    """A conversation run with `POISSON_LABS_GATEWAY` unset fails as the harness's own fault,
    `GatewayDown`, with the line that names the variable; no connection is tried for it and the
    system's code is not run."""
    said = built_in_a_child(bench, tmp_path, "--run", "order-status")
    assert said["built"] is None, f"building the rollout with no gateway named raised: {said['built']}"
    assert said["ran"] == "GatewayDown", f"the conversation ended {said['ran']}: {said['line']}"
    assert said["line"].startswith(f"{GATEWAY_VARIABLE} is not set"), said["line"]
    assert said["tried_at_run"] == [], f"a connection was tried with no gateway named: {said['tried_at_run']}"
    assert said["imported_at_run"] == [], "the system's code was imported for a conversation that could not start"
    assert bench.seen_file.read_text(encoding="utf-8") == ""
