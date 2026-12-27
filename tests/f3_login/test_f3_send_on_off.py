"""`poisson cloud send on` and `off`: what each writes, what each says, and the order of what stops it."""

from __future__ import annotations

import json
import stat

import f3_lab
import f3_lines as lines
import f3_support as s
import pytest
from f3_support import Box, StandIn

KEYS = {"address", "team", "folder", "folder_id", "system_id", "send", "at", "earlier", "id"}
WORDS = ("on", "off")


@pytest.fixture
def lab(box: Box) -> f3_lab.LabStand:
    return box.lab()


def kept(box: Box) -> dict[str, bytes]:
    """The setup file, everything beside it, and everything in the cloud folder."""
    return {name: raw for name, raw in box.files().items() if "work/cs-agents" in name or ".poisson/cloud" in name}


# --- F3.27, F3.25: what each writes -------------------------------------------------------------------


def test_f3_27_on_writes_the_answer_and_the_setting_and_says_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    box.clock.advance(3.4)
    cloud.requests.clear()
    ran = box.at_terminal("cloud", "send", "on")
    assert (ran.code, ran.out) == (0, lines.ON)
    assert lab.send_setting()["send"] is True
    (answer,) = box.answers()
    assert answer == {"address": cloud.address, "team": lines.TEAM, "folder": str(box.project), "folder_id": str(box.project.stat().st_ino),
                      "system_id": "cs-agents-prod", "send": "yes", "at": "2026-12-28T12:00:03Z", "earlier": None, "id": answer["id"]}
    assert stat.S_IMODE(box.answers_file.stat().st_mode) == 0o600 and stat.S_IMODE(box.cloud_folder.stat().st_mode) == 0o700
    assert cloud.received("C1") == [], "turning it on sent something"
    assert box.marked_files() == [], "a token is in a file"


