"""Every way a send ends: the line, the log's word, whether the pass goes on, and whether a later pass
tries that record again."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn, document
from poisson_contract_tests.cloud import SENTENCES, Answer, broken, hang_up, redirect, refusal, says, too_many_tries, wrong_digest

FIRST, OTHERS = lines.RESULT, ("cs-agents-compare-5", "cs-agents-compare-6")
SAID = "Come back tomorrow, please."


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def three(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    for at, name in enumerate((FIRST, *OTHERS)):
        lab.made(name, ended=at)
    box.clock.advance(10)


def now(box: Box, **how: Any) -> str:
    return box.at_terminal("cloud", "send", "now", **how).out


def names(cloud: StandIn) -> list[str]:
    return [one.json["name"] for one in cloud.received("C1")]


def a_page(status: int) -> Callable[..., Answer]:
    return broken(status)


# --- the ones about the one record --------------------------------------------------------------------------


@dataclass
class Row:
    answer: Callable[..., Answer]
    line: str
    outcome: str
    reason: str


ABOUT_ONE = {
    "a wrong digest": Row(wrong_digest(), lines.wrong_copy(), "failed", "digest"),
    "held_differs": Row(refusal("held_differs"), lines.refused(SENTENCES["held_differs"]), "refused", "held_differs"),
    "record_gone": Row(refusal("record_gone"), lines.refused(SENTENCES["record_gone"]), "refused", "record_gone"),
    "record_gone, with no sentence": Row(document(409, {"error": "refused", "reason": "record_gone", "sentence": None, "next": None}),
                                         lines.deleted(), "refused", "record_gone"),
    "413": Row(says(413, "too_large", sentence=SAID), lines.too_large(), "refused", "too_large"),
    "a reason no lab knows": Row(says(409, "refused", "a_new_reason", SAID), lines.refused(SAID), "refused", "a_new_reason"),
    "400": Row(says(400, "bad_request", "record", SAID), lines.unread(400), "refused", "unread"),
    "404 of another word": Row(says(404, "not_found", sentence=SAID), lines.unread(404), "refused", "unread"),
    "422": Row(says(422, "a_new_word", sentence=SAID), lines.unread(422), "refused", "unread"),
    "200 with a page": Row(a_page(200), lines.unread(200), "refused", "unread"),
    "201 with another document": Row(document(201, {"schema": "poisson.api.results_have/1", "have": []}), lines.unread(201), "refused", "unread"),
    "409 with a page": Row(a_page(409), lines.unread(409), "refused", "unread"),
}


@pytest.mark.parametrize("which", ABOUT_ONE)
def test_f3_58_one_refused_record_never_stops_the_others(box: Box, cloud: StandIn, lab: f3_lab.LabStand, which: str) -> None:
    row = ABOUT_ONE[which]
    three(box, cloud, lab)
    cloud.script("C1", row.answer)
    assert now(box) == row.line + "".join(lines.sent(name) for name in OTHERS)
    assert names(cloud) == [FIRST, *OTHERS]
    first, *rest = box.sent()
    assert (first["name"], first["outcome"], first["reason"], first["received_at"]) == (FIRST, row.outcome, row.reason, None)
    assert [(one["name"], one["outcome"]) for one in rest] == [(name, "sent") for name in OTHERS]
    assert SAID not in box.log_file.read_text(encoding="utf-8")
    assert now(box) == lines.NONE_WAITS and len(cloud.received("C1")) == 3, "a later pass sent it again"


def test_f3_58_a_record_over_32_mb_is_not_posted(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    three(box, cloud, lab)
    job = lab.jobs[FIRST]
    lab.records["cs-agents", job["record"]["id"]] = lab.record(FIRST).rstrip() + b" " * (32 * 1024 * 1024)
    assert now(box) == lines.too_large() + "".join(lines.sent(name) for name in OTHERS)
    assert names(cloud) == list(OTHERS)
    assert (box.sent()[0]["outcome"], box.sent()[0]["reason"]) == ("refused", "too_large")
    assert now(box) == lines.NONE_WAITS


def test_f3_58_a_record_that_is_no_longer_on_this_machine(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    three(box, cloud, lab)
    del lab.records["cs-agents", lab.jobs[FIRST]["record"]["id"]]
    assert now(box) == lines.not_here() + "".join(lines.sent(name) for name in OTHERS)
    assert (box.sent()[0]["outcome"], box.sent()[0]["reason"]) == ("refused", "not_here")
    assert now(box) == lines.NONE_WAITS and names(cloud) == list(OTHERS)
    assert box.at_terminal("cloud", "send", FIRST).out == lines.not_here()


# --- the ones the next record would be answered the same -------------------------------------------------------

STOPS = {
    "project_unknown": Row(refusal("project_unknown"), SENTENCES["project_unknown"] + "\n" + lines.AN_ADMIN_ADDS, "waiting", "project_unknown"),
    "sending_off": Row(refusal("sending_off"), SENTENCES["sending_off"] + "\n", "waiting", "sending_off"),
    "billing_ended": Row(says(409, "refused", "billing_ended", SAID), SAID + "\n", "waiting", "billing_ended"),
    "an older cloud": Row(says(400, "unknown_field", sentence=SAID), lines.OLDER_CLOUD, "waiting", "older_cloud"),
    "403": Row(says(403, "not_allowed", sentence=SAID), SAID + "\n", "waiting", "not_allowed"),
    "429": Row(says(429, "too_many_tries", sentence=SAID), SAID + "\n", "waiting", "too_many_tries"),
    "a redirect": Row(redirect("http://127.0.0.1:9/"), lines.REDIRECT, "waiting", "redirect"),
    "503": Row(says(503, "unavailable", sentence=SAID), lines.unavailable(), "waiting", "unavailable"),
    "500 with a page": Row(broken(), lines.unavailable(), "waiting", "unavailable"),
    "no answer": Row(hang_up(), lines.not_known(FIRST), "waiting", "no_answer"),
}


@pytest.mark.parametrize("which", STOPS)
def test_f3_58_what_the_next_would_meet_too_stops_the_pass(box: Box, cloud: StandIn, lab: f3_lab.LabStand, which: str) -> None:
    row = STOPS[which]
    three(box, cloud, lab)
    cloud.script("C1", row.answer)
    assert now(box) == row.line
    assert names(cloud) == [FIRST], "the pass went on"
    (line,) = box.sent()
    assert (line["name"], line["outcome"], line["reason"], line["received_at"]) == (FIRST, row.outcome, row.reason, None)
    # A later pass tries it again: first, or behind the others where it was the connection.
    behind = row.reason in ("unavailable", "no_answer")
    assert now(box) == "".join(lines.sent(name) for name in ((*OTHERS, FIRST) if behind else (FIRST, *OTHERS)))


def test_f3_30_the_backends_sentence_is_printed_as_given(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Character for character, whatever it says: no word of the lab's is put inside it."""
    sentence = 'Not sent: "cs-agents" — paused by É. Ruiz;  two  spaces, 100% & <b>.'
    for reason, two_more in (("sending_off", ""), ("billing_ended", ""), ("project_unknown", lines.AN_ADMIN_ADDS), ("held_differs", None)):
        name = reason.replace("_", "-")
        if reason == "sending_off":
            box.sends(cloud)
        lab.made(name)
        cloud.script("C1", says(409, "refused", reason, sentence))
        said = box.at_terminal("cloud", "send", name).out
        assert said == (lines.refused(sentence, name) if two_more is None else sentence + "\n" + two_more)


