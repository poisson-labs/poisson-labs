"""The one-time question: when it is asked, what it says, what each answer does, and what a sign-in
says last."""

from __future__ import annotations

import json

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn

DAY = "2026-12-28"


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def login(box: Box, cloud: StandIn, *typed: str) -> s.Ran:
    cloud.approve_next = "member"
    ran = box.at_terminal("login", at=cloud, typed=list(typed))
    cloud.approve_next = None
    assert ran.code == 0, ran.out
    return ran


def after(ran: s.Ran) -> str:
    """What a sign-in said after its last line about the sign-in itself."""
    _, found, rest = ran.out.partition("Signing in sends nothing.\n")
    assert found, ran.out
    return rest


def forget_the_answer(box: Box) -> None:
    box.answers_file.unlink(missing_ok=True)


# --- F3.24: what the screen holds before the question -------------------------------------------------------


def test_f3_24_the_ask_after_a_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ran = login(box, cloud, "n\n")
    assert after(ran) == lines.LOGIN_NEVER_ASKED + "\n\n" + lines.ASK + lines.QUESTION + " " + lines.STAYS_OFF


def test_f3_24_the_ask_where_the_chat_opens(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    ran = box.chat("n\n")
    assert lines.ASK + lines.QUESTION + " " + lines.STAYS_OFF in ran.out
    assert box.answers()[0]["send"] == "no"
    assert lines.QUESTION not in box.chat().out, "it was asked again"


def test_f3_24_the_commands_the_ask_names_are_there(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """It says to read a result as it would be sent, and every field of one: both are commands of this lab."""
    lab.made(lines.RESULT)
    shown = box.run("results", "preview", lines.RESULT)
    assert shown.code == 0 and json.loads(shown.out)["name"] == lines.RESULT, shown.said
    assert box.run("results", "format").code == 0


def test_f3_24_a_setting_already_on_is_said(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    ran = login(box, cloud, "n\n")
    assert after(ran) == lines.LOGIN_NEVER_ASKED + "\n\n" + lines.ASK + lines.ASK_SETTING_ON + lines.QUESTION + " " + lines.STAYS_OFF


# --- F3.23: which answers are yes ------------------------------------------------------------------------------


@pytest.mark.parametrize("typed", ["y\n", "Y\n", "yes\n", "YES\n", " yes \n"])
def test_f3_23_f3_25_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    ran = login(box, cloud, typed)
    assert after(ran).partition(lines.QUESTION + " ")[2] == lines.ON + lines.AN_ADMIN_ADDS
    assert [one["send"] for one in box.answers()] == ["yes"] and lab.send_setting()["send"] is True
    (line,) = lab.consent()
    assert line["value"] is True and "by" in line


@pytest.mark.parametrize("typed", ["\n", "n\n", "no\n", "yep\n", "ye\n", "ok\n", "1\n", "true\n", "y y\n"])
def test_f3_23_f3_25_anything_else_is_no_and_writes_nothing_in_the_project(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    before = {name: raw for name, raw in box.files().items() if "work/cs-agents" in name}
    ran = login(box, cloud, typed)
    assert after(ran).endswith(lines.QUESTION + " " + lines.STAYS_OFF)
    (answer,) = box.answers()
    assert (answer["send"], answer["earlier"]) == ("no", None)
    assert {name: raw for name, raw in box.files().items() if "work/cs-agents" in name} == before
    assert lab.asked("O17") == [] and cloud.received("C1") == cloud.received("C2") == []


@pytest.mark.parametrize("where", ["login", "chat"])
@pytest.mark.parametrize("key", ["\x04", "\x03"], ids=["end of input", "Ctrl-C"])
def test_f3_23_leaving_the_question_keeps_no_answer_and_it_is_asked_next_time(box: Box, cloud: StandIn, lab: f3_lab.LabStand, key: str, where: str) -> None:
    if where == "login":
        cloud.approve_next = "member"
        ran = box.at_terminal("login", at=cloud, typed=[key])
        cloud.approve_next = None
    else:
        box.signed_in(cloud)
        ran = box.chat(key)
    assert lines.QUESTION in ran.out and "Traceback" not in ran.out, ran.out
    assert box.answers() == [] and lab.send_setting()["send"] is False
    assert box.token() is not None and box.account_file.exists(), "leaving the question undid the sign-in"
    assert lines.QUESTION in box.chat("n\n").out


def test_f3_23_after_a_yes_it_is_not_asked_again_and_after_another_sign_in_neither(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    login(box, cloud, "y\n")
    assert lines.QUESTION not in box.chat().out
    assert box.run("logout").code == 0
    assert lines.QUESTION not in login(box, cloud).out


def test_f3_23_another_team_is_asked_on_its_own(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    login(box, cloud, "y\n")
    assert box.run("logout").code == 0
    cloud.approve_next = "other_admin"
    ran = box.at_terminal("login", at=cloud, typed=["n\n"])
    assert lines.ASK + lines.ASK_SETTING_ON + lines.QUESTION in ran.out
    assert [(one["address"], one["team"], one["send"]) for one in box.answers()] == [(cloud.address, lines.TEAM, "yes"), (cloud.address, "other-team", "no")]
    # The first team's yes stands under its own sign-in.
    assert box.run("logout").code == 0
    assert lines.login_on(DAY) in login(box, cloud).out


def test_f3_23_an_answer_given_under_another_address_is_not_this_ones(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    login(box, cloud, "y\n")
    assert box.run("logout").code == 0
    assert lines.QUESTION in login(box, box.cloud(), "n\n").out


# --- F3.23: where it is not asked ---------------------------------------------------------------------------------


def test_f3_23_with_no_terminal_nothing_is_asked_and_nothing_is_turned_on(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud, typed="y\ny\n")
    assert ran.code == 0 and after(ran) == lines.LOGIN_NO_TERMINAL + "\n"
    chat = box.run(typed="y\n/exit\n")
    assert lines.QUESTION not in chat.said
    assert box.answers() == [] and lab.send_setting()["send"] is False and lab.asked("O17") == []


def test_f3_23_in_a_team_container_nothing_is_asked(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    cloud.requests.clear()
    ran = box.chat(env={"POISSON_TEAM": "1"})
    assert lines.QUESTION not in ran.out and box.answers() == [] and cloud.requests == []


def test_f3_23_the_demos_system_is_not_asked_about(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    record = box.project / ".poisson" / "lab" / "demo.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps({"schema": "poisson.lab.demo/1", "demo": "cs-agents", "version": "0.1.0", "change_applied_at": None}), encoding="utf-8")
    ran = login(box, cloud)
    assert after(ran) == lines.LOGIN_NO_SYSTEM + "\n"
    assert lines.QUESTION not in box.chat().out and box.answers() == []


def test_f3_23_not_signed_in_nothing_is_asked(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    assert lines.QUESTION not in box.chat(at=cloud).out and cloud.requests == [] and not box.cloud_folder.exists()


@pytest.mark.parametrize("where", ["login", "chat"])
@pytest.mark.parametrize("system", ["cs agents", "a" * 81])
def test_f3_48_an_id_poisson_cloud_cannot_take_is_not_asked_about(box: Box, cloud: StandIn, system: str, where: str) -> None:
    box.lab(f'[system]\nname = "cs-agents"\nid = {json.dumps(system)}\n')
    if where == "login":
        ran = login(box, cloud)
    else:
        box.signed_in(cloud)
        ran = box.chat()
    shown = system if len(system) <= 80 else system[:80] + "…"
    assert lines.two_lines(shown) + lines.CANNOT_TAKE in ran.out and lines.QUESTION not in ran.out
    assert box.answers() == []


# --- F3.25: a yes the local server will not write ---------------------------------------------------------------------


def test_f3_25_a_yes_the_local_server_refuses_leaves_no_answer(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.instead["O17"] = f3_lab.refusal(409, "refused", "lab_folder_not_own", "The folder .poisson/lab here is a link, so nothing was written.")
    lab.made(lines.RESULT)
    ran = login(box, cloud, "y\n")
    assert ran.out.endswith("The folder .poisson/lab here is a link, so nothing was written.\n" + lines.NOTHING_CHANGED + "\n")
    assert box.answers() == [] and cloud.received("C2") == []


# --- F3.22 ---------------------------------------------------------------------------------------------------------------


def test_f3_22_a_sign_in_turns_nothing_on(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    before = (box.project / "poisson.toml").read_bytes()
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    login(box, cloud, "\x03")               # the question is left unanswered
    box.clock.advance(5)
    lab.run(lines.RESULT)
    ran = box.chat("\x03", s.once(f"done        {lines.RESULT}\n", "/cloud\n"))
    assert lines.CHAT_OFF in ran.out
    assert (box.project / "poisson.toml").read_bytes() == before and not box.answers_file.exists()
    assert cloud.received("C1") == cloud.received("C2") == []


# --- F3.54: the last lines of a sign-in, by the folder's state ---------------------------------------------------------------


def test_f3_54_the_six_ends_of_a_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    assert after(login(box, cloud, "y\n")).startswith(lines.LOGIN_NEVER_ASKED + "\n")
    box.clock.advance(3 * 86400)
    said: dict[str, str] = {}

    def again(state: str) -> None:
        assert box.run("logout").code == 0
        said[state] = after(login(box, cloud))

    again("on")
    lab.set_send(False)
    again("the setting is off")
    lab.set_send(True)
    assert box.at_terminal("cloud", "send", "off").code == 0
    again("no")
    lab.forget("cs-agents")
    again("no system")
    assert said == {"on": lines.login_on(DAY) + "\n", "the setting is off": lines.LOGIN_OFF + "\n",
                    "no": lines.login_said_no("2026-12-31") + "\n", "no system": lines.LOGIN_NO_SYSTEM + "\n"}


def test_f3_54_the_offer_of_earlier_results_a_sign_in_names_is_there(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """`Results of runs that end from now on are sent. Earlier ones: poisson cloud send earlier.`"""
    login(box, cloud, "y\n")
    assert box.run("logout").code == 0
    box.clock.advance(60)
    lab.made("made-signed-out")
    box.clock.advance(60)
    assert lines.login_on(DAY) in login(box, cloud).out
    box.clock.advance(5)
    lab.made("made-since")
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    assert box.at_terminal("cloud", "send", "now").out == lines.sent("made-since")
    ran = box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
    assert ran.out == "\n" + lines.offer(1, typed=True) + " " + lines.sent("made-signed-out") + lines.count(1, 1)
