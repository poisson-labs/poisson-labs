"""`poisson cloud`, and that a text somebody else chose is printed clean."""

from __future__ import annotations

import json
import re
import secrets
import unicodedata

import f3_lines as lines
import f3_support as s
import poisson_contract_tests.cloud as cloud_module
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import broken, changed, hang_up, redirect, refusal, says, too_many_tries

ADMIN = ("\nAn admin adds this system as a project in Poisson Cloud with the system id and name above,\n"
         "and turns sending on for it there.\n")
CANNOT_TAKE = ("Poisson Cloud cannot take this system id: it allows letters, digits, dots, underscores and\n"
               "dashes, 80 at most. Change [system] id in poisson.toml, once, with your team: it is this\n"
               "agent's name on every machine.\n")


def head(cloud: StandIn, signed: str) -> str:
    return f"Poisson Cloud   {cloud.origin}\nsigned in       {signed}\n"


def folder(name: str = "cs-agents", system: str = "cs-agents-prod", setting: str = "[cloud] send is on in poisson.toml") -> str:
    return f"\nthis folder     {name}\n  system id     {system}\n  name          {name}\n  the setting   {setting}\n" + lines.NOT_ASKED + lines.NOTHING_YET


HOLDS = f"Robin Tester, team fixture-team, until {s.ENDS}"


# --- where things stand -----------------------------------------------------------------------------


@pytest.mark.parametrize(("send", "word"), [("true", "on"), ("false", "off")])
def test_the_screen_in_a_systems_folder_character_for_character(box: Box, cloud: StandIn, send: str, word: str) -> None:
    box.system(s.SETUP + f"\n[cloud]\nsend = {send}\n")
    box.signed_in(cloud)
    cloud.requests.clear()
    ran = box.run("cloud")
    assert (ran.code, ran.err) == (0, "")
    assert ran.out == head(cloud, HOLDS) + folder(setting=f"[cloud] send is {word} in poisson.toml") + ADMIN
    assert cloud.calls() == ["O3"] and cloud.requests[0].client == "cli"


