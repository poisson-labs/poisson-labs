"""F2's tests of `poisson up`, `poisson down` and the server line of `doctor`.

1. `poisson up` and `poisson down` are commands. They are not in the reserved list, and the line
   for a word outside the tree names them among the first words.
2. `poisson doctor` gains one line, straight after `git`, and `poisson.cli.doctor/1` one field,
   `server`: 19 fields. A stopped server is no failure.

What `up` and `down` do to a server is F0's, and `tests/f0_server/` holds it. Here: the command
line, the help, and that `doctor` and `down` with no server start nothing and write nothing.
"""

from __future__ import annotations

import socket
from pathlib import Path

import pytest
from f2_support import (
    COMMANDS,
    DOCTOR_KEYS,
    F2_3_NAMES,
    FIRST_WORDS,
    GIT,
    READY,
    RESERVED_COMMANDS,
    SCENES,
    TREE,
    WORLDS,
    Box,
    one_document,
    reserved_in_spec,
    unbuilt,
    value,
)

# `look` reads the keyless demo.
FIVE = "approve, doctor, down, github, init, look, mcp, open, setup, up, version"
SERVER_KEYS = ["state", "address", "started_at", "contract", "version"]
STOPPED = {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None}
STOPPED_LINE = "stopped · poisson up"
UP_USAGE = "poisson up [--port N] [--foreground]"
DOWN_USAGE = "poisson down"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --- the tree -------------------------------------------------------------------------------------


def test_f2_s3_up_and_down_are_in_the_tree_with_their_flags() -> None:
    assert ("up",) in COMMANDS and ("down",) in COMMANDS
    assert TREE[("up",)] == {"--port", "--foreground"}
    assert TREE[("down",)] == frozenset()
    assert FIRST_WORDS == ("approve", "doctor", "down", "github", "init", "look", "mcp", "open", "setup", "up", "version")


def test_f2_s3_up_and_down_have_left_the_reserved_list() -> None:
    commands, _ = reserved_in_spec()
    assert "up" not in commands and "down" not in commands
    assert set(RESERVED_COMMANDS) == commands == set(F2_3_NAMES)
    assert sorted(RESERVED_COMMANDS) == ["login", "logout"]


@pytest.mark.parametrize("word", ["frobnicate", "login", "serve"])
def test_f2_s3_the_line_for_a_word_outside_the_tree_names_the_five_first_words(box: Box, word: str) -> None:
    ran = box.run(word)
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == f'poisson: no command "{word}" in this version. the commands are: {FIVE}\n'


def test_f2_s3_a_word_that_is_not_shown_gets_the_same_five(box: Box) -> None:
    ran = box.run("UP")
    assert (ran.code, ran.out) == (2, "")
    assert ran.err == f"poisson: no such command. the commands are: {FIVE}\n"


def test_f2_s3_the_help_of_poisson_names_up_and_down(box: Box) -> None:
    ran = box.run("--help")
    assert ran.code == 0, ran.said
    assert UP_USAGE in ran.out and f"\n{DOWN_USAGE}\n" in ran.out
    # The one line for the chat is set aside, and with it aside help still names nothing
    # unbuilt.
    chat_line = "  poisson                                  open the chat"
    rest = "\n".join(line for line in ran.out.splitlines() if line != chat_line)
    assert [name for name in unbuilt(rest) if name != "chat"] == []


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_f2_s3_up_and_down_each_have_their_own_help(box: Box, flag: str) -> None:
    up, down = box.run("up", flag), box.run("down", flag)
    for ran, usage in ((up, UP_USAGE), (down, DOWN_USAGE)):
        assert (ran.code, ran.err) == (0, ""), ran.said
        assert ran.out.splitlines()[0] == usage
        assert unbuilt(ran.out) == [], "the help names something that is not built"
    assert "--port" in up.out and "--foreground" in up.out
    assert up.out != down.out


def test_f2_s3_help_starts_nothing_and_writes_nothing(box: Box) -> None:
    before = box.picture()
    for line in (("up", "--help"), ("down", "--help"), ("up", "--port", "8000", "--help")):
        ran = box.run(*line, env={"F2_NO_NETWORK": "1"})
        assert ran.code == 0, ran.said
        assert box.programs() == [] and box.audit("network") == [] and box.audit("write") == []
    assert box.picture() == before


WRONG = {
    "up with an unknown flag": ("up", "--bogus"),
    "up with a word after it": ("up", "extra"),
    "up --port with no value": ("up", "--port"),
    "up --port with a word": ("up", "--port", "eight"),
    "up --port 0": ("up", "--port", "0"),
    "up --port over 65535": ("up", "--port", "70000"),
    "up --port given twice": ("up", "--port", "8000", "--port", "8001"),
    "up --foreground with a value": ("up", "--foreground=yes"),
    "up with a shortened flag": ("up", "--fore"),
    "up --json": ("up", "--json"),
    "up --yes": ("up", "--yes"),
    "down with a flag": ("down", "--json"),
    "down with a word after it": ("down", "extra"),
    "down --port": ("down", "--port", "8000"),
}


@pytest.mark.parametrize("why", list(WRONG))
def test_f2_s3_a_wrong_line_after_up_or_down_is_exit_2_and_starts_nothing(box: Box, why: str) -> None:
    line = WRONG[why]
    before = box.picture()
    ran = box.run(*line, env={"F2_NO_NETWORK": "1"})
    assert ran.code == 2, ran.said
    assert ran.out == "" and "Traceback" not in ran.err
    assert ran.err.count("\n") == 1 and ran.err.rstrip().endswith(UP_USAGE if line[0] == "up" else DOWN_USAGE)
    assert box.programs() == [] and box.audit("network") == [] and box.audit("write") == []
    assert box.picture() == before


