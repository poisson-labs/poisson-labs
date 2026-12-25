"""The terminal's token: where it is kept, who reads it, and the places it is never in."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import MARK, broken, changed, hang_up, redirect, says

CANNOT_READ = "The kept sign-in cannot be read. Run poisson login."


def nowhere_but_its_store(box: Box, *rans: s.Ran) -> None:
    """No secret of the stand-in's is in an output, in a file but the token's own, or in the
    arguments or the environment of any program that was started."""
    assert [ran.said for ran in rans if s.marked(ran.said)] == []
    assert box.marked_files() in ([], [str(box.token_file.relative_to(box.root))])
    programs = [event for event in box.events() if event["kind"] == "program"]
    assert [one["argv"] for one in programs if s.marked(json.dumps(one["argv"]))] == [], "a program was given it as an argument"
    assert [one["argv"] for one in programs if s.marked(json.dumps(one["env"]))] == [], "a program was given it in its environment"
    assert [line for line in box.keychain.command_lines() if s.marked(json.dumps(line))] == []


# --- F3.12 ------------------------------------------------------------------------------------------


def test_f3_12_with_a_keychain_the_token_is_there_and_in_no_file(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    (cli,) = [text for text, token in cloud.issued.items() if token.kind == "cli"]
    assert box.keychain.items() == {(s.SERVICE, s.ACCOUNT): cli}
    assert not box.token_file.exists() and box.marked_files() == [] and box.account()["kept"] == "keychain"


@pytest.mark.parametrize("why", ["there is none", "it refuses"])
def test_f3_12_with_no_keychain_the_token_is_one_line_of_a_file_only_this_person_reads(box: Box, cloud: StandIn, why: str) -> None:
    box.no_keychain() if why == "there is none" else box.keychain.refuse()
    box.signed_in(cloud, env={"PYTHONUTF8": "1"})
    (cli,) = [text for text, token in cloud.issued.items() if token.kind == "cli"]
    assert box.token_file.read_text(encoding="utf-8").rstrip("\n") == cli and box.keychain.items() == {}
    assert box.token_file.stat().st_mode & 0o777 == 0o600 and box.cloud_folder.stat().st_mode & 0o777 == 0o700
    assert box.marked_files() == [str(box.token_file.relative_to(box.root))] and box.account()["kept"] == "files"


def test_f3_12_a_file_is_made_readable_by_nobody_else_from_the_start(box: Box, cloud: StandIn) -> None:
    """Also where the shell's own mask would let others read what it makes."""
    box.no_keychain()
    held = os.umask(0)
    try:
        box.signed_in(cloud)
    finally:
        os.umask(held)
    for file in box.cloud_folder.iterdir():
        assert file.stat().st_mode & 0o077 == 0, file.name
    assert box.cloud_folder.stat().st_mode & 0o777 == 0o700


def test_f3_12_the_keychain_is_asked_by_service_and_account_together(box: Box, cloud: StandIn) -> None:
    """Another program's item under the same service, and one under the same account, stay as they are."""
    box.keychain.plant(s.SERVICE, "somebody-else", "not-the-labs")
    box.keychain.plant("another-service", s.ACCOUNT, "not-the-labs-either")
    others = box.keychain.items()
    cloud.approve_next = "member"
    assert box.run("login", at=cloud).code == 0
    assert box.run("cloud").code == 0 and cloud.received("O3")[-1].token == box.keychain.items()[s.SERVICE, s.ACCOUNT]
    assert box.run("logout").code == 0
    assert box.keychain.items() == others
    asked = [line for line in [*box.keychain.command_lines(), *box.keychain.typed()] if line != ["-i"]]
    assert asked and all(line[line.index("-s") + 1] == s.SERVICE and line[line.index("-a") + 1] == s.ACCOUNT for line in asked)


def test_f3_12_the_second_token_is_kept_nowhere(box: Box, cloud: StandIn) -> None:
    ran = box.signed_in(cloud)
    status, out = box.run("cloud"), box.run("logout")
    (mcp,) = [text for text, token in cloud.issued.items() if token.kind == "mcp"]
    for form in (mcp, mcp.encode().hex()):
        assert form not in ran.said + status.said + out.said
        assert [name for name, raw in box.files().items() if form.encode() in raw] == []
        assert form not in box.log.read_text(encoding="utf-8"), "a program was given it"
        assert form not in (box.keychain.store.read_text(encoding="utf-8") if box.keychain.store.exists() else "")
        assert [one.path for one in cloud.requests if form in json.dumps([one.query, one.headers]) or form.encode() in one.raw] == []
    assert not any("pc_mcp" in json.dumps(line) for line in box.keychain.typed())


