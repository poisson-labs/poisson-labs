"""The pull request check's money paths: the month cap held by the command and by the server, a
second sweep never started while one runs, and every exit of the command stopping its job.

MPT.60 to MPT.72.

Two lanes, as F10's own tests run them. The command, `poisson github run`, runs as a child
process against F10's stand-in GitHub and F10's stand-in local server on loopback
(`tests/f10_checks/f10_support.py`'s `Scene`). The server's half is asked directly, as the
`action` client, on the lab's own local server through its loader with F11's stand-in Prove and
stand-in provider (`tests/f11_runs/f11_world.py`). Nothing calls a model, reads a key or spends.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import pytest

HERE = Path(__file__).resolve().parent
for folder in ("f7_downstream", "f10_checks"):
    if str(HERE.parent / folder) not in sys.path:
        sys.path.insert(0, str(HERE.parent / folder))

#: The check's status line for `over_month_cap`: fixed text, no figures.
OVER_MONTH_CAP = "not run: over this month's cap in poisson.yml. Nothing was spent."


# ---------------------------------------------------------------- lane N: the command

@pytest.fixture
def scene(tmp_path: Path) -> Iterator[Any]:
    """F10's lane N scene: a pull request that goes to a verdict, a plan estimated at $0.61, a
    per-check cap of $2.00 and a month cap of $40.00 in the base branch's poisson.yml."""
    import f10_support

    made = f10_support.Scene(tmp_path / "scene")
    yield made
    made.close()


def last_status(done: Any) -> dict[str, Any]:
    import f10_support as s

    return done.last(s.CONTEXT)


def month_spent(scene: Any, *amounts: str) -> None:
    """The action's jobs of this month already in the server's records, finished, at these spends."""
    import f10_support as s

    scene.backend.jobs_before = [s.month_job(amount, n=n) for n, amount in enumerate(amounts, start=1)]


def test_mpt_60_the_command_sends_the_month_cap_to_o24(scene: Any) -> None:
    """MPT.60: O24's body from `action` carries
    `month_cap_usd`, the base branch's `POISSON_MONTH_CAP_USD` as a money string."""
    scene.run()
    assert len(scene.started) == 1, f"the check was not started: {scene.backend.asked}"
    body = scene.started[0].json or {}
    assert body.get("month_cap_usd") == "40.00", f"O24's body holds no month cap: {body!r}"


def test_mpt_61_with_nothing_left_of_the_month_nothing_is_planned(scene: Any) -> None:
    """MPT.61: with nothing left of the month the command refuses
    `over_month_cap` before O20. No plan is made, none with a cap of "0", and nothing starts."""
    month_spent(scene, "39.00", "1.00")
    done = scene.run()
    zero = [body for body in scene.planned if Decimal(str(body.get("cap_usd"))) == 0]
    assert scene.planned == [], f"a plan was made with nothing left of the month ({len(zero)} with a cap of \"0\"): {scene.planned}"
    assert scene.started == [] and scene.backend.jobs == {}
    assert done.manifest()["status"]["reason"] == "over_month_cap"
    assert last_status(done)["state"] == "pending"


def test_mpt_62_the_over_month_cap_line_has_no_figures() -> None:
    """MPT.62: `over_month_cap`'s status line is fixed text with no figure in it."""
    from poisson_labs import words

    try:
        line = words.status_note("over_month_cap")
    except Exception as error:  # noqa: BLE001 - a line that still asks for figures is the defect
        pytest.fail(f"over_month_cap's line still takes figures: {error!r}")
    assert line == OVER_MONTH_CAP


def test_mpt_63_a_check_over_the_month_cap_says_so_without_figures_and_the_summary_holds_them(scene: Any) -> None:
    """MPT.63: a check whose $0.61 estimate is above the $0.50 left of the month posts
    `not run: over this month's cap in poisson.yml. Nothing was spent.` with no dollar figure;
    the estimate, what is left and the month's cap are in the run's summary."""
    month_spent(scene, "39.00", "0.50")
    done = scene.run()
    status = last_status(done)
    assert status["description"] == OVER_MONTH_CAP and "$" not in status["description"], status["description"]
    assert status["state"] == "pending"
    assert scene.started == [] and scene.backend.jobs == {}
    for figure in ("$0.61", "$0.50", "$40.00"):
        assert figure in done.summary, f"the summary does not hold {figure}:\n{done.summary}"


