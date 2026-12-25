"""The offer of earlier results: once after a yes, and again whenever a person types
`poisson cloud send earlier`."""

from __future__ import annotations

from collections.abc import Callable

import f3_lab
import f3_lines as lines
import pytest
from f3_support import Box, StandIn, document
from poisson_contract_tests.cloud import Answer, broken, hang_up, refusal, says


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def ready(box: Box, cloud: StandIn) -> None:
    """Signed in, with the project there. No yes yet: what is made now is earlier."""
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    cloud.requests.clear()


def made(box: Box, lab: f3_lab.LabStand, many: int) -> list[str]:
    names = [f"earlier-{at:04}" for at in range(many)]
    for at, name in enumerate(names):
        lab.made(name, ended=at - many)
    box.clock.advance(60)
    return names


def turned_on(box: Box, *typed: str | Callable[[str], str]) -> str:
    ran = box.at_terminal("cloud", "send", "on", typed=typed)
    assert ran.out.startswith(lines.ON), ran.out
    return ran.out.removeprefix(lines.ON)


def earlier(box: Box, *typed: str | Callable[[str], str]) -> str:
    return box.at_terminal("cloud", "send", "earlier", typed=typed).out


def names(cloud: StandIn) -> list[str]:
    return [one.json["name"] for one in cloud.received("C1")]


# --- F3.33: after a yes, once -------------------------------------------------------------------------------


