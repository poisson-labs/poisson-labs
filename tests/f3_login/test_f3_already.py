"""`poisson login` where a sign-in is kept, and `poisson logout`."""

from __future__ import annotations

import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import broken, hang_up, redirect, says, too_many_tries

ENDED = "Your earlier sign-in had ended. Its token is removed from this machine."


@pytest.fixture(params=["keychain", "files"])
def kept(request: pytest.FixtureRequest, box: Box, cloud: StandIn) -> str:
    """A sign-in kept on this machine, its token in the keychain and then in a file. The requests of
    making it are set aside."""
    if request.param == "files":
        box.no_keychain()
    box.signed_in(cloud)
    cloud.requests.clear()
    token = box.token()
    assert token is not None
    return token


def live(cloud: StandIn) -> list[str]:
    return [text for text, token in cloud.issued.items() if token.kind == "cli" and not token.ended]


# --- F3.8 -------------------------------------------------------------------------------------------


def test_f3_8_a_sign_in_that_holds_is_said_and_no_second_is_started(box: Box, cloud: StandIn, kept: str) -> None:
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.said) == (0, "Already signed in as Robin Tester, team fixture-team. Run poisson logout first to sign in as someone else.\n")
    assert cloud.calls() == ["O3"] and cloud.requests[0].token == kept and cloud.requests[0].client == "cli"
    assert box.token() == kept and live(cloud) == [kept]


def test_f3_8_the_same_team_named_again_is_the_same_answer(box: Box, cloud: StandIn, kept: str) -> None:
    ran = box.run("login", "--team", "fixture-team", at=cloud)
    assert ran.code == 0 and ran.lines == ["Already signed in as Robin Tester, team fixture-team. Run poisson logout first to sign in as someone else."]


def test_f3_8_another_team_named_is_told_how_to_change(box: Box, cloud: StandIn, kept: str) -> None:
    ran = box.run("login", "--team", "globex", at=cloud)
    assert (ran.code, ran.said) == (1, "Signed in to fixture-team. Run poisson logout, then poisson login --team globex.\n")
    assert cloud.calls() == ["O3"] and box.token() == kept


def test_f3_8_a_sign_in_for_another_address_is_named_and_nothing_is_sent_to_either(box: Box, cloud: StandIn, kept: str) -> None:
    another = box.cloud()
    ran = box.run("login", at=another)
    assert (ran.code, ran.said) == (1, f"You are signed in at {cloud.origin}. Run poisson logout first.\n")
    assert cloud.requests == [] and another.requests == [] and ran.reached == set() and box.token() == kept


def test_f3_8_a_sign_in_that_ended_is_removed_said_and_a_new_one_starts(box: Box, cloud: StandIn, kept: str) -> None:
    cloud.end_token(kept)
    ran = box.signed_in(cloud)
    assert ran.lines[:2] == [ENDED, s.signing_in(cloud.address)], ran.said
    assert cloud.calls() == ["O3", "O2", "C25", "C26"]
    assert box.token() not in (None, kept) and live(cloud) == [box.token()]


def test_f3_8_a_sign_in_that_ended_is_gone_also_where_the_new_one_stops(box: Box, cloud: StandIn, kept: str) -> None:
    cloud.end_token(kept)
    cloud.refuse_next = "denied"
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and ran.lines[0] == ENDED and ran.lines[-1] == "Sign-in was refused in the browser. Run poisson login to try again."
    box.nothing_kept()


def test_f3_8_where_the_address_does_not_answer_the_sign_in_is_left_as_it_is(box: Box, cloud: StandIn, kept: str) -> None:
    cloud._stop()
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.said) == (1, f"Could not reach Poisson Cloud at {cloud.origin}. You are still signed in on this machine.\n")
    assert box.token() == kept and box.account()["cli_ended_at"] is None


@pytest.mark.parametrize("answer", [says(503, "unavailable"), broken(), too_many_tries(), broken(200)], ids=["503", "500", "429", "a page"])
def test_f3_8_an_answer_that_does_not_say_leaves_the_sign_in_and_is_not_called_no_answer(box: Box, cloud: StandIn, kept: str, answer) -> None:  # noqa: ANN001
    cloud.script("O3", answer)
    ran = box.run("login", at=cloud)
    assert (ran.code, ran.said) == (1, f"Poisson Cloud at {cloud.origin} did not say whether your sign-in still holds. You are still signed in on this machine.\n")
    assert cloud.calls() == ["O3"] and box.token() == kept


def test_f3_8_a_redirect_leaves_the_sign_in_and_is_not_followed(box: Box, cloud: StandIn, kept: str) -> None:
    another = box.cloud()
    cloud.script("O3", redirect(another.address + "/whoami"))
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and "You are still signed in on this machine." in ran.said
    assert another.requests == [] and box.token() == kept


