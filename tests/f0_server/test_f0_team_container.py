"""What a team container (F14) asks of the local server, beside the team container's own tests
in `tests/f14_team/`.

The links: the links the server builds start at `POISSON_LAB_PUBLIC_ADDRESS` when it is set.
Keys as files: a key kept as a file in `POISSON_LAB_KEYS_DIR` is found (`where: "file"`), and is
given to the one child that runs the system, Prove's sweep, and to no other process.

Every key here is made up, in a folder of the test's own. No key file of anyone's is read.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest

import f0_support as s

PUBLIC = "https://lab.example.internal:8443"
MARKER = "sk-made-up-TEAMPREPMARKERq7w8e9"


# ---------------------------------------------------------------- the links

def test_n1_a_plans_link_and_the_one_time_codes_link_start_at_the_public_address(labs: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = labs()
    monkeypatch.setenv("POISSON_LAB_PUBLIC_ADDRESS", PUBLIC)
    made = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "smoke"}).must_be(201)
    plan = made.json
    assert plan["approve_with"]["url"] == f"{PUBLIC}/{lab.fx.system}/runs/{plan['name']}"
    assert plan["approve_with"]["command"] == f"poisson approve {plan['name']}"
    assert lab.api.get(f"/plans/{plan['name']}").must_be(200).json["approve_with"]["url"] == plan["approve_with"]["url"]
    coded = lab.api.post("/session/code").must_be(201)
    code = coded.json
    assert code["url"] == f"{PUBLIC}/?code={code['code']}"
    for answer in (made, coded):
        assert "localhost" not in answer.text and "127.0.0.1" not in answer.text


@pytest.mark.parametrize("public", ["http://10.0.0.7", "https://lab.example.internal", "https://[2001:db8::7]:8443", "http://lab:80"])
def test_n1_the_address_is_taken_as_given(labs: Any, monkeypatch: pytest.MonkeyPatch, public: str) -> None:
    lab = labs()
    monkeypatch.setenv("POISSON_LAB_PUBLIC_ADDRESS", public)
    code = lab.api.post("/session/code").must_be(201).json
    assert code["url"] == f"{public}/?code={code['code']}"


@pytest.mark.parametrize("unset", [None, ""], ids=["unset", "empty"])
def test_n1_with_no_public_address_the_links_are_this_machines(labs: Any, monkeypatch: pytest.MonkeyPatch, unset: str | None) -> None:
    lab = labs()
    monkeypatch.delenv("POISSON_LAB_PUBLIC_ADDRESS", raising=False)
    if unset is not None:
        monkeypatch.setenv("POISSON_LAB_PUBLIC_ADDRESS", unset)
    port = lab.backend.port
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["approve_with"]["url"] == f"http://localhost:{port}/{lab.fx.system}/runs/{plan['name']}"
    code = lab.api.post("/session/code").must_be(201).json
    assert code["url"] == f"http://localhost:{port}/?code={code['code']}"


def test_n1_the_public_address_changes_no_check_of_host_or_origin(labs: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The address is for links only: the server still answers only its own loopback names."""
    lab = labs()
    monkeypatch.setenv("POISSON_LAB_PUBLIC_ADDRESS", PUBLIC)
    refused = s.send("GET", lab.backend.address + "/health", {"Host": "lab.example.internal:8443"}, None)
    assert refused.status == 400 and refused.json["reason"] == "host"
    assert lab.api.get("/health").status == 200


BAD = ["lab.example.internal", "https://lab.example.internal/", "https://lab.example.internal/lab", "https://lab.example.internal:8443/?x=1",
       "ftp://lab.example.internal", "https://lab example", "https://", "https://lab.example.internal:0", "https://user@lab.example.internal"]


@pytest.mark.parametrize("bad", BAD)
def test_n1_up_refuses_to_start_on_a_value_that_is_no_address(tmp_path: Path, bad: str) -> None:
    box = s.Box(tmp_path)
    try:
        box.env["POISSON_LAB_PUBLIC_ADDRESS"] = bad
        done = box.up()
        assert done.returncode == 1, s.said(done)
        assert done.stderr.strip() == ("poisson up: POISSON_LAB_PUBLIC_ADDRESS is not an address like https://lab.example.com:8443. "
                                       "nothing was started.")
        assert done.stdout == ""
        assert not box.address_file.exists() and s.answers(box.port) is None, "nothing was started"
    finally:
        box.close()


def test_n1_up_prints_the_dashboards_link_at_the_public_address(tmp_path: Path) -> None:
    box = s.Box(tmp_path)
    try:
        box.env["POISSON_LAB_PUBLIC_ADDRESS"] = PUBLIC
        done = box.up()
        assert done.returncode == 0, s.said(done)
        lines = {line.split(None, 1)[0]: line for line in done.stdout.splitlines() if line.strip()}
        assert lines["dashboard"].split()[-1].startswith(PUBLIC + "/?code="), done.stdout
        assert f"http://127.0.0.1:{box.port}/api/v1" in lines["local"], "the server itself is still on loopback"
    finally:
        box.close()


