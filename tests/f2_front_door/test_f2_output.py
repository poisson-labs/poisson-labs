"""F2.18 to F2.21: the two output streams, the exit codes, what no command of F2 ever does, and
the hand-over of `mcp` and `mcp install` to F6."""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import time

import pytest
from f2_support import (
    HELPS,
    LABELS,
    MADE_UP,
    NOT_SHOWN,
    RESERVED_COMMANDS,
    SCENES,
    WORLDS,
    WRONG_F6,
    WRONG_OWN,
    Box,
    line_id,
    one_document,
    plain,
    value,
)

MARK = "F2MARK"
OWN_LINES = [(), ("version",), ("--version",), ("version", "--json"), ("doctor",), ("doctor", "--json")]

# --- F2.18 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("line", [*OWN_LINES, *[h for h in HELPS if h[0] != "mcp"]], ids=line_id)
def test_f2_18_a_result_is_on_standard_output_and_standard_error_is_empty(box: Box, line: tuple[str, ...]) -> None:
    SCENES["installed"][0](box)
    ran = box.run(*line)
    assert ran.code == 0, ran.said
    assert ran.out.strip() != "" and ran.out.endswith("\n")
    assert ran.err == ""


@pytest.mark.parametrize("why", [*WRONG_OWN, *WRONG_F6])
def test_f2_18_an_error_is_on_standard_error_and_standard_output_is_empty(box: Box, why: str) -> None:
    line = {**WRONG_OWN, **WRONG_F6}[why]
    if line[0] == "mcp":
        box.as_built()
    ran = box.run(*line)
    assert ran.out == ""
    assert ran.err.strip() != "" and ran.err.endswith("\n")


@pytest.mark.parametrize("word", [*RESERVED_COMMANDS, MADE_UP[0], NOT_SHOWN["capitals"]])
def test_f2_18_the_line_for_a_word_outside_the_tree_is_on_standard_error(box: Box, word: str) -> None:
    ran = box.run(word)
    assert ran.out == "" and len(ran.err.splitlines()) == 1


@pytest.mark.parametrize("world", [w for w, (_, fails) in WORLDS.items() if fails])
def test_f2_18_when_doctor_finds_a_failure_its_screen_is_still_on_standard_output(box: Box, world: str) -> None:
    box.world(**WORLDS[world][0])
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 1, ran.said
    for label in LABELS:
        value(ran.out, label)
    assert "Traceback" not in ran.err


@pytest.mark.parametrize("world", list(WORLDS))
@pytest.mark.parametrize("scene", ["an empty folder", "a setup file that is not TOML", "installed", "installed, with no git"])
def test_f2_18_with_json_standard_output_is_one_document_and_nothing_else(box: Box, scene: str, world: str) -> None:
    box.world(**WORLDS[world][0])
    SCENES[scene][0](box)
    for line in (("doctor", "--json"), ("version", "--json")):
        ran = box.run(*line)
        assert ran.code in (0, 1), ran.said
        doc, keys = one_document(ran.out)
        assert keys[0] == "schema"
        assert ran.out.count("\n") == ran.out.rstrip("\n").count("\n") + 1, "more than one line break at the end"
        assert ran.err == ""


@pytest.mark.parametrize("line", [("doctor", "--json"), ("version", "--json")], ids=line_id)
def test_f2_18_json_on_a_terminal_is_the_same_document_with_no_colour(box: Box, line: tuple[str, ...]) -> None:
    SCENES["installed"][0](box)
    piped = box.run(*line)
    typed = box.run(*line, terminal=True)
    assert "\x1b" not in typed.out
    assert one_document(typed.out) == one_document(piped.out)


def test_f2_18_colour_is_off_into_a_pipe_and_with_no_color_and_carries_no_meaning(box: Box) -> None:
    SCENES["installed"][0](box)
    piped = box.doctor()
    assert "\x1b" not in piped.out
    typed = box.doctor(terminal=True)
    assert plain(typed.out) == piped.out, "the screen says something in colour that it does not say in words"
    quiet = box.doctor(terminal=True, env={"NO_COLOR": "1"})
    assert quiet.out == piped.out


# --- F2.19 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("why", [*WRONG_OWN, *WRONG_F6])
def test_f2_19_a_wrong_command_line_is_exit_2_for_every_command(box: Box, why: str) -> None:
    line = {**WRONG_OWN, **WRONG_F6}[why]
    box.setup()
    if line[0] == "mcp":
        box.as_built()
    before = box.picture()
    ran = box.run(*line)
    assert ran.code == 2, ran.said
    assert ran.out == "" and ran.err.strip() != ""
    assert "Traceback" not in ran.err
    assert box.picture() == before


