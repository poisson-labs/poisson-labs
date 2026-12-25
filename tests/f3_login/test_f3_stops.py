"""Every way `poisson login` stops: its line, its exit code, and that nothing is left on the machine."""

from __future__ import annotations

import socket

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import broken, changed, hang_up, redirect, refusal, says, too_many_tries

FORM = "poisson login: --team takes a team's short name: lowercase letters, digits and single dashes."
NOT_AN_ADDRESS = f"{s.ADDRESS}: not a cloud address. It reads like https://cloud.poissonlabs.ai/api/v1."
CALLS = ("O2", "C25", "C26")
UP_TO = {"O2": ["O2"], "C25": ["O2", "C25"], "C26": ["O2", "C25", "C26"]}


#: More polls than any sign-in makes: a failure that lasts to the end.
TO_THE_END = 200


def failing(cloud: StandIn, call: str, answer) -> None:  # noqa: ANN001
    """This call fails. A poll that fails is made again, so there it fails each time."""
    cloud.script(call, *[answer] * (TO_THE_END if call == "C26" else 1))


def asked_up_to(cloud: StandIn, call: str) -> None:
    """Nothing is asked after the call that failed, but the poll itself, again and to the end."""
    calls = cloud.calls()
    assert call != "C26" or len(calls) > 100, "it stopped at the first poll with no answer"
    assert calls[: len(UP_TO[call])] == UP_TO[call] and set(calls[len(UP_TO[call]) :]) <= ({"C26"} if call == "C26" else set()), calls


def and_after_a_poll(call: str, line: str) -> str:
    """A poll the lab got no readable answer to may have been the one that gave the tokens: the line
    then says that a sign-in may be valid, and where to end it. Before the first poll there is none."""
    return f"{line} {s.MAY_BE_VALID}" if call == "C26" else line


def stopped(box: Box, cloud: StandIn, line: str, *args: str, code: int = 1, env: dict[str, str | None] | None = None) -> s.Ran:
    """A sign-in that ends with this line and leaves nothing: no token, no account, no folder."""
    ran = box.run("login", *args, at=cloud, env=env)
    assert ran.lines[-1:] == [line] and ran.code == code, ran.said
    assert ran.lines[0] == s.signing_in(cloud.address), "the address is said before anything else"
    box.nothing_kept()
    assert not box.cloud_folder.exists(), "the cloud folder was made with no token to put in it"
    assert not s.marked(ran.said)
    return ran


def shown_code(ran: s.Ran) -> bool:
    return any(line.startswith("  type   ") for line in ran.lines)


# --- row 6: no answer -------------------------------------------------------------------------------


def test_f3_6_an_address_nothing_listens_at_could_not_be_reached(box: Box, cloud: StandIn) -> None:
    cloud._stop()
    ran = stopped(box, cloud, f"Could not reach Poisson Cloud at {cloud.origin}. No token was kept.")
    assert len(ran.lines) == 2, ran.said


@pytest.mark.parametrize("call", CALLS)
def test_f3_6_a_connection_that_closes_with_no_answer_could_not_be_reached(box: Box, cloud: StandIn, call: str) -> None:
    failing(cloud, call, hang_up())
    stopped(box, cloud, and_after_a_poll(call, f"Could not reach Poisson Cloud at {cloud.origin}. No token was kept."))
    asked_up_to(cloud, call)


