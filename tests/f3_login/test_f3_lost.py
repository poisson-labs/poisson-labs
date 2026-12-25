"""An answer to a poll that is lost on the way. It may have been the one that gave the tokens, and then
nobody holds them: the lab asks again, and once more after the code has run out, so that Poisson Cloud
ends what it gave."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import broken, changed, hang_up, refusal, says, too_many_tries

RAN_OUT = "Sign-in ran out: the code was not approved in time. Run poisson login again."
REPLAYED = "Sign-in failed: it was answered twice, so Poisson Cloud ended it to be safe. Run poisson login again."
LOST = {"no answer": hang_up(), "500": broken(500), "502": broken(502), "503": says(503, "unavailable")}
usual = changed()


def at(cloud: StandIn) -> list[int]:
    """When each poll came, in seconds from the start of the sign-in."""
    started = cloud.received("C25")[0].at
    return [round((one.at - started).total_seconds()) for one in cloud.received("C26")]


def approved_by(cloud: StandIn) -> Callable[[], None]:
    return lambda: cloud.approve(next(iter(cloud.signins.values())).user_code)


def lost_between(cloud: StandIn, first: int, last: int, answer=hang_up()) -> None:  # noqa: ANN001, B008
    """Every poll from `first` to `last` seconds goes without an answer; the others are answered."""
    cloud.script("C26", *[answer if first <= second <= last else usual for second in range(0, 700, 5)])


def approved_and_lost(cloud: StandIn):  # noqa: ANN202
    """The person approves, the tokens are given, and the answer never arrives."""

    def lost(request, answer):  # noqa: ANN001, ANN202
        approved_by(cloud)()
        return s.carried_out_and_lost()(request, answer)

    return lost


# --- it asks again ----------------------------------------------------------------------------------


@pytest.mark.parametrize("how", LOST)
def test_f3_4_a_lost_answer_does_not_end_the_sign_in(box: Box, cloud: StandIn, how: str) -> None:
    """The person had not approved yet: the sign-in goes on, at the same gap, to one that works."""
    cloud.script("C26", usual, LOST[how], LOST[how], *s.pending_then(1, approved_by(cloud)))
    ran = box.run("login", at=cloud)
    assert ran.code == 0 and "Signed in as Robin Tester" in ran.out, ran.said
    assert at(cloud) == [0, 5, 10, 15, 20] and "lost" not in ran.said
    assert box.token() in cloud.issued and not any(token.ended for token in cloud.issued.values()), "a poll went out after the tokens came"


def test_f3_4_a_lost_answer_keeps_the_gap_a_slow_down_made(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", changed(slow_down=True), hang_up(), too_many_tries(), hang_up(), *s.pending_then(0, approved_by(cloud)))
    assert box.run("login", at=cloud).code == 0
    assert at(cloud) == [0, 10, 20, 35, 50]


def test_f3_4_while_the_address_is_gone_after_a_lost_answer_it_goes_on(box: Box, cloud: StandIn) -> None:
    """The first poll was sent and lost; the later ones could not be sent at all."""

    def lost_then_gone(request, answer):  # noqa: ANN001, ANN202
        answer()
        cloud._stop()
        return s.Answer(0, hang_up=True)

    cloud.approve_next = "member"
    cloud.script("C26", lost_then_gone)
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.lines[-1]) == (1, f"Could not reach Poisson Cloud at {cloud.origin}. No token was kept. {s.MAY_BE_VALID}")
    assert len(ran.of("connected")) > 100, "it stopped trying"


@pytest.mark.parametrize("reason", ["denied", "no_access"])
def test_f3_4_the_next_answer_decides(box: Box, cloud: StandIn, reason: str) -> None:
    cloud.script("C26", hang_up(), refusal(reason))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and s.END_IT not in ran.said and at(cloud) == [0, 5]


def test_f3_5_the_value_asked_with_again_is_printed_and_written_nowhere(box: Box, cloud: StandIn) -> None:
    lost_between(cloud, 0, 400)
    ran = box.run("login", at=cloud)
    (value,) = cloud.signins
    assert value not in ran.said and "pc_poll" not in ran.said and value not in box.log.read_text(encoding="utf-8")
    assert [name for name, raw in box.files().items() if value.encode() in raw] == []


# --- the last poll, after the code has run out ------------------------------------------------------


def test_f3_3_an_approval_in_the_last_seconds_whose_answer_is_lost_is_found_after_the_end(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", *[usual] * 59, approved_and_lost(cloud))
    ran = box.run("login", at=cloud)
    assert at(cloud)[-2:] == [295, 300] and (ran.code, ran.lines[-1]) == (1, REPLAYED)
    assert len(cloud.issued) == 2 and all(token.ended for token in cloud.issued.values())
    assert s.STILL_ASKING not in ran.said, "the first question after the end was answered"
    box.nothing_kept()


def test_f3_3_one_lost_answer_long_ago_is_still_asked_about_after_the_end(box: Box, cloud: StandIn) -> None:
    lost_between(cloud, 100, 100)
    ran = box.run("login", at=cloud)
    assert at(cloud) == list(range(0, 301, 5)) and (ran.code, ran.lines[-1]) == (1, RAN_OUT)


@pytest.mark.parametrize("answer", [usual, too_many_tries(), changed(slow_down=True)], ids=["waiting", "429", "slow down"])
def test_f3_3_where_every_poll_was_answered_none_goes_out_after_the_end(box: Box, cloud: StandIn, answer) -> None:  # noqa: ANN001
    cloud.script("C26", answer)
    ran = box.run("login", at=cloud)
    assert at(cloud)[-1] < 300 and (ran.code, ran.lines[-1]) == (1, RAN_OUT)


@pytest.mark.parametrize("how", LOST)
def test_f3_3_with_no_answer_to_the_end_it_stops_five_minutes_after_the_code_did(box: Box, cloud: StandIn, how: str) -> None:
    lost_between(cloud, 0, 700, LOST[how])
    ran = box.run("login", at=cloud)
    assert at(cloud) == list(range(0, 601, 5)) and ran.code == 1 and ran.lines[-1].endswith(s.MAY_BE_VALID)
    assert ran.lines.count(s.STILL_ASKING) == 1 and ran.lines[-2] == s.STILL_ASKING
    box.nothing_kept()
    assert not box.cloud_folder.exists()


def test_f3_3_an_answer_in_the_added_wait_ends_what_was_given(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", *[usual] * 58, approved_and_lost(cloud), *[hang_up()] * 40)
    ran = box.run("login", at=cloud)
    assert at(cloud)[-1] == 495 and (ran.code, ran.lines[-2:]) == (1, [s.STILL_ASKING, REPLAYED])
    assert all(token.ended for token in cloud.issued.values())


def test_f3_3_a_poll_that_was_overlapped_is_asked_after_too(box: Box, cloud: StandIn) -> None:
    """After the end, "waiting" can only be a poll that crossed the one that gave the tokens."""

    def crossed(request, answer):  # noqa: ANN001, ANN202
        return s.Answer(200, {"schema": "poisson.api.device_token/1", "status": "pending"})

    cloud.script("C26", *[usual] * 59, approved_and_lost(cloud), crossed)
    ran = box.run("login", at=cloud)
    assert at(cloud)[-3:] == [295, 300, 305] and ran.lines[-1] == REPLAYED
    assert all(token.ended for token in cloud.issued.values())


# --- what "ran out" proves --------------------------------------------------------------------------


@pytest.mark.parametrize(("first", "last", "proof"), [(5, 295, False), (0, 295, False), (10, 295, True), (100, 385, True), (100, 390, False), (100, 400, False)])
def test_f3_3_ran_out_is_proof_that_nothing_was_given_for_five_minutes_only(box: Box, cloud: StandIn, first: int, last: int, proof: bool) -> None:
    """Poisson Cloud remembers a used value for five minutes. Later it says "ran out" of that one too. The
    value was surely unused only when the last poll went out that was answered, so they count from there."""
    lost_between(cloud, first, last)
    ran = box.run("login", at=cloud)
    assert at(cloud)[-1] == last + 5 and ran.code == 1
    assert ran.lines[-1] == (RAN_OUT if proof else f"{RAN_OUT} {s.MAY_BE_VALID}")


def test_f3_3_an_answer_in_between_starts_the_five_minutes_again(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", hang_up(), usual, hang_up(), *[usual] * 57, *[hang_up()] * 2)
    ran = box.run("login", at=cloud)
    assert at(cloud)[-1] == 310 and ran.lines[-1] == RAN_OUT


def test_f3_3_tokens_given_and_forgotten_are_said_to_be_valid(box: Box, cloud: StandIn) -> None:
    """The one case left: the answer that gave them is lost and nothing answers for five minutes."""
    cloud.approve_next = "member"
    cloud.script("C26", s.carried_out_and_lost(), *[hang_up()] * 60)
    ran = box.run("login", at=cloud)
    assert ran.lines[-1] == f"{RAN_OUT} {s.MAY_BE_VALID}"
    assert len(cloud.issued) == 2 and not any(token.ended for token in cloud.issued.values()), "the line is there because this is so"


# --- Ctrl-C -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("sleep", [3, 70], ids=["before the code ran out", "in the added wait"])
def test_f3_9_ctrl_c_after_a_lost_answer_stops_at_once_and_says_what_may_be_valid(box: Box, cloud: StandIn, sleep: int) -> None:
    lost_between(cloud, 0, 700)
    ran = box.run("login", at=cloud, env={"F3_INTERRUPT": str(sleep)})
    assert (ran.code, ran.lines[-1]) == (130, f"Stopped. No token was kept. {s.MAY_BE_VALID}")
    assert len(cloud.received("C26")) == sleep and "C27" not in cloud.calls()
    assert (s.STILL_ASKING in ran.lines) is (sleep == 70)


def test_f3_9_ctrl_c_once_a_later_poll_said_waiting_still_says_what_may_be_valid(box: Box, cloud: StandIn) -> None:
    """The lost one may still be being answered: "waiting" is also said to a poll that crossed it."""
    lost_between(cloud, 0, 5)
    ran = box.run("login", at=cloud, env={"F3_INTERRUPT": "4"})
    assert (ran.code, ran.lines[-1]) == (130, f"Stopped. No token was kept. {s.MAY_BE_VALID}")


def test_f3_9_ctrl_c_after_a_waiting_that_crossed_the_tokens_says_so_and_they_are_live(box: Box, cloud: StandIn) -> None:
    def crossed(request, answer):  # noqa: ANN001, ANN202
        approved_and_lost(cloud)(request, answer)
        return s.Answer(200, {"schema": "poisson.api.device_token/1", "status": "pending"})

    cloud.script("C26", hang_up(), crossed)
    ran = box.run("login", at=cloud, env={"F3_INTERRUPT": "2"})
    assert (ran.code, ran.lines[-1]) == (130, f"Stopped. No token was kept. {s.MAY_BE_VALID}")
    assert len(cloud.issued) == 2 and not any(token.ended for token in cloud.issued.values()), "the line is there because this is so"


# --- the edge, and a machine that slept -------------------------------------------------------------


@pytest.mark.parametrize("answered_at", [295, 300])
def test_f3_3_tokens_given_at_the_start_are_ended_or_said_at_either_side_of_the_edge(box: Box, cloud: StandIn, answered_at: int) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", s.carried_out_and_lost(), *[hang_up()] * (answered_at // 5 - 1))
    ran = box.run("login", at=cloud)
    assert at(cloud)[-1] == answered_at
    assert ran.lines[-1] == (REPLAYED if answered_at == 295 else f"{RAN_OUT} {s.MAY_BE_VALID}")
    assert {token.ended for token in cloud.issued.values()} == {answered_at == 295}


def test_f3_3_a_machine_that_woke_after_the_end_does_not_poll(box: Box, cloud: StandIn) -> None:
    ran = box.run("login", at=cloud, env={"F3_LATE": "59:8"})
    assert at(cloud)[-1] == 290 and (ran.code, ran.lines[-1]) == (1, RAN_OUT)


def test_f3_3_a_machine_that_woke_long_after_a_lost_answer_says_what_may_be_valid(box: Box, cloud: StandIn) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", s.carried_out_and_lost())
    ran = box.run("login", at=cloud, env={"F3_LATE": "1:3600"})
    assert at(cloud) == [0] and ran.code == 1 and ran.lines[-1].endswith(s.MAY_BE_VALID)
    assert not any(token.ended for token in cloud.issued.values())


def test_the_clock_that_is_waited_by_runs_while_the_machine_sleeps(box: Box) -> None:
    code = ("import time; from poisson_labs.cloud import _clock; "
            "print(abs(_clock.monotonic() - time.clock_gettime(getattr(time, 'CLOCK_BOOTTIME', time.CLOCK_MONOTONIC))) < 5)")
    done = subprocess.run([sys.executable, "-c", code], env=box.environ({"F3_CLOCK": None}), capture_output=True, text=True, timeout=60)
    assert done.stdout.strip() == "True", done.stderr
