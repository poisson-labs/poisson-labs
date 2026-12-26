"""Sending at its edges: a chat with nobody at it, more than a pass takes, an approval typed elsewhere,
a no that comes while results are on their way, and files on this machine that are not as they were left."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn, document
from poisson_contract_tests.cloud import Answer, Request, hang_up, refusal

PLAN, RUN = "cs-agents-compare-9-plan", "cs-agents-compare-9"
NO_LOG = "not sent: the send log in ~/.poisson/cloud cannot be written, so nothing was sent.\n"


def more_wait(many: int) -> str:
    first = "1 more result of cs-agents is waiting. It is" if many == 1 else f"{many} more results of cs-agents are waiting. They are"
    return f"{first} sent the next time the lab is used here, or now with poisson cloud send now.\n"


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def now(box: Box) -> tuple[int, str]:
    ran = box.at_terminal("cloud", "send", "now")
    return ran.code, ran.out


def names(cloud: StandIn) -> list[str]:
    return [one.json["name"] for one in cloud.received("C1")]


def meanwhile(cloud: StandIn, does: Callable[[], Any]) -> None:
    """Something a person does in another window while the first result is on its way."""

    def answer(request: Request, usual: Callable[[], Answer]) -> Answer:
        given = usual()
        does()
        return given

    cloud.script("C1", answer)


# --- a chat with nobody at it -----------------------------------------------------------------------------


def test_a_chat_that_reads_a_script_asks_nothing_and_sends_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    cloud.requests.clear()
    asked = box.run(typed="y\ny\n/exit\n")
    assert lines.QUESTION not in asked.said and box.answers() == [] and cloud.requests == []
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on").code == 0
    box.clock.advance(5)
    lab.made(lines.RESULT)
    lab.run(RUN)
    said = box.run(typed="/cloud\n/verdict\n/exit\n").said
    assert lines.CHAT_SENDS in said and "sent      " not in said
    assert cloud.requests == [] and box.sent() == []
    # The same chat with a person at it does.
    assert lines.sent() in box.chat().out


# --- more than a pass takes ---------------------------------------------------------------------------------


@pytest.mark.parametrize("left", [1, 3])
def test_a_pass_that_leaves_some_says_how_many_and_what_sends_them(box: Box, cloud: StandIn, lab: f3_lab.LabStand, left: int) -> None:
    box.sends(cloud)
    made = [f"result-{at:02}" for at in range(25 + left)]
    for at, name in enumerate(made):
        lab.made(name, ended=at)
    assert now(box) == (1, "".join(lines.sent(name) for name in made[:25]) + more_wait(left))
    assert now(box) == (0, "".join(lines.sent(name) for name in made[25:]))
    assert names(cloud) == made


def test_a_pass_of_the_chat_that_leaves_some_says_it_too_and_the_next_one_sends_them(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(27):
        lab.made(f"result-{at:02}", ended=at)
    assert lines.sent("result-24") + more_wait(2) in box.chat().out
    assert lines.sent("result-25") + lines.sent("result-26") in box.chat().out


def test_a_pass_that_was_stopped_does_not_count_what_is_left(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(27):
        lab.made(f"result-{at:02}", ended=at)
    cloud.script("C1", hang_up())
    code, said = now(box)
    assert code == 1 and said.startswith("not known result-00: ") and said.count("\n") == 1


# --- an approval typed in another folder ----------------------------------------------------------------------


def approve(box: Box, lab: f3_lab.LabStand, cwd: Path) -> s.Ran:
    lab.plan(PLAN, job=RUN)
    ran = box.at_terminal("approve", PLAN, typed=["y"], cwd=cwd)
    assert ran.code == 0 and f"done        {RUN}\n" in ran.out, ran.out
    return ran


@pytest.mark.parametrize("where", ["a folder of no system", "another system's folder"])
def test_an_approval_typed_elsewhere_sends_for_the_plans_own_system(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str) -> None:
    box.sends(cloud)
    elsewhere = another(box, lab) if where == "another system's folder" else box.home
    ran = approve(box, lab, elsewhere)
    assert ran.out.endswith(lines.sent(RUN)) and names(cloud) == [RUN]


def another(box: Box, lab: f3_lab.LabStand) -> Path:
    folder = box.home / "work" / "desk"
    folder.mkdir(exist_ok=True)
    (folder / "poisson.toml").write_text('[system]\nname = "desk"\nid = "desk-prod"\n[cloud]\nsend = true\n', encoding="utf-8")
    lab.register(folder, "desk")
    return folder


def no_yes(box: Box, lab: f3_lab.LabStand) -> None:
    box.answers_file.write_text(json.dumps({"schema": "poisson.lab.cloud_answers/1", "answers": []}), encoding="utf-8")


def setting_off(box: Box, lab: f3_lab.LabStand) -> None:
    lab.set_send(False)


@pytest.mark.parametrize("missing", [no_yes, setting_off])
def test_typed_elsewhere_the_three_are_asked_of_the_plans_system_and_not_of_the_folder(box: Box, cloud: StandIn, lab: f3_lab.LabStand,
                                                                                       missing: Callable[..., None]) -> None:
    """The folder it was typed in sends its own results. The plan's does not."""
    box.sends(cloud)
    desk = another(box, lab)
    assert box.at_terminal("cloud", "send", "on", cwd=desk).code == 0
    entry = next(one for one in box.answers() if one["folder"] == str(desk))
    missing(box, lab)
    kept = [one for one in box.answers() if one["folder"] != str(desk)]
    box.answers_file.write_text(json.dumps({"schema": "poisson.lab.cloud_answers/1", "answers": [*kept, entry]}), encoding="utf-8")
    cloud.requests.clear()
    ran = approve(box, lab, desk)
    assert ran.out.endswith("next        poisson, then /verdict\n") and cloud.requests == [] and lab.previews == []