def test_f3_6_a_poll_that_was_never_sent_gave_no_tokens_and_none_are_spoken_of(box: Box, cloud: StandIn) -> None:
    """The address stops listening while the person is at the page: the next poll is not sent at all."""

    def then_gone(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        cloud._stop()
        return given

    cloud.script("C26", then_gone)
    stopped(box, cloud, f"Could not reach Poisson Cloud at {cloud.origin}. No token was kept.")
    assert cloud.calls() == ["O2", "C25", "C26"]


def test_f3_6_an_address_that_does_not_answer_in_thirty_seconds_could_not_be_reached(box: Box) -> None:
    with socket.create_server(("127.0.0.1", 0)) as silent:
        address = f"http://127.0.0.1:{silent.getsockname()[1]}/api/v1"
        ran = box.run("login", at=address, env={"F3_TIMEOUT": "0.3"})
    assert (ran.code, ran.lines) == (1, [s.signing_in(address), f"Could not reach Poisson Cloud at {s.shown(address)}. No token was kept."])
    assert [event["waits"] for event in ran.of("connected")] == [30], "it waits 30 seconds for an answer, once"
    box.nothing_kept()


# --- rows 7, 8, 9, 10: an answer that stops it ------------------------------------------------------


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("call", CALLS)
def test_f3_6_a_redirect_from_any_call_stops_it_and_is_not_followed(box: Box, cloud: StandIn, call: str, status: int) -> None:
    another = box.cloud()
    cloud.script(call, redirect(another.address + "/contract", status))
    ran = stopped(box, cloud, and_after_a_poll(
        call, f"Poisson Cloud at {cloud.origin} answered with a redirect, which the lab does not follow. No token was kept."))
    assert cloud.calls() == UP_TO[call] and another.requests == []
    assert ran.reached == {s.host_port(cloud.address)}


@pytest.mark.parametrize("call", CALLS)
def test_f3_6_a_503_from_any_call_says_it_is_not_available(box: Box, cloud: StandIn, call: str) -> None:
    failing(cloud, call, says(503, "unavailable", "database", "A sentence of its own."))
    ran = stopped(box, cloud, and_after_a_poll(call, "Poisson Cloud is not available right now. No token was kept. Try again later."))
    asked_up_to(cloud, call)
    assert "A sentence of its own." not in ran.said


@pytest.mark.parametrize("version", ["1.2", "1.0", "0.9"])
def test_f3_6_an_address_of_an_older_contract_takes_no_sign_in(box: Box, cloud: StandIn, version: str) -> None:
    cloud.script("O2", changed(contract=version))
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} does not take sign-ins from this version of the lab.")
    assert cloud.calls() == ["O2"]


@pytest.mark.parametrize("version", ["1.3", "1.4", "1.10"])
def test_f3_6_an_address_of_this_contract_or_a_later_one_takes_sign_ins(box: Box, cloud: StandIn, version: str) -> None:
    """1.10 comes after 1.3: the version is two numbers and not a text."""
    cloud.script("O2", changed(contract=version))
    box.signed_in(cloud)


@pytest.mark.parametrize("how", ["not served", "not listed"])
def test_f3_6_an_address_that_does_not_serve_signing_in_is_not_asked_to(box: Box, cloud: StandIn, how: str) -> None:
    def without(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        calls = [dict(one) for one in given.body["calls"]]
        if how == "not listed":
            calls = [one for one in calls if one["id"] != "C25"]
        for one in calls:
            if one["id"] == "C25":
                one["served"] = False
        given.body["calls"] = calls
        return given

    cloud.script("O2", without)
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} does not take sign-ins from this version of the lab.")
    assert cloud.calls() == ["O2"]


def test_f3_6_a_404_to_starting_a_sign_in_says_the_same(box: Box, cloud: StandIn) -> None:
    cloud.script("C25", says(404, "not_in_this_version", sentence="This version does not serve that call."))
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} does not take sign-ins from this version of the lab.")
    assert cloud.calls() == ["O2", "C25"]


@pytest.mark.parametrize("call", ["O2", "C25"])
def test_f3_6_too_many_tries_is_said_in_the_backends_words(box: Box, cloud: StandIn, call: str) -> None:
    cloud.script(call, too_many_tries())
    stopped(box, cloud, "Too many tries from this address. Wait and try again.")
    assert cloud.calls() == UP_TO[call]


@pytest.mark.parametrize("answer", [says(429, "too_many_tries", sentence=""), s.document(429, {}), broken(429)], ids=["an empty sentence", "none", "a page"])
def test_f3_6_too_many_tries_with_no_sentence_has_one_of_the_labs(box: Box, cloud: StandIn, answer) -> None:  # noqa: ANN001
    cloud.script("C25", answer)
    stopped(box, cloud, "Too many sign-in tries from this network. Wait a minute, then run poisson login again.")


# --- row 11: a page or a code the lab does not show -------------------------------------------------


@pytest.mark.parametrize("code", ["ABC", "A" * 21, "abcd-efgh", "ABCD EFGH", "ABCD\nEFGH", "ABCD\x1b[2JEF", "ABCD\u202eEFGH", "ÀBCD-EFGH", "", None, 12345678])
def test_f3_6_a_code_outside_its_form_stops_it_unshown(box: Box, cloud: StandIn, code) -> None:  # noqa: ANN001
    cloud.script("C25", changed(user_code=code))
    ran = stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered a sign-in page or code the lab does not show. No token was kept.")
    assert not shown_code(ran) and len(ran.lines) == 2, ran.said
    assert cloud.calls() == ["O2", "C25"], "it polled for a code nobody was shown"


@pytest.mark.parametrize("code", ["ABCD", "0" * 20, "RRGQ-BJVS"])
def test_f3_6_a_code_at_the_ends_of_its_form_is_shown(box: Box, cloud: StandIn, code: str) -> None:
    cloud.script("C25", changed(user_code=code))
    assert f"  type   {code}\n" in box.signed_in(cloud).out