def hold_the_stop(backend: Any, seconds: float) -> None:
    """The stand-in server's job ends `seconds` after O28 asks it to stop, as a job whose tools
    take time to stop does: until then it reads `running`."""
    asked: dict[str, float] = {}
    state, stop = backend._state, backend._O28

    def held_state(name: str) -> dict[str, Any]:
        if name in asked and time.monotonic() - asked[name] < seconds and name in backend.stopped:
            backend.stopped.remove(name)
            try:
                return state(name)
            finally:
                backend.stopped.append(name)
        return state(name)

    def o28(s: Any, m: Any, b: Any) -> Any:
        asked.setdefault(m["job"], time.monotonic())
        return stop(s, m, b)

    backend._state = held_state
    backend._O28 = o28


def until_running(scene: Any, child: subprocess.Popen) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not (scene.backend.of("O26") and any(
            one["description"].startswith("simulating ") for one in scene.github.statuses)):
        assert child.poll() is None, f"the command ended before its job ran:\n{child.stdout.read().decode()}"
        time.sleep(0.05)
    assert scene.backend.of("O26"), "the job was never watched"


def ended(child: subprocess.Popen, seconds: float = 60) -> str:
    try:
        out, _ = child.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        out, _ = child.communicate()
        pytest.fail(f"the command did not end in {seconds} s:\n{out.decode('utf-8', 'replace')[-1500:]}")
    return out.decode("utf-8", "replace")


def test_mpt_70_a_poll_that_fails_still_stops_the_job(scene: Any) -> None:
    """MPT.70: the command sends O28 for its job on every way it ends before the job
    does. Its job runs, and the server's answer to its next poll (O26) breaks off: the command
    ends, and O28 for that job was sent first."""
    scene.backend.statuses = ["running"]
    polls = {"n": 0}
    poll = scene.backend._O26

    def broken(s: Any, m: Any, b: Any) -> Any:
        polls["n"] += 1
        if polls["n"] >= 2:
            raise ConnectionAbortedError("the answer to this poll breaks off")
        return poll(s, m, b)

    scene.backend._O26 = broken
    child = scene.runner.start()
    out = ended(child, 90)
    assert scene.started, f"the job was never started:\n{out[-1500:]}"
    assert polls["n"] >= 2, f"the failing poll was never made:\n{out[-1500:]}"
    job = list(scene.backend.jobs)[0]
    stops = [seen.path for seen in scene.backend.of("O28")]
    assert stops == [f"/jobs/{job}/stop"], f"the command ended on a failed poll and did not stop its job: O28 {stops}\n{out[-1500:]}"


def test_mpt_71_a_cancelled_check_waits_for_its_job_as_long_as_the_servers_stop_takes(scene: Any) -> None:
    """MPT.71: cancelled, the command waits for its job to end as long as the
    server's own stop takes, not a shorter wait. The job ends 4 seconds after O28 (the server's
    own stop waits 15): the command reads it stopped, and posts what finished."""
    import f10_text as t

    scene.backend.statuses = ["running"]
    hold_the_stop(scene.backend, 4.0)
    child = scene.runner.start()
    until_running(scene, child)
    os.kill(child.pid, signal.SIGINT)
    out = ended(child, 60)
    assert len(scene.backend.of("O28")) == 1, f"the job was not stopped:\n{out[-1500:]}"
    at = scene.backend.requests.index(scene.backend.of("O28")[0])
    after = [seen for seen in scene.backend.requests[at + 1:] if seen.call is not None and seen.call.id == "O26"]
    last = scene.github.statuses[-1]
    assert last["description"] == t.note("stopped", done=30, conversations=72), \
        f"the command gave up before its job ended (it read the job {len(after)} times after O28): {last['description']!r}"


