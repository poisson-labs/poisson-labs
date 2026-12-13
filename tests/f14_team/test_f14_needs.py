"""What the container needs of the lab's other parts, held from the container's side (TC.46's
command half, TC.53's command half).

Each runs the lab's own command (`python -m poisson_labs`) or F0 in this process, as it runs in
the `lab` container: with `POISSON_TEAM` set and keys as files.
"""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

import f14_support as s


def lab_env(lab: s.Lab, **more: str) -> dict[str, str]:
    env = dict(os.environ)
    env.update(lab.backend.environment())
    env.update({"POISSON_LAB_HOME": str(lab.home), "POISSON_TEAM": s.TEAM_NAME, "NO_COLOR": "1", "TERM": "xterm",
                "COLUMNS": "120", "LINES": "60", "PYTHONPATH": os.pathsep.join([str(s.SRC), env.get("PYTHONPATH", "")])})
    env.update(more)
    (lab.home / "service.address").write_text(lab.backend.address + "\n")
    os.chmod(lab.home / "service.address", 0o600)
    return env


def test_tc53_poisson_login_under_poisson_team_answers_the_line_and_exit_2(labs: Any, tmp_path: Path) -> None:
    """`poisson login` inside the container refuses: it is never signed in to the cloud."""
    lab = labs()
    env = lab_env(lab, HOME=str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    before = s.tree(tmp_path / "home") | s.tree(lab.home)
    term = s.Term([__import__("sys").executable, "-m", "poisson_labs", "login"], env=env, cwd=lab.folder)
    try:
        code = term.wait(60)
    finally:
        term.close()
    assert code == 2, term.transcript
    assert s.NEVER_SIGNED_IN in term.transcript
    assert (s.tree(tmp_path / "home") | s.tree(lab.home)) == before, "no cloud token is stored (planted mistake 23)"


def test_tc46_poisson_approve_inside_the_container_starts_the_plan_with_no_name(labs: Any) -> None:
    """`poisson approve NAME` inside the container starts the plan, and the chat sends no name."""
    lab = labs()
    plan = lab.plan(kind="smoke")
    env = lab_env(lab, USER="ada", LOGNAME="ada", GIT_AUTHOR_NAME="Ada Lovelace")
    term = s.Term([__import__("sys").executable, "-m", "poisson_labs", "approve", plan["name"]], env=env, cwd=lab.folder)
    try:
        term.expect(r"\[y/N\]", 60)
        term.line("y")
        term.wait(120)
    finally:
        term.close()
    held = lab.api.get(f"/plans/{plan['name']}").must_be(200).json
    assert held["job"] is not None, f"the plan did not start:\n{term.transcript[-2000:]}"
    job = lab.api.get(f"/jobs/{held['job']}").must_be(200).json
    assert job["started"]["by"]["name"] is None, "the chat sent a person's name on the team container"
    assert job["started"]["client"] in ("chat", "cli")


def test_n7_the_chat_writes_the_send_setting_with_no_name_under_poisson_team(labs: Any) -> None:
    """The chat's `/cloud send on|off` (O17) sends `by` with no name."""
    lab = labs()
    env = lab_env(lab, USER="ada", LOGNAME="ada", GIT_AUTHOR_NAME="Ada Lovelace")
    term = s.Term([__import__("sys").executable, "-m", "poisson_labs"], env=env, cwd=lab.folder)
    try:
        term.expect(r"(?m)^\s*>|›|❯", 60)
        term.line("/cloud send on")
        assert s.poll(lambda: lab.api.get(f"/systems/{s.SYSTEM}/send").json.get("send") is True, 30), "waited, and it did not come"
        term.line("/exit")
        term.wait(60)
    finally:
        term.close()
    assert lab.api.get(f"/systems/{s.SYSTEM}/send").json["send"] is True, f"the chat did not write the setting:\n{term.transcript[-2000:]}"
    records = [json.loads(line) for line in (lab.folder / ".poisson" / "lab" / "consent.jsonl").read_text().splitlines() if line.strip()]
    assert records and records[-1].get("by") in (None, {"id": "local", "name": None}), records[-1]
    assert "ada" not in json.dumps(records[-1]).lower() and "lovelace" not in json.dumps(records[-1]).lower()


def test_n19_f0_reads_a_key_from_the_keys_folder_and_holds_it_in_no_environment_of_its_own(labs: Any, tmp_path: Path) -> None:
    """F0 finds a key as a file in `POISSON_LAB_KEYS_DIR`, says so in O5
    as `where: "file"`, and passes it only to the Prove child that runs the system."""
    keys = tmp_path / "keys"
    keys.mkdir(mode=0o700)
    marker = "sk-" + "proj-F14N19MARKERq1w2e3r4t5"
    lab = labs(scene="no_key", environ={"POISSON_LAB_KEYS_DIR": str(keys)})
    name = lab.fx.environ_names["key"]
    (keys / name).write_text(marker)
    os.chmod(keys / name, 0o600)
    os.environ.pop(name, None)
    found = {k["name"]: k for k in lab.api.get("/keys").must_be(200).json["keys"]}
    assert found[name]["found"] is True and found[name]["where"] == "file", found[name]
    plan = lab.plan(kind="smoke")
    assert plan["ready"] is True, plan.get("not_ready")
    started = lab.api.post(f"/plans/{plan['name']}/start", {})
    assert started.status == 202, started.text
    assert s.poll(lambda: lab.api.get(f"/jobs/{plan['name']}").json["status"] in ("done", "failed", "stopped"), 60), "waited, and it did not come"
    assert marker not in json.dumps(dict(os.environ)), "F0's own process holds the key in its environment"
    assert s.holds_bytes(lab.home, marker.encode()) == [] and s.holds_bytes(lab.folder, marker.encode(), skip=(".git",)) == []
    assert marker not in json.dumps(lab.api.get("/keys").json)
