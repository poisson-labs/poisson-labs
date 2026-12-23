"""`poisson demo`: where it starts a run with no question, and where it still asks (KD.62 to
KD.66).

The command starts its own two runs itself only when the system's demo record names the
installed demo, the folder's tree is one of the demo's two versions, and the plan the server
returned replays recorded replies, needs no key and is estimated at $0. Each of those is made
false here in turn: the tree and the record by changing the laid folder while the command is
held just before it asks for its plan, the plan's key list and estimate by changing what the
command reads of the server's answer. In each the command must make no job without a `y`.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest

import kd_demo as kd
import kd_support as s

stages = kd.make_fixture()

JOBS_AT = r"/plans/[^/]+/start$"


def no_job_without_y(stage: Any, screen: Any, *, asked: bool) -> None:
    """The command prints a plan and asks, or stops; either way no job exists, the next step is
    not printed, and Enter alone starts nothing."""
    answered = screen.until(s.RUN_IT, 120)
    if asked:
        assert answered, f"the command did not ask:\n{screen.text[-2500:]}"
        assert kd.PLAN_MADE in screen.flat, f"the plan is printed above the question:\n{screen.text[-2500:]}"
    if answered:
        assert stage.jobs() == [], f"a job exists before any answer: {stage.jobs()}"
        screen.type("")
    screen.end(120)
    assert stage.jobs() == [] and stage.requests(JOBS_AT) == [], f"with no y: jobs {stage.jobs()}, starts {stage.requests(JOBS_AT)}"
    shown = screen.shown()
    assert 4 not in shown.steps and 6 not in shown.steps, f"the command went on past a run nobody started: {sorted(shown.steps)}"


# ================================================================ KD.62

def test_kd_62_both_runs_start_with_no_question_and_standard_input_is_never_read(stages: Any, story_demo: Any) -> None:
    """KD.62: on the demo as laid, at a terminal, the command asks nothing: no `Run it?` is
    printed, both runs are started by the command itself, two jobs exist at the end, and the
    command read nothing from standard input."""
    stage = stages(story_demo)
    code, shown = stage.run("--no-open")
    assert code == 0, shown.text[-2500:]
    assert s.RUN_IT not in shown.text and "[y/N]" not in shown.text
    assert len(stage.requests(JOBS_AT)) == 2 and len(stage.jobs()) == 2, (stage.requests(JOBS_AT), stage.jobs())
    assert stage.stdin_reads() == [], stage.stdin_reads()


def test_kd_62_a_no_waiting_on_standard_input_is_not_read(stages: Any, story_demo: Any) -> None:
    """KD.62: with `n` waiting on a pipe as its standard input, the command still runs both
    runs to the end and exits 0: it never reads the answer."""
    stage = stages(story_demo)
    done = stage.piped(stdin="n\nn\nn\n")
    assert done.code == 0, done.text[-2500:]
    assert len(stage.jobs()) == 2 and sorted(kd.Shown(done.out).steps) == [1, 2, 3, 4, 5, 6]
    assert stage.stdin_reads() == [], stage.stdin_reads()


@pytest.mark.parametrize("case", ["a key is listed", "the estimate is above $0"])
def test_kd_62_a_plan_that_is_not_the_free_replay_is_printed_and_asked_about(stages: Any, story_demo: Any, case: str) -> None:
    """KD.62: when the plan the server returns lists a key as needed, or is estimated above $0,
    the command prints the plan and asks `Run it? [y/N]`, and makes no job without `y`."""
    stage = stages(story_demo)
    changed = ({"keys": [{"name": "OPENAI_API_KEY", "found": True, "where": "environment", "host": "openai"}]} if case == "a key is listed"
               else {"estimate_usd": "0.42"})
    screen = stage.screen("--no-open", env=stage.env(**stage.alter(kd.PLAN_MADE_AT, **changed)))
    no_job_without_y(stage, screen, asked=True)


def test_kd_62_with_such_a_plan_y_starts_it(stages: Any, story_demo: Any) -> None:
    """KD.62: the question is a real one: `y` at it starts that run and no other."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.alter(kd.PLAN_MADE_AT, estimate_usd="0.42")))
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    assert stage.jobs() == []
    at = screen.type("y")
    assert screen.until(s.RUN_IT, 180, after=at), f"the second plan, read the same way, is asked about too:\n{screen.text[-2500:]}"
    assert len(stage.jobs()) == 1, stage.jobs()
    screen.type("")
    screen.end(120)
    assert len(stage.jobs()) == 1, stage.jobs()