@pytest.mark.parametrize("uri", [
    "http://auth.poissonlabs.ai/device", "http://10.0.0.5/device", "ftp://auth.poissonlabs.ai/device", "javascript:alert(1)", "auth.poissonlabs.ai/device",
    "https://auth.poissonlabs.ai/dev ice", "https://auth.poissonlabs.ai/\x1b[2J", "https://auth.poissonlabs.ai/\u202edevice",
    "https://auth.poissonlabs.ai/\ndevice", "https://auth.poissonläbs.ai/device", "https://auth.poissonlabs.ai/" + "a" * 173, "https://", "", None, 7,
], ids=lambda uri: repr(uri)[:40])
def test_f3_6_a_page_outside_its_form_stops_it_unshown(box: Box, cloud: StandIn, uri) -> None:  # noqa: ANN001
    cloud.script("C25", changed(verification_uri=uri))
    ran = stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered a sign-in page or code the lab does not show. No token was kept.")
    assert not shown_code(ran) and len(ran.lines) == 2, ran.said
    assert cloud.calls() == ["O2", "C25"]


@pytest.mark.parametrize("uri", ["https://auth.poissonlabs.ai/device", "https://auth.poissonlabs.ai/" + "a" * 172,
                                 "http://localhost:8787/device", "http://127.0.0.1:8787/device", "http://[::1]:8787/device"], ids=lambda uri: uri[:40])
def test_f3_6_a_page_inside_its_form_is_shown_whole(box: Box, cloud: StandIn, uri: str) -> None:
    cloud.script("C25", changed(verification_uri=uri))
    assert f"  open   {uri}\n" in box.signed_in(cloud).out


# --- rows 12 to 22: what the poll says --------------------------------------------------------------

REASONS = {
    "expired": "Sign-in ran out: the code was not approved in time. Run poisson login again.",
    "denied": "Sign-in was refused in the browser. Run poisson login to try again.",
    "replayed": "Sign-in failed: it was answered twice, so Poisson Cloud ended it to be safe. Run poisson login again.",
    "try_again": "Sign-in failed on Poisson Cloud's side. Run poisson login again.",
    "no_access": "You signed in, but you are not a member of a team on Poisson Cloud. Ask your team's admin for an invitation.",
    "signin_rule": "Your team asks for Google, GitHub or a passkey. Run poisson login again and sign in that way.",
    "proof_needed": "Your team asks you to confirm your mailbox first. Sign in once in the browser with the emailed code, "
                    "then run poisson login again.",
    "address": "Could not sign in: the address you signed in with is not the one your team invited. Ask your admin.",
}


@pytest.mark.parametrize("reason", REASONS)
def test_f3_6_a_reason_the_lab_knows_is_said_in_its_own_words(box: Box, cloud: StandIn, reason: str) -> None:
    cloud.script("C26", refusal(reason, "A sentence of the backend's own."))
    ran = stopped(box, cloud, REASONS[reason])
    assert cloud.calls() == ["O2", "C25", "C26"] and "the backend's own" not in ran.said


@pytest.mark.parametrize("reason", ["read_only", "password_not_allowed", "a_word_no_lab_knows", None])
def test_f3_6_a_reason_the_lab_does_not_know_is_said_in_the_backends_words(box: Box, cloud: StandIn, reason: str | None) -> None:
    cloud.script("C26", says(409, "refused", reason, "This seat cannot be connected. Ask an admin."))
    stopped(box, cloud, "This seat cannot be connected. Ask an admin.")
    assert cloud.calls() == ["O2", "C25", "C26"]


@pytest.mark.parametrize(("member", "line"), [
    ("no_team", REASONS["no_access"]),
    ("viewer", "This seat only reads. No terminal is connected for it."),
    ("password", "No terminal is connected by a password. Sign in another way."),
    ("two_teams", "You are in more than one team: fixture-team, other-team. Run poisson login --team fixture-team, or name another."),
])
def test_f3_6_a_person_who_cannot_be_signed_in_is_told_why(box: Box, cloud: StandIn, member: str, line: str) -> None:
    cloud.approve_next = member
    stopped(box, cloud, line)


def test_f3_6_the_teams_are_named_in_the_answers_order(box: Box, cloud: StandIn) -> None:
    cloud.script("C26", refusal("team_required", teams=["globex", "acme"]))
    stopped(box, cloud, "You are in more than one team: globex, acme. Run poisson login --team globex, or name another.")


