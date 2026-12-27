"""What a second terminal, a copied folder, a clock set back, a lost connection, a full disk and Ctrl-C do to
sending. What a person said yes to is what is sent, whatever happens between the yes and the request;
what stops half way leaves less sent and not more; and each line says what is known by then."""

from __future__ import annotations

import fcntl
import json
import os
import pty
import resource
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import termios
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn, document
from poisson_contract_tests.cloud import Answer, Request

CHANGED = ("The sign-in on this machine changed meanwhile, so your answer was not kept and nothing is sent. "
           "To turn sending on, run poisson cloud send on.\n")
ANOTHER_SIGN_IN = "not sent: the sign-in on this machine changed meanwhile.\n"
ANOTHER_YES = "not sent: sending was turned on again meanwhile.\n"
NO_LOG = "not sent: the send log in ~/.poisson/cloud cannot be written, so nothing was sent.\n"
NOT_IN_LOG = ("The send log in ~/.poisson/cloud could not be written, so this is not in it, and it may be sent again. "
              "Only one copy is kept.\n")
ENDED_NOT_NOTED = lines.SIGNED_OUT.rstrip("\n") + " This could not be written to ~/.poisson/cloud.\n"
AS_IT_WAS = "This machine's answer is as it was."


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def names(cloud: StandIn) -> list[str]:
    return [one.json["name"] for one in cloud.received("C1")]


def send(box: Box, word: str, *typed: Any, **how: Any) -> tuple[int, str]:
    ran = box.at_terminal("cloud", "send", word, typed=list(typed), **how)
    return ran.code, ran.out


def while_read(lab: f3_lab.LabStand, does: Callable[[], Any], call: str = "O43") -> None:
    """Something done in another terminal while the local server answers this call for the first time."""
    done: list[bool] = []

    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        if not done:
            done.append(True)
            lab.lock.release()          # the other terminal asks the same server
            try:
                does()
            finally:
                lab.lock.acquire()
        return usual

    lab.instead[call] = answer


def while_sent(cloud: StandIn, does: Callable[[], Any]) -> None:
    """Something done in another terminal while the first result is on its way."""

    def answer(request: Request, usual: Callable[[], Answer]) -> Answer:
        given = usual()
        does()
        return given

    cloud.script("C1", answer)


def another_team(box: Box, cloud: StandIn) -> None:
    assert box.run("logout").code == 0
    box.signed_in(cloud, member="other_admin")


# --- the one gate -------------------------------------------------------------------------------------------------