# ---------------------------------------------------------------- the server's half

def action(world: Any) -> Any:
    return world.api.with_(client="action")


def action_plan(world: Any, cap: str = "2.00") -> dict[str, Any]:
    """A baseline plan the `action` client made, ready, under this cap."""
    body = {"kind": "baseline", "where": "this_machine", "cap_usd": cap}
    world.measure(body)
    made = action(world).post(f"/systems/{world.sys}/plans", body)
    assert made.status == 201, (made.status, made.json)
    assert made.json["ready"] is True and made.json["made_by"] == "action", made.json
    return made.json


def o24(world: Any, plan: dict[str, Any], month: str | None) -> Any:
    return action(world).post(f"/plans/{plan['name']}/start", {} if month is None else {"month_cap_usd": month})


def no_job_for(world: Any, plan: dict[str, Any]) -> None:
    assert [j["name"] for j in world.api.items("/jobs") if (j.get("started") or {}).get("plan") == plan["name"]] == [], "a job exists"
    assert world.api.get(f"/plans/{plan['name']}").json.get("job") is None, "the plan names a job"


def refused(reply: Any, reason: str) -> None:
    assert (reply.status, (reply.json or {}).get("error"), (reply.json or {}).get("reason")) == (409, "refused", reason), \
        f"not 409 refused `{reason}`: {reply.status} {reply.json}"


def stop_all(world: Any) -> None:
    for job in world.api.items("/jobs"):
        if job["status"] in ("queued", "running"):
            world.api.post(f"/jobs/{job['name']}/stop")


@pytest.mark.parametrize("month", ["5.00", "2.00"])
def test_mpt_64_o24_from_action_takes_the_month_cap_and_starts_a_plan_that_fits(world: Any, month: str) -> None:
    """MPT.64: O24 from `action` takes `month_cap_usd`, a money string.
    With no job of the action's this month, a plan whose $2.00 cap fits what is left starts;
    equal starts."""
    plan = action_plan(world)
    started = o24(world, plan, month)
    try:
        assert started.status == 202, f"O24 with the month cap did not start: {started.status} {started.json}"
    finally:
        stop_all(world)


@pytest.mark.parametrize("month", ["1.99", "0"])
def test_mpt_65_o24_from_action_refuses_a_cap_above_what_is_left_of_the_month(world: Any, month: str) -> None:
    """MPT.65: when the plan's $2.00 cap is above what is left of
    `month_cap_usd`, or nothing is left, O24 answers 409 `refused`, `over_month_cap`, and no
    job exists."""
    plan = action_plan(world)
    reply = o24(world, plan, month)
    stop_all(world)
    refused(reply, "over_month_cap")
    no_job_for(world, plan)


def test_mpt_66_the_months_finished_action_jobs_count_at_what_they_spent(world: Any) -> None:
    """MPT.66: a finished `action` job of this month counts at its
    `progress.spent_usd`. After one baseline that spent S, a $2.00 plan is refused under a month
    cap of $2.00 + S less a millionth, and starts under $2.00 + S."""
    first = action_plan(world)
    started = o24(world, first, "100.00")
    assert started.status == 202, f"O24 with the month cap did not start: {started.status} {started.json}"
    job = world.wait(started.json["name"], 120)
    assert job["status"] == "done", job
    spent = Decimal(job["progress"]["spent_usd"])
    plan = action_plan(world)
    refused(o24(world, plan, str(Decimal("2.00") + spent - Decimal("0.000001"))), "over_month_cap")
    no_job_for(world, plan)
    fits = o24(world, plan, str(Decimal("2.00") + spent))
    stop_all(world)
    assert fits.status == 202, f"a plan that fits what is left did not start: {fits.status} {fits.json}"