@pytest.mark.parametrize(("many", "said"), [(10, ""), (11, " and 1 more"), (14, " and 4 more")])
def test_f3_6_ten_teams_are_named_and_the_rest_counted(box: Box, cloud: StandIn, many: int, said: str) -> None:
    teams = [f"team-{n}" for n in range(1, many + 1)]
    cloud.script("C26", refusal("team_required", teams=teams))
    named = ", ".join(teams[:10]) + said
    stopped(box, cloud, f"You are in more than one team: {named}. Run poisson login --team team-1, or name another.")


def test_f3_6_a_team_the_person_is_not_in_is_said_with_their_own(box: Box, cloud: StandIn) -> None:
    cloud.approve_next = "two_teams"
    stopped(box, cloud, 'You are not in the team "xyz". Your teams: fixture-team, other-team. Run poisson login --team fixture-team, or name another.',
            "--team", "xyz")


def test_f3_6_a_person_in_one_team_is_not_told_to_name_another(box: Box, cloud: StandIn) -> None:
    cloud.approve_next = "member"
    stopped(box, cloud, 'You are not in the team "xyz". Your team: fixture-team. Run poisson login --team fixture-team.', "--team", "xyz")


# --- row 23: anything else --------------------------------------------------------------------------


@pytest.mark.parametrize("status", [400, 401, 403, 418, 500, 502])
@pytest.mark.parametrize("call", CALLS)
def test_f3_6_any_other_answer_is_said_with_its_status(box: Box, cloud: StandIn, call: str, status: int) -> None:
    if status >= 500:
        failing(cloud, call, broken(status))
    else:
        cloud.script(call, broken(status))
    ran = stopped(box, cloud, and_after_a_poll(
        call, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP {status}). No token was kept."))
    assert "Something went wrong" not in ran.said
    if status >= 500:
        asked_up_to(cloud, call)
    else:
        assert cloud.calls() == UP_TO[call]


NOT_THE_DOCUMENT = {"a page": broken(200), "a list": s.document(200, []), "an empty document": s.document(200, {}), "a number": s.document(200, 7)}


@pytest.mark.parametrize("how", NOT_THE_DOCUMENT)
@pytest.mark.parametrize("call", CALLS)
def test_f3_6_a_200_that_is_not_the_document_is_said_the_same(box: Box, cloud: StandIn, call: str, how: str) -> None:
    cloud.script(call, NOT_THE_DOCUMENT[how])
    stopped(box, cloud, and_after_a_poll(
        call, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP 200). No token was kept."))
    assert cloud.calls() == UP_TO[call]


def named(keys: dict) -> str:
    return " ".join(f"{k}={v!r}" for k, v in keys.items())


@pytest.mark.parametrize("keys", [{"cli_token": None}, {"cli_token": 7}, {"cli_token": "too short"}, {"cli_token": "a token with spaces in it"}], ids=named)
def test_f3_6_a_201_with_no_token_in_it_keeps_nothing_and_says_what_may_be_valid(box: Box, cloud: StandIn, keys: dict) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", changed(**keys))
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP 201). No token was kept. "
                        f"{s.MAY_BE_VALID}")
    assert cloud.calls() == ["O2", "C25", "C26"], "there was no token to end it with, and the second is sent nowhere"


NOT_READ = [{"team": None}, {"by": None}, {"by": "Robin"}, {"by": {"name": "Robin"}}, {"expires_at": "soon"}, {"expires_at": None}]


@pytest.mark.parametrize("keys", NOT_READ, ids=named)
def test_f3_6_a_201_the_lab_cannot_read_that_holds_a_token_is_ended_with_it(box: Box, cloud: StandIn, keys: dict) -> None:
    cloud.approve_next = "member"
    cloud.script("C26", changed(**keys))
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP 201), so the sign-in "
                        "was ended. No token was kept.")
    assert cloud.calls() == ["O2", "C25", "C26", "C27"]
    (ended,) = cloud.received("C27")
    assert ended.token in cloud.issued and cloud.issued[ended.token].kind == "cli" and ended.client == "cli"
    assert all(token.ended for token in cloud.issued.values())


@pytest.mark.parametrize("answer", [hang_up(), says(503, "unavailable"), broken()], ids=["none", "503", "500"])
def test_f3_6_where_that_end_is_not_confirmed_it_says_the_sign_in_may_stay(box: Box, cloud: StandIn, answer) -> None:  # noqa: ANN001
    cloud.approve_next = "member"
    cloud.script("C26", changed(expires_at="soon"))
    cloud.script("C27", answer)
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP 201). No token was kept. "
                        f"Poisson Cloud did not confirm that the sign-in is ended, so it may stay valid there. {s.END_IT}")
    assert len(cloud.received("C27")) == 1, "one call, and no second try"