@pytest.mark.parametrize("line", [*OWN_LINES, ("--help",), ("doctor", "--help")], ids=line_id)
def test_f2_19_stopped_with_ctrl_c_is_exit_130_with_no_traceback(box: Box, line: tuple[str, ...]) -> None:
    box.setup()
    ran = box.run(*line, env={"F2_STDOUT": "interrupted"})
    assert ran.code == 130, ran.said
    assert "Traceback" not in ran.err and "KeyboardInterrupt" not in ran.err


FAILURES = [f"{MARK} went wrong in /made/up/{MARK}/path.py", "another thing entirely"]


@pytest.mark.parametrize("line", OWN_LINES, ids=line_id)
def test_f2_19_an_unexpected_failure_is_exit_3_with_one_line_and_no_traceback(box: Box, line: tuple[str, ...]) -> None:
    SCENES["installed"][0](box)
    ran = box.run(*line, env={"F2_STDOUT": "fails", "F2_STDOUT_TEXT": FAILURES[0]})
    assert ran.code == 3, ran.said
    assert len(ran.err.splitlines()) == 1 and ran.err.strip()
    for sign in ("Traceback", 'File "', MARK, "RuntimeError", str(box.root), ".py"):
        assert sign not in ran.err, f"{sign} is in the line for an unexpected failure"


def test_f2_19_the_line_for_an_unexpected_failure_is_fixed(box: Box) -> None:
    said = set()
    for line in OWN_LINES:
        for text in FAILURES:
            ran = box.run(*line, env={"F2_STDOUT": "fails", "F2_STDOUT_TEXT": text})
            assert ran.code == 3, ran.said
            said.add(ran.err)
    assert len(said) == 1, f"the line changes with the command or the failure: {sorted(said)}"


def test_f2_19_the_other_exits_are_not_3(box: Box) -> None:
    """A wrong command line, a failure doctor finds and a clean run keep their own codes."""
    assert box.run("frobnicate").code == 2
    assert box.run("version").code == 0
    box.world(mcp=None)
    assert box.doctor().code == 1


def _first_frame(child: subprocess.Popen[bytes], seconds: float) -> bytes:
    """The first line the server writes, or nothing if it writes none in time."""
    assert child.stdout is not None
    until = time.monotonic() + seconds
    read = b""
    while b"\n" not in read and time.monotonic() < until:
        ready, _, _ = select.select([child.stdout], [], [], 0.2)
        if ready:
            chunk = os.read(child.stdout.fileno(), 65536)
            if not chunk:
                break
            read += chunk
    return read