# ---------------------------------------------------------------- keys as files

class FakeSetup:
    """What the server reads of a setup file to find a key: the variable's name."""

    def __init__(self, name: str | None) -> None:
        self.model_key = name
        self.cloud = {"key_env": None}


def keys_folder(tmp: Path, **files: str) -> Path:
    folder = tmp / "keys"
    folder.mkdir(mode=0o700)
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
        (folder / name).chmod(0o600)
    return folder


def test_n19_a_key_file_is_found_by_its_name_and_reported_as_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _calls as calls

    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, MADE_UP_MODEL_KEY=MARKER + "\n")))
    monkeypatch.delenv("MADE_UP_MODEL_KEY", raising=False)
    report = calls.key_report(tmp_path, FakeSetup("MADE_UP_MODEL_KEY"))
    assert report == [{"name": "MADE_UP_MODEL_KEY", "needed_for": "model", "found": True, "where": "file"}]
    assert MARKER not in json.dumps(report) and str(tmp_path) not in json.dumps(report), "never a value, never a path"


def test_n19_a_key_file_is_named_before_the_shell_because_it_is_the_one_the_run_gets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _calls as calls
    from poisson_labs.server import _jobs as jobs

    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, MADE_UP_MODEL_KEY=MARKER)))
    monkeypatch.setenv("MADE_UP_MODEL_KEY", "sk-made-up-the-shells-own")
    assert calls.key_report(tmp_path, FakeSetup("MADE_UP_MODEL_KEY"))[0]["where"] == "file"
    assert jobs.sweep_environment(FakeSetup("MADE_UP_MODEL_KEY"))["MADE_UP_MODEL_KEY"] == MARKER


@pytest.mark.parametrize("case", ["no folder set", "no file", "empty file", "a folder of that name", "another key's file"])
def test_n19_with_no_key_file_the_server_is_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    from poisson_labs.server import _calls as calls
    from poisson_labs.server import _files as files
    from poisson_labs.server import _jobs as jobs

    folder = keys_folder(tmp_path, OTHER_KEY=MARKER)
    monkeypatch.setattr(calls, "in_keychain", lambda name: False)
    monkeypatch.setenv("MADE_UP_MODEL_KEY", "sk-made-up-the-shells-own")
    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(folder))
    if case == "no folder set":
        (folder / "MADE_UP_MODEL_KEY").write_text(MARKER)
        monkeypatch.delenv("POISSON_LAB_KEYS_DIR")
    elif case == "empty file":
        (folder / "MADE_UP_MODEL_KEY").write_text("")
    elif case == "a folder of that name":
        (folder / "MADE_UP_MODEL_KEY").mkdir()
    assert files.key_file("MADE_UP_MODEL_KEY") is None and files.read_key("MADE_UP_MODEL_KEY") is None
    assert calls.key_report(tmp_path, FakeSetup("MADE_UP_MODEL_KEY"))[0]["where"] == "shell"
    assert jobs.sweep_environment(FakeSetup("MADE_UP_MODEL_KEY")) is None, "the child takes the server's environment, as before"
    monkeypatch.delenv("MADE_UP_MODEL_KEY")
    assert calls.key_report(tmp_path, FakeSetup("MADE_UP_MODEL_KEY")) == [
        {"name": "MADE_UP_MODEL_KEY", "needed_for": "model", "found": False, "where": None}]


@pytest.mark.parametrize("name", ["../outside", "a/b", "", ".", "..", "KEY NAME", "KEY\n", "1KEY"])
def test_n19_only_a_variables_name_names_a_key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    from poisson_labs.server import _files as files

    folder = keys_folder(tmp_path)
    (tmp_path / "outside").write_text(MARKER)
    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(folder))
    assert files.key_file(name) is None and files.read_key(name) is None


def test_n19_the_sweeps_environment_is_the_servers_plus_the_one_key_and_the_server_keeps_none(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _jobs as jobs

    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, MADE_UP_MODEL_KEY=f"  {MARKER}\n", OTHER_KEY="sk-made-up-other")))
    monkeypatch.delenv("MADE_UP_MODEL_KEY", raising=False)
    before = dict(os.environ)
    env = jobs.sweep_environment(FakeSetup("MADE_UP_MODEL_KEY"))
    assert env == {**before, "MADE_UP_MODEL_KEY": MARKER}, "the value without the line end, and no other key's file"
    assert dict(os.environ) == before and MARKER not in json.dumps(dict(os.environ))
    assert jobs.sweep_environment(FakeSetup(None)) is None