def turned_off(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    assert box.at_terminal("cloud", "send", "off").out == lines.OFF
    return lines.missing("off")


def signed_out(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    assert box.run("logout").code == 0
    return lines.missing("signed out")


def signed_in_to_another_team(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    another_team(box, cloud)
    return ANOTHER_SIGN_IN


def another_folder_at_the_path(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    was = box.project.rename(box.project.with_name("moved-away"))
    shutil.copytree(was, box.project)
    return lines.missing("no yes")


def registered_under_another_name(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    # The server goes on answering for the old name; the pointer on disk is what says whose folder it is.
    pointer = lab.home / "systems" / "cs-agents.json"
    pointer.rename(pointer.with_name("another.json"))
    return lines.missing("no yes")


def another_system_id(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    file = box.project / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace("cs-agents-prod", "cs-agents-next"), encoding="utf-8")
    return lines.OTHER_ID


def turned_off_and_on_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> str:
    turned_off(box, cloud, lab)
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on", rest="n\n").code == 0
    return ANOTHER_YES


CHANGES = [turned_off, signed_out, signed_in_to_another_team, another_folder_at_the_path, registered_under_another_name, another_system_id,
           turned_off_and_on_again]


@pytest.mark.parametrize("change", CHANGES)
@pytest.mark.parametrize("how", ["now", "one", "earlier", "the chat"])
def test_what_changed_while_the_first_result_was_read_stops_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str,
                                                                change: Callable[[Box, StandIn, f3_lab.LabStand], str]) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two")):
        lab.made(name, ended=at - (3600 if how == "earlier" else 0))
    line: list[str] = []
    while_read(lab, lambda: line.append(change(box, cloud, lab)))
    if how == "the chat":
        said = box.chat().out
        assert "sent      " not in said and "not sent" not in said, said
    else:
        code, said = send(box, how, *(["y\n"] if how == "earlier" else []))
        assert code == 1 and said.endswith(line[0] + (lines.count(0, 2) if how == "earlier" else "")), said
    assert cloud.received("C1") == [], "it went all the same"


@pytest.mark.parametrize("change", CHANGES[2:])
def test_what_changed_while_the_first_result_was_on_its_way_stops_the_next(box: Box, cloud: StandIn, lab: f3_lab.LabStand,
                                                                          change: Callable[[Box, StandIn, f3_lab.LabStand], str]) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two")):
        lab.made(name, ended=at)
    line: list[str] = []
    if change in (signed_in_to_another_team, turned_off_and_on_again):
        # These ask the stand-in cloud something, which answers one call at a time: the first is answered by then.
        while_read(lab, lambda: line.append(change(box, cloud, lab)), "O43")
        first, lab.instead["O43"] = lab.instead["O43"], lambda asked, usual: usual if len(lab.asked("O43")) == 1 else first(asked, usual)
    else:
        while_sent(cloud, lambda: line.append(change(box, cloud, lab)))
    assert send(box, "now") == (1, lines.sent("one") + line[0])
    assert names(cloud) == ["one"]


def test_a_no_to_an_earlier_result_holds_for_a_pass_that_is_already_going(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for name in ("one", "two"):
        lab.made(name)
        box.clock.advance(1)

    def again() -> None:
        box.at_terminal("cloud", "send", "off")
        box.clock.advance(9)
        assert box.at_terminal("cloud", "send", "on", rest="n\n").code == 0

    while_read(lab, again)
    assert send(box, "now") == (1, ANOTHER_YES)
    assert box.answers()[0]["earlier"] == "no" and names(cloud) == []
    assert send(box, "now") == (0, lines.NONE_WAITS), "both ended before the yes that stands"


def test_each_batch_of_ids_is_asked_about_only_while_all_of_it_holds(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(1001):
        lab.made(f"result-{at:04}", ended=-7200 + at)

    def off(request: Request, usual: Callable[[], Answer]) -> Answer:
        lab.set_send(False)
        return usual()

    cloud.script("C2", off)
    assert send(box, "earlier") == (1, lines.missing("off"))
    assert [len(one.json["ids"]) for one in cloud.received("C2")] == [1000] and cloud.received("C1") == []


# --- one home --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("given", ["absolute", "relative"])
def test_the_server_and_the_folder_are_looked_for_under_one_home(box: Box, cloud: StandIn, given: str) -> None:
    """Two homes hold a system of the same name and id, at two folders. The yes given for one sends nothing of the other."""
    theirs = f3_lab.LabStand(box)
    elsewhere = box.home / "elsewhere"
    theirs.home.rename(elsewhere)
    theirs.home = elsewhere
    box.holds(theirs)
    other = box.home / "work" / "other-copy"
    other.mkdir()
    (other / "poisson.toml").write_text(s.WITH_CAP + "\n[cloud]\nsend = true\n", encoding="utf-8")
    theirs.register(other)
    ours = box.lab()
    box.sends(cloud)
    ours.set_send(False)
    theirs.made(lines.RESULT)
    home = str(elsewhere) if given == "absolute" else os.path.relpath(elsewhere, box.project)
    for word in ("now", "earlier", lines.RESULT):
        assert send(box, word, env={"POISSON_LAB_HOME": home}) == (1, lines.NO_SYSTEM)
    assert lines.sent() not in box.chat(env={"POISSON_LAB_HOME": home}).out
    assert cloud.requests == []
    # In that home's own folder it sends as anywhere.
    home = str(elsewhere) if given == "absolute" else os.path.relpath(elsewhere, other)
    assert box.at_terminal("cloud", "send", "on", cwd=other, env={"POISSON_LAB_HOME": home}, typed=["y\n"]).code == 0
    assert names(cloud) == [lines.RESULT]


# --- a question belongs to the sign-in it was asked for -----------------------------------------------------------------


@pytest.mark.parametrize("typed", ["y\n", "n\n"])
@pytest.mark.parametrize("where", ["login", "chat"])
def test_the_answer_to_the_question_is_kept_only_for_the_sign_in_it_named(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str, typed: str) -> None:
    def answer(shown: str) -> str:
        another_team(box, cloud)
        return typed

    if where == "login":
        cloud.approve_next = "member"
        said = box.at_terminal("login", at=cloud, typed=[answer]).out
    else:
        box.signed_in(cloud)
        said = box.chat(answer).out
    assert lines.QUESTION + " " + CHANGED in said, said
    assert box.answers() == [] and lab.asked("O17") == [] and lab.send_setting()["send"] is False
    assert cloud.received("C1") == cloud.received("C2") == []


def test_a_yes_to_the_offer_sends_to_the_team_it_named_or_to_none(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    another_team(box, cloud)
    assert box.at_terminal("cloud", "send", "on").code == 0
    assert box.run("logout").code == 0
    box.signed_in(cloud)
    lab.made(lines.RESULT, ended=-3600)
    cloud.requests.clear()

    def yes(shown: str) -> str:
        another_team(box, cloud)
        return "y\n"

    code, said = send(box, "earlier", yes)
    assert code == 1 and said.endswith("[y/N] " + ANOTHER_SIGN_IN), said
    assert cloud.received("C1") == [] and [one["earlier"] for one in box.answers()] == [None, None]


@pytest.mark.parametrize("word", ["on", "off"])
def test_how_names_are_written_stays_as_another_terminal_left_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    """A teammate's edit lands between anything the command reads and what it writes."""
    box.sends(cloud)
    file = box.project / "poisson.toml"

    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        text = file.read_text(encoding="utf-8")
        file.write_text(text.replace("[cloud]\n", '[cloud]\ntool_names = "keyed"\nkey_env = "DESK_KEY"\n'), encoding="utf-8")
        if "tool_names" in asked.body:          # what is given is written, over what is there
            now = file.read_text(encoding="utf-8")
            file.write_text(now.replace('tool_names = "keyed"\nkey_env = "DESK_KEY"', f'tool_names = "{asked.body["tool_names"]}"'), encoding="utf-8")
        lab.set_send(asked.body["send"])
        return 200, lab.send_setting()

    lab.instead["O17"] = answer
    assert send(box, word)[0] == 0
    assert {**lab.send_setting(), "send": None} == {"schema": "poisson.api.send/1", "send": None, "tool_names": "keyed", "key_env": "DESK_KEY"}


# --- half way is the safe half ---------------------------------------------------------------------------------------------


REFUSED = f3_lab.refusal(409, "refused", "lab_folder_not_own", "The folder .poisson/lab here is a link, so nothing was written.")


@pytest.mark.parametrize("word", ["off", "on"])
def test_answers_that_others_can_write_are_not_made_good_by_a_change_that_was_refused(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    box.answers_file.chmod(0o620)
    lab.instead["O17"] = REFUSED
    assert send(box, word)[0] == 1
    del lab.instead["O17"]
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.requests == []


def test_a_no_stands_though_the_setting_could_not_be_turned_off(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    lab.instead["O17"] = REFUSED
    assert send(box, "off") == (1, REFUSED[1]["sentence"] + "\nNothing more of cs-agents is sent from this machine. [cloud] send is on in poisson.toml.\n")
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.requests == []


def killed(box: Box, lab: f3_lab.LabStand) -> None:
    """The command that asks to write the setting is killed while it waits for the answer."""
    before = box.log.stat().st_size

    def kill(asked: f3_lab.Seen, usual: Any) -> Any:
        pid = [one["pid"] for one in box.events(before) if one["kind"] == "connected"][-1]
        os.kill(pid, signal.SIGKILL)
        return REFUSED

    lab.instead["O17"] = kill


def test_turning_on_that_was_cut_off_leaves_no_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)                      # a teammate's commit
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    killed(box, lab)
    assert send(box, "on")[0] == -signal.SIGKILL
    del lab.instead["O17"]
    box.clock.advance(5)
    lab.made(lines.RESULT)
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.received("C1") == []


def test_turning_off_that_was_cut_off_leaves_no_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    killed(box, lab)
    assert send(box, "off")[0] == -signal.SIGKILL
    del lab.instead["O17"]
    lab.made(lines.RESULT)
    assert send(box, "now") == (1, lines.missing("no yes")) and cloud.received("C1") == []


@pytest.mark.parametrize("key", ["address", "team", "system_id", "at"])
def test_a_damaged_answer_takes_no_other_with_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand, key: str) -> None:
    box.sends(cloud)
    held = json.loads(box.answers_file.read_text(encoding="utf-8"))
    held["answers"].insert(0, {name: value for name, value in held["answers"][0].items() if name != key})
    box.answers_file.write_text(json.dumps(held), encoding="utf-8")
    lab.made(lines.RESULT)
    assert send(box, "now") == (0, lines.sent())
    assert send(box, "off") == (0, lines.OFF)
    assert [one["send"] for one in box.answers()] == ["no"] and lab.send_setting()["send"] is False


# --- what a line says is so ----------------------------------------------------------------------------------------------------


def written_and_refused(lab: f3_lab.LabStand) -> None:
    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        lab.set_send(asked.body["send"])
        return f3_lab.refusal(503, "unavailable", "write_failed", "A file could not be written.")

    lab.instead["O17"] = answer


def test_a_setting_that_was_written_though_the_server_refused_is_said_as_it_is(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    written_and_refused(lab)
    assert send(box, "on") == (1, f"A file could not be written.\n[cloud] send is on in poisson.toml. {AS_IT_WAS}\n")
    assert box.answers() == [] and lab.send_setting()["send"] is True
    assert send(box, "off") == (1, "A file could not be written.\nNothing more of cs-agents is sent from this machine. [cloud] send is off in poisson.toml.\n")


def test_a_setup_file_that_cannot_be_read_after_a_refusal_is_said_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        (box.project / "poisson.toml").write_text("[system\n", encoding="utf-8")
        return f3_lab.refusal(503, "unavailable", None, "The lab cannot reach what it needs.")

    box.signed_in(cloud)
    lab.instead["O17"] = answer
    said = send(box, "on")[1]
    assert said == f"The lab cannot reach what it needs.\npoisson.toml cannot be read now, so look at [cloud] send in it. {AS_IT_WAS}\n"


def test_a_yes_that_could_not_be_put_in_its_place_is_said_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)

    def answer(asked: f3_lab.Seen, usual: Any) -> Any:
        lab.set_send(True)
        (box.answers_file / "in the way").mkdir(parents=True)
        return 200, lab.send_setting()

    lab.instead["O17"] = answer
    assert send(box, "on") == (1, f"[cloud] send is on in poisson.toml.\nThis machine's answer could not be written to ~/.poisson/cloud. {AS_IT_WAS}\n")


def lost(cloud: StandIn) -> None:
    cloud.script("C1", s.carried_out_and_lost())


def not_known(name: str = lines.RESULT, *, again: bool = True) -> str:
    then = " It is tried again the next time the lab is used here, and only one copy is kept." if again else ""
    return f"not known {name}: the connection ended before Poisson Cloud answered, so it may have been sent.{then}\n"


def test_an_answer_that_was_lost_is_not_said_as_not_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    lost(cloud)
    assert send(box, "now") == (1, not_known())
    assert len(cloud.records()) == 1, "the stand-in was to hold it"
    shown = box.run("cloud").out
    assert "  last try      not known (no_answer), " in shown and "poisson cloud send now says why." in shown
    lost(cloud)
    assert send(box, lines.RESULT) == (1, not_known(again=False))
    assert send(box, "now") == (0, lines.sent()) and len(cloud.records()) == 1, "only one copy is kept"


def test_where_nothing_left_it_is_said_as_not_reached(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud._stop()
    assert send(box, "now") == (1, lines.unreachable())
    assert box.sent()[-1]["reason"] == "unreachable"


def test_what_another_terminal_sent_meanwhile_is_not_counted_as_left(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    made = [f"result-{at:02}" for at in range(26)]
    for at, name in enumerate(made):
        lab.made(name, ended=at)
    while_read(lab, lambda: send(box, made[-1]))
    assert send(box, "now") == (0, "".join(lines.sent(name) for name in made[:-1]))
    assert send(box, "now") == (0, lines.NONE_WAITS)


def test_only_a_401_ends_a_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", document(409, {"error": "refused", "reason": "signed_out", "sentence": "This one is not taken.", "next": None}))
    assert send(box, "now") == (1, lines.refused("This one is not taken."))
    assert box.account()["cli_ended_at"] is None
    assert box.run("logout").code == 0 and len(cloud.received("C27")) == 1


def test_an_end_that_cannot_be_written_down_is_said(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two", "three")):
        lab.made(name, ended=at)
    assert send(box, "one")[0] == 0
    cloud.end_token(str(box.token()))
    cloud.requests.clear()
    box.cloud_folder.chmod(0o500)
    try:
        assert send(box, "now") == (1, ENDED_NOT_NOTED)
    finally:
        box.cloud_folder.chmod(0o700)
    assert names(cloud) == ["two"] and box.account()["cli_ended_at"] is None


# --- the log ------------------------------------------------------------------------------------------------------------------------


def test_a_log_that_others_can_write_is_not_written_and_nothing_leaves(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    box.log_file.touch()
    box.log_file.chmod(0o620)
    assert send(box, "now") == (1, NO_LOG) and cloud.requests == []
    box.log_file.chmod(0o600)
    assert send(box, "now") == (0, lines.sent())


@contextmanager
def no_file_over(size: int) -> Iterator[None]:
    """The disk is full, for whatever a command writes past this many bytes of a file."""
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, before[1]))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, before)


@pytest.mark.parametrize("room", [0, 40], ids=["no byte fits", "a part of the line fits"])
def test_a_receipt_that_cannot_be_kept_is_said_and_the_next_is_not_begun(box: Box, cloud: StandIn, lab: f3_lab.LabStand, room: int) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two")):
        lab.made(name, ended=at)
    size = 4 << 20                      # more than any other file a command writes here
    box.log_file.write_bytes(b"x" * (size - 1) + b"\n")
    box.log_file.chmod(0o600)
    with no_file_over(size + room):
        assert send(box, "now") == (1, lines.sent("one") + NOT_IN_LOG)
    assert names(cloud) == ["one"]
    # What was left of that line takes nothing of the next one with it.
    assert send(box, "now") == (0, lines.sent("one") + lines.sent("two"))
    assert send(box, "now") == (0, lines.NONE_WAITS)


def test_a_line_that_was_cut_off_takes_no_other_with_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    box.log_file.write_text('{"at": "2026-12-28T12:0', encoding="utf-8")
    box.log_file.chmod(0o600)
    assert send(box, "now") == (0, lines.sent())
    assert send(box, "now") == (0, lines.NONE_WAITS) and names(cloud) == [lines.RESULT]


# --- what is never printed or kept, and what is never a yes -----------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["before the cut", "over the cut", "in a longer word"])
def test_a_token_that_poisson_cloud_sends_back_is_neither_shown_nor_kept(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str) -> None:
    box.sends(cloud)
    token = str(box.token())
    said = {"before the cut": f"Not taken: {token} is known.", "over the cut": "x" * 270 + " " + token, "in a longer word": f"token={token};again"}[where]
    for reason in (token, "sending_off", "held_differs"):
        lab.made(reason[:12])
        cloud.script("C1", document(409, {"error": "refused", "reason": reason, "sentence": said, "next": token}))
        assert not s.marked(send(box, reason[:12])[1])
        assert not s.marked(box.run("cloud", "--json").said) and not s.marked(box.run("cloud").said)
    lab.made(lines.RESULT)
    cloud.script("C1", lambda request, usual: Answer(201, {**usual().body, "received_at": token}))
    assert send(box, lines.RESULT) == (0, lines.sent())
    assert box.marked_files() == [] and token[:20] not in box.log_file.read_text(encoding="utf-8")


UNFINISHED = "y" + s.END + s.END


@pytest.mark.parametrize("where", ["login", "chat"])
def test_a_y_with_no_enter_after_it_is_no_answer(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str) -> None:
    if where == "login":
        cloud.approve_next = "member"
        box.at_terminal("login", at=cloud, typed=[UNFINISHED])
    else:
        box.signed_in(cloud)
        box.chat(UNFINISHED)
    assert box.answers() == [] and lab.send_setting()["send"] is False and lab.asked("O17") == []


def test_a_y_with_no_enter_after_it_sends_no_earlier_result(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT, ended=-3600)
    assert send(box, "earlier", UNFINISHED)[1].endswith(lines.STAY)
    assert cloud.received("C1") == [] and box.answers()[0]["earlier"] == "no"


def test_another_result_than_the_one_asked_for_is_not_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("one")
    lab.made("two", send=False)
    lab.instead["O43"] = (200, lab.record("two"))
    assert send(box, "now") == (1, "not sent  one: the lab's local server answered with another result.\n")
    assert cloud.requests == [] and box.sent() == []


# --- time ---------------------------------------------------------------------------------------------------------------------------------------


def test_a_result_made_before_the_yes_waits_for_the_offer_also_where_the_clock_was_set_back(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    box.clock.advance(60)
    lab.made("before")
    box.clock.advance(-20)
    assert send(box, "on", "n\n") == (0, lines.ON + "\n" + lines.offer(1) + " " + lines.STAY)
    assert box.answers()[0]["at"] == lab.jobs["before"]["ended_at"]
    box.clock.advance(30)
    lab.made("after")
    assert send(box, "now") == (0, lines.sent("after")) and names(cloud) == ["after"]


SLOW = """
import sys, time
from poisson_labs.cloud import _http
_http.TIMEOUT_S = 1
began = time.monotonic()
try:
    print("ANSWER", _http.call(sys.argv[1], "POST", "/results", client="cli", token="pc_cli_" + "0" * 30, body=b"{}").status)
except _http.CallFailed as failed:
    print("SENT" if failed.sent else "NOT SENT")
print(time.monotonic() - began)
"""


@contextmanager
def slow_server(first: bytes, drops: bytes, gap: float) -> Iterator[tuple[str, list[bytes]]]:
    """A server that answers a byte at a time, each well within any one wait."""
    came: list[bytes] = []
    with socket.create_server(("127.0.0.1", 0)) as server:

        def serve() -> None:
            at, _ = server.accept()
            with at:
                try:
                    came.append(at.recv(65536))
                    at.sendall(first)
                    for one in drops:
                        time.sleep(gap)
                        at.sendall(bytes([one]))
                except OSError:
                    pass

        threading.Thread(target=serve, daemon=True).start()
        yield f"http://127.0.0.1:{server.getsockname()[1]}/api/v1", came


@pytest.mark.parametrize("part", ["the headers", "the body"])
def test_a_call_has_one_limit_for_all_of_it(box: Box, part: str) -> None:
    head = b"HTTP/1.1 201 Created\r\nContent-Length: 200\r\n"
    first, drops = (b"", head + b"X: " + b"x" * 200) if part == "the headers" else (head + b"\r\n", b"x" * 200)
    with slow_server(first, drops, 0.1) as (address, came):
        done = subprocess.run([sys.executable, "-c", SLOW, address], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    said, took = done.stdout.split("\n")[:2]
    assert said == "SENT" and float(took) < 5, done.stdout + done.stderr
    assert came and came[0].startswith(b"POST ")


def test_a_call_that_is_left_before_it_is_connected_is_not_sent(box: Box) -> None:
    """The other side takes the connection and never speaks TLS."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        address = f"https://127.0.0.1:{server.getsockname()[1]}/api/v1"
        done = subprocess.run([sys.executable, "-c", SLOW, address], env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    said, took = done.stdout.split("\n")[:2]
    assert said == "NOT SENT" and float(took) < 5, done.stdout + done.stderr


# --- Ctrl-C, and nobody there ---------------------------------------------------------------------------------------------------------------------


def with_keys(box: Box, *args: str, term: str, then: Callable[[Callable[[bytes], None]], None]) -> bytes:
    """A command at a terminal whose keys are typed when `then` says so, and everything it wrote."""
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 110, 0, 0))
    child = subprocess.Popen([sys.executable, s.CALL, *args], cwd=box.project, env=box.environ({"TERM": term}), stdin=theirs, stdout=theirs,  # noqa: S603
                             stderr=theirs, start_new_session=True, preexec_fn=s.take_terminal)
    raw, ends = b"", time.monotonic() + 60
    threading.Thread(target=then, args=(lambda keys: os.write(ours, keys),), daemon=True).start()
    try:
        more = b""
        while (more or child.poll() is None) and time.monotonic() < ends:
            try:
                more = os.read(ours, 65536) if select.select([ours], [], [], 0.1)[0] else b""
            except OSError:             # Linux's word for a terminal with nobody at its other end
                more = b""
            raw += more
        assert child.poll() is not None, raw.decode("utf-8", "replace")
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
        os.close(theirs)
        os.close(ours)
    return raw


@pytest.mark.parametrize("how", ["drawn", "plain", "typed"])
def test_ctrl_c_stops_a_pass_after_the_result_on_its_way(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    """That one is sent, written down and said; the next is not begun."""
    box.sends(cloud)
    for at, name in enumerate(("one", "two", "three")):
        lab.made(name, ended=at)
    keys: list[Callable[[bytes], None]] = []

    def pressed(request: Request, usual: Callable[[], Answer]) -> Answer:
        given = usual()
        keys[0](b"\x03")
        time.sleep(0.5)
        return given

    cloud.script("C1", pressed)

    def then(typed: Callable[[bytes], None]) -> None:
        keys.append(typed)
        if how != "typed":
            ends = time.monotonic() + 30
            while not box.sent() and time.monotonic() < ends:
                time.sleep(0.05)
            time.sleep(1)
            typed(b"/exit\r" if how == "drawn" else b"/exit\n")

    first = with_keys(box, *(["cloud", "send", "now"] if how == "typed" else []), term="xterm-256color" if how == "drawn" else "dumb", then=then)
    assert names(cloud) == ["one"] and [one["outcome"] for one in box.sent()] == ["sent"]
    assert b"sent      one to Poisson Cloud" in first, first.decode("utf-8", "replace")
    assert send(box, "now") == (0, lines.sent("two") + lines.sent("three"))


LOOKS = """
import os, sys
looked, stat = [], os.stat
def seen(file, *rest, **more):
    if str(file).endswith(os.path.join("cloud", "account.json")):
        looked.append(str(file))
    return stat(file, *rest, **more)
os.stat = seen
from poisson_labs.cli import main
try:
    main([])
finally:
    sys.stderr.write(f"LOOKED {len(looked)}\\n")
"""


def test_a_chat_with_nobody_at_it_does_not_look_for_a_sign_in(box: Box, lab: f3_lab.LabStand) -> None:
    done = subprocess.run([sys.executable, "-c", LOOKS], input="/exit\n", env=box.environ(), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert "LOOKED 0" in done.stderr, done.stdout + done.stderr


SAME = """
from poisson_labs.cloud import _system
from poisson_labs.server import client
import os
print(str(_system.home()) == os.path.abspath(client.home_folder()), _system.home().is_absolute())
"""


@pytest.mark.parametrize("given", [None, "", "a-home", "../a-home", "/tmp/a-home"])
def test_the_home_is_the_one_the_server_is_looked_for_in(box: Box, given: str | None) -> None:
    done = subprocess.run([sys.executable, "-c", SAME], env=box.environ({"POISSON_LAB_HOME": given}), cwd=box.project, capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == ["True", "True"], done.stdout + done.stderr