def test_f2_19_poisson_mcp_stopped_with_ctrl_c_is_exit_130(box: Box) -> None:
    """The server is running, since it has answered a client's first message, and
    then it is sent what Ctrl-C sends."""
    box.as_built()
    hello = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "f2-tests", "version": "0"},
        },
    }
    child = subprocess.Popen(
        box.command("call", ("mcp", "--dir", str(box.project))),
        cwd=str(box.project),
        env=box.environ(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert child.stdin is not None
        child.stdin.write((json.dumps(hello) + "\n").encode("utf-8"))
        child.stdin.flush()
        first = _first_frame(child, 60)
        assert first.endswith(b"\n"), f"the server did not answer: {child.poll()}"
        answer = json.loads(first.splitlines()[0])
        assert answer.get("jsonrpc") == "2.0" and answer.get("id") == 1, "F2 printed something before the protocol"
        child.send_signal(signal.SIGINT)
        out, err = child.communicate(timeout=60)
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate()
    assert child.returncode == 130, err.decode("utf-8", "replace")
    assert b"Traceback" not in err and b"KeyboardInterrupt" not in err
    for line in out.splitlines():
        assert json.loads(line).get("jsonrpc") == "2.0", "after Ctrl-C something that is no frame was printed"


# --- F2.20 ----------------------------------------------------------------------------------------

QUIET = [
    *OWN_LINES[:4],
    *[h for h in HELPS if h[0] != "mcp"],
    ("login",),
    ("frobnicate",),
    ("--bogus",),
    ("doctor", "--bogus"),
    ("version", "extra"),
]


@pytest.mark.parametrize("line", QUIET, ids=line_id)
def test_f2_20_no_command_but_doctor_starts_a_program_and_none_opens_a_connection(box: Box, line: tuple[str, ...]) -> None:
    # `mcp` and `mcp install` are F6's: F6.6 and F6.34 hold the same for them.
    SCENES["installed"][0](box)
    free = box.run(*line)
    barred = box.run(*line, env={"F2_NO_NETWORK": "1"})
    assert (barred.code, barred.out, barred.err) == (free.code, free.out, free.err)
    assert barred.code in (0, 2), barred.said
    assert box.audit("network") == []
    assert box.audit("program") == [] and box.git_runs() == []


@pytest.mark.parametrize("line", [("doctor",), ("doctor", "--json"), ("doctor", "--dir", ".")], ids=line_id)
@pytest.mark.parametrize("world", ["everything installed", "nothing installed"])
def test_f2_20_doctor_starts_git_version_and_nothing_else_and_opens_no_connection(
    box: Box, world: str, line: tuple[str, ...]
) -> None:
    box.world(**WORLDS[world][0])
    SCENES["installed"][0](box)
    ran = box.run(*line, env={"F2_NO_NETWORK": "1"})
    assert ran.code in (0, 1), ran.said
    assert box.audit("network") == []
    assert [[os.path.basename(argv[0]), *argv[1:]] for argv in box.programs()] == [["git", "version"]]
    assert box.git_runs() == ["version"]


@pytest.mark.parametrize("line", [*OWN_LINES, ("--help",)], ids=line_id)
def test_f2_20_nothing_but_git_is_looked_for_or_run_from_path(box: Box, line: tuple[str, ...]) -> None:
    """Programs that would leave a mark if anything ran them."""
    SCENES["installed"][0](box)
    for name in ("poisson", "poisson-graph", "claude", "cursor", "codex", "uv", "pip", "python", "python3", "sh"):
        program = box.bin / name
        program.write_text(f"#!/bin/sh\necho ran >> '{box.harness / 'ran.log'}'\n", encoding="utf-8")
        program.chmod(0o755)
    ran = box.run(*line)
    assert ran.code == 0, ran.said
    assert not (box.harness / "ran.log").exists()


# --- F2.21 ----------------------------------------------------------------------------------------
#
# That the arguments typed reach F6 is held by F6's own tests, which enter through
# `poisson_labs.cli:main`: F6.4 (`--dir`), F6.5 (`--setup`), F6.21 to F6.30 (`--for`, `--here`,
# `--repo`, `--accept`, `--repair`, `--dir`). That F2 prints nothing of its own is held for a
# session by F6.3 and for install's first lines by F6.32. What is left is tested here.


def test_f2_21_poisson_mcp_with_no_client_prints_nothing_to_standard_output(box: Box) -> None:
    box.as_built()
    box.setup()
    before = box.picture()
    ran = box.run("mcp", "--dir", str(box.project))  # standard input is already at its end
    assert ran.out == "", "something that is no answer to a client was printed"
    assert "Traceback" not in ran.err
    assert box.picture() == before


def test_f2_21_poisson_mcp_prints_nothing_before_its_first_protocol_frame(box: Box) -> None:
    box.as_built()
    hello = (
        '{"jsonrpc":"2.0","id":7,"method":"initialize","params":{"protocolVersion":"2025-06-18",'
        '"capabilities":{},"clientInfo":{"name":"f2-tests","version":"0"}}}\n'
    )
    done = subprocess.run(
        box.command("script", ("mcp",)),
        cwd=str(box.project),
        env=box.environ(),
        input=hello.encode("utf-8"),
        capture_output=True,
        timeout=120,
    )
    lines = done.stdout.decode("utf-8").splitlines()
    assert lines, done.stderr.decode("utf-8", "replace")
    assert all(json.loads(line).get("jsonrpc") == "2.0" for line in lines)
    assert json.loads(lines[0]).get("id") == 7


def test_f2_21_the_arguments_of_mcp_install_reach_f6_in_whatever_order_they_are_typed(box: Box) -> None:
    box.as_built()
    one = box.run("mcp", "install", "--for", "generic", "--dir", str(box.project), cwd=box.outside)
    two = box.run("mcp", "install", "--dir", str(box.project), "--for", "generic", cwd=box.outside)
    assert one.code == 0, one.said
    assert (two.code, two.out, two.err) == (one.code, one.out, one.err)
    assert str(box.project) in one.out, "the folder typed did not reach the installer"


def test_f2_21_f2_adds_no_line_of_its_own_to_what_mcp_install_prints(box: Box) -> None:
    box.as_built()
    for form in ("call", "script", "module"):
        ran = box.run("mcp", "install", "--for", "generic", form=form)
        assert ran.code == 0, ran.said
        assert ran.err == ""
        assert not set("▁▃▆█▄▂") & set(ran.out) and "poisson labs  " not in ran.out
