"""F2.11 to F2.17: `poisson doctor`. What is installed is made up for every test here
(`Box.world`), so nothing depends on what this machine really has."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest
from f2_support import (
    ACCEPTED_AT,
    ACCEPTED_ON_SCREEN,
    BROKEN_SETUP,
    CLIENTS,
    DOCTOR_KEYS,
    DOCTOR_SCHEMA,
    FOLDER_MISSING,
    GIT,
    GIT_NO_PARTIAL,
    GIT_NOT_FOUND,
    GIT_OLD,
    LABELS,
    MCP,
    NO_REPO_NAME,
    NO_RUNS,
    NOT_ACCEPTED,
    NOT_FOUND_HERE,
    NOT_READY,
    NOT_TOML,
    READY,
    SCENES,
    SETUP,
    TOML_STATES,
    UNCHANGED,
    UPSTREAM,
    WORLDS,
    Box,
    ends_ready,
    lab_version,
    last_line,
    one_document,
    plain,
    python_version,
    value,
)

MARK = "F2MARK"


def parts(text: str) -> list[str]:
    """The parts of a value that are set two or more spaces apart."""
    return re.split(r"\s{2,}", text.strip())


def by_name(repos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(repos, key=lambda repo: repo["name"])


# --- F2.11 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", ["an empty folder", "installed"])
@pytest.mark.parametrize("world", list(WORLDS))
def test_f2_11_doctor_exits_1_exactly_when_something_stage_1_needs_is_missing(
    box: Box, world: str, scene: str, json_flag: tuple[str, ...]
) -> None:
    given, fails = WORLDS[world]
    box.world(**given)
    SCENES[scene][0](box)
    ran = box.doctor(*json_flag)
    assert ran.code == (1 if fails else 0), ran.said
    assert "Traceback" not in ran.err


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_11_with_everything_installed_it_exits_0_whatever_the_folder_holds(
    box: Box, scene: str, json_flag: tuple[str, ...]
) -> None:
    SCENES[scene][0](box)
    ran = box.doctor(*json_flag)
    assert ran.code == 0, ran.said


@pytest.mark.parametrize("world", [w for w, (_, fails) in WORLDS.items() if fails])
def test_f2_11_a_failure_shows_on_its_line_and_ends_not_ready(box: Box, world: str) -> None:
    given, _ = WORLDS[world]
    box.world(**given)
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 1, ran.said
    upstream, sdk = value(ran.out, "poisson-graph"), value(ran.out, "mcp sdk")
    if given.get("upstream", UPSTREAM) is None:
        assert "not installed" in upstream and "downstream: yes" not in upstream
    elif given.get("downstream", True) is False:
        assert parts(upstream) == [UPSTREAM, "downstream: no"]
    else:
        assert parts(upstream) == [UPSTREAM, "downstream: yes"]
    if given.get("mcp", MCP) is not None:
        assert given.get("mcp", MCP) in sdk
    assert last_line(ran.out).startswith(NOT_READY)
    doc = box.facts()
    assert doc["ready"] is False
    assert doc["poisson_graph"] == given.get("upstream", UPSTREAM)
    assert doc["downstream"] is (given.get("upstream", UPSTREAM) is not None and given.get("downstream", True))
    assert doc["mcp"] == given.get("mcp", MCP)


# --- F2.12 ----------------------------------------------------------------------------------------


def test_f2_12_the_screen_holds_its_eleven_lines_in_order_and_ends_ready(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    lines = ran.out.splitlines()
    at = [next(i for i, line in enumerate(lines) if re.match(re.escape(label) + r"\s{2,}\S", line)) for label in LABELS]
    assert at == sorted(at), "the lines are not in the screen's order"
    assert value(ran.out, "poisson labs") == lab_version()
    assert value(ran.out, "python") == python_version()
    assert parts(value(ran.out, "poisson-graph")) == [UPSTREAM, "downstream: yes"]
    assert value(ran.out, "mcp sdk") == MCP
    assert value(ran.out, "git") == GIT
    assert value(ran.out, "this folder") == "~/work/cs-agents"
    assert value(ran.out, "poisson.toml") == "found · system cs-agents"
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service, pricing-service"
    assert value(ran.out, "accepted") == f"{ACCEPTED_ON_SCREEN} · {UNCHANGED}"
    assert parts(value(ran.out, "coding agents")) == [
        "claude-code: poisson added (.mcp.json)",
        "cursor: poisson added (.cursor/mcp.json)",
        "codex: poisson added (.codex/config.toml)",
    ]
    assert lines[-1] == READY
    assert ran.err == ""


def test_f2_12_with_no_setup_file(box: Box) -> None:
    ran = box.doctor()
    assert ran.code == 0, ran.said
    for label in ("poisson labs", "python", "poisson-graph", "mcp sdk", "git", "this folder"):
        value(ran.out, label)
    assert value(ran.out, "poisson.toml") == NOT_FOUND_HERE
    assert last_line(ran.out).startswith(NOT_READY)
    doc = box.facts()
    assert (doc["poisson_toml"], doc["system"], doc["ready"]) == ("not_found", None, False)
    assert (doc["here"], doc["repos"], doc["accepted_at"], doc["changed_since"]) == (None, [], None, None)
    assert doc["recorded_runs"] is False


@pytest.mark.parametrize(
    "text",
    [BROKEN_SETUP, f"{MARK} is not TOML", "[system\n", f'name = "{MARK}"\nname = "twice"\n', "\x00\x01\x02"],
    ids=["a string left open", "plain words", "a table left open", "a key twice", "bytes"],
)
def test_f2_12_with_a_setup_file_that_is_not_toml(box: Box, text: str) -> None:
    box.setup(text)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert value(ran.out, "poisson.toml") == NOT_TOML
    assert last_line(ran.out).startswith(NOT_READY)
    assert MARK not in ran.said, "a value from the file that could not be read was printed"
    doc = box.facts()
    assert (doc["poisson_toml"], doc["system"], doc["ready"]) == ("unreadable", None, False)


def test_f2_12_with_a_setup_file_it_names_the_system(box: Box) -> None:
    box.setup(SETUP.replace('name = "cs-agents"', 'name = "refund-desk"'))
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert value(ran.out, "poisson.toml") == "found · system refund-desk"
    doc = box.facts()
    assert (doc["poisson_toml"], doc["system"]) == ("found", "refund-desk")


def test_f2_12_with_no_registration(box: Box) -> None:
    box.setup()
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert value(ran.out, "this checkout") == NO_REPO_NAME
    assert value(ran.out, "accepted") == NOT_ACCEPTED
    assert ran.lines[-1] == READY
    doc = box.facts()
    assert (doc["here"], doc["repos"], doc["accepted_at"], doc["changed_since"]) == (None, [], None, None)
    assert doc["ready"] is True


def test_f2_12_a_registration_with_here_and_no_other_repo(box: Box) -> None:
    box.setup()
    box.register(here="cs-agents")
    ran = box.doctor()
    checkout = value(ran.out, "this checkout")
    assert checkout.split(" · ")[0] == "cs-agents"
    assert "no repo name yet" not in checkout and "--here" not in checkout
    doc = box.facts()
    assert (doc["here"], doc["repos"]) == ("cs-agents", [])


def test_f2_12_a_registration_with_here_and_other_repos(box: Box) -> None:
    box.setup()
    box.register(
        here="cs-agents",
        repos={"booking-service": box.repo("booking-service"), "pricing-service": box.repo("pricing-service")},
    )
    ran = box.doctor()
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service, pricing-service"
    doc = box.facts()
    assert doc["here"] == "cs-agents"
    assert by_name(doc["repos"]) == [
        {"name": "booking-service", "folder_missing": False},
        {"name": "pricing-service", "folder_missing": False},
    ]


def test_f2_12_a_registration_without_here(box: Box) -> None:
    box.setup()
    box.register(here=None, repos={"booking-service": box.repo("booking-service")})
    ran = box.doctor()
    checkout = value(ran.out, "this checkout")
    assert NO_REPO_NAME in checkout
    assert not checkout.startswith("cs-agents")
    doc = box.facts()
    assert doc["here"] is None
    assert doc["repos"] == [{"name": "booking-service", "folder_missing": False}]


def test_f2_12_a_repo_whose_folder_is_gone_is_marked(box: Box) -> None:
    box.setup()
    box.register(
        repos={
            "booking-service": box.repo("booking-service"),
            "pricing-service": box.repo("pricing-service", exists=False),
        }
    )
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert (
        value(ran.out, "this checkout")
        == f"cs-agents · other repos here: booking-service, pricing-service {FOLDER_MISSING}"
    )
    assert by_name(box.facts()["repos"]) == [
        {"name": "booking-service", "folder_missing": False},
        {"name": "pricing-service", "folder_missing": True},
    ]


@pytest.mark.parametrize("stored", [ACCEPTED_AT, ACCEPTED_AT.replace("Z", "+00:00")], ids=["written with Z", "written with +00:00"])
def test_f2_12_accepted_and_unchanged(box: Box, stored: str) -> None:
    box.setup()
    box.register(accepted="unchanged", at=stored)
    ran = box.doctor()
    assert value(ran.out, "accepted") == f"{ACCEPTED_ON_SCREEN} · {UNCHANGED}"
    doc = box.facts()
    assert (doc["accepted_at"], doc["changed_since"]) == (ACCEPTED_AT, False)


@pytest.mark.parametrize("how", ["the record holds another digest", "the file is edited afterwards"])
def test_f2_12_accepted_and_changed(box: Box, how: str) -> None:
    box.setup()
    if how == "the record holds another digest":
        box.register(accepted="changed")
    else:
        box.register(accepted="unchanged")
        box.setup(SETUP + '\n[[scenarios]]\nid = "flight_cancellation"\n')
    ran = box.doctor()
    assert ran.code == 0, ran.said
    accepted = value(ran.out, "accepted")
    assert accepted.startswith(ACCEPTED_ON_SCREEN)
    assert UNCHANGED not in accepted and NOT_ACCEPTED not in accepted
    doc = box.facts()
    assert (doc["accepted_at"], doc["changed_since"]) == (ACCEPTED_AT, True)
    assert doc["ready"] is True and ran.lines[-1] == READY


def test_f2_12_a_registration_that_was_never_accepted(box: Box) -> None:
    box.setup()
    box.register(accepted=None)
    ran = box.doctor()
    assert value(ran.out, "accepted") == NOT_ACCEPTED
    assert value(ran.out, "this checkout").split(" · ")[0] == "cs-agents"
    doc = box.facts()
    assert (doc["accepted_at"], doc["changed_since"]) == (None, None)


def test_f2_12_with_no_runs_file(box: Box) -> None:
    box.setup()
    (box.runs_file.parent).mkdir(parents=True)  # the folder alone is not a runs file
    ran = box.doctor()
    assert value(ran.out, "recorded runs") == NO_RUNS
    assert box.facts()["recorded_runs"] is False


@pytest.mark.parametrize("text", ['{"schema": "not opened"}\n', f"{MARK} not a document", ""], ids=["a document", "not a document", "empty"])
def test_f2_12_with_a_runs_file_which_is_not_opened(box: Box, text: str) -> None:
    box.setup()
    runs = box.runs(text)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert NO_RUNS not in value(ran.out, "recorded runs")
    opened = [e for e in box.audit() if e["kind"] in ("read", "write") and str(runs) in e["paths"]]
    assert opened == [], "doctor does not open the runs file"
    assert box.facts()["recorded_runs"] is True
    assert MARK not in ran.said


EIGHT = [(a, b, c) for a in (True, False) for b in (True, False) for c in (True, False)]


@pytest.mark.parametrize("claude,cursor,codex", EIGHT, ids=["".join("y" if x else "n" for x in e) for e in EIGHT])
def test_f2_12_each_coding_agent_installed_or_not(box: Box, claude: bool, cursor: bool, codex: bool) -> None:
    box.setup()
    held = {"claude-code": claude, "cursor": cursor, "codex": codex}
    for client, installed in held.items():
        if installed:
            box.client(client)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert parts(value(ran.out, "coding agents")) == [
        f"{client}: poisson added ({CLIENTS[client][0]})" if installed else f"{client}: poisson not added here"
        for client, installed in held.items()
    ]
    assert box.facts()["coding_agents"] == held


def test_f2_12_a_coding_agent_on_this_machine_is_never_said_to_be_missing(box: Box) -> None:
    """`doctor` looks for a `poisson` server in this project's own config files. It does not look
    for the coding agents themselves, so no word of its line says that one is not installed."""
    said = value(box.doctor().out, "coding agents")
    assert parts(said) == [f"{client}: poisson not added here" for client in CLIENTS]
    assert "installed" not in said


@pytest.mark.parametrize("client", list(CLIENTS))
def test_f2_12_a_config_file_holding_only_another_server_is_not_installed(box: Box, client: str) -> None:
    box.setup()
    box.client(client, poisson=False)
    ran = box.doctor()
    assert f"{client}: poisson not added here" in parts(value(ran.out, "coding agents"))
    assert box.facts()["coding_agents"] == {name: False for name in CLIENTS}


# --- F2.13 ----------------------------------------------------------------------------------------

GITS = {
    "2.48.1": ("git version 2.48.1", "2.48.1", "current"),
    "2.44.0": ("git version 2.44.0", "2.44.0", "current"),
    "2.50.1 (Apple)": ("git version 2.50.1 (Apple Git-155)", "2.50.1", "current"),
    "2.43.7": ("git version 2.43.7", "2.43.7", "no partial clone"),
    "2.24.0": ("git version 2.24.0", "2.24.0", "no partial clone"),
    "2.39.5 (Apple)": ("git version 2.39.5 (Apple Git-154)", "2.39.5", "no partial clone"),
    "2.23.4": ("git version 2.23.4", "2.23.4", "old"),
    "2.9.5": ("git version 2.9.5", "2.9.5", "old"),
    "1.8.3.1": ("git version 1.8.3.1", "1.8.3.1", "old"),
}


@pytest.mark.parametrize("which", list(GITS))
def test_f2_13_doctor_reports_git_by_its_version(box: Box, which: str) -> None:
    line, version, state = GITS[which]
    box.setup()
    box.git(None, line=line)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert value(ran.out, "git").startswith(version)
    assert (GIT_OLD in ran.out) is (state == "old")
    assert (GIT_NO_PARTIAL in ran.out) is (state == "no partial clone")
    assert GIT_NOT_FOUND not in value(ran.out, "git")
    assert box.facts()["git"] == version
    assert ran.lines[-1] == READY


def test_f2_13_a_current_git_is_its_version_and_nothing_more(box: Box) -> None:
    box.setup()
    ran = box.doctor()
    assert value(ran.out, "git") == GIT


def test_f2_13_with_no_git_it_says_so_and_exits_0(box: Box) -> None:
    box.setup()
    box.git(None)
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert GIT_NOT_FOUND in value(ran.out, "git")
    assert GIT_OLD in ran.out and GIT_NO_PARTIAL not in ran.out
    assert ran.lines[-1] == READY
    doc = box.facts()
    assert doc["git"] is None and doc["ready"] is True
    assert box.doctor("--json").code == 0


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_13_doctor_starts_exactly_one_program_git_version_with_no_shell(
    box: Box, scene: str, json_flag: tuple[str, ...]
) -> None:
    make, _ = SCENES[scene]
    make(box)
    has_git = (box.bin / "git").exists()
    ran = box.doctor(*json_flag)
    assert ran.code == 0, ran.said
    started = box.programs()
    for argv in started:
        assert len(argv) == 2, f"not `git version` as an argument list: {argv}"
        assert os.path.basename(argv[0]) == "git" and argv[1] == "version", argv
    if has_git:
        assert len(started) == 1, started
        assert box.git_runs() == ["version"]
    else:
        assert len(started) <= 1 and box.git_runs() == []
    assert not [e for e in box.audit("program") if e["event"] in ("os.system", "os.fork", "os.forkpty", "pty.spawn")]


def test_f2_13_git_is_not_asked_about_the_folder(box: Box) -> None:
    """A `git` that would leave a mark if it were run with anything but `version`."""
    SCENES["installed"][0](box)
    box.doctor()
    box.doctor("--json", "--dir", str(box.project), cwd=box.outside)
    assert box.git_runs() == ["version", "version"]


# --- F2.14 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_14_doctor_writes_nothing(box: Box, scene: str, json_flag: tuple[str, ...]) -> None:
    SCENES[scene][0](box)
    before = box.picture()
    ran = box.doctor(*json_flag)
    assert ran.code == 0, ran.said
    assert box.picture() == before
    assert box.audit("write") == [] and box.audit("file") == []
    assert list(box.tmp.iterdir()) == []


def test_f2_14_doctor_does_not_make_the_labs_folder_or_the_record(box: Box) -> None:
    box.setup()
    box.doctor()
    box.doctor("--json")
    assert not (box.project / ".poisson").exists()
    (box.project / ".poisson" / "lab").mkdir(parents=True)
    before = box.picture()
    box.doctor()
    assert box.picture() == before and list((box.project / ".poisson" / "lab").iterdir()) == []


@pytest.mark.parametrize("world", ["everything installed", "nothing installed", "mcp sdk 1.27.0"])
def test_f2_14_doctor_writes_nothing_when_something_is_missing_either(box: Box, world: str) -> None:
    box.world(**WORLDS[world][0])
    SCENES["installed"][0](box)
    before = box.picture()
    box.doctor()
    box.doctor("--json")
    assert box.picture() == before
    assert box.audit("write") == [] and box.audit("file") == []


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("scene", ["an empty folder", "installed", "installed, with no git"])
def test_f2_14_doctor_opens_no_connection_with_socket_made_to_raise(
    box: Box, scene: str, json_flag: tuple[str, ...]
) -> None:
    SCENES[scene][0](box)
    free = box.doctor(*json_flag)
    barred = box.doctor(*json_flag, env={"F2_NO_NETWORK": "1"})
    assert (barred.code, barred.out, barred.err) == (free.code, free.out, free.err)
    assert barred.code == 0, barred.said
    assert box.audit("network") == []


# --- F2.15 ----------------------------------------------------------------------------------------

MARKED_SETUP = f"""\
# {MARK} in a comment
note = "{MARK}-top"

