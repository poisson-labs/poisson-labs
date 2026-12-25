"""`poisson cloud send NAME`: one result of this folder's system, sent now because a person said its name."""

from __future__ import annotations

import f3_lab
import f3_lines as lines
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import hang_up, refusal, says


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def send(box: Box, name: str = lines.RESULT) -> tuple[int, str]:
    ran = box.at_terminal("cloud", "send", name)
    return ran.code, ran.out


# --- F3.61 --------------------------------------------------------------------------------------------------


def test_f3_61_a_result_the_log_holds_as_sent_is_sent_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """After Poisson Cloud was restored from a copy, what it held may be gone."""
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    assert box.at_terminal("cloud", "send", "now").out == lines.sent()
    box.clock.advance(60)
    cloud.project("cs-agents-prod", "cs-agents", send=True).held.clear()
    assert send(box) == (0, lines.sent())
    first, second = cloud.received("C1")
    assert second.raw == first.raw == lab.record(lines.RESULT)
    assert second.headers["idempotency-key"] == first.headers["idempotency-key"]
    assert [one["outcome"] for one in box.sent()] == ["sent", "sent"]
    assert cloud.records() == {job["record"]["id"]: lab.record(lines.RESULT)}
    # Neither a pass nor the offer does.
    assert box.at_terminal("cloud", "send", "now").out == lines.NONE_WAITS
    assert box.at_terminal("cloud", "send", "earlier").out == lines.NONE_EARLIER
    box.chat()
    assert len(cloud.received("C1")) == 2


def test_f3_61_the_answer_is_the_answers_own_line(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    box.at_terminal("cloud", "send", "now")
    assert send(box) == (0, lines.sent()), "it holds the same bytes, and says so with the same digest"
    cloud.delete_record(job["record"]["id"])
    code, said = send(box)
    assert code == 1 and said.startswith(f"{lines.RESULT}: ") and "sent      " not in said
    assert box.sent()[-1]["reason"] == "record_gone"


def test_by_its_name_or_its_records_id_and_a_refused_one_is_tried_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made(lines.RESULT)
    cloud.script("C1", refusal("held_differs"))
    box.at_terminal("cloud", "send", "now")
    assert send(box) == (0, lines.sent())
    assert send(box, job["record"]["id"]) == (0, lines.sent())


@pytest.mark.parametrize(("answer", "line"), [(says(503, "unavailable"), lines.unavailable(again=False)), (hang_up(), lines.unreachable(again=False)),
                                              (says(413, "too_large"), lines.too_large())], ids=["503", "no answer", "413"])
def test_what_is_not_sent_is_said_and_ends_in_1(box: Box, cloud: StandIn, lab: f3_lab.LabStand, answer: object, line: str) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT, ended=-3600)         # an earlier one, which no pass tries
    cloud.script("C1", answer)
    assert send(box) == (1, line)


# --- F3.52, F3.36: only a result of this folder's system ------------------------------------------------------------


def test_f3_52_another_systems_result_is_no_result_here_and_is_not_read(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    other = box.home / "work" / "desk"
    other.mkdir()
    (other / "poisson.toml").write_text('[system]\nname = "desk"\nid = "desk-prod"\n[cloud]\nsend = true\n', encoding="utf-8")
    lab.register(other, "desk")
    box.sends(cloud)
    job = lab.made("desk-compare-1", system="desk")
    for name in ("desk-compare-1", job["record"]["id"], "desk", "../desk", "no-such-result"):
        assert send(box, name) == (1, lines.no_result(name))
    assert lab.previews == [] and cloud.requests == [] and box.sent() == []


def test_f3_52_every_result_is_read_as_this_systems(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at in range(3):
        lab.made(f"result-{at}", ended=at)
    lab.made("earlier", ended=-60)
    box.clock.advance(10)
    box.at_terminal("cloud", "send", "now")
    box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
    send(box, "result-0")
    box.chat()
    assert len(lab.previews) == 5 and {system for _, system in lab.previews} == {"cs-agents"}


@pytest.mark.parametrize(("kind", "status"), [("import", "done"), ("experiment", "done"), ("propose", "done"), ("compare", "failed"),
                                              ("compare", "stopped"), ("baseline", "failed"), ("smoke", "stopped")])
def test_f3_36_a_job_with_no_record_is_never_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand, kind: str, status: str) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT, kind=kind, status=status)
    assert lab.jobs[lines.RESULT]["record"] is None
    assert box.at_terminal("cloud", "send", "now").out == lines.NONE_WAITS
    assert box.at_terminal("cloud", "send", "earlier").out == lines.NONE_EARLIER
    assert send(box) == (1, lines.no_result(lines.RESULT))
    assert lab.previews == [] and cloud.requests == []


# --- F3.52: the three conditions ----------------------------------------------------------------------------------------


def test_f3_52_with_one_of_the_three_missing_nothing_is_read_and_nothing_is_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(True)
    lab.made(lines.RESULT)
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    ran = box.at_terminal("cloud", "send", lines.RESULT, at=cloud)
    assert (ran.code, ran.out) == (1, lines.missing("signed out"))
    box.signed_in(cloud)
    cloud.requests.clear()
    assert send(box) == (1, lines.missing("no yes"))
    lab.set_send(False)
    assert send(box) == (1, lines.missing("off")), "the first that is missing"
    box.at_terminal("cloud", "send", "on", typed=["n\n"])
    cloud.requests.clear()
    lab.seen.clear()
    lab.set_send(False)
    assert send(box) == (1, lines.missing("off"))
    assert cloud.requests == [] and lab.previews == [] and box.sent() == []
    lab.set_send(True)
    assert send(box) == (0, lines.sent())


def test_a_name_that_is_also_a_word_of_the_command_is_reached_by_its_records_id(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    job = lab.made("now")
    assert send(box, job["record"]["id"]) == (0, lines.sent("now"))