# --- a no while results are on their way ------------------------------------------------------------------------


def turned_off(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.at_terminal("cloud", "send", "off").out == lines.OFF
    return lines.missing("off")


def turned_off_by_the_repo(box: Box, lab: f3_lab.LabStand) -> str:
    lab.set_send(False)
    return lines.missing("off")


def no_here_and_on_in_the_repo(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.at_terminal("cloud", "send", "off").code == 0
    lab.set_send(True)
    return lines.missing("no yes")


def signed_out(box: Box, lab: f3_lab.LabStand) -> str:
    """The stand-in cloud answers one call at a time, so this one is not confirmed. The sign-in is gone from here."""
    assert "Signed out on this machine: the token is removed." in box.run("logout", env={"F3_TIMEOUT": "0.5"}).out
    return lines.missing("signed out")


@pytest.mark.parametrize("change", [turned_off, turned_off_by_the_repo, no_here_and_on_in_the_repo, signed_out])
@pytest.mark.parametrize("how", ["typed", "the chat", "earlier"])
def test_nothing_more_is_sent_from_the_moment_one_of_the_three_goes(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str,
                                                                    change: Callable[[Box, f3_lab.LabStand], str]) -> None:
    box.sends(cloud)
    for at, name in enumerate(("one", "two", "three")):
        lab.made(name, ended=at - (3600 if how == "earlier" else 0))
    line: list[str] = []
    meanwhile(cloud, lambda: line.append(change(box, lab)))
    if how == "typed":
        assert now(box) == (1, lines.sent("one") + line[0])
    elif how == "earlier":
        ran = box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
        assert (ran.code, ran.out) == (1, "\n" + lines.offer(3, typed=True) + " " + lines.sent("one") + line[0] + lines.count(1, 3))
    else:
        out = box.chat().out
        assert lines.sent("one") in out and "not sent" not in out, "what a person just turned off was told to them as a failure"
    assert names(cloud) == ["one"]


# --- a no is this folder's, whoever signs in next -----------------------------------------------------------------


@pytest.mark.parametrize("state", ["signed out", "another team"])
def test_a_no_takes_back_the_yes_given_under_another_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand, state: str) -> None:
    """`Nothing more of cs-agents is sent from this machine` is said, so it has to stay so."""
    box.sends(cloud)
    assert box.run("logout").code == 0
    if state == "another team":
        box.signed_in(cloud, member="other_admin")
    assert box.at_terminal("cloud", "send", "off", at=cloud).out == lines.OFF
    if state == "another team":
        assert box.run("logout").code == 0
    lab.set_send(True)                      # a teammate's commit
    box.signed_in(cloud)
    box.clock.advance(5)
    lab.made(lines.RESULT)
    cloud.requests.clear()
    assert now(box) == (1, lines.missing("no yes")) and "sent      " not in box.chat().out
    assert cloud.requests == [] and {one["send"] for one in box.answers()} == {"no"}


def test_a_no_for_one_folder_leaves_another_folders_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    desk = another(box, lab)
    assert box.at_terminal("cloud", "send", "on", cwd=desk).code == 0
    assert box.at_terminal("cloud", "send", "off").code == 0
    assert {one["folder"]: one["send"] for one in box.answers()} == {str(box.project): "no", str(desk): "yes"}


# --- files that are not as they were left ----------------------------------------------------------------------------


def not_a_document(file: Path) -> None:
    file.write_text("{", encoding="utf-8")


def another_schema(file: Path) -> None:
    file.write_text(file.read_text(encoding="utf-8").replace("cloud_answers/1", "cloud_answers/2"), encoding="utf-8")


def a_list(file: Path) -> None:
    file.write_text("[]", encoding="utf-8")


def no_time(file: Path) -> None:
    held = json.loads(file.read_text(encoding="utf-8"))
    held["answers"][0]["at"] = "2026-12-28T12:00:05"        # no zone
    file.write_text(json.dumps(held), encoding="utf-8")


def an_odd_entry(file: Path) -> None:
    held = json.loads(file.read_text(encoding="utf-8"))
    held["answers"] = [None, 5, {**held["answers"][0], "send": True}]
    file.write_text(json.dumps(held), encoding="utf-8")


def others_can_write_it(file: Path) -> None:
    file.chmod(0o620)


@pytest.mark.parametrize("how", [not_a_document, another_schema, a_list, no_time, an_odd_entry, others_can_write_it])
def test_answers_that_cannot_be_trusted_are_no_yes_and_the_next_answer_replaces_them(box: Box, cloud: StandIn, lab: f3_lab.LabStand,
                                                                                     how: Callable[[Path], None]) -> None:
    box.sends(cloud)
    how(box.answers_file)
    lab.made(lines.RESULT)
    assert now(box) == (1, lines.missing("no yes")) and cloud.requests == []
    assert box.run("cloud").code == 0
    assert box.at_terminal("cloud", "send", "on", typed=["n\n"]).code == 0
    assert [one["send"] for one in box.answers()] == ["yes"] and box.answers_file.stat().st_mode & 0o777 == 0o600


def test_a_damaged_line_of_the_log_is_passed_over(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("one")
    assert now(box) == (0, lines.sent("one"))
    whole = box.log_file.read_bytes()
    box.log_file.write_bytes(b'{"at": "2026-\n[]\n5\n\xff\xfe\n{"record": "res_1"}\n' + whole + b'{"at": "2026-12-')
    assert now(box) == (0, lines.NONE_WAITS)
    assert "last sent     one, " in box.run("cloud").out


def test_with_no_send_log_to_write_nothing_leaves(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """What was sent could not be written down, so it would be sent again each time."""
    box.sends(cloud)
    lab.made(lines.RESULT)
    box.log_file.mkdir()
    assert now(box) == (1, NO_LOG) and cloud.requests == []
    box.log_file.rmdir()
    assert now(box) == (0, lines.sent())


def test_a_result_that_was_sent_stays_sent_whatever_a_later_try_by_its_name_met(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    assert now(box) == (0, lines.sent())
    for how in (hang_up(), refusal("record_gone")):
        cloud.script("C1", how)
        assert box.at_terminal("cloud", "send", lines.RESULT).code == 1
        assert now(box) == (0, lines.NONE_WAITS)
        assert box.at_terminal("cloud", "send", "earlier").out == lines.NONE_EARLIER


# --- the local server, gone or half gone ------------------------------------------------------------------------------


def test_a_sign_in_with_no_local_server_asks_nothing_it_could_not_keep(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    address = lab.home / "service.address"
    kept = address.read_text(encoding="utf-8")
    address.unlink()
    cloud.approve_next = "member"
    ran = box.at_terminal("login", at=cloud)
    assert ran.code == 0 and ran.out.endswith("Signing in sends nothing.\n" + lines.LOGIN_NO_TERMINAL + "\n") and box.answers() == []
    address.write_text(kept, encoding="utf-8")
    os.utime(address)
    assert lines.QUESTION in box.chat("n\n").out


@pytest.mark.parametrize("word", ["on", "off"])
def test_a_setting_that_was_written_though_its_answer_was_lost_is_said_as_written(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    if word == "on":
        box.signed_in(cloud)
    else:
        box.sends(cloud)

    def lost(asked: f3_lab.Seen, usual: object) -> tuple[int, object]:
        lab.set_send(asked.body["send"])
        raise ConnectionResetError

    lab.instead["O17"] = lost
    ran = box.at_terminal("cloud", "send", word)
    assert (ran.code, ran.out) == (0, lines.ON if word == "on" else lines.OFF)
    assert [one["send"] for one in box.answers()] == ["yes" if word == "on" else "no"]


def test_a_setting_that_was_not_written_and_not_answered_changes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    def gone(asked: f3_lab.Seen, usual: object) -> tuple[int, object]:
        raise ConnectionResetError

    box.signed_in(cloud)
    lab.instead["O17"] = gone
    ran = box.at_terminal("cloud", "send", "on")
    assert (ran.code, ran.out) == (1, lines.NO_SERVER + lines.NOTHING_CHANGED + "\n")
    assert not box.answers_file.exists() and lab.send_setting()["send"] is False


# --- what a line can name ------------------------------------------------------------------------------------------------


def test_a_setup_file_with_no_id_is_told_so_and_no_line_says_none(box: Box, cloud: StandIn) -> None:
    box.lab('[system]\nname = "cs-agents"\n')
    box.signed_in(cloud)
    ran = box.at_terminal("cloud", "send", "on")
    assert (ran.code, ran.out) == (1, lines.two_lines("(none)") + lines.CANNOT_TAKE + lines.NOT_TURNED_ON)
    assert "None" not in box.chat().out and box.answers() == []


def test_an_unknown_project_with_no_sentence_is_said_in_the_labs_words(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", document(409, {"error": "refused", "reason": "project_unknown", "sentence": None, "next": None}))
    assert now(box) == (1, lines.unread(409) + lines.AN_ADMIN_ADDS)