[system]
name = "cs-agents"
id = "{MARK}-id"
owner = "{MARK}-owner"
api_key = "sk-{MARK}-key"

[depends.{MARK}-part]
kind = "agent"
repo = "{MARK}-repo"
version_from = "git"
deploys = "branch"
tools = ["{MARK}_tool"]
calls = ["{MARK}-model"]
cited = ["{MARK}-repo:{MARK}/tools.py:1"]

[depends.{MARK}-model]
kind = "model"
names = ["{MARK}-4.1-mini"]
version_from = "measurement"

[[scenarios]]
id = "{MARK}_scenario"
"""
KEYS = {"ANTHROPIC_API_KEY": f"sk-ant-{MARK}-a", "OPENAI_API_KEY": f"sk-{MARK}-o", "POISSON_API_KEY": f"psn_{MARK}_p"}


def marked(box: Box) -> None:
    box.setup(MARKED_SETUP)
    there = box.repo("booking-service", under=box.outside / f"{MARK}-there")
    gone = box.repo("pricing-service", under=box.outside / f"{MARK}-gone", exists=False)
    box.register(repos={"booking-service": there, "pricing-service": gone})
    box.runs(f'{{"{MARK}": 1}}\n')
    for client in CLIENTS:
        box.client(client)


@pytest.mark.parametrize("json_flag", [(), ("--json",)], ids=["the screen", "--json"])
@pytest.mark.parametrize("world", ["everything installed", "nothing installed"])
def test_f2_15_no_marker_from_the_setup_file_a_repos_folder_or_a_key_is_printed(
    box: Box, world: str, json_flag: tuple[str, ...]
) -> None:
    box.world(**WORLDS[world][0])
    marked(box)
    ran = box.doctor(*json_flag, env=KEYS)
    assert ran.code in (0, 1) and ran.out.strip(), ran.said
    assert MARK not in ran.said
    assert str(box.root) not in ran.said and str(box.outside) not in ran.said


def test_f2_15_the_only_value_from_the_setup_file_is_the_systems_name(box: Box) -> None:
    marked(box)
    ran = box.doctor(env=KEYS)
    assert value(ran.out, "poisson.toml") == "found · system cs-agents"
    assert value(ran.out, "this checkout") == (
        f"cs-agents · other repos here: booking-service, pricing-service {FOLDER_MISSING}"
    )
    doc = box.facts(env=KEYS)
    assert doc["system"] == "cs-agents"
    assert all(set(repo) == {"name", "folder_missing"} for repo in doc["repos"])


def test_f2_15_the_folder_it_acts_in_is_shown_with_the_home_folder_as_a_tilde(box: Box) -> None:
    marked(box)
    ran = box.doctor()
    assert value(ran.out, "this folder") == "~/work/cs-agents"
    assert str(box.home) not in ran.said
    assert box.facts()["folder"] == "~/work/cs-agents"
    assert value(box.doctor("--dir", str(box.project), cwd=box.outside).out, "this folder") == "~/work/cs-agents"


def test_f2_15_the_home_folder_itself_is_a_tilde(box: Box) -> None:
    ran = box.doctor(cwd=box.home)
    assert value(ran.out, "this folder") == "~"
    assert box.facts(cwd=box.home)["folder"] == "~"
    assert str(box.home) not in ran.said


def test_f2_15_a_folder_outside_the_home_folder_is_shown_whole_and_is_the_only_path(box: Box) -> None:
    marked(box)
    beside = Path(str(box.home) + "-beside") / "cs-agents"  # begins as the home folder does
    for project in (box.outside / "elsewhere", beside):
        project.mkdir(parents=True)
        (project / "poisson.toml").write_text(MARKED_SETUP, encoding="utf-8")
        ran = box.doctor(cwd=project)
        assert ran.code == 0, ran.said
        assert value(ran.out, "this folder") == str(project)
        assert box.facts(cwd=project)["folder"] == str(project)
        assert ran.said.count(str(box.root)) == 1, "another path of this machine is printed"
        assert MARK not in ran.said.replace(str(project), "")


# --- F2.16 ----------------------------------------------------------------------------------------


def check_shape(doc: dict[str, Any], keys: list[str]) -> None:
    assert keys[0] == "schema"
    assert sorted(keys) == sorted(DOCTOR_KEYS)
    assert doc["schema"] == DOCTOR_SCHEMA
    for key in ("ready", "downstream", "recorded_runs", "other_poisson_first"):
        assert isinstance(doc[key], bool), key
    for key in ("poisson_labs", "python", "folder"):
        assert isinstance(doc[key], str), key
    for key in ("poisson_graph", "mcp", "git", "system", "here", "accepted_at"):
        assert doc[key] is None or isinstance(doc[key], str), key
    assert doc["changed_since"] is None or isinstance(doc["changed_since"], bool)
    assert (doc["accepted_at"] is None) is (doc["changed_since"] is None)
    assert doc["poisson_toml"] in TOML_STATES
    assert isinstance(doc["repos"], list)
    for repo in doc["repos"]:
        assert set(repo) == {"name", "folder_missing"}
        assert isinstance(repo["name"], str) and isinstance(repo["folder_missing"], bool)
    assert set(doc["coding_agents"]) == set(CLIENTS)
    assert all(isinstance(held, bool) for held in doc["coding_agents"].values())


@pytest.mark.parametrize("world", ["everything installed", "nothing installed", "mcp sdk 3.0.0"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_16_json_is_one_document_with_the_ruled_fields(box: Box, scene: str, world: str) -> None:
    box.world(**WORLDS[world][0])
    SCENES[scene][0](box)
    ran = box.doctor("--json")
    doc, keys = one_document(ran.out)
    check_shape(doc, keys)
    assert ran.err == ""


def test_f2_16_every_fact_of_the_screen_is_a_field(box: Box) -> None:
    SCENES["installed"][0](box)
    doc = box.facts()
    doc["repos"] = by_name(doc["repos"])
    assert doc == {
        "schema": DOCTOR_SCHEMA,
        "ready": True,
        "poisson_labs": lab_version(),
        "python": python_version(),
        "poisson_graph": UPSTREAM,
        "downstream": True,
        "mcp": MCP,
        "git": GIT,
        "server": {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None},
        "folder": "~/work/cs-agents",
        "poisson_toml": "found",
        "system": "cs-agents",
        "here": "cs-agents",
        "repos": [
            {"name": "booking-service", "folder_missing": False},
            {"name": "pricing-service", "folder_missing": False},
        ],
        "accepted_at": ACCEPTED_AT,
        "changed_since": False,
        "recorded_runs": True,
        "coding_agents": {"claude-code": True, "cursor": True, "codex": True},
        "other_poisson_first": False,
    }


def test_f2_16_what_is_not_known_is_null(box: Box) -> None:
    box.world(upstream=None, mcp=None)
    box.git(None)
    assert box.facts() == {
        "schema": DOCTOR_SCHEMA,
        "ready": False,
        "poisson_labs": lab_version(),
        "python": python_version(),
        "poisson_graph": None,
        "downstream": False,
        "mcp": None,
        "git": None,
        "server": {"state": "stopped", "address": None, "started_at": None, "contract": None, "version": None},
        "folder": "~/work/cs-agents",
        "poisson_toml": "not_found",
        "system": None,
        "here": None,
        "repos": [],
        "accepted_at": None,
        "changed_since": None,
        "recorded_runs": False,
        "coding_agents": {"claude-code": False, "cursor": False, "codex": False},
        "other_poisson_first": False,
    }


@pytest.mark.parametrize("world", ["everything installed", "no poisson-graph", "poisson-graph without its downstream package", "no mcp sdk", "mcp sdk 1.27.0"])
@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_16_ready_is_true_exactly_when_the_screen_ends_ready(box: Box, scene: str, world: str) -> None:
    given, fails = WORLDS[world]
    make, ready_here = SCENES[scene]
    box.world(**given)
    make(box)
    screen = box.doctor()
    document = box.doctor("--json")
    doc, _ = one_document(document.out)
    assert doc["ready"] is ends_ready(screen.out)
    # Ready: nothing failed, and a setup file was found and read as TOML.
    assert doc["ready"] is (ready_here and not fails)
    assert document.code == screen.code == (1 if fails else 0)


@pytest.mark.parametrize("scene", list(SCENES))
def test_f2_16_the_document_and_the_screen_say_the_same(box: Box, scene: str) -> None:
    SCENES[scene][0](box)
    screen = plain(box.doctor().out)
    doc = box.facts()
    assert value(screen, "poisson labs") == doc["poisson_labs"]
    assert value(screen, "python") == doc["python"]
    assert value(screen, "this folder") == doc["folder"]
    assert parts(value(screen, "poisson-graph"))[0] == doc["poisson_graph"]
    assert value(screen, "mcp sdk") == doc["mcp"]
    assert (GIT_NOT_FOUND in value(screen, "git")) is (doc["git"] is None)
    assert (value(screen, "poisson.toml") == NOT_FOUND_HERE) is (doc["poisson_toml"] == "not_found")
    assert (value(screen, "poisson.toml") == NOT_TOML) is (doc["poisson_toml"] == "unreadable")
    if doc["poisson_toml"] == "found":
        assert value(screen, "poisson.toml") == f"found · system {doc['system']}"
        assert (NO_REPO_NAME in value(screen, "this checkout")) is (doc["here"] is None)
        assert (value(screen, "accepted") == NOT_ACCEPTED) is (doc["accepted_at"] is None)
        assert (UNCHANGED in value(screen, "accepted")) is (doc["changed_since"] is False)
        assert (value(screen, "recorded runs") == NO_RUNS) is (doc["recorded_runs"] is False)
        for repo in doc["repos"]:
            assert repo["name"] in value(screen, "this checkout")
        agents = parts(value(screen, "coding agents"))
        assert [not part.endswith(": poisson not added here") for part in agents] == [doc["coding_agents"][c] for c in CLIENTS]


# --- F2.17 ----------------------------------------------------------------------------------------


def other_poisson(box: Box, *, runs: bool = True) -> None:
    """Another package's `poisson`, in the box's PATH folder."""
    other = box.bin / "poisson"
    other.write_text("#!/bin/sh\necho another poisson\n", encoding="utf-8")
    other.chmod(0o755 if runs else 0o644)


def paths(*folders: Path) -> dict[str, str]:
    return {"PATH": os.pathsep.join(str(folder) for folder in folders)}


@pytest.mark.parametrize("path", ["the other alone", "the other first"])
def test_f2_17_when_another_poisson_comes_first_on_path_doctor_says_so_in_one_line(box: Box, path: str) -> None:
    box.setup()
    env = box.env
    without = box.doctor(form="script", env=paths(env.scripts, box.bin))
    assert without.code == 0 and box.facts(form="script", env=paths(env.scripts, box.bin))["other_poisson_first"] is False
    other_poisson(box)
    given = paths(box.bin) if path == "the other alone" else paths(box.bin, env.scripts)
    ran = box.doctor(form="script", env=given)
    assert ran.code == 0, ran.said
    added = [line for line in ran.lines if line not in without.lines]
    assert len(added) == 1, f"not one line more:\n{ran.out}"
    assert [line for line in without.lines if line not in ran.lines] == []
    assert str(box.root) not in ran.said, "the line holds a path"
    assert ran.lines[-1] == READY
    doc = box.facts(form="script", env=given)
    assert doc["other_poisson_first"] is True and doc["ready"] is True


@pytest.mark.parametrize(
    "path", ["this one first", "this one alone", "no poisson on PATH", "the other cannot be run"]
)
def test_f2_17_otherwise_it_does_not(box: Box, path: str) -> None:
    box.setup()
    env = box.env
    plain_run = box.doctor(form="script", env=paths(env.scripts, box.bin))
    if path == "this one first":
        other_poisson(box)
        given = paths(env.scripts, box.bin)
    elif path == "this one alone":
        given = paths(env.scripts, box.bin)
    elif path == "no poisson on PATH":
        given = paths(box.bin)
    else:
        other_poisson(box, runs=False)
        given = paths(box.bin, env.scripts)
    ran = box.doctor(form="script", env=given)
    assert (ran.code, ran.out, ran.err) == (plain_run.code, plain_run.out, plain_run.err)
    assert box.facts(form="script", env=given)["other_poisson_first"] is False


def test_f2_17_python_m_poisson_labs_says_the_same(box: Box) -> None:
    box.setup()
    other_poisson(box)
    given = paths(box.bin, box.env.scripts)
    script = box.doctor(form="script", env=given)
    module = box.doctor(form="module", env=given)
    assert (module.code, module.out, module.err) == (script.code, script.out, script.err)
    assert box.facts(form="module", env=given)["other_poisson_first"] is True