def test_mpt_67_a_running_action_job_counts_at_its_cap(world: Any) -> None:
    """MPT.67: under one lock, a queued or running `action` job counts at
    its `cap_usd`. One $2.00 job runs; on another commit, a second $2.00 plan is refused under a
    $3.00 month cap with `over_month_cap`, and starts under $4.00."""
    world.how(delay_ms=600)
    first = action_plan(world)
    started = o24(world, first, "100.00")
    assert started.status == 202, f"O24 with the month cap did not start: {started.status} {started.json}"
    try:
        world.commit("another commit")
        plan = action_plan(world)
        assert world.job(started.json["name"])["status"] in ("queued", "running"), "the first job ended too soon for this test"
        refused(o24(world, plan, "3.00"), "over_month_cap")
        no_job_for(world, plan)
        fits = o24(world, plan, "4.00")
        assert fits.status == 202, f"a plan that fits what is left did not start: {fits.status} {fits.json}"
    finally:
        stop_all(world)


def test_mpt_68_a_second_sweep_of_the_same_system_and_commit_is_refused_while_one_runs(world: Any) -> None:
    """MPT.68: while an `action` job of the same system and
    commit is queued or running, O24 from `action` answers 409 `refused`, `running`, and starts
    nothing. The rule does not hang on the month cap, so neither start sends one."""
    world.how(delay_ms=600)
    first = action_plan(world)
    second = action_plan(world)
    started = o24(world, first, None)
    assert started.status == 202, (started.status, started.json)
    try:
        assert world.job(started.json["name"])["status"] in ("queued", "running"), "the first job ended too soon for this test"
        again = o24(world, second, None)
        refused(again, "running")
        no_job_for(world, second)
    finally:
        stop_all(world)


def test_mpt_69_a_job_that_failed_before_any_call_spent_zero(world: Any) -> None:
    """MPT.69: a job that failed before any call has
    `progress.spent_usd` "0", its ledger's sum, never null and never its cap. Prove cannot be
    started, so the job fails before its first conversation."""
    plan = action_plan(world)
    (world.tools.bin / "poisson-prove").unlink()
    started = action(world).post(f"/plans/{plan['name']}/start", {})
    assert started.status == 202, (started.status, started.json)
    job = world.wait(started.json["name"], 60)
    assert job["status"] == "failed", (job["status"], world.log(job["name"]))
    assert job["progress"]["spent_usd"] == "0", f"a job that made no call reads spent_usd {job['progress']['spent_usd']!r}"


# ---------------------------------------------------------------- one server for the home

SECOND = """
from poisson_labs.github import _lab
lab = _lab.connect()
print("connected", "served here" if lab.running is not None else "found running", flush=True)
lab.close()
"""


def test_mpt_72_a_second_check_waits_for_the_first_checks_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """MPT.72: with no `poisson up`, a second check on the same home waits for
    the first check's in-process server to close rather than starting its own. The first check
    serves the home here; a second, in a process of its own, connects only once it is closed."""
    import poisson_labs
    from poisson_labs.github import _lab

    home = tmp_path / "lab-home"
    monkeypatch.setenv("POISSON_LAB_HOME", str(home))
    first = _lab.connect()
    child = None
    try:
        assert first.running is not None, "the first check found a server running: the home was not empty"
        found = str(Path(poisson_labs.__file__).resolve().parents[1])
        env = {**os.environ, "POISSON_LAB_HOME": str(home), "PYTHONPATH": os.pathsep.join([found, os.environ.get("PYTHONPATH", "")])}
        child = subprocess.Popen([sys.executable, "-c", SECOND], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        lines: list[str] = []
        reader = threading.Thread(target=lambda: lines.extend(line.decode("utf-8", "replace") for line in child.stdout), daemon=True)
        reader.start()
        time.sleep(4.0)
        early = [line for line in lines if line.startswith("connected")]
        assert early == [], f"the second check did not wait for the first check's server: {early}"
        first.close()
        child.wait(timeout=60)
        reader.join(5)
        assert any(line.startswith("connected") for line in lines), f"the second check never connected:\n{''.join(lines)[-1500:]}"
    finally:
        first.close()
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
