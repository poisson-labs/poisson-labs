"""What a send pass takes and what it leaves: `poisson cloud send now`, typed."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import timedelta

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import Answer, Request, broken, refusal, says, wrong_digest

LINE_KEYS = {"at", "address", "team", "system_id", "record", "name", "kind", "sha256", "outcome", "reason", "received_at", "client"}


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def now(box: Box) -> str:
    return box.at_terminal("cloud", "send", "now").out


def names(cloud: StandIn) -> list[str]:
    """The records that were sent, by name, in the order they came."""
    return [one.json["name"] for one in cloud.received("C1")]


def always(cloud: StandIn, *failing: str, how: Callable[..., Answer] | None = None, times: int = 40) -> None:
    """These records are answered with 503 each time they are sent, and every other as usual."""
    does = how or says(503, "unavailable")

    def answer(request: Request, usual: Callable[[], Answer]) -> Answer:
        return does(request, usual) if request.json["name"] in failing else usual()

    cloud.script("C1", *[answer] * times)


# --- F3.28 ----------------------------------------------------------------------------------------------


def test_f3_28_what_is_sent_is_the_local_servers_answer_byte_for_byte(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    raw = lab.record(lines.RESULT)
    assert json.dumps(json.loads(raw)).encode() != raw, "written again it would be the same, so this would show nothing"
    ran = box.at_terminal("cloud", "send", "now")
    assert (ran.code, ran.out) == (0, lines.sent())
    (sent,) = cloud.received("C1")
    assert sent.raw == raw
    assert sent.headers["idempotency-key"] == hashlib.sha256(raw).hexdigest()
    assert (sent.token, sent.client) == (box.token(), "cli")
    assert (sent.headers["x-poisson-contract"], sent.headers["x-poisson-install"]) == ("1.3", lab.install)
    assert lab.previews == [(job["record"]["id"], "cs-agents")]
    assert cloud.calls() == ["C1"] and cloud.unsaid == [] and cloud.records() == {job["record"]["id"]: raw}


# --- F3.32 ----------------------------------------------------------------------------------------------


def test_f3_32_only_what_ended_in_a_later_second_than_the_yes_is_taken(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    box.clock.advance(20.7)
    assert box.at_terminal("cloud", "send", "on").code == 0
    assert box.answers()[0]["at"] == "2026-12-28T12:00:20Z"
    lab.made("a-second-before", ended=-1)
    lab.made("the-same-second")
    lab.made("a-second-after", ended=1)
    box.clock.advance(30)
    cloud.requests.clear()
    assert now(box) == lines.sent("a-second-after")
    assert names(cloud) == ["a-second-after"]
    ran = box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
    assert ran.out == "\n" + lines.offer(2, typed=True) + " " + lines.sent("a-second-before") + lines.sent("the-same-second") + lines.count(2, 2)


def test_f3_32_only_what_ended_in_a_later_second_than_the_sign_in_is_taken(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Signed out and in again, the yes still stands. What was made in between was made signed out."""
    box.sends(cloud)
    assert box.run("logout").code == 0
    box.clock.advance(20.7)
    box.signed_in(cloud)
    assert box.account()["signed_in_at"] == "2026-12-28T12:00:30Z"
    lab.made("in-between", ended=-5)
    lab.made("the-same-second")
    lab.made("a-second-after", ended=1)
    box.clock.advance(30)
    assert now(box) == lines.sent("a-second-after")
    assert box.at_terminal("cloud", "send", "in-between").out == lines.sent("in-between")
    assert names(cloud) == ["a-second-after", "in-between"]