def test_the_screen_where_there_is_no_system(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    ran = box.run("cloud")
    assert (ran.code, ran.said) == (0, head(cloud, HOLDS))


def test_a_setup_file_nobody_registered_is_no_system(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    (box.project / "poisson.toml").write_text(s.SETUP, encoding="utf-8")
    assert box.run("cloud").said == head(cloud, HOLDS)


def test_the_demos_system_is_left_out(box: Box, cloud: StandIn) -> None:
    box.system()
    box.signed_in(cloud)
    demo = box.project / ".poisson" / "lab" / "demo.json"
    demo.parent.mkdir(parents=True, exist_ok=True)
    demo.write_text(json.dumps({"schema": "poisson.lab.demo/1", "demo": "cs-agents", "version": "0.1.0", "change_applied_at": None}), encoding="utf-8")
    assert box.run("cloud").said == head(cloud, HOLDS)


def test_not_signed_in_it_names_no_address_and_makes_no_call(box: Box, cloud: StandIn) -> None:
    ran = box.run("cloud", at=cloud)
    assert ran.said == "signed in       no. run poisson login\n"
    assert cloud.requests == [] and ran.reached == set() and ran.refused == [] and not box.cloud_folder.exists()


def test_a_sign_in_that_ended_is_said(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    cloud.end_token(str(box.token()))
    assert box.run("cloud").said == head(cloud, "no: the sign-in has ended. run poisson login")


def test_an_address_that_does_not_answer_is_said_and_who_is_signed_in_still_is(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    cloud.script("O3", hang_up())
    said = head(cloud, "Robin Tester, team fixture-team (Poisson Cloud could not be reached just now)")
    assert box.run("cloud").said == said
    cloud._stop()
    assert box.run("cloud").said == said


@pytest.mark.parametrize("answer", [says(503, "unavailable"), broken(), too_many_tries(), redirect("http://127.0.0.1:9/"), broken(200)],
                         ids=["503", "500", "429", "a redirect", "a page"])
def test_an_answer_that_does_not_say_is_not_called_no_answer(box: Box, cloud: StandIn, answer) -> None:  # noqa: ANN001
    box.signed_in(cloud)
    cloud.script("O3", answer)
    assert box.run("cloud").said == head(cloud, "Robin Tester, team fixture-team (Poisson Cloud did not say whether it still holds)")


def test_the_same_facts_as_one_document(box: Box, cloud: StandIn) -> None:
    box.system()
    box.signed_in(cloud)
    ran = box.run("cloud", "--json")
    held = json.loads(ran.out)
    assert ran.code == 0 and ran.err == "" and held["schema"] == "poisson.lab.cloud_status/1"
    assert not s.marked(ran.out)
    for fact in (cloud.origin, "Robin Tester", "fixture-team", s.ENDS, "cs-agents-prod", "cs-agents"):
        assert fact in ran.out, fact


def test_it_writes_nothing_and_asks_for_nothing_more(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    before = box.files()
    box.run("cloud")
    box.run("cloud", "--json")
    assert box.files() == before and cloud.calls()[3:] == ["O3", "O3"]


@pytest.mark.parametrize("line", [("extra",), ("--yes",), ("--json", "extra")], ids=lambda line: " ".join(line))
def test_a_wrong_line_makes_no_call(box: Box, cloud: StandIn, line: tuple[str, ...]) -> None:
    box.signed_in(cloud)
    cloud.requests.clear()
    ran = box.run("cloud", *line)
    assert ran.code == 2 and ran.out == "" and ran.err.startswith("poisson cloud: ") and ran.err.count("\n") == 1 and cloud.requests == []


# --- the system's id, where Poisson Cloud cannot take it --------------------------------------------


def rewritten(box: Box, system: str, name: str = "cs-agents") -> None:
    """The setup file as a pull might leave it, after the folder was registered."""
    (box.project / "poisson.toml").write_text(f"[system]\nname = {json.dumps(name)}\nid = {json.dumps(system)}\n\n[cloud]\nsend = true\n", encoding="utf-8")


@pytest.mark.parametrize("system", ["cs agents", "cs/agents", "a" * 81, "café"])
def test_an_id_poisson_cloud_cannot_take_is_said(box: Box, cloud: StandIn, system: str) -> None:
    box.system()
    box.signed_in(cloud)
    rewritten(box, system)
    ran = box.run("cloud")
    assert ran.code == 0 and CANNOT_TAKE in ran.out, ran.said


@pytest.mark.parametrize("system", ["a", "a" * 80, "Cs.Agents_1-prod"])
def test_an_id_poisson_cloud_takes_is_not_warned_of(box: Box, cloud: StandIn, system: str) -> None:
    box.system()
    box.signed_in(cloud)
    rewritten(box, system)
    ran = box.run("cloud")
    assert f"  system id     {system}\n" in ran.out and "cannot take" not in ran.out


# --- F3.48 ------------------------------------------------------------------------------------------

#: An escape that clears the screen, one that colours, a direction override and its isolate, a line
#: break, a return, a line separator, a zero-width character, a byte-order mark, a C1 control, a tab.
PLANTED = ["\x1b[2J", "\x1b[31m", "\u202e", "\u2066", "\n", "\r", "\u2028", "\u2029", "\u200b", "\ufeff", "\x9b31m", "\t", "\x07", "\x00", "\x7f"]
#: TOML cannot hold a NUL in every reader; the setup file's plants leave it out.
IN_A_FILE = [one for one in PLANTED if one != "\x00"]


def clean(text: str) -> None:
    """Nothing in what was printed moves the terminal: no control but the line's own end, no line or
    paragraph separator, no character that changes a line's direction or layout."""
    found = [hex(ord(ch)) for ch in text if ch != "\n" and unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp")]
    assert found == [], text


def as_shown(text: str) -> str:
    return "".join("?" if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") else ch for ch in text)


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_a_members_name_is_printed_clean(box: Box, cloud: StandIn, planted: str) -> None:
    name = f"Robin{planted}Tester"
    cloud.people["member"].name = name
    ran = box.signed_in(cloud)
    rans = [ran, box.run("cloud"), box.run("login", at=cloud), box.run("cloud", "--json")]
    for one in rans:
        clean(one.said)
    assert f"\nSigned in as {as_shown(name)}, team fixture-team.\n" in ran.out
    assert as_shown(name) in rans[1].out and as_shown(name) in rans[2].out


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_a_team_that_is_no_short_name_is_shown_as_one_mark(box: Box, cloud: StandIn, planted: str) -> None:
    cloud.script("C26", changed(team=f"acme{planted}x"))
    ran = box.signed_in(cloud)
    rans = [ran, box.run("cloud"), box.run("login", at=cloud), box.run("logout")]
    for one in rans:
        clean(one.said)
        assert "acme" not in one.said, one.said
    assert "team ?." in ran.out and "team ?, until" in rans[1].out and "team ?." in rans[2].out and rans[3].out.startswith("Signed out of ?.")


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_the_teams_of_a_refusal_are_printed_clean(box: Box, cloud: StandIn, planted: str) -> None:
    cloud.script("C26", refusal("team_required", teams=[f"ac{planted}me", "globex"]))
    ran = box.run("login", at=cloud)
    clean(ran.said)
    assert ran.code == 1 and ran.lines[-1].startswith("You are in more than one team: ?, globex. Run poisson login --team ")


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
@pytest.mark.parametrize("call", ["C25", "C26"])
def test_f3_48_a_backends_sentence_is_printed_clean(box: Box, cloud: StandIn, call: str, planted: str) -> None:
    sentence = f"Not today.{planted}Run this instead."
    cloud.script(call, too_many(sentence) if call == "C25" else says(409, "refused", "a_word_no_lab_knows", sentence))
    ran = box.run("login", at=cloud)
    clean(ran.said)
    assert (ran.code, ran.lines[-1]) == (1, as_shown(sentence))


def too_many(sentence: str):  # noqa: ANN201
    return says(429, "too_many_tries", sentence=sentence)


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_a_code_or_a_page_with_one_in_it_stops_the_sign_in(box: Box, cloud: StandIn, planted: str) -> None:
    for keys in ({"user_code": f"RRGQ{planted}BJVS"}, {"verification_uri": f"https://auth.poissonlabs.ai/{planted}device"}):
        cloud.script("C25", changed(**keys))
        ran = box.run("login", at=cloud)
        clean(ran.said)
        assert ran.code == 1 and "answered a sign-in page or code the lab does not show" in ran.said and "  type   " not in ran.said


@pytest.mark.parametrize("planted", IN_A_FILE, ids=ascii)
def test_f3_48_a_systems_id_is_printed_clean(box: Box, cloud: StandIn, planted: str) -> None:
    box.system()
    box.signed_in(cloud)
    system = f"cs{planted}agents"
    rewritten(box, system)
    ran = box.run("cloud")
    clean(ran.said)
    assert f"  system id     {as_shown(system)}\n  name          cs-agents\n" in ran.out and CANNOT_TAKE in ran.out, ran.said
    clean(box.run("cloud", "--json").said)


def test_f3_48_no_command_and_no_chat_prints_a_systems_name_as_the_file_has_it(box: Box, cloud: StandIn) -> None:
    """A name with such a character is none the lab takes: what is said of it, if anything, is clean."""
    box.system()
    box.signed_in(cloud)
    rewritten(box, f"cs{''.join(IN_A_FILE)}agents", f"the{''.join(IN_A_FILE)}agents")
    for line in (("cloud",), ("cloud", "--json"), ("doctor",), ("login",)):
        clean(box.run(*line, at=cloud if line == ("login",) else None).said)
    clean(box.run(typed="/cloud\n/doctor\n/exit\n").said)


def cut(shown: str, whole: str, length: int) -> None:
    """A text over its length is cut to it and ends with the mark that says so."""
    assert shown.endswith("…") and length - 1 <= len(shown) - 1 <= length and whole.startswith(shown[:-1]), (len(shown), shown)


def test_f3_48_a_text_over_its_length_is_cut_and_says_so(box: Box, cloud: StandIn) -> None:
    name, sentence, system = "R" * 81, "N" * 301, "s" * 81
    cloud.script("C25", too_many(sentence))
    cut(box.run("login", at=cloud).lines[-1], sentence, 300)
    box.system()
    cloud.people["member"].name = name
    ran = box.signed_in(cloud)
    cut(ran.out.split("Signed in as ", 1)[1].split(", team", 1)[0], name, 80)
    rewritten(box, system)
    cut(box.run("cloud").out.split("  system id     ", 1)[1].split("\n", 1)[0], system, 80)


def test_f3_48_a_text_at_its_length_is_whole(box: Box, cloud: StandIn) -> None:
    cloud.script("C25", too_many("N" * 300))
    assert box.run("login", at=cloud).lines[-1] == "N" * 300
    cloud.people["member"].name = "É" * 80
    assert f"Signed in as {'É' * 80}, team" in box.signed_in(cloud).out, "an accent is not a control"


# --- F3.31 ------------------------------------------------------------------------------------------

CROCKFORD = "0123456789abcdefghjkmnpqrstvwxyz"
FORMS = {
    "32 hexadecimal": lambda kind: f"{kind}_{secrets.token_hex(16)}",
    "26 of base 32": lambda kind: f"{kind}_{''.join(secrets.choice(CROCKFORD) for _ in range(26))}",
    "another form": lambda kind: f"{kind}_{secrets.token_hex(3).upper()}.x",
}


def one_life(box: Box, cloud: StandIn, team: str | None) -> tuple[list[str], dict[str, str]]:
    """A sign-in, a look and a sign-out by a member with no name, whose id is therefore shown: every
    output, and every file kept in between, with the ids and what moves with the run put as words."""
    member = cloud.people["member"]
    member.name = None  # type: ignore[assignment]
    says_, files = [], {}
    for line in (("login",), ("cloud",), ("cloud", "--json"), ("login",), ("logout",)):
        cloud.approve_next = "member"
        says_.append(box.run(*line, at=cloud if line == ("login",) else None).said)
        if line == ("login",) and not files:
            files = {name: raw.decode("utf-8") for name, raw in box.files().items() if ".poisson/cloud" in name}
    # What ties the account to its token differs with each token.
    files = {name: re.sub(r'("token_check": ")[0-9a-f]{64}"', r'\1THE-TIE"', text) for name, text in files.items()}
    codes = {one.user_code: "CODE" for one in cloud.signins.values()}

    def plain(text: str) -> str:
        for was, word in {member.id: "THE-ID", cloud.origin: "ORIGIN", **codes}.items():
            text = text.replace(was, word)
        return text

    assert any("THE-ID" in plain(text) for text in says_), "the member's id is nowhere, so this would show nothing"
    return [plain(text) for text in says_], {name: plain(text) for name, text in files.items()}


def test_f3_31_an_id_in_any_form_is_carried_whole_and_never_read(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    lives = {}
    for at, (form, make) in enumerate(FORMS.items()):
        monkeypatch.setattr(cloud_module, "_hex", make)
        box = Box(tmp_path / str(at))
        try:
            lives[form] = one_life(box, box.cloud(), None)
        finally:
            box.close()
    first, *others = lives.values()
    assert "Signed in as THE-ID, team fixture-team." in first[0][0]
    for other in others:
        assert other == first