def test_n19_a_failed_sweeps_last_line_holding_the_files_key_is_never_logged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _jobs as jobs

    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, MADE_UP_MODEL_KEY=MARKER)))
    monkeypatch.delenv("MADE_UP_MODEL_KEY", raising=False)
    line = jobs.Worker._last_line(f"Traceback\nAuthError: bad key {MARKER}\n".encode(), FakeSetup("MADE_UP_MODEL_KEY"))
    assert MARKER not in line and line == "Prove's sweep stopped with an error."
    kept = jobs.Worker._last_line(b"RateLimit: slow down\n", FakeSetup("MADE_UP_MODEL_KEY"))
    assert kept.endswith("RateLimit: slow down")


RECORDER = """#!/bin/sh
# Records whether this child was given the key, then runs the command it stands before.
case "$(env)" in *{marker}*) held=1 ;; *) held=0 ;; esac
printf '%s {tool} %s\\n' "$held" "$*" >> "{log}"
PATH="{rest}" exec {tool} "$@"
"""


def test_n19_no_child_the_server_starts_is_given_the_key(labs: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A whole job, with every child the server starts recorded: Prove's dry run, Prove's sweep,
    Prove's `runs`, Trace and git. None of them holds the key, the sweep that runs the system
    included: the job's gateway, in the server, holds it."""
    from poisson_labs.server import _setup as setups

    lab = labs("no_key")
    name = lab.fx.environ_names["key"]
    if setups.read(lab.folder).model_key is None:
        # The server as `main` has it reads the key's variable from `[model] key_env`, which the
        # fixture's file no longer holds (F11's build moves it). Until then
        # this test names the variable for it. With F11's build in, this branch is not taken.
        monkeypatch.setattr(setups.Setup, "model_key", property(lambda self: name))
    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(keys_folder(tmp_path, **{name: MARKER + "\n"})))
    monkeypatch.delenv(name, raising=False)
    log, rec = tmp_path / "children.log", tmp_path / "rec-bin"
    rec.mkdir()
    rest = os.environ["PATH"]
    for tool in ("poisson-prove", "poisson-trace", "git"):
        (rec / tool).write_text(RECORDER.format(marker=MARKER, tool=tool, log=log, rest=rest), encoding="utf-8")
        (rec / tool).chmod(0o755)
    monkeypatch.setattr("poisson_labs._tools.script_folder", lambda: str(rec))
    monkeypatch.setenv("PATH", str(rec) + os.pathsep + rest)

    found = {k["name"]: k for k in lab.api.get("/keys").must_be(200).json["keys"]}
    assert found[name] == {"name": name, "needed_for": "model", "found": True, "where": "file"}
    plan = lab.api.post(f"/systems/{lab.s}/plans", {"kind": "smoke"}).must_be(201).json
    assert plan["ready"] is True, plan["not_ready"]
    assert lab.api.post(f"/plans/{plan['name']}/start", {}).status == 202
    assert s.until(lambda: lab.api.get(f"/jobs/{plan['name']}").json["status"] in ("done", "failed", "stopped"), 60)
    lab.api.get(f"/systems/{lab.s}/runs")
    lab.api.get(f"/systems/{lab.s}")

    children = [line.split(" ", 2) for line in log.read_text(encoding="utf-8").splitlines()]
    sweeps = [c for c in children if c[1] == "poisson-prove" and c[2].split()[0] == "sweep" and "--dry-run" not in c[2].split()]
    others = [c for c in children if c not in sweeps]
    assert len(sweeps) == 1 and sweeps[0][0] == "0", f"the sweep that runs the system holds no key: {sweeps}"
    assert {c[1] for c in others} >= {"poisson-prove", "git"}, f"other children were started and recorded: {others}"
    assert any("--dry-run" in c[2].split() for c in others), "the dry run among them"
    assert [c for c in others if c[0] != "0"] == [], "no other child holds the key"
    assert MARKER not in json.dumps(dict(os.environ)), "the server's own environment never holds it"
    for root in (lab.home, lab.folder):
        for path in root.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                assert MARKER.encode() not in path.read_bytes(), f"the key is written to {path.name}"
    for path in ("/keys", f"/jobs/{plan['name']}", f"/jobs/{plan['name']}/log", f"/plans/{plan['name']}"):
        assert MARKER not in lab.api.get(path).text


def test_n19_the_key_file_itself_is_left_as_it_was(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _files as files

    folder = keys_folder(tmp_path, MADE_UP_MODEL_KEY=MARKER + "\n")
    monkeypatch.setenv("POISSON_LAB_KEYS_DIR", str(folder))
    file = folder / "MADE_UP_MODEL_KEY"
    before = (file.read_bytes(), stat.S_IMODE(file.stat().st_mode), file.stat().st_mtime_ns, sorted(p.name for p in folder.iterdir()))
    assert files.read_key("MADE_UP_MODEL_KEY") == MARKER
    assert (file.read_bytes(), stat.S_IMODE(file.stat().st_mode), file.stat().st_mtime_ns, sorted(p.name for p in folder.iterdir())) == before