def test_f3_32_times_are_compared_as_times(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """The same second written with another zone is that second, though its text sorts after the other's."""
    box.sends(cloud)                        # the yes was at 12:00:05
    for name, at in (("the-same-second", "2026-12-28T13:00:05+01:00"), ("a-second-after", "2026-12-28T11:00:06-01:00")):
        lab.made(name, ended_at=at)
    now(box)
    assert names(cloud) == ["a-second-after"]


# --- F3.51 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["by the command", "by an edit of the file"])
def test_f3_51_what_was_made_while_sending_was_off_is_not_sent_by_itself(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: str) -> None:
    box.sends(cloud)

    def turn(on: bool) -> None:
        if how == "by the command":
            assert box.at_terminal("cloud", "send", "on" if on else "off").code == 0
        else:
            lab.set_send(on)
        box.clock.advance(5)

    turn(False)
    lab.made("made-while-off")
    lab.made("another-made-while-off", ended=1)
    box.clock.advance(5)
    lab_made_off = [job["record"]["send"] for job in lab.jobs.values()]
    assert lab_made_off == [False, False]
    if how == "by the command":
        ran = box.at_terminal("cloud", "send", "on", typed=["n\n"])     # what was made while off is offered, once
        assert ran.out == lines.ON + "\n" + lines.offer(2) + " " + lines.STAY
        box.clock.advance(5)
    else:
        turn(True)
    for _ in range(2):
        assert now(box) == lines.NONE_WAITS
    assert cloud.received("C1") == []
    lab.made("made-since")
    assert now(box) == lines.sent("made-since")
    assert box.at_terminal("cloud", "send", "made-while-off").out == lines.sent("made-while-off")
    ran = box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
    assert ran.out == "\n" + lines.offer(1, typed=True) + " " + lines.sent("another-made-while-off") + lines.count(1, 1)


# --- F3.56 ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("id", "shown"), [("proj-b", "proj-b"), (None, "no system id")])
def test_f3_56_a_result_made_under_another_id_is_sent_under_no_yes_for_this_one(box: Box, cloud: StandIn, lab: f3_lab.LabStand, id: str | None,
                                                                                shown: str) -> None:
    box.sends(cloud)
    file = box.project / "poisson.toml"
    was = file.read_text(encoding="utf-8")
    file.write_text(was.replace('id = "cs-agents-prod"\n', "" if id is None else f'id = "{id}"\n'), encoding="utf-8")
    lab.made(lines.RESULT)
    file.write_text(was, encoding="utf-8")
    assert lab.jobs[lines.RESULT]["record"]["system_id"] == id
    box.clock.advance(5)
    assert now(box) == lines.NONE_WAITS
    assert box.at_terminal("cloud", "send", "earlier").out == lines.NONE_EARLIER
    ran = box.at_terminal("cloud", "send", lines.RESULT)
    assert (ran.code, ran.out) == (1, lines.another_id(lines.RESULT, shown))
    assert cloud.requests == [] and lab.previews == [] and box.sent() == []


def test_f3_56_an_old_ids_results_are_in_nothing_after_a_yes_for_the_new_one(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    file = box.project / "poisson.toml"
    file.write_text(file.read_text(encoding="utf-8").replace("cs-agents-prod", "proj-b"), encoding="utf-8")
    cloud.project("proj-b", "cs-agents-b", send=True)
    assert now(box) == lines.missing("no yes"), "the yes names the old id"
    ran = box.at_terminal("cloud", "send", "on")
    assert (ran.code, ran.out) == (0, lines.ON), "the old id's result was offered"
    box.clock.advance(5)
    assert now(box) == lines.NONE_WAITS
    assert box.at_terminal("cloud", "send", "earlier").out == lines.NONE_EARLIER
    assert box.at_terminal("cloud", "send", lines.RESULT).out == lines.another_id(lines.RESULT, "cs-agents-prod", "proj-b")
    assert cloud.received("C1") == []
    # The new id's own is sent.
    lab.made("made-under-the-new-id")
    assert now(box) == lines.sent("made-under-the-new-id")


def test_the_id_changing_between_the_check_and_the_read_stops_the_pass(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    lab.made("another", ended=1)
    box.clock.advance(5)
    lab.rewrite(lines.RESULT, lambda held: held["system"].update(id="proj-b"))
    assert now(box) == lines.OTHER_ID
    assert cloud.requests == [] and box.sent() == []
    assert box.at_terminal("cloud", "send", lines.RESULT).out == lines.OTHER_ID


# --- what else it takes -----------------------------------------------------------------------------------


def test_a_pass_reads_every_page_of_the_jobs_and_sends_the_oldest_first(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(3):
        lab.made(f"wanted-{at}", ended=at)
    for at in range(230):
        lab.made(f"an-experiment-{at}", kind="experiment", ended=10 + at)
    assert now(box) == "".join(lines.sent(f"wanted-{at}") for at in range(3))
    assert all(one.query.get("system") == "cs-agents" for one in lab.asked("O25"))


def test_a_pass_sends_25_at_most_and_the_next_one_the_rest(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(28):
        lab.made(f"result-{at:02}", ended=at)
    now(box)
    assert names(cloud) == [f"result-{at:02}" for at in range(25)]
    now(box)
    assert names(cloud)[25:] == ["result-25", "result-26", "result-27"]
    assert now(box) == lines.NONE_WAITS


# --- F3.29, F3.37 -----------------------------------------------------------------------------------------


def test_f3_29_a_receipt_with_another_digest_is_not_said_as_sent_and_not_tried_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", wrong_digest())
    assert now(box) == lines.wrong_copy()
    (line,) = box.sent()
    assert (line["outcome"], line["reason"], line["received_at"]) == ("failed", "digest", None)
    assert now(box) == lines.NONE_WAITS and len(cloud.received("C1")) == 1


def test_f3_29_a_record_poisson_cloud_already_holds_is_sent_when_its_digest_is_the_same(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    cloud.hold(job["record"]["id"], "cs-agents-prod", lab.record(lines.RESULT))
    assert now(box) == lines.sent()
    assert box.sent()[0]["outcome"] == "sent"


def test_f3_37_the_log_holds_one_line_a_try_and_nothing_of_the_record(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    raw = lab.record(lines.RESULT)
    now(box)
    (line,) = box.sent()
    assert line == {"at": "2026-12-28T12:00:10Z", "address": cloud.address, "team": lines.TEAM, "system_id": "cs-agents-prod",
                    "record": job["record"]["id"], "name": lines.RESULT, "kind": "comparison", "sha256": hashlib.sha256(raw).hexdigest(),
                    "outcome": "sent", "reason": None, "received_at": "2026-12-28T12:00:10Z", "client": "cli"}
    assert set(line) == LINE_KEYS and box.log_file.stat().st_mode & 0o777 == 0o600


def test_f3_37_the_log_holds_no_sentence_no_person_and_no_token(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    sentence = "zq-a-sentence of the backend's"
    for name, answer in (("one", refusal("held_differs", sentence)), ("two", says(409, "refused", "a_new_reason", sentence)),
                         ("three", refusal("sending_off", sentence))):
        lab.made(name)
        lab.rewrite(name, lambda held: held.update(consent=[{"by": "zq-a-person"}], setup={"scenario_ids": ["zq-a-scenario"]}))
        cloud.script("C1", answer)
    now(box)
    text = box.log_file.read_text(encoding="utf-8")
    assert [json.loads(line)["reason"] for line in text.splitlines()] == ["held_differs", "a_new_reason", "sending_off"]
    assert "zq-a" not in text and "Robin" not in text and "Tester" not in text and "café" not in text and not s.marked(text)
    assert all(set(json.loads(line)) == LINE_KEYS for line in text.splitlines())


def test_f3_37_a_reason_word_that_is_long_or_unprintable_is_cleaned_in_the_log(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", says(409, "refused", "w\x1b[2J" + "x" * 200, "No."))
    now(box)
    reason = box.sent()[0]["reason"]
    assert reason.startswith("w?[2Jxx") and len(reason) <= 81


def test_f3_37_a_record_that_waits_for_one_reason_is_written_once(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    cloud.script("C1", refusal("sending_off"), refusal("sending_off"), refusal("project_unknown"), refusal("sending_off"))
    for _ in range(4):
        now(box)
        box.clock.advance(60)
    assert [(line["outcome"], line["reason"]) for line in box.sent()] == [("waiting", "sending_off"), ("waiting", "project_unknown"), ("waiting", "sending_off")]
    assert now(box) == lines.sent() and box.sent()[-1]["outcome"] == "sent"


# --- the order is by the last try ---------------------------------------------------------------------------


@pytest.mark.parametrize("how", [says(503, "unavailable"), broken(), lambda request, usual: Answer(0, hang_up=True)], ids=["503", "500", "no answer"])
def test_f3_58_one_record_that_always_fails_holds_up_none_behind_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: Callable[..., Answer]) -> None:
    box.sends(cloud)
    for at, name in enumerate(("always-fails", "one", "two", "three")):
        lab.made(name, ended=at)
    box.clock.advance(10)
    always(cloud, "always-fails", how=how)
    now(box)
    assert names(cloud) == ["always-fails"], "a pass stops at the first"
    box.clock.advance(60)
    said = now(box)
    assert names(cloud)[1:] == ["one", "two", "three", "always-fails"]
    assert said.startswith(lines.sent("one") + lines.sent("two") + lines.sent("three") + ("not sent: " if box.sent()[-1]["reason"] == "unavailable" else "not known always-fails: "))


def test_f3_58_of_those_that_failed_the_one_tried_longest_ago_goes_first(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("older")
    lab.made("newer", ended=1)
    box.clock.advance(10)
    always(cloud, "older", "newer")
    for _ in range(5):
        now(box)
        box.clock.advance(60)
    assert names(cloud) == ["older", "newer", "older", "newer", "older"]
    assert [(line["name"], line["reason"]) for line in box.sent()] == [(name, "unavailable") for name in names(cloud)], "each such try writes its line"
    lab.made("never-tried")
    now(box)
    assert names(cloud)[5:] == ["never-tried", "newer"]


def test_f3_58_a_reason_that_is_not_about_the_connection_leaves_the_order_by_age(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("older")
    lab.made("newer", ended=1)
    box.clock.advance(10)
    cloud.project("cs-agents-prod", "cs-agents", send=False)
    now(box)
    now(box)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    now(box)
    assert names(cloud) == ["older", "older", "older", "newer"]


def test_a_record_that_waited_for_no_connection_and_then_for_another_reason_is_ordered_by_its_last(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made("older")
    lab.made("newer", ended=1)
    box.clock.advance(10 + timedelta(minutes=1).total_seconds())
    cloud.script("C1", says(503, "unavailable"), refusal("sending_off"), refusal("sending_off"))
    now(box)                                # older: no connection
    now(box)                                # newer, never tried: sending is off, and the pass stops
    now(box)                                # newer again: only what the connection stopped goes behind
    assert names(cloud) == ["older", "newer", "newer"]
