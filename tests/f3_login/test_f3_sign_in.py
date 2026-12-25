"""`poisson login`, when it works: the calls it makes, how it waits, and what a person reads."""

from __future__ import annotations

import hashlib
import json
import signal
import time

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import MARK, changed, says, too_many_tries

FORM = "poisson login: --team takes a team's short name: lowercase letters, digits and single dashes."


def signin(cloud: StandIn):
    (only,) = cloud.signins.values()
    return only


def gaps(cloud: StandIn) -> list[float]:
    """The seconds between one poll and the next."""
    at = [one.at for one in cloud.received("C26")]
    return [round((after - before).total_seconds(), 3) for before, after in zip(at, at[1:], strict=False)]


# --- F3.1 -------------------------------------------------------------------------------------------


def test_f3_1_it_asks_what_the_address_serves_then_starts_then_polls_and_reaches_no_other_host(box: Box, cloud: StandIn) -> None:
    ran = box.signed_in(cloud)
    assert cloud.calls() == ["O2", "C25", "C26"]
    assert ran.reached == {s.host_port(cloud.address)} and ran.refused == []
    assert [one.path for one in cloud.requests] == ["/contract", "/auth/device", "/auth/device/token"]


def test_f3_1_its_calls_carry_the_client_word_the_contract_and_no_token(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    for one in cloud.requests:
        assert (one.client, one.headers.get("x-poisson-contract")) == ("cli", "1.3"), one.path
        assert one.token is None and "cookie" not in one.headers, one.path
        assert "idempotency-key" not in one.headers, "signing in takes no key"
    assert cloud.received("C26")[0].json == {"poll": signin(cloud).poll}


# --- what a person reads ----------------------------------------------------------------------------


def test_the_screen_of_a_sign_in_that_works_character_for_character(box: Box, cloud: StandIn) -> None:
    ran = box.signed_in(cloud)
    first = s.signing_in(cloud.address) + s.waiting(f"{cloud.origin}/device", signin(cloud).user_code)
    assert ran.err == "" and ran.out.startswith(first), ran.said
    assert ran.out[len(first):].lstrip("\n") == s.signed_in_as("Robin Tester", "fixture-team"), ran.said


def test_with_no_keychain_the_screen_says_where_the_token_is_kept(box: Box, cloud: StandIn) -> None:
    box.no_keychain()
    ran = box.signed_in(cloud)
    assert ran.out.endswith("\n" + s.signed_in_as("Robin Tester", "fixture-team", kept=s.KEPT_IN_FILES)), ran.said


def test_a_member_with_no_name_is_shown_by_their_id(box: Box, cloud: StandIn) -> None:
    cloud.people["member"].name = None  # type: ignore[assignment]
    ran = box.signed_in(cloud)
    assert f"\nSigned in as {cloud.people['member'].id}, team fixture-team.\n" in ran.out


@pytest.mark.parametrize(("seconds", "minutes"), [(300, 5), (240, 4), (179, 2)])
def test_the_code_works_for_as_many_whole_minutes_as_the_answer_says(box: Box, cloud: StandIn, seconds: int, minutes: int) -> None:
    cloud.script("C25", changed(expires_in=seconds))
    ran = box.signed_in(cloud)
    assert f"The code works for {minutes} minutes. Ctrl-C stops.\n" in ran.out


def test_in_a_folder_with_a_system_it_ends_as_it_does_anywhere(box: Box, cloud: StandIn) -> None:
    """No line of a sign-in names a command this version does not have."""
    box.system()
    ran = box.signed_in(cloud)
    assert ran.out.endswith("\n" + s.signed_in_as("Robin Tester", "fixture-team")), ran.said


def test_nothing_is_printed_while_it_waits(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", *s.pending_then(3, lambda: cloud.approve(signin(cloud).user_code)))
    ran = box.run("login", at=cloud)
    assert ran.code == 0 and len(cloud.received("C26")) == 4
    between = ran.out.split("Ctrl-C stops.\n", 1)[1].split("Signed in as", 1)[0]
    assert between.strip("\n") == "", between


# --- F3.2 -------------------------------------------------------------------------------------------


def test_f3_2_the_address_and_the_code_are_shown_apart_and_no_browser_is_started(box: Box, cloud: StandIn) -> None:
    opened = box.harness / "opened"
    browser = box.bin / "a-browser"
    browser.write_text(f"#!/bin/sh\necho \"$@\" >> '{opened}'\n", encoding="utf-8")
    browser.chmod(0o755)
    full = f"{cloud.origin}/device?user_code="
    cloud.script("C25", lambda request, usual: changed(verification_uri_complete=full + "FULL-ADDR")(request, usual))
    ran = box.signed_in(cloud, env={"BROWSER": str(browser)})
    code = signin(cloud).user_code
    assert f"  open   {cloud.origin}/device\n" in ran.out and f"  type   {code}\n" in ran.out
    assert "user_code=" not in ran.said and "FULL-ADDR" not in ran.said
    assert [line for line in ran.lines if code in line] == [f"  type   {code}"], "the code stands on its own line and in no address"
    assert not opened.exists() and {one["argv"][0] for one in ran.programs} <= {box.security}, "a program was started for the page"


# --- F3.3 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("interval", [5, 7])
def test_f3_3_it_polls_no_sooner_than_the_interval(box: Box, cloud: StandIn, interval: int) -> None:
    cloud.script("C25", changed(interval=interval))
    cloud.script("C26", *s.pending_then(4, lambda: cloud.approve(signin(cloud).user_code)))
    assert box.run("login", at=cloud).code == 0
    assert gaps(cloud) == [interval] * 4


def test_f3_3_each_slow_down_and_each_429_adds_five_seconds_to_every_later_wait(box: Box, cloud: StandIn) -> None:
    slow, usual = changed(slow_down=True), changed()
    then = s.pending_then(0, lambda: cloud.approve(signin(cloud).user_code))
    cloud.script("C26", usual, slow, usual, too_many_tries(), usual, slow, slow, *then)
    ran = box.run("login", at=cloud)
    assert ran.code == 0, ran.said
    assert gaps(cloud) == [5, 10, 10, 15, 15, 20, 25]


def test_f3_3_it_stops_when_the_codes_life_is_up(box: Box, cloud: StandIn) -> None:
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.lines[-1]) == (1, "Sign-in ran out: the code was not approved in time. Run poisson login again.")
    started, polls = cloud.received("C25")[0].at, cloud.received("C26")
    assert polls and set(gaps(cloud)) == {5}
    assert (polls[-1].at - started).total_seconds() < 300, "a poll went out after the code's life was up"
    assert (polls[-1].at - started).total_seconds() >= 290, "it gave up while the code still worked"
    assert {one.status for one in polls} == {200}
    box.nothing_kept()


REPLAYED = "Sign-in failed: it was answered twice, so Poisson Cloud ended it to be safe. Run poisson login again."


# --- F3.4, F3.5 -------------------------------------------------------------------------------------


def test_f3_4_after_the_tokens_the_value_is_never_polled_again(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    box.run("cloud")
    box.run("login", at=cloud)
    assert len(cloud.received("C26")) == 1
    assert not any(token.ended for token in cloud.issued.values()), "a second poll ended the tokens just issued"


def test_f3_4_an_answer_that_never_arrived_is_asked_for_again_and_its_tokens_are_ended(box: Box, cloud: StandIn) -> None:
    """The value may have been used, and nobody here holds the tokens it gave: the next poll ends them."""
    cloud.approve_next = "member"
    cloud.script("C26", s.carried_out_and_lost())
    ran = box.run("login", at=cloud)
    assert gaps(cloud) == [5] and cloud.calls() == ["O2", "C25", "C26", "C26"]
    assert (ran.code, ran.lines[-1]) == (1, REPLAYED)
    assert len(cloud.issued) == 2 and all(token.ended for token in cloud.issued.values())
    box.nothing_kept()


def test_f3_5_the_poll_value_is_written_nowhere_and_printed_nowhere(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", *s.pending_then(2, lambda: cloud.approve(signin(cloud).user_code)))
    ran = box.run("login", at=cloud)
    assert ran.code == 0
    poll = signin(cloud).poll
    assert MARK in poll and poll not in ran.said and "pc_poll" not in ran.said
    assert [name for name, raw in box.files().items() if poll.encode() in raw or b"pc_poll" in raw or poll.encode().hex().encode() in raw] == []
    assert poll not in box.log.read_text(encoding="utf-8"), "a program was given it, as an argument or in its environment"
    assert [one.path for one in cloud.requests if poll in one.path or poll in json.dumps([one.query, one.headers])] == []
    assert [one.call for one in cloud.requests if poll.encode() in one.raw] == ["C26"] * 3


# --- F3.7 -------------------------------------------------------------------------------------------


def test_f3_7_a_team_is_sent_as_the_team(box: Box, cloud: StandIn) -> None:
    ran = box.signed_in(cloud, "--team", "other-team", member="two_teams")
    assert cloud.received("C25")[0].json == {"team": "other-team"}
    assert "Signed in as Kim Tester, team other-team." in ran.out and box.account()["team"] == "other-team"


def test_f3_7_with_no_team_none_is_sent(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    raw = cloud.received("C25")[0].raw
    assert not raw or json.loads(raw) in ({}, {"team": None})


@pytest.mark.parametrize("team", ["", "Acme", "acme_1", "-acme", "acme-", "ac--me", "acme/../x", "a cme", "acmé", "a" * 81, "acme\n", "\x1b[31macme"])
def test_f3_7_a_team_that_is_no_short_name_is_refused_before_any_call(box: Box, cloud: StandIn, team: str) -> None:
    ran = box.run("login", "--team", team, at=cloud)
    assert (ran.code, ran.out, ran.err) == (2, "", FORM + "\n")
    assert cloud.requests == [] and ran.reached == set() and ran.refused == []


@pytest.mark.parametrize("line", [("extra",), ("--team",), ("--teams", "acme"), ("--team", "acme", "extra"), ("--yes",), ("--json",)],
                         ids=lambda line: " ".join(line))
def test_f3_7_a_wrong_line_is_refused_before_any_call(box: Box, cloud: StandIn, line: tuple[str, ...]) -> None:
    ran = box.run("login", *line, at=cloud)
    assert (ran.code, ran.out, ran.err) == (2, "", FORM + "\n")
    assert cloud.requests == [] and ran.reached == set()


# --- F3.9 -------------------------------------------------------------------------------------------


@pytest.mark.parametrize("at", [1, 3])
def test_f3_9_ctrl_c_while_it_waits_keeps_nothing_and_sends_nothing_after(box: Box, cloud: StandIn, at: int) -> None:
    ran = box.run("login", at=cloud, env={"F3_INTERRUPT": str(at)})
    assert ran.code == 130 and ran.lines[-1] == "Stopped. No token was kept.", ran.said
    assert cloud.calls()[:2] == ["O2", "C25"] and set(cloud.calls()[2:]) <= {"C26"}
    assert at - 1 <= len(cloud.received("C26")) <= at, "a call went out after Ctrl-C"
    assert "C27" not in cloud.calls()
    box.nothing_kept()
    assert not box.cloud_folder.exists()


def test_f3_9_ctrl_c_while_a_poll_is_out_says_what_may_be_valid(box: Box, cloud: StandIn) -> None:
    """The answer that was on its way may have held the tokens."""
    child: list = []

    def struck(request, usual):  # noqa: ANN001, ANN202
        cloud.approve(signin(cloud).user_code)
        usual()
        child[0].send_signal(signal.SIGINT)
        time.sleep(1)
        return s.Answer(0, hang_up=True)

    cloud.script("C26", struck)
    child.append(box.start("login", at=cloud))
    out, err = child[0].communicate(timeout=60)
    assert child[0].returncode == 130 and err == b"", err
    assert out.decode().splitlines()[-1] == f"Stopped. No token was kept. {s.MAY_BE_VALID}"
    assert cloud.calls() == ["O2", "C25", "C26"]
    box.nothing_kept()


@pytest.mark.parametrize("confirmed", [True, False], ids=["confirmed", "not confirmed"])
def test_f3_9_ctrl_c_while_the_token_is_being_kept_ends_the_sign_in(box: Box, cloud: StandIn, confirmed: bool) -> None:
    """The tokens are here, so this is no longer waiting: what was given is ended, and nothing is left."""
    slow = box.harness / "slow-keychain"
    slow.write_text("#!/bin/sh\n[ \"$1\" = -i ] || exit 44\nkill -INT $PPID\nsleep 1\n", encoding="utf-8")
    slow.chmod(0o755)
    box.security = str(slow)
    cloud.approve_next = "member"
    if not confirmed:
        cloud.script("C27", says(503, "unavailable"))
    ran = box.run("login", at=cloud)
    stays = f" Poisson Cloud did not confirm that the sign-in is ended, so it may stay valid there until {s.ENDS}. {s.END_IT}"
    assert (ran.code, ran.lines[-1]) == (130, "Stopped. No token was kept." + ("" if confirmed else stays)), ran.said
    assert cloud.calls() == ["O2", "C25", "C26", "C27"] and "Signed in as" not in ran.said
    assert box.marked_files() == [] and not box.account_file.exists() and not box.token_file.exists()


# --- what is kept beside the token ------------------------------------------------------------------


@pytest.mark.parametrize("keychain", [True, False], ids=["keychain", "files"])
def test_the_account_file_holds_who_where_and_until_when_and_no_secret(box: Box, cloud: StandIn, keychain: bool) -> None:
    if not keychain:
        box.no_keychain()
    box.clock.advance(0.75)
    box.signed_in(cloud)
    member = cloud.people["member"]
    tie = hashlib.sha256(f"{cloud.address}\n{box.token()}".encode()).hexdigest()
    assert box.account() == {
        "schema": "poisson.lab.cloud_account/1", "address": cloud.address, "team": "fixture-team",
        "by": {"id": member.id, "name": member.name}, "expires_at": f"{s.ENDS}T12:00:00Z", "signed_in_at": "2026-12-28T12:00:00Z",
        "kept": "keychain" if keychain else "files", "token_check": tie, "cli_ended_at": None,
    }
    assert box.account_file.stat().st_mode & 0o777 == 0o600 and box.cloud_folder.stat().st_mode & 0o777 == 0o700


def test_a_429_with_no_sentence_while_it_polls_is_only_a_longer_wait(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", says(429, "too_many_tries", sentence=""), *s.pending_then(0, lambda: cloud.approve(signin(cloud).user_code)))
    ran = box.run("login", at=cloud)
    assert ran.code == 0 and gaps(cloud) == [10]