def test_f3_58_a_cloud_that_does_not_serve_the_call(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    three(box, cloud, lab)
    cloud.script("C1", says(404, "not_in_this_version", sentence=SAID))
    assert now(box) == lines.not_served(cloud.origin) and names(cloud) == [FIRST]
    assert (box.sent()[0]["outcome"], box.sent()[0]["reason"]) == ("waiting", "not_served")
    assert now(box) == "".join(lines.sent(name) for name in (FIRST, *OTHERS))


def test_f3_34_an_address_nobody_is_at_and_a_wait_that_is_over(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    three(box, cloud, lab)

    def nothing(request: object, usual: object) -> Answer:
        import time

        time.sleep(3)
        return Answer(0, hang_up=True)

    cloud.script("C1", nothing)
    before = box.log.stat().st_size
    assert now(box, env={"F3_TIMEOUT": "0.5"}) == lines.not_known(FIRST)
    assert 30 in [event["waits"] for event in box.events(before) if event["kind"] == "connected" and event["port"] == cloud.port]
    cloud._stop()
    box.clock.advance(60)
    assert now(box) == lines.unreachable()
    assert [one["outcome"] for one in box.sent()] == ["waiting", "waiting"]
    cloud._listen()
    now(box)
    assert sorted(one["name"] for one in box.sent() if one["outcome"] == "sent") == sorted((FIRST, *OTHERS))


def test_f3_34_a_proxy_setting_that_cannot_be_used_is_named(box: Box) -> None:
    cloud, lab = box.cloud(tls=True), box.lab()
    trusts = {"SSL_CERT_FILE": str(cloud.certificate)}
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud, env=trusts)
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on", env=trusts).code == 0
    box.clock.advance(5)
    lab.made(FIRST)
    cloud.requests.clear()
    assert now(box, env={**trusts, "HTTPS_PROXY": "not-an-address"}) == lines.unreachable(lines.PROXY)
    assert cloud.requests == []
    assert now(box, env=trusts) == lines.sent()


# --- F3.35 ----------------------------------------------------------------------------------------------------


def test_f3_35_after_a_401_no_client_sends_that_token_again(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    three(box, cloud, lab)
    ended = str(box.token())
    cloud.end_token(ended)
    assert now(box) == lines.SIGNED_OUT and names(cloud) == [FIRST], "the pass went on"
    assert box.account()["cli_ended_at"] == "2026-12-28T12:00:20Z"
    assert (box.sent()[0]["outcome"], box.sent()[0]["reason"]) == ("waiting", "signed_out")
    cloud.requests.clear()
    assert now(box) == lines.missing("signed out")
    assert box.at_terminal("cloud", "send", FIRST).out == lines.missing("signed out")
    assert box.at_terminal("cloud", "send", "earlier").out == lines.missing("signed out")
    assert "signed in       no: the sign-in has ended. run poisson login\n" in box.run("cloud").out
    assert lines.CHAT_NOT_SIGNED_IN in box.run(typed="/cloud\n/exit\n").out
    lab.plan()
    assert box.at_terminal("approve", "cs-agents-compare-9-plan", typed=["y"]).code == 0
    assert cloud.requests == []
    cloud.approve_next = "member"
    again = box.run("login", at=cloud)
    assert again.code == 0 and again.out.startswith("Your earlier sign-in had ended. Its token is removed from this machine.\n")
    assert ended not in [one.token for one in cloud.requests] and box.token() != ended
    # What was made before this sign-in waits for its name, or the offer.
    box.clock.advance(5)
    assert now(box) == lines.NONE_WAITS
    assert box.at_terminal("cloud", "send", FIRST).out == lines.sent()


def test_f3_35_signing_out_after_a_401_sends_that_token_nowhere(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(FIRST)
    cloud.end_token(str(box.token()))
    now(box)
    cloud.requests.clear()
    box.run("logout")
    assert cloud.requests == []
    box.nothing_kept()


# --- the local server's own refusals --------------------------------------------------------------------------


def test_f3_39_keyed_names_with_no_key_send_nothing_and_name_the_variable(box: Box, cloud: StandIn) -> None:
    lab = box.lab(s.SETUP + '\n[cloud]\nsend = true\ntool_names = "keyed"\nkey_env = "FOO_KEY"\n')
    three(box, cloud, lab)
    lab.instead["O43"] = f3_lab.refusal(409, "refused", "no_names_key", "Tool names are keyed, and the variable FOO_KEY that holds the key is not set.")
    assert now(box) == lines.no_key("FOO_KEY")
    assert cloud.requests == [] and len(lab.previews) == 1, "every record needs the key, so the pass stops"
    assert (box.sent()[0]["outcome"], box.sent()[0]["reason"]) == ("waiting", "no_names_key")
    del lab.instead["O43"]
    now(box)
    assert names(cloud) == [FIRST, *OTHERS]


@pytest.mark.parametrize("call", ["O16", "O25", "O43"])
def test_anything_else_the_local_server_answers_is_said_and_stops_the_pass(box: Box, cloud: StandIn, lab: f3_lab.LabStand, call: str) -> None:
    three(box, cloud, lab)
    lab.instead[call] = f3_lab.refusal(400, "unknown_field", None, "The lab does not take the field system.")
    assert now(box) == "The lab does not take the field system.\n"
    assert cloud.requests == [] and box.sent() == []
    del lab.instead[call]
    now(box)
    assert names(cloud) == [FIRST, *OTHERS]


# --- an answer that comes before the record is written out ---------------------------------------------------------


@pytest.mark.parametrize("tls", [False, True], ids=["http", "https"])
@pytest.mark.parametrize("status", [413, 503])
def test_an_answer_that_comes_before_the_record_is_written_out_is_read(box: Box, status: int, tls: bool) -> None:
    """Poisson Cloud answers a large record at its first bytes and closes with the rest unread, so the
    write breaks. The answer is there to be read, and its own row is what is said."""
    cloud, lab = box.cloud(tls=tls), box.lab()
    trusts = {"SSL_CERT_FILE": str(cloud.certificate)} if tls else {}
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud, env=trusts)
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on", env=trusts).code == 0
    box.clock.advance(5)
    job = lab.made(FIRST)
    lab.records["cs-agents", job["record"]["id"]] = lab.record(FIRST).rstrip() + b" " * (24 * 1024 * 1024)
    cloud.script("C1", cloud_answers_at_once(status))
    assert now(box, env=trusts) == (lines.too_large() if status == 413 else lines.unavailable())
    (request,) = cloud.received("C1")
    assert len(request.raw) == 0, "the stand-in read the record, so the write never broke"
    assert box.sent()[0]["reason"] == ("too_large" if status == 413 else "unavailable")


def cloud_answers_at_once(status: int) -> Callable[..., Answer]:
    from poisson_contract_tests.cloud import before_the_body

    return before_the_body(status, "too_large" if status == 413 else "unavailable", sentence=SAID)


def test_a_connection_closed_before_the_record_is_written_out_and_no_answer(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """Only where no answer can be read is it said not to be known what became of the result."""
    from poisson_contract_tests.cloud import before_the_body

    box.sends(cloud)
    job = lab.made(FIRST)
    lab.records["cs-agents", job["record"]["id"]] = lab.record(FIRST).rstrip() + b" " * (24 * 1024 * 1024)
    cloud.script("C1", before_the_body(0, "", hang_up=True))
    assert now(box) == lines.not_known(FIRST)
    assert box.sent()[0]["reason"] == "no_answer"


def test_too_many_tries_is_said_in_the_backends_words(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(FIRST)
    cloud.script("C1", too_many_tries())
    said = now(box)
    assert said.count("\n") == 1 and not said.startswith("not sent"), said