def test_kd_62_a_tree_that_is_neither_of_the_demos_versions_starts_nothing(stages: Any, story_demo: Any) -> None:
    """KD.62: the folder is edited, by someone other than the demo, after the command laid it
    and before it asks for its first plan. No run starts by itself: no job exists without `y`,
    and the command does not go on to the next step."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    edited = stage.folder() / "desk" / "tools.py"
    edited.write_text(edited.read_text(encoding="utf-8") + "\n# an edit of the person's own\n", encoding="utf-8")
    stage.release(1)
    no_job_without_y(stage, screen, asked=False)


def test_kd_62_a_demo_record_of_a_version_that_is_not_installed_starts_nothing(stages: Any, story_demo: Any) -> None:
    """KD.62: the folder's demo record names a version of the demo that is not the installed
    one when the command asks for its first plan. No run starts by itself."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    record = stage.folder() / ".poisson" / "lab" / "demo.json"
    held = json.loads(record.read_text(encoding="utf-8"))
    assert held.get("version") == story_demo.version, held
    held["version"] = "99.0.0"
    record.write_text(json.dumps(held), encoding="utf-8")
    stage.release(1)
    no_job_without_y(stage, screen, asked=False)


def test_kd_62_the_demo_record_is_the_commands_own_check_whatever_the_plan_says(stages: Any, story_demo: Any) -> None:
    """KD.62: the command itself reads the folder's demo record before it starts a run. The
    record is made to name a version that is not installed, and the plan the command reads is
    made to look like the demo's free replay all the same (ready, the recorded-replies sentence,
    no key, $0). The command still sends no start: a plan that looks free is not enough."""
    stage = stages(story_demo)
    looks_free = stage.alter(kd.PLAN_MADE_AT, ready=True, not_ready=None, keys=[], estimate_usd="0.0", says=[s.REPLAYS])
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1), **looks_free))
    stage.held(1, screen)
    record = stage.folder() / ".poisson" / "lab" / "demo.json"
    held = json.loads(record.read_text(encoding="utf-8"))
    held["version"] = "99.0.0"
    record.write_text(json.dumps(held), encoding="utf-8")
    stage.release(1)
    no_job_without_y(stage, screen, asked=False)


# ================================================================ KD.63

def planted_keys(stage: Any) -> dict[str, str]:
    """Key-shaped markers in the environment and in `.env` files where a key is looked for."""
    for folder in (stage.cwd, stage.home):
        (folder / ".env").write_text("".join(f"{name}={value}-in-a-file\n" for name, value in s.MARKERS.items()), encoding="utf-8")
    return dict(s.MARKERS)


def holding(root: Path, words: list[str], skip: tuple[str, ...] = (".env",)) -> list[str]:
    found = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name not in skip:
            data = path.read_bytes()
            found += [f"{path.relative_to(root)} holds {word[:12]}…" for word in words if word.encode() in data]
    return found


@pytest.mark.parametrize("how", ["at a terminal", "with no terminal"])
def test_kd_63_the_whole_command_asks_no_place_for_a_keys_value(stages: Any, story_demo: Any, how: str) -> None:
    """KD.63: with a `security` first on PATH that writes down how it is asked, key-shaped
    markers in the environment and in `.env` files beside the folder and in the home folder,
    the whole command runs to exit 0 and: the keychain is never asked for a value (`-w`, or
    `find-generic-password` at all); no marker is in what the command printed, in any request
    it sent, or in any file it or its server wrote; and nothing was tried beyond this machine."""
    stage = stages(story_demo)
    markers = planted_keys(stage)
    env = stage.env(**markers)
    if how == "at a terminal":
        code, shown = stage.run("--no-open", env=env)
        text = shown.text
    else:
        done = stage.piped(env=env)
        code, text = done.code, done.text
    assert code == 0, text[-2500:]
    asks = stage.keychain_asks()
    assert [a["argv"] for a in asks if "-w" in a["argv"] or "find-generic-password" in a["argv"] or "find-internet-password" in a["argv"]] == [], asks
    words = [*markers.values(), *(f"{value}-in-a-file" for value in markers.values())]
    assert [word[:12] for word in words if word in text] == []
    sent = json.dumps(stage.looker.requests())
    assert [word[:12] for word in words if word in sent] == []
    assert holding(stage.home, words) == []
    assert s.left(stage.looker.netoff_log) == []
    assert len(stage.jobs()) == 2


# ================================================================ KD.64