def test_f3_33_a_yes_sends_each_of_them_oldest_first(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    held = made(box, lab, 7)
    said = turned_on(box, "y\n")
    assert said == "\n" + lines.offer(7) + " " + "".join(lines.sent(name) for name in held) + lines.count(7, 7)
    assert names(cloud) == held
    assert cloud.calls() == ["C2"] + ["C1"] * 7
    (have,) = cloud.received("C2")
    assert sorted(have.json["ids"]) == sorted(lab.jobs[name]["record"]["id"] for name in held) and set(have.json) == {"ids"}
    assert box.answers()[0]["earlier"] == "yes" and cloud.unsaid == []


@pytest.mark.parametrize("typed", ["n\n", "\n", "\x03", "\x04"], ids=["n", "Enter", "Ctrl-C", "end of input"])
def test_f3_33_a_no_sends_none(box: Box, cloud: StandIn, lab: f3_lab.LabStand, typed: str) -> None:
    ready(box, cloud)
    made(box, lab, 3)
    assert turned_on(box, typed).endswith(lines.STAY)
    assert cloud.received("C1") == [] and box.answers()[0]["earlier"] == "no" and box.answers()[0]["send"] == "yes"


def test_f3_33_after_the_ask_after_a_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Nothing is asked of Poisson Cloud about the earlier results before the yes."""
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    made(box, lab, 2)
    before: list[str | None] = []

    def yes(shown: str) -> str:
        before.extend(cloud.calls())
        return "y\n"

    cloud.approve_next = "member"
    ran = box.at_terminal("login", at=cloud, typed=[yes, "n\n"])
    assert set(before) == {"O2", "C25", "C26"}, "it was asked before the yes"
    assert ran.out.endswith(lines.ON + lines.AN_ADMIN_ADDS + "\n" + lines.offer(2) + " " + lines.STAY)
    assert "C1" not in cloud.calls()


def test_f3_33_after_a_no_nothing_is_asked_of_poisson_cloud(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    made(box, lab, 2)
    cloud.approve_next = "member"
    box.at_terminal("login", at=cloud, typed=["n\n"])
    assert set(cloud.calls()) == {"O2", "C25", "C26"}


def test_f3_33_in_the_chat(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    held = made(box, lab, 2)
    ran = box.chat("y\n", "y\n")
    assert lines.ON + lines.AN_ADMIN_ADDS in ran.out and lines.offer(2) in ran.out and lines.count(2, 2) in ran.out
    assert names(cloud) == held and {one.client for one in cloud.requests} == {"chat"}


def test_f3_33_with_none_earlier_nothing_is_offered_and_nothing_is_asked(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    assert turned_on(box) == "" and cloud.requests == [] and box.answers()[0]["earlier"] is None
    assert earlier(box) == lines.NONE_EARLIER


# --- which are earlier, and how they are counted ------------------------------------------------------------------


@pytest.mark.parametrize(("many", "held"), [(1, 0), (2, 0), (7, 2), (3, 2)])
def test_f3_33_only_what_poisson_cloud_does_not_hold_is_sent_and_the_numbers_are_true(box: Box, cloud: StandIn, lab: f3_lab.LabStand, many: int, held: int) -> None:
    ready(box, cloud)
    all_of_them = made(box, lab, many)
    for name in all_of_them[:held]:
        cloud.hold(lab.jobs[name]["record"]["id"], "cs-agents-prod", lab.record(name))
    left = all_of_them[held:]
    assert turned_on(box, "y\n") == "\n" + lines.offer(many, held) + " " + "".join(lines.sent(name) for name in left) + lines.count(len(left), len(left))
    assert names(cloud) == left


def test_f3_33_where_poisson_cloud_holds_them_all_nothing_is_offered(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    for name in made(box, lab, 2):
        cloud.hold(lab.jobs[name]["record"]["id"], "cs-agents-prod", lab.record(name))
    assert turned_on(box) == "" and box.answers()[0]["earlier"] is None
    assert earlier(box) == lines.ALL_HELD


def test_f3_33_a_thousand_ids_a_call_at_most(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    held = made(box, lab, 2003)
    cloud.hold(lab.jobs[held[0]]["record"]["id"], "cs-agents-prod", lab.record(held[0]))
    cloud.hold(lab.jobs[held[-1]]["record"]["id"], "cs-agents-prod", lab.record(held[-1]))
    assert turned_on(box, "n\n") == "\n" + lines.offer(2003, 2) + " " + lines.STAY
    asked = [one.json["ids"] for one in cloud.received("C2")]
    assert sorted(len(ids) for ids in asked) == [3, 1000, 1000]
    assert sorted(one for ids in asked for one in ids) == sorted(job["record"]["id"] for job in lab.jobs.values())


def test_f3_33_earlier_is_each_result_a_pass_would_not_take(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    lab.made("before-the-yes", ended=-60)
    assert turned_on(box, "n\n").endswith(lines.STAY)
    lab.made("made-while-off", ended=60, send=False)
    lab.made("refused", ended=61)
    lab.made("sent", ended=62)
    lab.made("waiting", ended=63)
    lab.made("an-experiment", ended=64, kind="experiment")
    lab.made("failed", ended=65, status="failed")
    box.clock.advance(120)
    cloud.script("C1", refusal("held_differs"), lambda request, usual: usual(), says(503, "unavailable"))
    box.at_terminal("cloud", "send", "now")
    cloud.requests.clear()
    said = earlier(box, "y\n")
    assert said.startswith("\n" + lines.offer(3, typed=True) + " ")
    assert names(cloud) == ["before-the-yes", "made-while-off", "refused"]
    assert lab.jobs["waiting"]["record"]["id"] not in cloud.received("C2")[0].json["ids"], "a pass takes that one"


# --- what stops it --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", [broken(), hang_up(), says(400, "unknown_field"), document(200, {"schema": "poisson.api.results_have/1"})],
                         ids=["500", "no answer", "400", "a document that is not the one"])
def test_f3_33_where_poisson_cloud_does_not_say_what_it_holds_nothing_is_offered(box: Box, cloud: StandIn, lab: f3_lab.LabStand,
                                                                                 how: Callable[..., Answer]) -> None:
    ready(box, cloud)
    made(box, lab, 2)
    cloud.script("C2", how)
    assert turned_on(box) == ""
    assert box.answers()[0] | {"earlier": None} == box.answers()[0] and cloud.received("C1") == []
    assert lines.offer(2, typed=True) in earlier(box, "n\n")


@pytest.mark.parametrize(("how", "line"), [(broken(), lines.unavailable(again=False)), (hang_up(), lines.unreachable(again=False)),
                                           (says(401, "no_token"), lines.SIGNED_OUT)], ids=["500", "no answer", "401"])
def test_typed_it_says_why_nothing_was_offered(box: Box, cloud: StandIn, lab: f3_lab.LabStand, how: Callable[..., Answer], line: str) -> None:
    ready(box, cloud)
    made(box, lab, 2)
    turned_on(box, "n\n")
    cloud.requests.clear()
    cloud.script("C2", how)
    ran = box.at_terminal("cloud", "send", "earlier")
    assert (ran.code, ran.out) == (1, line) and cloud.calls() == ["C2"]


def test_f3_33_an_answer_that_stops_a_pass_stops_the_offer_and_one_that_does_not_does_not(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ready(box, cloud)
    one, two, three, four = made(box, lab, 4)
    cloud.script("C1", lambda request, usual: usual(), refusal("held_differs"), says(503, "unavailable"))
    said = turned_on(box, "y\n")
    assert said.partition("[y/N] ")[2].startswith(lines.sent(one)) and said.endswith(lines.unavailable(again=False) + lines.count(1, 4))
    assert names(cloud) == [one, two, three]
    ran = box.at_terminal("cloud", "send", "earlier", typed=["y\n"])
    assert ran.code == 0 and names(cloud)[3:] == [two, three, four] and ran.out.endswith(lines.count(3, 3))


def off(box: Box, lab: f3_lab.LabStand) -> str:
    lab.set_send(False)
    return lines.missing("off")


def signed_out(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.run("logout").code == 0
    return lines.missing("signed out")


def said_no(box: Box, lab: f3_lab.LabStand) -> str:
    assert box.at_terminal("cloud", "send", "off").code == 0
    lab.set_send(True)
    return lines.missing("no yes")


@pytest.mark.parametrize("change", [off, signed_out, said_no])
@pytest.mark.parametrize("which", ["after a yes", "typed"])
def test_f3_33_what_changed_while_the_question_waited_is_seen(box: Box, cloud: StandIn, lab: f3_lab.LabStand, which: str,
                                                              change: Callable[[Box, f3_lab.LabStand], str]) -> None:
    ready(box, cloud)
    made(box, lab, 2)
    if which == "typed":
        turned_on(box, "n\n")
    line: list[str] = []

    def yes(shown: str) -> str:
        line.append(change(box, lab))
        return "y\n"

    said = turned_on(box, yes) if which == "after a yes" else earlier(box, yes)
    assert said.endswith("[y/N] " + line[0]), said
    assert cloud.received("C1") == [] and box.sent() == []


@pytest.mark.parametrize("change", [off, signed_out, said_no])
def test_f3_33_typed_with_one_of_the_three_missing_nothing_is_asked_and_nothing_is_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand,
                                                                                        change: Callable[[Box, f3_lab.LabStand], str]) -> None:
    ready(box, cloud)
    made(box, lab, 2)
    turned_on(box, "n\n")
    line = change(box, lab)
    cloud.requests.clear()
    ran = box.at_terminal("cloud", "send", "earlier", at=cloud)
    assert (ran.code, ran.out) == (1, line) and cloud.requests == []


def test_f3_33_a_result_that_was_sent_while_the_question_waited_is_not_said_as_new(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Two terminals: what the other one sent is held already, and the answer to it is `200` with the same digest."""
    ready(box, cloud)
    (only,) = made(box, lab, 1)

    def yes(shown: str) -> str:
        cloud.hold(lab.jobs[only]["record"]["id"], "cs-agents-prod", lab.record(only))
        return "y\n"

    assert turned_on(box, yes).endswith(lines.sent(only) + lines.count(1, 1))
    assert cloud.records() == {lab.jobs[only]["record"]["id"]: lab.record(only)}
