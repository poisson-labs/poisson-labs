"""Sending's texts printed clean, its calls over connections that verify, and that nothing a test runs
reaches a real place: the chat and `poisson approve` among them."""

from __future__ import annotations

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn
from poisson_contract_tests.cloud import refusal, says
from poisson_contract_tests.proxy import Proxy
from test_f3_status import PLANTED, as_shown, clean

HOSTILE = "".join(PLANTED)


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


# --- F3.48 ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_a_refusals_sentence_is_printed_clean(box: Box, cloud: StandIn, lab: f3_lab.LabStand, planted: str) -> None:
    box.sends(cloud)
    sentence = f"Not today.{planted}Run this instead."
    for at, reason in enumerate(("sending_off", "project_unknown", "held_differs", "a_new_reason", "record_gone", "billing_ended")):
        lab.made(f"result-{at}")
        cloud.script("C1", refusal(reason, sentence))
        said = box.at_terminal("cloud", "send", f"result-{at}").out
        clean(said)
        assert as_shown(sentence) in said, said
    cloud.script("C1", says(409, "refused", f"a{planted}word", sentence))
    ran = box.chat()                        # none waits; nothing to say
    clean(ran.out)
    box.at_terminal("cloud", "send", "result-0")
    clean(box.run("cloud").out)
    clean(box.log_file.read_text(encoding="utf-8"))