@pytest.mark.parametrize("status", [200, 202, 500])
def test_f3_6_an_answer_of_another_status_that_holds_a_token_is_ended_too(box: Box, cloud: StandIn, status: int) -> None:
    cloud.approve_next = "member"

    def under(request, usual):  # noqa: ANN001, ANN202
        given = usual()
        given.status = status
        return given

    cloud.script("C26", under)
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered in a way this version of the lab does not read (HTTP {status}), so the sign-in "
                        "was ended. No token was kept.")
    assert cloud.calls() == ["O2", "C25", "C26", "C27"] and all(token.ended for token in cloud.issued.values())


# --- row 24: a token that cannot be kept ------------------------------------------------------------

NOT_KEPT = "Signed in, but the token could not be kept on this machine, so the sign-in was ended. No token was kept."
NOT_KEPT_NOT_ENDED = ("Signed in, but the token could not be kept on this machine. No token was kept. Poisson Cloud did not confirm that the "
                      f"sign-in is ended, so it may stay valid there until {s.ENDS}. An admin, or you, can end it on Poisson Cloud's Tokens page.")


def no_folder(box: Box) -> None:
    """A machine where the cloud folder cannot be made: a file stands in its place."""
    box.cloud_folder.parent.mkdir(parents=True, exist_ok=True)
    box.cloud_folder.write_text("in the way", encoding="utf-8")


@pytest.mark.parametrize("keychain", ["none", "refuses", "takes it"])
def test_f3_6_a_sign_in_that_cannot_be_kept_is_ended_and_leaves_nothing(box: Box, cloud: StandIn, keychain: str) -> None:
    """With a keychain that takes the token and no place for the account, the item is taken back out."""
    no_folder(box)
    if keychain == "none":
        box.no_keychain()
    elif keychain == "refuses":
        box.keychain.refuse()
    cloud.approve_next = "member"
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.lines[-1]) == (1, NOT_KEPT), ran.said
    assert "Signed in as" not in ran.said and not s.marked(ran.said)
    (ended,) = cloud.received("C27")
    assert ended.token in cloud.issued and cloud.issued[ended.token].kind == "cli" and ended.client == "cli"
    assert ended.status == 200 and all(token.ended for token in cloud.issued.values())
    assert box.keychain.items() == {} and box.marked_files() == []
    assert box.cloud_folder.read_text(encoding="utf-8") == "in the way"


@pytest.mark.parametrize("answer", [hang_up(), says(503, "unavailable"), broken()], ids=["none", "503", "500"])
def test_f3_6_a_sign_in_that_could_be_neither_kept_nor_ended_says_so(box: Box, cloud: StandIn, answer) -> None:  # noqa: ANN001
    no_folder(box)
    box.no_keychain()
    cloud.approve_next = "member"
    cloud.script("C27", answer)
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.lines[-1]) == (1, NOT_KEPT_NOT_ENDED), ran.said
    assert len(cloud.received("C27")) == 1 and box.marked_files() == []


# --- the order --------------------------------------------------------------------------------------


def test_f3_6_the_rows_hold_in_their_order_where_two_apply(box: Box, cloud: StandIn) -> None:
    # A team container comes before a wrong line, a wrong line before a wrong address, and a wrong
    # address before a sign-in that is kept.
    nowhere = "http://10.0.0.5/api/v1"
    team = box.run("login", "--team", "NOT A SLUG", at=nowhere, env={"POISSON_TEAM": "example-team"})
    assert (team.code, team.err) == (2, s.TEAM_LINE + "\n")
    wrong = box.run("login", "--team", "NOT A SLUG", at=nowhere)
    assert (wrong.code, wrong.err) == (2, FORM + "\n")
    box.signed_in(cloud)
    before = len(cloud.requests)
    address = box.run("login", at="https://cloud.poissonlabs.ai")
    assert (address.code, address.err) == (2, NOT_AN_ADDRESS + "\n")
    assert len(cloud.requests) == before


def test_f3_6_an_older_contract_is_said_before_a_sign_in_is_tried(box: Box, cloud: StandIn) -> None:
    cloud.script("O2", changed(contract="1.2"))
    cloud.script("C25", too_many_tries())
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} does not take sign-ins from this version of the lab.")


def test_f3_6_a_page_outside_its_form_is_said_before_the_code_is_waited_on(box: Box, cloud: StandIn) -> None:
    cloud.refuse_next = "denied"
    cloud.script("C25", changed(user_code="no"))
    stopped(box, cloud, f"Poisson Cloud at {cloud.origin} answered a sign-in page or code the lab does not show. No token was kept.")