def test_kd_64_with_no_terminal_all_six_steps_run_and_no_browser_is_opened(stages: Any, story_demo: Any) -> None:
    """KD.64: with no terminal (input nothing, output a file) the command runs all six steps
    with no question, exits 0 with the result printed, opens no browser, and its closing gives
    the address, "Open it in a browser" and `poisson up`."""
    stage = stages(story_demo)
    done = stage.piped()
    assert done.code == 0, done.text[-2500:]
    shown = kd.Shown(done.out)
    assert [(n, title) for n, title, _ in shown.headings] == [*kd.HEADINGS.items(), (None, kd.CLOSING)], shown.headings
    assert s.RUN_IT not in done.text and s.NEEDS_A_TERMINAL not in done.text
    assert len(stage.jobs()) == 2 and stage.opened() == []
    closing = " ".join(" ".join(shown.closing).split())
    assert shown.address()[0] in closing and kd.OPEN_IT in closing and kd.OPENING_IT not in closing, closing
    assert "poisson up" in closing, closing
    told = kd.Told(story_demo)
    assert shown.steps[6] and str(shown.steps[6][next(i for i, line in enumerate(shown.steps[6]) if line.strip())]).split()[0] == "WORSE"
    assert told.system in shown.flat(1)


# ================================================================ KD.65

def test_kd_65_a_plan_on_the_demo_is_never_started_by_the_mcp_client(world: Any) -> None:
    """KD.65: on a demo system, a start sent with the `mcp` client's word is answered
    `not_allowed` and makes no job, for the baseline's plan and for the comparison's, however
    free the plan is; the same plan started by a person's client runs."""
    world.lay()
    as_mcp = world.api.with_(client="mcp")
    plan = world.planned("baseline")
    assert plan["ready"] is True and plan["keys"] == [] and plan["says"] == [s.REPLAYS], plan
    as_mcp.post(f"/plans/{kd.q(plan['name'])}/start", {}).must_be_error(403, "not_allowed")
    as_mcp.post(f"/plans/{kd.q(plan['name'])}/start", {"by": "A Person", "yes": True}).must_be_error(403, "not_allowed")
    own = as_mcp.post(f"/systems/{world.sys}/plans", {"kind": "baseline", "where": "this_machine"}).must_be(201).json
    assert own["made_by"] == "mcp", own
    as_mcp.post(f"/plans/{kd.q(own['name'])}/start", {}).must_be_error(403, "not_allowed")
    assert world.jobs() == [] and world.sweeps(dry=False) == []
    plan = world.planned("baseline")
    job = world.wait(world.start(plan["name"]).must_be(202).json["name"])
    assert job["status"] == "done"
    compare = world.planned("compare")
    as_mcp.post(f"/plans/{kd.q(compare['name'])}/start", {}).must_be_error(403, "not_allowed")
    assert len(world.jobs()) == 1


def test_kd_65_a_run_on_the_demos_folder_that_the_command_did_not_make_still_asks(story_ran: Any) -> None:
    """KD.65: after the demo has run, `poisson approve` on a new plan of the demo's system still
    prints the plan and asks `Run it? [y/N]`, and makes no job on Enter: only the command's own
    two runs start without a question."""
    stage = story_ran.ok().stage
    system = story_ran.shown.address()[2]
    before = stage.jobs()
    status, plan = stage.ask("POST", f"/systems/{kd.q(system)}/plans", {"kind": "compare", "where": "this_machine", "all": True})
    assert status == 201 and plan["ready"] is True and plan["keys"] == [], plan
    screen = kd.Screen([stage.python, "-m", "poisson_labs", "approve", plan["name"]], stage.folder(), stage.env())
    stage.screens.append(screen)
    assert screen.until(s.RUN_IT, 60), screen.text[-2000:]
    screen.type("")
    screen.end(60)
    assert stage.jobs() == before, (before, stage.jobs())


# ================================================================ KD.66

def waiting(stage: Any, system: str) -> list[str]:
    """The plans Runs lists as waiting: made, started by no job and replaced by none."""
    return [p["name"] for p in stage.items(f"/systems/{kd.q(system)}/plans") if p.get("job") is None and p.get("replaced_by") is None]


def test_kd_66_a_deleted_demos_waiting_plan_is_not_listed_after_a_clean_start(stages: Any, story_demo: Any) -> None:
    """KD.66: a run of the demo leaves a plan waiting (it asked, and nobody typed `y`). Its
    folder is deleted and the demo is started clean. When it ends, no plan of the deleted copy
    is listed as waiting: every plan of the system has its job."""
    stage = stages(story_demo)
    system = kd.Told(story_demo).system
    screen = stage.screen("--no-open", env=stage.env(**stage.alter(kd.PLAN_MADE_AT, estimate_usd="0.42")))
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    screen.type("")
    screen.end(120)
    left = waiting(stage, system)
    assert len(left) == 1 and stage.jobs() == [], (left, stage.jobs())
    (stage.control / "alter.json").unlink()
    shutil.rmtree(stage.folder())
    code, shown = stage.run("--no-open")
    assert code == 0 and sorted(shown.steps) == [1, 2, 3, 4, 5, 6], shown.text[-2500:]
    assert waiting(stage, system) == [], f"still waiting after a clean start: {waiting(stage, system)} (the deleted copy's was {left})"
    assert len(stage.jobs()) == 2
    assert os.path.isdir(stage.folder())
