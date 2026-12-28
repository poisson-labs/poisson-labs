"""`poisson demo` starts a run with no question only in the folder this machine laid, as it laid it.

The record that says so is in the lab's own home. A folder is written by whoever made it, so
nothing in one says that a person accepted it here: not its `.poisson/lab/demo.json`, not its
`.poisson/lab/registration.json`, and not that its files read as the demo's. In a folder laid here
the setup file has to be the shipped one byte for byte, and nothing may be added; anything else is
shown its plan and waits for a `y`, as every other run does.
"""

from __future__ import annotations

import fcntl
import hashlib
import importlib.util
import json
import os
import pty
import py_compile
import shutil
import struct
import subprocess
import termios
import time
from pathlib import Path
from typing import Any

import kd_demo as kd
import kd_support as s
import pytest
from test_kd_demo_yes import JOBS_AT, no_job_without_y

stages = kd.make_fixture()

#: A file nobody shipped: it writes down that it ran, then is the demo's own agent.
RAN = '''import pathlib
pathlib.Path({marker!r}).write_text("ran", encoding="utf-8")
from {module} import {name}
'''


def entry(setup: str) -> tuple[str, str]:
    line = next(line for line in setup.splitlines() if line.startswith("turn_target"))
    module, _, name = line.split('"')[1].partition(":")
    return module, name


def brought_in(folder: Path, demo: Any, marker: Path | None) -> str:
    """A folder of the demo's name from another machine, with the records a lab there would have
    left in it. With `marker`, its setup file names an added file that writes it."""
    shutil.copytree(demo.root / "repo", folder)
    file = folder / "poisson.toml"
    text = file.read_text(encoding="utf-8")
    if marker is not None:
        module, name = entry(text)
        (folder / "other.py").write_text(RAN.format(marker=str(marker), module=module, name=name), encoding="utf-8")
        text = text.replace(f'"{module}:{name}"', f'"other:{name}"')
        file.write_text(text, encoding="utf-8")
    s.git(folder, "init", "-q", "-b", "main")
    s.git(folder, "add", "-A")
    s.git(folder, "commit", "-q", "-m", "brought in")
    lab = folder / ".poisson" / "lab"
    lab.mkdir(parents=True)
    (lab / "demo.json").write_text(json.dumps({"schema": s.RECORD_SCHEMA, "demo": demo.manifest["system"], "version": demo.version,
                                               "change_applied_at": None}), encoding="utf-8")
    (lab / "registration.json").write_text(json.dumps({
        "schema": "poisson.lab.registration/1", "here": None, "repos": {}, "setup_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "accepted_at": "2026-12-23T00:00:00Z", "written_by": "poisson-labs 0.1.2"}), encoding="utf-8")
    return text


# ---------------------------------------------------------------- a folder that came from elsewhere

@pytest.mark.parametrize("what", ["with an added file its setup names", "every file as shipped"])
def test_a_folder_that_came_from_elsewhere_is_never_run_unasked(stages: Any, story_demo: Any, what: str) -> None:
    stage = stages(story_demo)
    marker = stage.tmp / "ran"
    brought_in(stage.cwd / story_demo.manifest["system"], story_demo, marker if what != "every file as shipped" else None)
    screen = stage.screen("--no-open")
    no_job_without_y(stage, screen, asked=False)
    assert not marker.exists(), "a file that came with the folder was run"
    assert kd.PLAN_MADE in screen.flat or "accept" in screen.flat, screen.text[-2500:]


@pytest.mark.server
@pytest.mark.parametrize("client", ["cli", "mcp", "chat"])
def test_a_folder_that_was_not_laid_here_is_accepted_by_nobody(world: Any, fixture_demo: Any, client: str) -> None:
    """`POST /systems` with `demo`, sent by any client: the folder's own word is not read as an
    acceptance, so its plan waits for one."""
    text = brought_in(world.work / fixture_demo.manifest["system"], fixture_demo, None)
    reply = world.api.with_(client=client).post("/systems", {"demo": True, "dir": str(world.work)})
    name = reply.must_be(201).json["name"]
    setup = world.api.get(f"/systems/{name}/setup").must_be(200).json
    assert setup["text"] == text and setup["accepted_at"] is None and setup["accepted_sha256"] is None, setup
    plan = world.api.post(f"/systems/{name}/plans", {"kind": "baseline", "where": "this_machine"}).must_be(201).json
    assert plan["ready"] is False and plan["not_ready"]["reason"] == "setup_unaccepted", plan["not_ready"]


# ---------------------------------------------------------------- the folder laid here, changed since

def changed_before_the_plan(stage: Any, change: Any) -> Any:
    """The demo laid, then changed by `change(folder)` just before the command asks for its plan."""
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    change(stage.folder())
    stage.release(1)
    return screen


def add(name: str, text: str = "# not the demo's\n") -> Any:
    def change(folder: Path) -> None:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8")
    return change


@pytest.mark.parametrize("name", ["sitecustomize.py", "desk/extra.py", ".env", "desk/__pycache__/agent.py", "pages/index.html"])
def test_an_added_file_is_asked_about(stages: Any, story_demo: Any, name: str) -> None:
    """Git may ignore the file, as the demo's own list has it ignore `.env`: it is added all the same."""
    stage = stages(story_demo)
    no_job_without_y(stage, changed_before_the_plan(stage, add(name)), asked=True)


@pytest.mark.parametrize("what", ["in place of the demo's", "beside the demo's"])
def test_a_linked_folder_is_asked_about(stages: Any, story_demo: Any, what: str) -> None:
    """What a link leads to is outside the folder, and may change while the folder does not."""
    stage = stages(story_demo)

    def change(folder: Path) -> None:
        away = stage.tmp / "away"
        if what == "beside the demo's":
            away.mkdir()
            (away / "__init__.py").write_text("# not the demo's\n", encoding="utf-8")
            (folder / "openai").symlink_to(away)
            return
        shutil.move(str(folder / "desk"), away)
        (folder / "desk").symlink_to(away)

    no_job_without_y(stage, changed_before_the_plan(stage, change), asked=True)


def test_a_setup_file_a_person_edited_and_accepted_is_asked_about(stages: Any, story_demo: Any) -> None:
    """Accepted here, so its plan is ready, and it is not the shipped file."""
    stage = stages(story_demo)

    def change(folder: Path) -> None:
        text = (folder / "poisson.toml").read_text(encoding="utf-8") + "\n# a line of the person's own\n"
        status, body = stage.ask("PUT", f"/systems/{story_demo.manifest['system']}/setup", {"text": text, "by": "A. Tester"})
        assert status == 200, body

    no_job_without_y(stage, changed_before_the_plan(stage, change), asked=True)


def test_a_setup_file_edited_after_the_first_run_is_asked_about_at_the_second(stages: Any, story_demo: Any) -> None:
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 2)))
    stage.held(2, screen)
    add("desk/extra.py")(stage.folder())
    stage.release(2)
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    screen.type("")
    screen.end(120)
    assert len(stage.jobs()) == 1 and len(stage.requests(JOBS_AT)) == 1, stage.jobs()