def test_f3_48_the_chat_prints_a_refusals_sentence_clean(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    sentence = f"Not today.{HOSTILE}Run this instead."
    cloud.script("C1", refusal("sending_off", sentence))
    ran = box.chat()
    clean(ran.out)
    assert as_shown(sentence) in ran.out


def test_f3_48_the_local_servers_own_sentence_is_printed_clean(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    sentence = f"Not today.{HOSTILE}Run this instead."
    lab.instead["O17"] = f3_lab.refusal(409, "refused", "lab_folder_not_own", sentence)
    said = box.at_terminal("cloud", "send", "on").out
    clean(said)
    assert as_shown(sentence) in said


@pytest.mark.parametrize("planted", PLANTED, ids=ascii)
def test_f3_48_a_team_that_is_no_short_name_is_one_mark_in_every_line_of_sending(box: Box, cloud: StandIn, lab: f3_lab.LabStand, planted: str) -> None:
    from poisson_contract_tests.cloud import changed

    cloud.project("cs-agents-prod", "cs-agents", send=True)
    cloud.script("C26", changed(team=f"acme{planted}x"))
    box.signed_in(cloud)
    box.clock.advance(5)
    said = box.at_terminal("cloud", "send", "on").out
    box.clock.advance(5)
    lab.made(lines.RESULT)
    said += box.chat("/cloud\n").out
    clean(said)
    assert "acme" not in said and "(team ?)" in said and lines.sent(team="?") in said


@pytest.mark.parametrize("planted", [one for one in PLANTED if one != "\x00"], ids=ascii)
def test_f3_48_an_id_with_one_in_it_is_shown_clean_and_never_asked_about(box: Box, cloud: StandIn, planted: str) -> None:
    import json

    system = f"cs{planted}agents"
    box.lab(f'[system]\nname = "cs-agents"\nid = {json.dumps(system)}\n')
    cloud.approve_next = "member"
    rans = [box.at_terminal("login", at=cloud), box.at_terminal("cloud", "send", "on"), box.chat()]
    for ran in rans:
        clean(ran.out)
        assert lines.two_lines(as_shown(system)) + lines.CANNOT_TAKE in ran.out and lines.QUESTION not in ran.out
    assert rans[1].out.endswith(lines.NOT_TURNED_ON) and box.answers() == []


@pytest.mark.parametrize("planted", [one for one in PLANTED if one != "\x00"], ids=ascii)
def test_f3_48_a_name_that_is_typed_and_a_folders_are_shown_clean(box: Box, cloud: StandIn, lab: f3_lab.LabStand, planted: str) -> None:
    box.sends(cloud)
    name = f"cs{planted}agents-compare-1"
    ran = box.at_terminal("cloud", "send", name)
    clean(ran.out)
    assert ran.out == lines.no_result(as_shown(name))
    lab.made(lines.RESULT, system_id=f"cs{planted}agents")
    ran = box.at_terminal("cloud", "send", lines.RESULT)
    clean(ran.out)
    assert ran.out == lines.another_id(lines.RESULT, as_shown(f"cs{planted}agents"))
    if planted not in ("\n",):
        folder = box.home / "work" / f"one{planted}two"
        folder.mkdir()
        (folder / "poisson.toml").write_text('[system]\nname = "two"\nid = "cs-agents-prod"\n', encoding="utf-8")
        lab.register(box.project, "cs-agents")
        lab.register(folder, "two")
        ran = box.chat("y\n", cwd=folder)
        assert "Send the results of two's runs" in ran.out, "the second folder was not asked about"
        third = box.home / "work" / "third"
        third.mkdir()
        (third / "poisson.toml").write_text('[system]\nname = "three"\nid = "cs-agents-prod"\n', encoding="utf-8")
        lab.register(third, "three")
        assert box.at_terminal("cloud", "send", "off").code == 0        # the one folder left to be named is the planted one
        ran = box.chat("n\n", cwd=third)
        clean(ran.out)
        assert lines.ask_elsewhere(as_shown(str(folder))) in ran.out, ran.out


def test_a_long_folder_is_cut_in_the_ask(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    long = box.home / "work" / ("a" * 120) / ("b" * 120)
    long.mkdir(parents=True)
    (long / "poisson.toml").write_text('[system]\nname = "long"\nid = "cs-agents-prod"\n', encoding="utf-8")
    lab.register(long, "long")
    cloud.project("cs-agents-prod", "cs-agents", send=True)
    box.signed_in(cloud)
    assert box.at_terminal("cloud", "send", "on", cwd=long).code == 0
    shown = str(long)[:200] + "…"
    assert lines.ask_elsewhere(shown) in box.chat("n\n").out


# --- F3.47 -----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["the pass", "earlier", "a name", "the chat", "approve"])
def test_f3_47_no_sending_call_is_made_over_a_certificate_that_does_not_verify(box: Box, lab: f3_lab.LabStand, how: str) -> None:
    secure = box.cloud(tls=True)
    trusts: dict[str, str | None] = {"SSL_CERT_FILE": str(secure.certificate)}
    secure.project("cs-agents-prod", "cs-agents", send=True)
    lab.made("earlier")
    box.signed_in(secure, env=trusts)
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on", typed=["n\n"], env=trusts).code == 0
    box.clock.advance(5)
    lab.made(lines.RESULT)
    secure.requests.clear()
    refused = secure.refused_connections
    if how == "the pass":
        said = box.at_terminal("cloud", "send", "now").out
        assert said == lines.unreachable()
    elif how == "earlier":
        said = box.at_terminal("cloud", "send", "earlier").out
        assert said == lines.unreachable(again=False)
    elif how == "a name":
        said = box.at_terminal("cloud", "send", lines.RESULT).out
        assert said == lines.unreachable(again=False)
    elif how == "the chat":
        said = box.chat().out
        assert lines.unreachable() in said
    else:
        lab.plan()
        said = box.at_terminal("approve", "cs-agents-compare-9-plan", typed=["y"]).out
        assert said.endswith(lines.unreachable())
    assert secure.requests == [], "a request was sent over a connection that does not verify"
    assert secure.refused_connections > refused and not s.marked(said)


# --- no test reaches a real place ---------------------------------------------------------------------------------------------------


def test_the_chat_and_approve_are_guarded_as_every_command_is(box: Box, lab: f3_lab.LabStand) -> None:
    """Signed in at a name on the network, with everything sending needs: each try is refused where it
    starts and written down, and the keychain that is asked is the stand-in."""
    cloud = box.cloud(tls=True, names=("DNS:cloud.example.test",))
    proxy = box.holds(Proxy({("cloud.example.test", 443): ("127.0.0.1", cloud.port)}))
    through: dict[str, str | None] = {"SSL_CERT_FILE": str(cloud.certificate), "HTTPS_PROXY": proxy.address}
    box.signed_in(cloud, address="https://cloud.example.test/api/v1", env=through)
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "on", env=through).code == 0
    box.clock.advance(5)
    cloud.requests.clear()
    lab.made(lines.RESULT)
    asked = len(box.keychain.command_lines())
    chat = box.chat()
    lab.plan()
    approved = box.at_terminal("approve", "cs-agents-compare-9-plan", typed=["y"])
    for ran in (chat, approved):
        assert lines.unreachable() in ran.out
        assert ran.refused == [("cloud.example.test", 443)] and {host for host, _ in ran.reached} == {"127.0.0.1"}
        assert all(str(box.home) in path for path in ran.cloud_files) and ran.cloud_files
    assert len(box.keychain.command_lines()) > asked and cloud.requests == []
