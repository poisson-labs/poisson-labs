"""When the three commands are there: with the switch off they are as the last release had them,
unless a person set an address or a sign-in is kept; and never in a team container."""

from __future__ import annotations

import re

import f3_support as s
import pytest
from f3_support import Box, StandIn

WORDS = ("login", "logout", "cloud")
COMMANDS = "approve, break, demo, doctor, down, github, graph, init, look, mcp, open, pin, prove, results, setup, tasks, trace, up, version"
TEAM = {"POISSON_TEAM": "example-team"}


def unknown(word: str) -> str:
    return f'poisson: no command "{word}" in this version. the commands are: {COMMANDS}\n'


def named(text: str) -> list[str]:
    """The three commands a text names: as `poisson login`, or as a word of a list of commands."""
    return [word for word in WORDS if re.search(rf"poisson {word}\b|^ +{word}(?: {{2,}}|$)|(?:, |: ){word}(?:,|$)", text, re.MULTILINE)]


# --- F3.19 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("rest", [(), ("--help",), ("--team", "acme"), ("--json",), ("send", "on")], ids=lambda rest: " ".join(rest) or "alone")
@pytest.mark.parametrize("word", WORDS)
def test_f3_19_not_open_each_is_a_word_this_version_does_not_have(box: Box, word: str, rest: tuple[str, ...]) -> None:
    ran = box.run(word, *rest)
    assert (ran.code, ran.out, ran.err) == (2, "", unknown(word))
    assert ran.reached == set() and ran.refused == [] and not (box.home / ".poisson").exists() and ran.programs == []


def test_f3_19_not_open_in_a_team_container_login_alone_has_the_team_line(box: Box) -> None:
    said = {word: box.run(word, env=TEAM) for word in WORDS}
    assert {word: ran.code for word, ran in said.items()} == dict.fromkeys(WORDS, 2)
    assert said["login"].said == s.TEAM_LINE + "\n"
    assert said["logout"].said == unknown("logout") and said["cloud"].said == unknown("cloud")


def test_f3_19_not_open_no_list_names_them(box: Box) -> None:
    for line in (("--help",), ("help",), ("doctor",)):
        assert named(box.run(*line).said) == [], line
    readme = (s.SRC.parents[1] / "README.md").read_text(encoding="utf-8")
    assert named(readme) == [] and "Poisson Cloud" not in readme and "login" not in readme
    chat = box.run(typed="/help\n/exit\n")
    assert chat.code == 0 and "/login" not in chat.said and "Poisson Cloud" not in chat.said


def test_f3_19_not_open_the_chats_own_setting_is_as_it_was_and_nothing_leaves(box: Box) -> None:
    whose, nothing = ("this is this repo's setting, so it is your team's.",
                      "this version sends nothing from this machine, whatever the setting reads.")
    file = box.system(s.SETUP + "\n[cloud]\nsend = false\n")
    ran = box.run(typed="/cloud\n/cloud send on\n/cloud send off\n/exit\n")
    said = [" ".join(line.split()) for line in ran.out.splitlines()]
    for first in ("send [cloud] send is off in poisson.toml", "ok [cloud] send is now on in poisson.toml", "ok [cloud] send is now off in poisson.toml"):
        at = said.index(first)
        assert said[at + 1 : at + 3] == [whose, nothing], ran.out
    assert "send = false" in file.read_text(encoding="utf-8")
    assert ran.refused == [] and ran.reached <= {("127.0.0.1", box.lab_port)} and not box.cloud_folder.exists()


# --- F3.20 ------------------------------------------------------------------------------------------


def test_f3_20_off_they_work_where_an_address_is_set_and_no_list_names_them(box: Box, cloud: StandIn) -> None:
    assert box.run("logout", at=cloud).said == "Not signed in.\n"
    assert "signed in       no. run poisson login" in box.run("cloud", at=cloud).out
    box.signed_in(cloud)
    for env in ({s.ADDRESS: cloud.address}, {}):
        for line in (("--help",), ("help",)):
            assert named(box.run(*line, env=env).said) == []


def test_f3_20_off_a_kept_sign_in_opens_them_without_the_address(box: Box, cloud: StandIn) -> None:
    box.signed_in(cloud)
    assert "Robin Tester" in box.run("cloud").out
    assert box.run("login").said == f"You are signed in at {cloud.origin}. Run poisson logout first.\n"
    assert box.run("logout").code == 0
    for word in WORDS:
        assert box.run(word).said == unknown(word), "signed out, with no address set, they are closed again"


def test_f3_20_on_they_work_and_the_help_names_them(box: Box) -> None:
    on = {"F3_CLOUD": "on"}
    assert box.run("logout", env=on).said == "Not signed in.\n"
    assert box.run("cloud", env=on).said == "signed in       no. run poisson login\n"
    assert box.run("login", env=on).lines[0] == s.signing_in(s.DEFAULT, default=True)
    for line in (("--help",), ("help",)):
        assert named(box.run(*line, env=on).out) == list(WORDS)


def test_f3_20_this_version_has_the_switch_off() -> None:
    import ast

    tree = ast.parse((s.SRC / "_released.py").read_text(encoding="utf-8"))
    values = [ast.literal_eval(node.value) for node in tree.body
              if isinstance(node, ast.Assign) and [getattr(one, "id", None) for one in node.targets] == ["CLOUD"]]
    assert values == [False]


# --- F3.10 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("rest", [(), ("--help",), ("--team", "NOT A SLUG"), ("extra",)], ids=lambda rest: " ".join(rest) or "alone")
@pytest.mark.parametrize("word", WORDS)
@pytest.mark.parametrize("why", ["an address is set", "a sign-in is kept", "the switch is on"])
def test_f3_10_open_in_a_team_container_each_is_refused_and_nothing_is_read_or_sent(
        box: Box, cloud: StandIn, why: str, word: str, rest: tuple[str, ...]) -> None:
    env: dict[str, str | None] = dict(TEAM)
    if why == "a sign-in is kept":
        box.signed_in(cloud)
        cloud.requests.clear()
    elif why == "an address is set":
        env[s.ADDRESS] = cloud.address
    else:
        env["F3_CLOUD"] = "on"
    before, asked = box.files(), len(box.keychain.command_lines())
    ran = box.run(word, *rest, env=env)
    assert (ran.code, ran.out, ran.err) == (2, "", s.TEAM_LINE + "\n")
    assert cloud.requests == [] and ran.reached == set() and ran.refused == []
    assert box.files() == before and len(box.keychain.command_lines()) == asked, "the token was read, or something was written"