def test_f3_12_the_second_token_is_in_no_item_and_no_file_while_signed_in(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    (mcp,) = [text for text, token in cloud.issued.items() if token.kind == "mcp"]
    assert [name for name, raw in box.files().items() if mcp.encode() in raw or b"pc_mcp" in raw or b"mcp_token" in raw] == []
    assert box.keychain.items() == {}


# --- F3.13 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_f3_13_no_command_shows_a_token_or_hands_it_to_a_program(box: Box, cloud: StandIn, keychain: bool) -> None:
    if not keychain:
        box.no_keychain()
    box.system()
    rans = [box.signed_in(cloud)]
    for line in (("cloud",), ("cloud", "--json"), ("doctor",), ("doctor", "--json"), ("version", "--json"), ("login",)):
        rans.append(box.run(*line, at=cloud if line == ("login",) else None))
    rans.append(box.run(typed="/cloud\n/doctor\n/exit\n"))
    nowhere_but_its_store(box, *rans)
    rans.append(box.run("logout"))
    nowhere_but_its_store(box, *rans)
    assert [one.path for one in cloud.requests if MARK in one.path or MARK in json.dumps(one.query)] == []


@pytest.mark.parametrize("answer", [hang_up(), broken(), says(503, "unavailable"), redirect("http://127.0.0.1:9/"), broken(200)],
                         ids=["none", "500", "503", "a redirect", "a page"])
@pytest.mark.parametrize("line", [("cloud",), ("cloud", "--json"), ("login",), ("logout",)], ids=lambda line: " ".join(line))
def test_f3_13_a_call_that_fails_shows_no_token(box: Box, cloud: StandIn, line: tuple[str, ...], answer) -> None:  # noqa: ANN001
    box.signed_in(cloud)
    cloud.script("C27" if line == ("logout",) else "O3", answer)
    before = len(cloud.requests)
    ran = box.run(*line, at=cloud if line == ("login",) else None)
    assert cloud.requests[before].token is not None, "the call that carries the token was made"
    assert "Traceback" not in ran.said and "Authorization" not in ran.said and "Bearer" not in ran.said
    nowhere_but_its_store(box, ran)


def test_f3_13_a_sign_in_that_fails_after_the_tokens_shows_none(box: Box, cloud: StandIn) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", changed(team=None))
    ran = box.run("login", at=cloud)
    assert cloud.received("C26")[-1].status == 201 and ran.code == 1, ran.said
    nowhere_but_its_store(box, ran)
    assert box.marked_files() == []


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_f3_13_the_chat_writes_no_line_that_holds_the_token(box: Box, cloud: StandIn, keychain: bool) -> None:
    if not keychain:
        box.no_keychain()
    box.signed_in(cloud)
    token = box.token()
    ran = box.run(typed=f"what is {token} for\n/exit\n")
    assert ran.code == 0, ran.said
    kept = b"\n".join(raw for name, raw in box.files().items() if name.startswith("state"))
    assert b"[a line holding a key was not kept]" in kept
    assert box.marked_files() in ([], [str(box.token_file.relative_to(box.root))])


CHAT_LOG = """
import os
from pathlib import Path
from poisson_labs.chat._files import Files
Files(Path(os.environ["XDG_STATE_HOME"]) / "poisson-labs", os.getcwd(), os.environ).log_error("Traceback\\n  a line\\n  held " + os.environ.pop("A_TEXT"))
"""


def test_f3_13_the_chats_error_log_never_holds_it(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    done = subprocess.run([sys.executable, "-c", CHAT_LOG], env=box.environ({"A_TEXT": str(box.token())}), cwd=box.project, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    log = (box.state / "poisson-labs" / "errors.log").read_text(encoding="utf-8")
    assert "a line" in log and MARK not in log


# --- F3.15 ------------------------------------------------------------------------------------------


def test_f3_15_only_the_terminals_token_is_sent_and_only_under_the_terminals_words(box: Box, cloud: StandIn) -> None:
    box.system()
    box.signed_in(cloud)
    box.run("cloud")
    box.run(typed="/cloud\n/exit\n")
    box.run("login", at=cloud)
    box.run("logout")
    assert {"O3", "C27"} <= set(cloud.calls())
    assert {one.client for one in cloud.requests} <= {"cli", "chat"}
    carried = {one.token for one in cloud.requests if one.token is not None}
    assert carried and {cloud.issued[text].kind for text in carried} == {"cli"}
    assert {one.call for one in cloud.requests if one.token is None} <= {"O2", "C25", "C26"}


# --- F3.55 ------------------------------------------------------------------------------------------

DAMAGED = {
    "a line break": f"pc_cli_{MARK}00000000\nX-Another: header",
    "a return": f"pc_cli_{MARK}00000000\rX-Another: header",
    "a space": f"pc_cli_{MARK} 00000000",
    "outside ascii": f"pc_cli_{MARK}é0000000",
    "a control character": f"pc_cli_{MARK}\x1b[31m0000",
    "too short": MARK,
    "too long": f"pc_cli_{MARK}" + "0" * 200,
    "nothing": "",
}


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
@pytest.mark.parametrize("how", DAMAGED)
def test_f3_55_a_kept_token_that_is_no_token_is_sent_nowhere_and_shown_nowhere(box: Box, cloud: StandIn, how: str, keychain: bool) -> None:
    if not keychain:
        box.no_keychain()
    box.signed_in(cloud)
    cloud.requests.clear()
    if keychain:
        box.keychain.plant(s.SERVICE, s.ACCOUNT, DAMAGED[how])
    else:
        box.token_file.write_text(DAMAGED[how], encoding="utf-8")
    account = box.account_file.read_bytes()
    status = box.run("cloud")
    assert CANNOT_READ in status.lines and status.code != 3, status.said
    box.run(typed="/cloud\n/exit\n")
    out = box.run("logout")
    assert (out.code, out.said) == (1, s.out_unread() + "\n")
    box.account_file.write_bytes(account)
    for ran in (status, out):
        assert not s.marked(ran.said) and "X-Another" not in ran.said and "Traceback" not in ran.said
    assert cloud.requests == [], "it was sent, whole or in part"
    logs = b"".join(raw for name, raw in box.files().items() if name.startswith("state"))
    assert not s.marked(logs) and b"X-Another" not in logs


def test_f3_55_signing_in_over_a_token_that_cannot_be_read_replaces_it(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    box.signed_in(cloud)
    cloud.requests.clear()
    box.token_file.write_text(DAMAGED["a line break"], encoding="utf-8")
    assert box.signed_in(cloud).lines[0] == s.not_read()
    assert cloud.calls() == ["O2", "C25", "C26"] and box.token() in cloud.issued


FAILS = """
import sys, traceback
from poisson_labs.cloud import _http
address, method, path, token, text = sys.argv[1:]
try:
    _http.call(address, method, path, client="cli", token=token, body={"a": text} if method == "POST" else None)
except _http.CallFailed as error:
    print("SAYS", str(error))
    print("HOLDS", repr(error), vars(error), error.args, repr(error.__cause__), error.__suppress_context__ or error.__context__ is None)
    print("".join(traceback.format_exception(error)))
else:
    print("no failure")
"""


@pytest.mark.parametrize("how", ["nothing listens", "no answer", "a damaged token", "not trusted"])
@pytest.mark.parametrize(("method", "path"), [("GET", "/whoami"), ("POST", "/auth/logout")])
def test_f3_55_a_failed_calls_error_holds_its_method_and_path_and_nothing_of_the_request(box: Box, how: str, method: str, path: str) -> None:
    cloud = box.cloud(tls=how == "not trusted")
    token = DAMAGED["a line break"] if how == "a damaged token" else f"pc_cli_{MARK}00000000"
    if how == "nothing listens":
        cloud._stop()
    cloud.script("O3" if method == "GET" else "C27", hang_up())
    done = subprocess.run([sys.executable, "-c", FAILS, cloud.address, method, path, token, "body-of-the-call"], env=box.environ(),
                          cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    said = re.search(r"^SAYS (.*)$", done.stdout, re.MULTILINE)
    assert said is not None and method in said[1] and path in said[1], done.stdout
    assert "None True" in done.stdout, "it carries the error it caught"
    for text in (MARK, "Bearer", "uthorization", "body-of-the-call", "X-Another", "X-Poisson"):
        assert text not in done.stdout, text
    assert how != "a damaged token" or cloud.requests == []


# --- F3.59 ------------------------------------------------------------------------------------------


def test_f3_59_the_keychains_program_is_named_by_its_full_path() -> None:
    """The one test that reads the name as the lab has it. Nothing is started."""
    done = subprocess.run([sys.executable, "-c", "from poisson_labs.cloud import _keep; print(_keep.SECURITY)"],
                          env={"PYTHONPATH": str(s.SRC.parent), "PATH": "", "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == s.KEYCHAIN, done.stderr


def test_f3_59_the_name_stands_once_in_the_cloud_package_and_is_never_looked_for() -> None:
    package = s.SRC / "cloud"
    assert package.is_dir(), "there is no cloud package"
    text = {file.name: file.read_text(encoding="utf-8") for file in sorted(package.rglob("*.py"))}
    assert sum(one.count(f'"{s.KEYCHAIN}"') for one in text.values()) == 1
    assert [name for name, one in text.items() if re.search(r"\bwhich\(|[\"']security[\"']|shell=True|os\.system", one)] == []


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_f3_59_a_program_of_that_name_first_on_path_is_never_started(box: Box, cloud: StandIn, keychain: bool) -> None:
    started = box.harness / "planted"
    planted = box.bin / "security"
    planted.write_text(f"#!/bin/sh\necho \"$@\" >> '{started}'\ncat >> '{started}'\n", encoding="utf-8")
    planted.chmod(0o755)
    if not keychain:
        box.no_keychain()
    ran = box.signed_in(cloud)
    assert f"Its token is kept {s.KEPT_IN_KEYCHAIN if keychain else s.KEPT_IN_FILES}." in ran.out
    assert "until" in box.run("cloud").out and box.run("logout").code == 0
    assert not started.exists(), started.read_text(encoding="utf-8")
    box.nothing_kept()
