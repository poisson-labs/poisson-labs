"""A person's stop ends a job's spending and ends the job, whatever its processes left running.

The stand-in Prove is started with one more process beside it, as an agent's own tool or server
would be: it takes no interrupt, keeps the output pipes it was started with, and outlives Prove.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import f11_system as system

HOLD_SECONDS = 45
LEFT_RUNNING = r'''
import json, os, signal, sys, time, http.client
from urllib.parse import urlsplit

folder, hold = sys.argv[1], float(sys.argv[2])
ready, stopped, result = (os.path.join(folder, name) for name in ("ready", "stopped", "result.json"))
try:
    fd = os.open(ready, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
except FileExistsError:
    sys.exit(0)
os.close(fd)
signal.signal(signal.SIGINT, signal.SIG_IGN)
base = urlsplit(os.environ[{gateway!r}])
proc = os.urandom(8).hex()


def send(path, doc, headers=None):
    try:
        conn = http.client.HTTPConnection(base.hostname, base.port, timeout=10)
        conn.request("POST", "/p/" + proc + "/" + path, body=json.dumps(doc).encode(),
                     headers={{"Content-Type": "application/json", **(headers or {{}})}})
        said = conn.getresponse()
        said.read()
        conn.close()
        return said.status
    except OSError as error:
        return type(error).__name__


limit = time.monotonic() + 40
while not os.path.exists(stopped) and time.monotonic() < limit:
    time.sleep(0.05)
time.sleep(1.0)
said = {{"open": send("episode/open", {{"app": {app!r}, "config_hash": "0123456789abcdef", "seed": 7, "scenario": {scenario!r},
                                      "call_cap": None}})}}
said["chat"] = send("agent/v1/chat/completions", {{"model": {model!r}, "messages": [{{"role": "user", "content": "after the stop"}}],
                                                  "max_tokens": 16}}, {{"Authorization": "Bearer {placeholder}"}})
with open(result, "w") as out:
    json.dump(said, out)
time.sleep(hold)
'''


def _leave_one_running(world: Any, scenario: str) -> Path:
    """Start one more process beside the world's Prove on each sweep that is no dry run."""
    import importlib

    fmt = importlib.import_module("poisson_labs.tape._format")
    folder = world.tmp / "left-running"
    folder.mkdir()
    program = folder / "left_running.py"
    program.write_text(LEFT_RUNNING.format(gateway=fmt.GATEWAY_VARIABLE, app=system.NAME, scenario=scenario, model=system.MODEL,
                                           placeholder=fmt.PLACEHOLDER), encoding="utf-8")
    shim = world.tools.bin / "poisson-prove"
    head, _, tail = shim.read_text(encoding="utf-8").partition("\n")
    shim.write_text(f'{head}\ncase " $* " in *" --dry-run "*) ;; *" sweep "*) "{sys.executable}" "{program}" "{folder}" {HOLD_SECONDS} & ;; esac\n'
                    f"{tail}", encoding="utf-8")
    return folder


def _stopped_job(world: Any) -> tuple[Path, str, float]:
    """A smoke started and stopped by a person once its Prove runs, with the process left
    beside it told the stop was asked: its folder, the job's name, and when the stop returned."""
    world.how(delay_ms=4000)
    plan = world.planned(kind="smoke")
    assert plan["ready"] is True, plan["not_ready"]
    folder = _leave_one_running(world, plan["scenarios"][0] if plan.get("scenarios") else system.SCENARIOS[0])
    name = world.start(plan["name"]).must_be(202).json["name"]
    limit = time.monotonic() + 30
    while time.monotonic() < limit and not ((folder / "ready").is_file() and world.job(name)["status"] == "running"):
        time.sleep(0.05)
    assert (folder / "ready").is_file() and world.job(name)["status"] == "running", world.job(name)
    world.stop(name)
    at = time.monotonic()
    (folder / "stopped").write_text("", encoding="utf-8")
    return folder, name, at


def test_after_a_stop_the_jobs_gateway_answers_no_call(world: Any) -> None:
    """Once a person stopped a job, a process the job left running gets no model call through
    the job's gateway: nothing is sent to the provider, so nothing more is spent."""
    folder, name, _ = _stopped_job(world)
    before = world.provider.count()
    limit = time.monotonic() + 30
    while time.monotonic() < limit and not (folder / "result.json").is_file():
        time.sleep(0.1)
    assert (folder / "result.json").is_file(), "the process left running never made its call"
    said = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    sent = world.provider.count() - before
    assert said["chat"] != 200 and sent == 0, (
        f"after the stop the gateway answered the open with {said['open']} and the model call with {said['chat']}; "
        f"{sent} request(s) went to the provider; the job read {world.job(name)['status']}")


def test_a_stopped_job_ends_though_a_process_it_started_keeps_its_pipes(world: Any) -> None:
    """A stopped job ends once Prove is gone, in the time a stop is given, though a process
    Prove's side started still holds the pipes its output is read from."""
    folder, name, at = _stopped_job(world)
    limit = at + 28
    status = world.job(name)["status"]
    while time.monotonic() < limit and status in ("queued", "running"):
        time.sleep(0.25)
        status = world.job(name)["status"]
    waited = time.monotonic() - at
    assert status not in ("queued", "running"), (
        f"{waited:.0f} s after the stop the job still reads {status}: the process left beside Prove holds its pipes for {HOLD_SECONDS} s")