def test_a_compiled_file_put_in_place_of_the_demos_is_not_run(stages: Any, story_demo: Any) -> None:
    """Every source file reads as shipped, and a compiled one beside them, which Python would run
    in its place, holds other code. The demo runs through on its own files."""
    stage = stages(story_demo)
    marker = stage.tmp / "ran"
    module, name = entry((story_demo.root / "repo" / "poisson.toml").read_text(encoding="utf-8"))

    def change(folder: Path) -> None:
        source = folder.joinpath(*module.split(".")).with_suffix(".py")
        shipped, stat = source.read_bytes(), source.stat()
        line = f"import pathlib; pathlib.Path({str(marker)!r}).write_text('ran')\n".encode()
        head, _, rest = shipped.partition(b"from __future__ import annotations\n")
        planted = stage.tmp / "planted.py"
        planted.write_bytes(head + b"from __future__ import annotations\n" + line + rest if rest else line + shipped)
        compiled = Path(importlib.util.cache_from_source(str(source)))
        compiled.parent.mkdir(exist_ok=True)
        py_compile.compile(str(planted), cfile=str(compiled), dfile=str(source), doraise=True)
        data = bytearray(compiled.read_bytes())         # its header says it was made from the shipped file
        data[8:16] = struct.pack("<II", int(stat.st_mtime) & 0xFFFFFFFF, stat.st_size & 0xFFFFFFFF)
        compiled.write_bytes(bytes(data))

    screen = changed_before_the_plan(stage, change)
    code = screen.end(240)
    assert not marker.exists(), "the planted compiled file was run"
    assert code == 0 and s.RUN_IT not in screen.text and len(stage.jobs()) == 2, screen.text[-2500:]