def test_f3_8_an_account_with_no_token_is_not_signed_in(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.store.unlink(missing_ok=True)
    box.token_file.unlink(missing_ok=True)
    ran = box.signed_in(cloud)
    assert cloud.calls() == ["O2", "C25", "C26"] and ran.lines[:2] == [s.not_read(), s.signing_in(cloud.address)]


def test_f3_8_a_token_with_no_account_is_not_signed_in_and_is_sent_nowhere(box: Box, cloud: StandIn, kept: str) -> None:
    box.account_file.unlink()
    ran = box.signed_in(cloud)
    assert ran.lines[:2] == [s.not_read(until=None), s.signing_in(cloud.address)]
    assert cloud.calls() == ["O2", "C25", "C26"] and box.token() != kept
    assert [one for one in cloud.requests if one.token is not None] == []


@pytest.mark.parametrize("raw", ["", "{", "[]", '{"schema": "poisson.lab.cloud_account/1"}'], ids=["empty", "half of one", "a list", "no keys"])
def test_f3_8_an_account_that_cannot_be_read_is_removed_said_and_its_token_sent_nowhere(box: Box, cloud: StandIn, kept: str, raw: str) -> None:
    box.account_file.write_text(raw, encoding="utf-8")
    ran = box.signed_in(cloud)
    assert ran.lines[:2] == [s.not_read(until=None), s.signing_in(cloud.address)]
    assert cloud.calls() == ["O2", "C25", "C26"] and box.token() != kept


def test_f3_8_what_could_not_be_read_is_gone_and_said_also_where_the_new_sign_in_stops(box: Box, cloud: StandIn, kept: str) -> None:
    box.keychain.store.unlink(missing_ok=True)
    box.token_file.unlink(missing_ok=True)
    cloud.refuse_next = "denied"
    ran = box.run("login", at=cloud)
    assert ran.code == 1 and ran.lines[0] == s.not_read() and ran.lines[-1].startswith("Sign-in was refused in the browser.")
    box.nothing_kept()


# --- F3.11 ------------------------------------------------------------------------------------------


OUT = "Signed out of fixture-team. The sign-in is ended, and its token is removed from this machine.\n"
MAY_STAY = (f"Signed out on this machine: the token is removed. Poisson Cloud did not confirm that the sign-in is ended, so it may stay "
            f"valid there until {s.ENDS}. An admin, or you, can end it on Poisson Cloud's Tokens page.\n")


def plant_the_rest(box: Box) -> dict[str, bytes]:
    """This machine's answers and its send log, which signing out leaves as they are."""
    rest = {"answers.json": b'{"schema": "poisson.lab.cloud_answers/1"}\n', "sent.jsonl": b'{"outcome": "sent"}\n'}
    for name, raw in rest.items():
        (box.cloud_folder / name).write_bytes(raw)
    return rest


def test_f3_11_signing_out_ends_the_sign_in_with_one_call_and_removes_the_token(box: Box, cloud: StandIn, kept: str) -> None:
    rest = plant_the_rest(box)
    ran = box.run("logout")
    assert (ran.code, ran.said) == (0, OUT)
    (only,) = cloud.requests
    assert (only.call, only.token, only.client) == ("C27", kept, "cli")
    assert all(token.ended for token in cloud.issued.values()), "the pair's other token is ended with it"
    box.nothing_kept()
    assert {name: (box.cloud_folder / name).read_bytes() for name in rest} == rest
    assert {one.name for one in box.cloud_folder.iterdir()} == set(rest)


def test_f3_11_a_sign_in_that_had_ended_already_is_ended(box: Box, cloud: StandIn, kept: str) -> None:
    cloud.end_token(kept)
    ran = box.run("logout")
    assert (ran.code, ran.said) == (0, OUT) and cloud.calls() == ["C27"] and cloud.requests[0].status == 401
    box.nothing_kept()


@pytest.mark.parametrize("answer", [says(503, "unavailable"), broken(), too_many_tries(), says(403, "not_allowed"), redirect("http://127.0.0.1:9/api/v1"), hang_up()],
                         ids=["503", "500", "429", "403", "a redirect", "none"])
def test_f3_11_where_it_is_not_confirmed_that_is_said_and_the_token_still_goes(box: Box, cloud: StandIn, kept: str, answer) -> None:  # noqa: ANN001
    cloud.script("C27", answer)
    ran = box.run("logout")
    assert (ran.code, ran.said) == (1, MAY_STAY)
    assert cloud.calls() == ["C27"], "one call, and no second try"
    assert ran.reached == {s.host_port(cloud.address)}
    box.nothing_kept()


def test_f3_11_where_nothing_listens_the_same_is_said(box: Box, cloud: StandIn, kept: str) -> None:
    cloud._stop()
    ran = box.run("logout")
    assert (ran.code, ran.said) == (1, MAY_STAY)
    box.nothing_kept()


def test_f3_11_not_signed_in_it_says_so_and_sends_nothing(box: Box, cloud: StandIn) -> None:
    ran = box.run("logout", at=cloud)
    assert (ran.code, ran.said) == (0, "Not signed in.\n")
    assert cloud.requests == [] and ran.reached == set() and not box.cloud_folder.exists()


@pytest.mark.parametrize("gone", ["the token", "the account"])
def test_f3_11_what_is_left_of_a_sign_in_is_removed_and_what_may_stay_valid_is_said(box: Box, cloud: StandIn, kept: str, gone: str) -> None:
    if gone == "the token":
        box.keychain.store.unlink(missing_ok=True)
        box.token_file.unlink(missing_ok=True)
    else:
        box.account_file.unlink()
    ran = box.run("logout", at=cloud)
    assert (ran.code, ran.said) == (1, s.out_unread(s.ENDS if gone == "the token" else None) + "\n")
    assert cloud.requests == [] and ran.reached == set()
    box.nothing_kept()
    assert box.run("logout", at=cloud).said == "Not signed in.\n"


@pytest.mark.parametrize("line", [("extra",), ("--team", "acme"), ("--yes",)], ids=lambda line: " ".join(line))
def test_f3_11_a_wrong_line_signs_nobody_out(box: Box, cloud: StandIn, kept: str, line: tuple[str, ...]) -> None:
    ran = box.run("logout", *line)
    assert ran.code == 2 and ran.out == "" and ran.err.startswith("poisson logout: ") and ran.err.count("\n") == 1
    assert cloud.requests == [] and box.token() == kept


def test_signing_in_again_after_signing_out_works(box: Box, cloud: StandIn, kept: str) -> None:
    assert box.run("logout").code == 0
    box.signed_in(cloud, member="admin")
    assert box.account()["by"]["name"] == "Sam Tester" and live(cloud) == [box.token()]
