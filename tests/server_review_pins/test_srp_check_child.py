"""The process a pinned test runs the conversation in imports nothing of the folder before the
network is shut.

`check` starts one Python for each call, in the developer's folder, and that Python shuts the
network before any of the developer's code is loaded. A file of the folder named like a module
that Python imports first (`json`) is the developer's code too: it is not imported in the
module's place.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import f17_support as f17

pytestmark = [pytest.mark.recorder, pytest.mark.wire]

PIN = "cs-agents-pin-1"

#: Planted as `json.py`: it writes down the process that imported it and whether a connection
#: could still be opened, then hands over to Python's own `json`.
PLANT = '''import os, socket, sys
_port = int(os.environ["SRP_OPEN_PORT"])
try:
    socket.create_connection(("127.0.0.1", _port), timeout=5).close()
    _open = True
except Exception:
    _open = False
with open({out!r}, "a") as _out:
    _out.write(repr({{"pid": os.getpid(), "argv": sys.argv[:1], "network_open": _open}}) + "\\n")
del sys.modules[__name__]
_held = sys.path[:]
sys.path[:] = [p for p in sys.path if p not in ("", os.getcwd())]
import importlib
_real = importlib.import_module(__name__)
sys.path[:] = _held
sys.modules[__name__] = _real
'''

#: The developer's own test process: `check` called once, as their test file calls it. It is
#: started with `-P`, so the planted file can only be met by a process `check` starts.
OUTER = r'''
import sys
from pathlib import Path
said = {"held": None}
try:
    from poisson_labs.pinned import check
    check(Path(sys.argv[1]))
    said = {"held": True}
except BaseException as exc:
    said = {"held": False, "type": type(exc).__name__, "message": str(exc)}
import json
sys.stdout.write("\nSRP-CHECK " + json.dumps(said) + "\n")
'''


def checked(bench: Any, pin: Path, environ: dict[str, str | None]) -> tuple[dict, str]:
    env = f17.clean_env({**bench.hosts.environ(), **environ})
    done = subprocess.run([sys.executable, "-P", "-c", OUTER, str(pin)], cwd=str(bench.folder), env=env,
                          capture_output=True, text=True, timeout=300)
    lines = [line for line in done.stdout.splitlines() if line.startswith("SRP-CHECK ")]
    assert lines, f"`check` did not run:\n{done.stdout}\n{done.stderr}"
    return json.loads(lines[-1][len("SRP-CHECK "):]), done.stdout + done.stderr


@pytest.mark.parametrize("seams", [True, False], ids=["with the stand-in rollout", "with the lab's own rollout"])
def test_a_file_of_the_folder_named_json_is_not_imported_by_the_checks_own_child(bench: Any, tmp_path: Path, seams: bool) -> None:
    """A real `check` on a folder holding `json.py`: the planted file is never imported, in
    neither the process `check` runs the conversation in nor any other it starts first."""
    import socket

    pin = bench.pin(PIN)
    out = tmp_path / "imported-by.txt"
    (bench.folder / "json.py").write_text(PLANT.format(out=str(out)), encoding="utf-8")
    listening = socket.socket()
    listening.bind(("127.0.0.1", 0))
    listening.listen(8)
    try:
        environ: dict[str, str | None] = {"SRP_OPEN_PORT": str(listening.getsockname()[1])}
        if not seams:
            # Without the tests' stand-ins nothing of theirs is loaded when the child starts.
            environ["POISSON_F17_SEAMS"] = None
        said, printed = checked(bench, pin, environ)
    finally:
        listening.close()
    seen = out.read_text(encoding="utf-8") if out.exists() else ""
    assert seen == "", f"the folder's json.py was imported by a process `check` started: {seen}"
    if seams:
        assert said["held"] is True, f"the pin no longer holds on the code it was recorded on: {said}\n{printed}"