@pytest.mark.parametrize("form", ["call", "script", "module"])
def test_f2_s3_down_with_no_server_says_so_and_touches_nothing(box: Box, form: str) -> None:
    before = box.picture()
    ran = box.run("down", form=form, env={"F2_NO_NETWORK": "1"})
    assert (ran.code, ran.err) == (0, ""), ran.said
    assert "not running" in ran.out
    assert box.programs() == [] and box.audit("network") == [] and box.audit("write") == [] and box.audit("file") == []
    assert box.picture() == before
    assert not (box.home / ".poisson").exists()


# --- doctor ---------------------------------------------------------------------------------------


def test_f2_s3_doctor_json_has_19_fields_with_server_among_them(box: Box) -> None:
    SCENES["installed"][0](box)
    doc, keys = one_document(box.doctor("--json").out)
    assert keys[0] == "schema" and len(keys) == len(set(keys)) == 19
    assert sorted(keys) == sorted(DOCTOR_KEYS) and "server" in keys
    assert list(doc["server"]) == SERVER_KEYS
    assert doc["server"] == STOPPED


@pytest.mark.parametrize("world", ["everything installed", "nothing installed", "mcp sdk 3.0.0"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_s3_the_server_line_comes_straight_after_git_and_a_stopped_server_fails_nothing(
    box: Box, scene: str, world: str
) -> None:
    given, fails = WORLDS[world]
    make, _ = SCENES[scene]
    box.world(**given)
    make(box)
    ran = box.doctor()
    assert ran.code == (1 if fails else 0), ran.said
    lines = ran.out.splitlines()
    at = [i for i, line in enumerate(lines) if line.startswith("local server")]
    assert len(at) == 1 and lines[at[0] - 1].startswith("git"), ran.out
    assert value(ran.out, "local server") == STOPPED_LINE
    assert box.facts()["server"] == STOPPED


def test_f2_s3_the_ready_screen_has_twelve_lines(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    labelled = [line for line in ran.out.splitlines() if line.strip() and line != READY]
    assert len(labelled) == 12, ran.out
    assert value(ran.out, "git") == GIT
    assert ran.out.splitlines()[-1] == READY


def test_f2_s3_with_no_address_file_doctor_opens_no_connection_and_starts_only_git(box: Box) -> None:
    SCENES["installed"][0](box)
    before = box.picture()
    for flags in ((), ("--json",)):
        ran = box.doctor(*flags, env={"F2_NO_NETWORK": "1"})
        assert ran.code == 0, ran.said
        assert box.audit("network") == [] and box.audit("write") == [] and box.audit("file") == []
        assert [argv[1:] for argv in box.programs()] == [["version"]]
    assert box.picture() == before
    assert not (box.home / ".poisson").exists(), "doctor made the server's home folder"


def address_file(folder: Path, port: int) -> Path:
    folder.mkdir(parents=True, mode=0o700)
    file = folder / "service.address"
    file.write_text(f"http://127.0.0.1:{port}/api/v1\n", encoding="utf-8")
    return file


def test_f2_s3_the_servers_home_is_dot_poisson_lab_under_the_home_folder(box: Box) -> None:
    """With `POISSON_LAB_HOME` unset, the address file is read from `~/.poisson/lab/`."""
    SCENES["installed"][0](box)
    port = free_port()
    address_file(box.home / ".poisson" / "lab", port)
    before = box.picture()
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert value(ran.out, "local server") == f"not answering at localhost:{port} · poisson up"
    assert box.facts()["server"] == {**STOPPED, "state": "not_answering", "address": f"http://127.0.0.1:{port}/api/v1"}
    assert box.picture() == before and box.audit("write") == [] and box.audit("file") == []
    assert ran.out.splitlines()[-1] == READY


def test_f2_s3_poisson_lab_home_moves_the_servers_home(box: Box) -> None:
    SCENES["installed"][0](box)
    port = free_port()
    moved = box.outside / "lab-home"
    address_file(moved, port)
    address_file(box.home / ".poisson" / "lab", free_port())
    ran = box.doctor(env={"POISSON_LAB_HOME": str(moved)})
    assert value(ran.out, "local server") == f"not answering at localhost:{port} · poisson up"
    assert str(moved) not in ran.said


@pytest.mark.parametrize("text", ["", "not an address\n", "http://example.invalid:7878/api/v1\n", "http://127.0.0.1:99999/api/v1\n",
                                  "http://127.0.0.1:7878/elsewhere\n", "\x00\x01\x02"])
def test_f2_s3_an_address_file_that_names_no_loopback_address_is_never_called(box: Box, text: str) -> None:
    """`doctor` asks the loopback address only. A file that holds anything else is read as a
    server that is not answering, and no connection is tried."""
    SCENES["installed"][0](box)
    folder = box.home / ".poisson" / "lab"
    folder.mkdir(parents=True)
    (folder / "service.address").write_text(text, encoding="utf-8")
    ran = box.doctor("--json", env={"F2_NO_NETWORK": "1"})
    assert ran.code == 0, ran.said
    doc, _ = one_document(ran.out)
    assert doc["server"] == {**STOPPED, "state": "not_answering"}
    assert box.audit("network") == []
    assert "example.invalid" not in box.doctor().out