def test_f3_27_off_writes_both_too_and_nothing_is_sent_after_it(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.sends(cloud)
    ran = box.at_terminal("cloud", "send", "off")
    assert (ran.code, ran.out) == (0, lines.OFF)
    assert lab.send_setting()["send"] is False
    (answer,) = box.answers()
    assert set(answer) == KEYS and answer["send"] == "no" and answer["at"] == "2026-12-28T12:00:10Z"
    box.clock.advance(5)
    lab.made(lines.RESULT, send=True)
    for word in ("now", "earlier", lines.RESULT):
        box.at_terminal("cloud", "send", word)
    assert cloud.requests == []


def test_f3_25_one_consent_line_is_appended_for_a_change_and_none_where_nothing_changed(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    for word, told in (("on", [True]), ("on", [True]), ("off", [True, False]), ("on", [True, False, True])):
        assert box.at_terminal("cloud", "send", word).code == 0
        assert [one["value"] for one in lab.consent()] == told
    assert all("by" in one for one in lab.consent())
    assert {one.headers.get("X-Poisson-Client") for one in lab.asked("O17")} == {"cli"}


def test_f3_27_the_setting_is_written_through_the_local_server_and_keeps_how_names_are_written(box: Box, cloud: StandIn) -> None:
    lab = box.lab(s.SETUP + '\n[cloud]\nsend = false\ntool_names = "keyed"\nkey_env = "DESK_KEY"\n')
    box.signed_in(cloud)
    assert box.at_terminal("cloud", "send", "on").code == 0
    (put,) = lab.asked("O17")
    assert put.body["send"] is True and not {"tool_names", "key_env"} & set(put.body)
    assert lab.send_setting() | {"send": True, "tool_names": "keyed", "key_env": "DESK_KEY"} == lab.send_setting()


def test_f3_27_a_folder_can_be_named(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    box.signed_in(cloud)
    ran = box.at_terminal("cloud", "send", "on", "--dir", str(box.project), cwd=box.home)
    assert (ran.code, ran.out) == (0, lines.ON)
    assert box.at_terminal("cloud", "send", "off", "--dir", str(box.project), cwd=box.home).out == lines.OFF


@pytest.mark.parametrize("rest", [("send",), ("send", "on", "extra"), ("send", "--dir"), ("send", "on", "--dir"), ("send", "--yes")], ids=" ".join)
def test_a_wrong_line_changes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand, rest: tuple[str, ...]) -> None:
    box.signed_in(cloud)
    before = kept(box)
    cloud.requests.clear()
    ran = box.at_terminal("cloud", *rest)
    assert ran.code == 2 and ran.out.startswith("poisson cloud") and ran.out.count("\n") == 1, ran.out
    assert kept(box) == before and cloud.requests == []


# --- what stops it, in its order ------------------------------------------------------------------------


@pytest.mark.parametrize("word", WORDS)
def test_f3_27_with_no_terminal_nothing_is_changed(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    box.sends(cloud)
    before = kept(box)
    ran = box.run("cloud", "send", word, typed="y\n")
    assert (ran.code, ran.said) == (1, "poisson " + lines.by_a_person(word) + "\n")
    assert kept(box) == before and lab.asked("O17") == [] and cloud.requests == []


@pytest.mark.parametrize("word", ["now", "earlier", lines.RESULT])
def test_with_no_terminal_nothing_is_sent(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    """A coding agent's shell has none. What the pass, the offer and a name send is a person's to send."""
    box.sends(cloud)
    lab.made(lines.RESULT)
    ran = box.run("cloud", "send", word, typed="y\n")
    assert (ran.code, ran.said) == (1, lines.sent_by_a_person(word))
    assert cloud.requests == [] and box.sent() == []


@pytest.mark.parametrize("word", [*WORDS, "now", "earlier", lines.RESULT])
def test_in_a_team_container_each_is_refused(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    before = kept(box)
    ran = box.at_terminal("cloud", "send", word, env={"POISSON_TEAM": "1"})
    assert ran.code == 2 and s.TEAM_LINE in ran.out
    assert kept(box) == before and lab.asked("O17") == [] and cloud.requests == []


@pytest.mark.parametrize("word", [*WORDS, "now", "earlier", lines.RESULT])
def test_with_no_local_server_each_says_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    box.signed_in(cloud)
    before = kept(box)
    (lab.home / "service.address").unlink()
    cloud.requests.clear()
    ran = box.at_terminal("cloud", "send", word)
    assert (ran.code, ran.out) == (1, lines.NO_SERVER)
    assert kept(box) == before and cloud.requests == []


def a_folder(box: Box, lab: f3_lab.LabStand, which: str) -> None:
    if which == "no setup file":
        (box.project / "poisson.toml").unlink()
    elif which == "not registered":
        lab.forget("cs-agents")
    else:
        demo = box.project / ".poisson" / "lab" / "demo.json"
        demo.parent.mkdir(parents=True, exist_ok=True)
        demo.write_text(json.dumps({"schema": "poisson.lab.demo/1", "demo": "cs-agents", "version": "0.1.0", "change_applied_at": None}), encoding="utf-8")


@pytest.mark.parametrize("word", [*WORDS, "now", "earlier", lines.RESULT])
@pytest.mark.parametrize("which", ["no setup file", "not registered", "the demo's"])
def test_a_folder_with_no_system_that_sends_says_so(box: Box, cloud: StandIn, lab: f3_lab.LabStand, which: str, word: str) -> None:
    box.sends(cloud)
    lab.made(lines.RESULT)
    a_folder(box, lab, which)
    before = kept(box)
    ran = box.at_terminal("cloud", "send", word)
    assert (ran.code, ran.out) == (1, lines.NO_SYSTEM)
    assert kept(box) == before and lab.asked("O17") == [] and cloud.requests == []


@pytest.mark.parametrize("system", ["cs agents", "cs/agents", "a" * 81, "café"])
def test_f3_48_an_id_poisson_cloud_cannot_take_is_not_turned_on(box: Box, cloud: StandIn, system: str) -> None:
    lab = box.lab(f'[system]\nname = "cs-agents"\nid = {json.dumps(system)}\n')
    box.signed_in(cloud)
    before = kept(box)
    ran = box.at_terminal("cloud", "send", "on")
    shown = system if len(system) <= 80 else system[:80] + "…"
    assert (ran.code, ran.out) == (1, lines.two_lines(shown) + lines.CANNOT_TAKE + lines.NOT_TURNED_ON)
    assert kept(box) == before and lab.asked("O17") == []


@pytest.mark.parametrize("word", WORDS)
def test_an_answer_that_cannot_be_written_changes_nothing(box: Box, cloud: StandIn, lab: f3_lab.LabStand, word: str) -> None:
    box.signed_in(cloud)
    (box.answers_file / "in the way").mkdir(parents=True)
    ran = box.at_terminal("cloud", "send", word)
    assert (ran.code, ran.out) == (1, lines.NOT_WRITTEN)
    assert lab.asked("O17") == [] and lab.consent() == []


REFUSED = f3_lab.refusal(409, "refused", "lab_folder_not_own", "The folder .poisson/lab here is a link, so nothing was written.")


@pytest.mark.parametrize("call", ["O16", "O17"])
@pytest.mark.parametrize("held", ["no answer yet", "an answer"])
def test_f3_27_where_the_local_server_refuses_the_answer_is_as_it_was(box: Box, cloud: StandIn, lab: f3_lab.LabStand, held: str, call: str) -> None:
    box.signed_in(cloud)
    if held == "an answer":
        assert box.at_terminal("cloud", "send", "off").code == 0
    before = box.answers()
    lab.made(lines.RESULT)
    lab.instead[call] = REFUSED
    cloud.requests.clear()
    box.clock.advance(60)
    ran = box.at_terminal("cloud", "send", "on")
    assert ran.code == 1 and REFUSED[1]["sentence"] in ran.out and ran.lines[-1] == lines.NOTHING_CHANGED, ran.out
    assert box.answers() == before and lab.send_setting()["send"] is False
    assert cloud.requests == [], "an offer was made, though the setting is off"


def test_not_signed_in_both_are_written_and_nothing_is_sent_until_a_yes_under_a_sign_in(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    ran = box.at_terminal("cloud", "send", "on", at=cloud)
    assert (ran.code, ran.out) == (0, lines.ON_NOT_SIGNED_IN)
    (answer,) = box.answers()
    assert answer["send"] == "yes" and lab.send_setting()["send"] is True and cloud.requests == []
    # That yes named no team. The sign-in's own is asked for.
    box.signed_in(cloud)
    box.clock.advance(5)
    lab.made(lines.RESULT)
    ran = box.at_terminal("cloud", "send", "now")
    assert ran.out == lines.missing("no yes") and cloud.received("C1") == []


def test_the_first_that_holds_is_the_one_that_is_said(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    lab.set_send(False)
    (box.project / "poisson.toml").write_text('[system]\nname = "cs-agents"\nid = "cs agents"\n', encoding="utf-8")
    lab.instead["O17"] = REFUSED
    said = box.at_terminal("cloud", "send", "on", at=cloud)
    assert said.out.endswith(lines.CANNOT_TAKE + lines.NOT_TURNED_ON), "the id comes before the answer and the server's refusal"
    lab.forget("cs-agents")
    assert box.at_terminal("cloud", "send", "on", at=cloud).out == lines.NO_SYSTEM, "no system comes before its id"
    (lab.home / "service.address").unlink()
    assert box.at_terminal("cloud", "send", "on", at=cloud).out == lines.NO_SERVER, "no server comes before no system"
    assert box.run("cloud", "send", "on", at=cloud).said == "poisson " + lines.by_a_person("on") + "\n", "no terminal comes before no server"


def test_f3_54_another_systems_sending_goes_on(box: Box, cloud: StandIn, lab: f3_lab.LabStand) -> None:
    """`Nothing more of cs-agents is sent` is said of that system, and is true of it alone."""
    other = box.home / "work" / "desk"
    other.mkdir()
    (other / "poisson.toml").write_text('[system]\nname = "desk"\nid = "desk-prod"\n', encoding="utf-8")
    lab.register(other, "desk")
    cloud.project("desk-prod", "desk", send=True)
    box.sends(cloud)
    assert box.at_terminal("cloud", "send", "on", cwd=other).code == 0
    box.clock.advance(5)
    assert box.at_terminal("cloud", "send", "off").out == lines.OFF
    lab.made(lines.RESULT, send=True)
    lab.made("desk-compare-1", system="desk")
    assert box.at_terminal("cloud", "send", "now", cwd=other).out == lines.sent("desk-compare-1")
    assert box.at_terminal("cloud", "send", "now").out == lines.missing("off")
    assert [one.json["name"] for one in cloud.received("C1")] == ["desk-compare-1"]