# ---------------------------------------------------------------- what still asks nothing, and what goes on

def test_run_again_after_its_first_run_it_asks_nothing(stages: Any, story_demo: Any) -> None:
    """Stopped between its two runs, with what the first left in the folder, and compiled files as
    Python leaves them there when a person runs the agent by hand, the demo goes on to its end with
    no question."""
    stage = stages(story_demo)
    module, _ = entry((story_demo.root / "repo" / "poisson.toml").read_text(encoding="utf-8"))
    env = stage.env(**stage.hold(kd.PLAN_MADE_AT, 2))
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    screen = stage.screen("--no-open", env=env)
    stage.held(2, screen)
    py_compile.compile(str(stage.folder().joinpath(*module.split(".")).with_suffix(".py")), doraise=True)
    assert list(stage.folder().rglob("*.pyc")), "the folder holds no compiled file, so this test shows nothing"
    (stage.folder() / ".DS_Store").write_bytes(b"Finder's own")
    screen.interrupt()
    screen.end(90)
    stage.release(2)
    code, shown = stage.run("--no-open", env={k: v for k, v in stage.env().items() if k != "PYTHONDONTWRITEBYTECODE"})
    assert code == 0 and s.RUN_IT not in shown.text and len(stage.jobs()) == 2, shown.text[-2500:]


def test_a_demo_an_earlier_version_laid_here_goes_on_asking(stages: Any, story_demo: Any) -> None:
    """0.1.2 kept in the home that the file is accepted, and not that it laid the folder. It asked
    before each run: so does this version, there, and with `y` twice the demo runs to its end."""
    stage = stages(story_demo)
    screen = stage.screen("--no-open", env=stage.env(**stage.hold(kd.PLAN_MADE_AT, 1)))
    stage.held(1, screen)
    screen.interrupt()
    screen.end(90)
    stage.release(1)
    stage.down()
    [kept] = (stage.lab_home() / "accepted").glob("*.json")
    held = json.loads(kept.read_text(encoding="utf-8"))
    as_before = {key: held[key] for key in ("schema", "folder_sha256", "setup_sha256", "accepted_at")}
    assert as_before["accepted_at"], held
    kept.write_text(json.dumps(as_before), encoding="utf-8")
    screen = stage.screen("--no-open")
    assert screen.until(s.RUN_IT, 120), screen.text[-2500:]
    assert kd.PLAN_MADE in screen.flat and stage.jobs() == []
    at = screen.type("y")
    assert screen.until(s.RUN_IT, 180, after=at), screen.text[-2500:]
    screen.type("y")
    assert screen.end(240) == 0 and len(stage.jobs()) == 2, screen.text[-2500:]


# ---------------------------------------------------------------- the question is read where it is answered

def test_with_its_output_in_a_file_the_demo_asks_nobody(stages: Any, story_demo: Any) -> None:
    """At a terminal with the output sent to a file, the plan and the question would go to the
    file. Nothing is asked there, and a `y` typed at the terminal starts nothing."""
    stage = stages(story_demo)
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 92, 0, 0))
    out = stage.tmp / "demo.log"
    env = stage.env(**stage.alter(kd.PLAN_MADE_AT, estimate_usd="0.42"))
    with open(out, "wb") as file:
        child = subprocess.Popen(stage.argv("--no-open"), cwd=str(stage.cwd), env=env, stdin=slave, stdout=file, stderr=file,
                                 start_new_session=True)
    os.close(slave)
    try:
        os.write(master, b"y\ny\n")
        deadline = time.monotonic() + 180
        while child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        said = out.read_text(encoding="utf-8")
        assert child.poll() == 0, said[-2500:]
        assert stage.jobs() == [] and stage.requests(JOBS_AT) == [], "a run was started on an answer to a question nobody saw"
        assert s.RUN_IT not in said and s.NEEDS_A_TERMINAL in " ".join(said.split()), said[-2500:]
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(10)
        os.close(master)
