"""Where a pass runs, and what it leaves alone: when the chat opens, after a run the chat shows ending,
after a run `poisson approve` waited for, and nowhere else."""

from __future__ import annotations

from collections.abc import Callable

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import Answer, broken, hang_up, redirect, says

PLAN, RUN = "cs-agents-compare-9-plan", "cs-agents-compare-9"
SAID = "Come back tomorrow, please."


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def approve(box: Box, lab: f3_lab.LabStand, *, ends: str = "done", **how: object) -> s.Ran:
    lab.plan(PLAN, job=RUN, ends=ends)
    return box.at_terminal("approve", PLAN, typed=["y"], **how)


def said_of_the_run(out: str) -> str:
    """What the command said from the run's end on. The line drawn while it went is redrawn in place."""
    return out.rpartition("\x1b[K")[2]


# --- where ----------------------------------------------------------------------------------------------------------


def test_a_run_a_person_approved_is_sent_when_it_ends(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    ran = approve(box, lab)
    assert ran.code == 0
    assert said_of_the_run(ran.out) == f"done        {RUN}\nnext        poisson, then /verdict\n" + lines.sent(RUN)
    assert [(one.json["name"], one.client) for one in cloud.received("C1")] == [(RUN, "cli")]


def test_a_run_the_chat_shows_ending_is_sent_then(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.run(RUN)
    ran = box.chat(s.once(lines.sent(RUN), "/cloud\n"))
    assert ran.out.index(f"done        {RUN}\n") < ran.out.index(lines.sent(RUN)), "its line comes after the run's own"
    assert lines.CHAT_SENDS in ran.out
    assert [one.client for one in cloud.received("C1")] == ["chat"]


def test_the_chat_sends_what_ended_since_when_it_opens(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    ran = box.chat()
    assert lines.sent() in ran.out and len(cloud.received("C1")) == 1
    assert "sent      " not in box.chat().out and len(cloud.received("C1")) == 1


def test_a_failed_runs_end_sends_what_else_waits_and_not_the_run(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    ran = approve(box, lab, ends="failed")
    assert ran.code == 1 and ran.out.endswith(lines.sent())
    assert [one.json["name"] for one in cloud.received("C1")] == [lines.RESULT]


def test_no_other_command_sends(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    lab.plan(PLAN)
    for words in (("cloud",), ("cloud", "--json"), ("verdict",), ("results", "preview", lines.RESULT), ("results", "format"), ("doctor",),
                  ("downstream",), ("approve", PLAN)):
        box.run(*words)
    assert cloud.received("C1") == cloud.received("C2") == [] and box.sent() == []


# --- F3.21, F3.26 ------------------------------------------------------------------------------------------------------


def session(box: Box, lab: f3_lab.LabStand, *first: str) -> str:
    """The chat opened, a job run to its end in front of it; then one run by `poisson approve`."""
    lab.run(RUN + "-in-the-chat")
    chat = box.chat(*first, s.once(f"done        {RUN}-in-the-chat\n", "/cloud\n"))
    return chat.out + approve(box, lab).out


def test_f3_21_with_all_three_a_session_sends(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """What the three tests below take away one at a time."""
    box.sends(cloud)
    session(box, lab)
    assert [one.json["name"] for one in cloud.received("C1")] == [RUN + "-in-the-chat", RUN]


def test_f3_21_signed_out_a_session_sends_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    assert box.run("logout").code == 0
    cloud.requests.clear()
    session(box, lab)
    assert cloud.requests == []


def test_f3_21_with_the_setting_off_a_session_sends_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.set_send(False)
    assert lines.CHAT_OFF in session(box, lab)
    assert cloud.requests == []


def test_f3_21_f3_26_a_repo_that_arrives_with_the_setting_on_sends_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    box.clock.advance(5)
    cloud.requests.clear()
    assert lines.CHAT_NO_YES in session(box, lab, "n\n")
    assert cloud.requests == [] and lab.previews == []


def test_f3_26_a_no_on_this_machine_is_not_undone_by_the_repos_setting(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    assert box.at_terminal("cloud", "send", "off").code == 0
    lab.set_send(True)                      # a teammate's commit
    assert lines.CHAT_NO_YES in session(box, lab)
    assert cloud.requests == []


# --- F3.51: a setting turned off while the job ran --------------------------------------------------------------------------


@pytest.mark.parametrize("where", ["approve", "chat"])
def test_f3_51_turned_off_while_the_run_goes_and_on_again_it_is_not_sent_by_itself(box: Box, cloud: StandIn, lab: f3_lab.LabStand, where: str) -> None:
    box.sends(cloud)
    lab.while_running = lambda job: lab.set_send(False)
    if where == "approve":
        assert "sent" not in said_of_the_run(approve(box, lab).out)
    else:
        lab.run(RUN)
        box.chat(s.once(f"done        {RUN}\n", "/cloud\n"))
    assert lab.jobs[RUN]["record"]["send"] is False
    lab.set_send(True)
    box.clock.advance(5)
    box.chat()
    assert box.at_terminal("cloud", "send", "now").out == lines.NONE_WAITS and cloud.received("C1") == []


# --- F3.34: a send changes no result and no exit code ----------------------------------------------------------------------------


@pytest.mark.parametrize("ends", ["done", "failed"])
@pytest.mark.parametrize(("answer", "line"), [
    (says(503, "unavailable", sentence=SAID), lines.unavailable()), (says(429, "too_many_tries", sentence=SAID), SAID + "\n"),
    (redirect("http://127.0.0.1:9/"), lines.REDIRECT), (hang_up(), lines.not_known("another")), (broken(), lines.unavailable()),
], ids=["503", "429", "a redirect", "no answer", "a page"])
def test_f3_34_a_send_that_fails_changes_nothing_of_the_run(box: Box, cloud: StandIn, lab: f3_lab.LabStand, ends: str,
                                                            answer: Callable[..., Answer], line: str) -> None:
    box.sends(cloud)
    lab.set_send(False)
    alone = approve(box, lab, ends=ends)
    lab.jobs.clear()
    lab.set_send(True)
    lab.made("another", ended=-1)
    cloud.script("C1", answer)
    ran = approve(box, lab, ends=ends)
    assert ran.code == alone.code == (0 if ends == "done" else 1)
    assert said_of_the_run(ran.out) == said_of_the_run(alone.out) + line, "one line, after the run's own"
    assert [one["outcome"] for one in box.sent()] == ["waiting"]
    box.clock.advance(5)
    box.at_terminal("cloud", "send", "now")
    assert {one["name"] for one in box.sent() if one["outcome"] == "sent"} == ({"another", RUN} if ends == "done" else {"another"})


def test_f3_34_the_chat_shows_the_verdict_as_with_sending_off(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)

    def shown(name: str) -> str:
        lab.run(name)
        out = box.chat(s.once(f"done        {name}\n", "/cloud\n")).out
        return out[out.index(f"done        {name}\n"):].replace(name, "NAME")

    lab.set_send(False)
    alone = shown("cs-agents-compare-6").partition("› ")[0]
    lab.set_send(True)
    cloud.script("C1", hang_up())
    assert shown("cs-agents-compare-7").startswith(alone + lines.not_known("NAME"))


# --- the chat's own lines --------------------------------------------------------------------------------------------------------------


def cloud_says(ran: s.Ran) -> list[str]:
    at = next(n for n, line in enumerate(ran.lines) if line.startswith("send        [cloud] send is"))
    return [line.strip() for line in ran.lines[at:at + 3]]


def test_the_chats_third_line_is_the_first_that_holds(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    seen = {}
    seen["signed out"] = cloud_says(box.run(typed="/cloud\n/exit\n", at=cloud))
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    seen["off"] = cloud_says(box.run(typed="/cloud\n/exit\n"))
    lab.set_send(True)
    seen["no yes"] = cloud_says(box.run(typed="/cloud\n/exit\n"))
    assert box.at_terminal("cloud", "send", "on").code == 0
    seen["all three"] = cloud_says(box.run(typed="/cloud\n/exit\n"))
    second = "this is this repo's setting, so it is your team's."
    assert seen == {
        "signed out": ["send        [cloud] send is not set in poisson.toml", second, lines.CHAT_NOT_SIGNED_IN],
        "off": ["send        [cloud] send is not set in poisson.toml", second, lines.CHAT_OFF],
        "no yes": ["send        [cloud] send is on in poisson.toml", second, lines.CHAT_NO_YES],
        "all three": ["send        [cloud] send is on in poisson.toml", second, lines.CHAT_SENDS],
    }


def test_the_chat_in_a_team_container_says_what_it_said(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    ran = box.run(typed="/cloud\n/exit\n", env={"POISSON_TEAM": "1"})
    assert cloud_says(ran)[2] == lines.CHAT_NOT_OPEN and cloud.requests == []


def test_f3_27_on_and_off_in_the_chat(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    box.at_terminal("cloud", "send", "off")
    ran = box.chat("/cloud send on\n", "/cloud send off\n")
    assert lines.ON in ran.out and lines.OFF in ran.out
    assert [one["send"] for one in box.answers()] == ["no"] and [one["value"] for one in lab.consent()] == [True, False]
    assert {one.headers.get("X-Poisson-Client") for one in lab.asked("O17")[1:]} == {"chat"}


def test_f3_27_the_chats_offer_follows_its_yes(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    box.at_terminal("cloud", "send", "off")
    lab.made(lines.RESULT)
    box.clock.advance(5)
    ran = box.chat("/cloud send on\n", "y\n")
    assert lines.ON + "\n" + lines.offer(1) + " " + lines.sent() + lines.count(1, 1) in ran.out


def test_f3_27_with_no_terminal_the_chat_changes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    for word in ("on", "off"):
        assert lines.by_a_person(word) in box.run(typed=f"/cloud send {word}\ny\n/exit\n").out
    assert box.answers() == [] and lab.asked("O17") == []


def test_the_chat_with_no_local_server_writes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    (lab.home / "service.address").unlink()
    ran = box.chat("/cloud send on\n")
    assert lines.CHAT_NO_SERVER in ran.out and box.answers() == []


# --- `poisson cloud` ---------------------------------------------------------------------------------------------------------------------


def of_this_folder(box: Box, **env: str) -> str:
    ran = box.run("cloud", env=env)
    assert ran.code == 0, ran.said
    return ran.out.partition(" in poisson.toml\n")[2].partition("\n\n")[0] + "\n"


def test_what_poisson_cloud_says_of_sending(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    assert of_this_folder(box) == lines.NOT_ASKED + lines.NOTHING_YET
    box.at_terminal("cloud", "send", "off")
    assert of_this_folder(box) == lines.said_no("2026-12-28") + lines.NOTHING_YET
    box.sends(cloud)
    assert of_this_folder(box) == lines.said_yes("2026-12-28") + lines.NOTHING_YET
    lab.made(lines.RESULT)
    box.at_terminal("cloud", "send", "now")
    box.clock.advance(3600)
    assert of_this_folder(box) == lines.said_yes("2026-12-28") + lines.last_sent(lines.RESULT, "2026-12-28 12:00")
    assert of_this_folder(box, TZ="America/New_York") == of_this_folder(box), "the time is said in the zone it names"


@pytest.mark.parametrize(("answer", "reason", "waits"), [(says(409, "refused", "sending_off", SAID), "sending_off", True),
                                                        (says(409, "refused", "held_differs", SAID), "held_differs", False)])
def test_f3_40_the_last_try_is_said_by_its_reasons_word(box: Box, cloud: StandIn, lab: f3_lab.LabStand, answer: Callable[..., Answer], reason: str,
                                                       waits: bool) -> None:
    box.sends(cloud)
    lab.made("the-first")
    box.at_terminal("cloud", "send", "now")
    box.clock.advance(3600)
    lab.made(lines.RESULT)
    cloud.script("C1", answer)
    box.at_terminal("cloud", "send", "now")
    said = of_this_folder(box)
    assert said == (lines.said_yes("2026-12-28") + lines.last_sent("the-first", "2026-12-28 12:00")
                    + lines.last_try(reason, "2026-12-28 13:00", None if waits else lines.RESULT))
    assert SAID not in said
    # What it names does what it says.
    cloud.script("C1", answer)
    again = box.at_terminal("cloud", "send", "now" if waits else lines.RESULT).out
    assert SAID in again


def test_the_same_facts_in_one_document(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    import json

    box.sends(cloud)
    lab.made(lines.RESULT)
    box.at_terminal("cloud", "send", "now")
    lab.made("another", ended=1)
    cloud.script("C1", says(503, "unavailable"))
    box.at_terminal("cloud", "send", "now")
    cloud.requests.clear()
    ran = box.run("cloud", "--json")
    held = json.loads(ran.out)
    assert held["schema"] == "poisson.lab.cloud_status/1" and not s.marked(ran.out)
    assert held["system"] == {
        "id": "cs-agents-prod", "name": "cs-agents", "id_taken": True, "send": True,
        "answer": {"send": "yes", "at": "2026-12-28T12:00:05Z"},
        "last_sent": {"name": lines.RESULT, "at": "2026-12-28T12:00:10Z"},
        "last_try": {"name": "another", "outcome": "waiting", "reason": "unavailable", "at": "2026-12-28T12:00:10Z"},
    }
    assert cloud.received("C1") == []


def test_looking_writes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    before = box.files()
    box.run("cloud")
    box.run("cloud", "--json")
    assert box.files() == before
