"""F2b.1 to F2b.8: what `doctor` and `poisson help` do beyond F2.1 to F2.21.

1. With no `poisson.toml`, `doctor` says not ready and points to the README's section that says
   what the file is.
2. `poisson help` prints what `poisson` alone prints.
3. A first word that begins with a hyphen is an unknown option: one line, exit 2.
4. `doctor` looks upward from a subfolder for `poisson.toml`.
5. A `poisson.toml` with no `[system].name`, or a coding agent's config that cannot be parsed,
   is not ready, with one line naming the file.
6. The words for four states: accepted and changed since, a runs file present, the MCP SDK
   missing or of another major version, and each `not ready` line.
7. The lab's record of the checkout: damaged, written by a newer version, read with or without
   the downstream layer.
8. The rest: the lines left out with no setup file, subfolders, and terminals.
"""

from __future__ import annotations

import pytest
from packaging.version import Version
from f2_support import (
    ACCEPTED_AT,
    BARS,
    CLIENTS,
    FORMS,
    NO_SUCH,
    NOT_READY,
    READY,
    SCENES,
    SETUP,
    Box,
    alone,
    last_line,
    lab_version,
    line_id,
    one_document,
    plain,
    unbuilt,
    value,
)

MARK = "F2MARK"
README_SECTION = "What it reads, and what it never does"


def not_ready(box: Box, *names: str, **how: object) -> str:
    """`doctor` answers, exits 0, ends `not ready` in one line holding each name, and its
    document says the same. Returns the screen."""
    ran = box.doctor(**how)
    assert ran.code == 0, ran.said
    last = last_line(ran.out)
    assert last.startswith(NOT_READY), last
    assert [line for line in ran.lines if line.startswith(NOT_READY)] == [last], "not one line"
    for name in names:
        assert name in last, f"the line does not name {name}: {last!r}"
    assert unbuilt(ran.said) == []
    assert MARK not in ran.said
    told = box.doctor("--json", **how)
    doc, _ = one_document(told.out)
    assert told.code == 0 and doc["ready"] is False
    return ran.out


# --- F2b.1: no setup file -------------------------------------------------------------------------


def test_f2b_1_with_no_setup_file_doctor_points_to_the_readmes_section(box: Box) -> None:
    screen = not_ready(box, "poisson.toml", "README", README_SECTION)
    assert value(screen, "poisson.toml") == "not found here"


def test_f2b_1_the_section_it_names_is_in_the_readme() -> None:
    from pathlib import Path

    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    assert f"## {README_SECTION}\n" in readme
    section = readme.split(f"## {README_SECTION}\n")[1].split("\n## ")[0]
    assert "poisson.toml" in section


# --- F2b.2: `poisson help` ------------------------------------------------------------------------


@pytest.mark.parametrize("form", FORMS)
def test_f2b_2_poisson_help_prints_what_poisson_alone_prints(box: Box, form: str) -> None:
    typed_alone = box.run(form=form)
    ran = box.run("help", form=form)
    assert (ran.code, ran.out, ran.err) == (typed_alone.code, typed_alone.out, typed_alone.err)
    assert ran.code == 0 and ran.out.splitlines() == alone()


def test_f2b_2_on_a_terminal_too(box: Box) -> None:
    ran = box.run("help", terminal=True)
    assert ran.code == 0, ran.said
    assert ran.out == box.run(terminal=True).out
    assert plain(ran.out.splitlines()[0]) == BARS


def test_f2b_2_help_does_nothing_else(box: Box) -> None:
    box.setup()
    before = box.picture()
    ran = box.run("help", env={"F2_NO_NETWORK": "1"})
    assert ran.code == 0, ran.said
    assert box.picture() == before
    assert box.programs() == [] and box.audit("network") == [] and box.audit("write") == []
    # `poisson_graph.downstream` is a package inside `poisson_graph`: the module or anything
    # under it, as `mcp` is.
    assert [m for m in box.modules() if any(m == p or m.startswith(p + ".") for p in ("mcp", "poisson_graph.downstream"))] == []


@pytest.mark.parametrize("line", [("help", "extra"), ("help", "doctor"), ("help", "--json"), ("help", "--bogus")], ids=line_id)
def test_f2b_2_help_takes_nothing_after_it(box: Box, line: tuple[str, ...]) -> None:
    ran = box.run(*line)
    assert (ran.code, ran.out) == (2, "")
    assert len(ran.err.splitlines()) == 1 and "Traceback" not in ran.err


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_f2b_2_help_after_help_is_the_help_of_poisson(box: Box, flag: str) -> None:
    ran = box.run("help", flag)
    assert (ran.code, ran.out, ran.err) == (0, box.run("--help").out, "")


# --- F2b.3: a first word that begins with a hyphen ------------------------------------------------

OPTIONS = [
    ("--bogus",),
    ("-x",),
    ("--yes",),
    ("--json",),
    ("--dir", "."),
    ("-",),
    ("--",),
    ("--UP",),
    ("---",),
    ("--bogus", "--help"),
    ("--bogus", "version"),
    ("-version",),
    ("--doctor",),
    ("--a b",),
    ("--" + "a" * 40,),
    ("--\x1b[31mred",),
]


@pytest.mark.parametrize("line", OPTIONS, ids=line_id)
def test_f2b_3_a_first_word_that_begins_with_a_hyphen_is_an_unknown_option(box: Box, line: tuple[str, ...]) -> None:
    box.setup()
    before = box.picture()
    ran = box.run(*line)
    assert (ran.code, ran.out) == (2, "")
    assert len(ran.err.splitlines()) == 1 and ran.err.endswith("\n")
    assert ran.err.startswith("poisson: ") and "option" in ran.err
    assert "command" not in ran.err.split(". the options are")[0], "it is answered as a command"
    assert ran.err.rstrip("\n").endswith("the options are: --help, -h, --version")
    assert "\x1b" not in ran.err and "Traceback" not in ran.err
    assert box.picture() == before and box.programs() == []


@pytest.mark.parametrize("word", ["--bogus", "-x", "--json", "--a-b-9", "--" + "a" * 30])
def test_f2b_3_the_option_typed_is_shown_when_it_is_plain(box: Box, word: str) -> None:
    assert box.run(word).err == f'poisson: no option "{word}" here. the options are: --help, -h, --version\n'


@pytest.mark.parametrize("word", ["-", "--", "--UP", "--a b", "--" + "a" * 31, "--naïve", "--\x1b[31mred", "--a=b", "--$HOME"])
def test_f2b_3_an_option_that_is_not_plain_is_not_shown(box: Box, word: str) -> None:
    assert box.run(word).err == "poisson: no such option. the options are: --help, -h, --version\n"


def test_f2b_3_a_word_that_only_holds_a_hyphen_is_still_a_word(box: Box) -> None:
    assert "no command" in box.run("a-b").err
    assert box.run("").err == NO_SUCH + "\n"


# --- F2b.4: `doctor` looks upward for `poisson.toml` ----------------------------------------------


def test_f2b_4_from_a_subfolder_doctor_finds_the_setup_file_above(box: Box) -> None:
    SCENES["installed"][0](box)
    below = box.project / "agent" / "tools"
    below.mkdir(parents=True)
    top = box.facts()
    before = box.picture()
    for how in ({"cwd": below}, {"cwd": box.outside}):
        args = () if how["cwd"] == below else ("--dir", str(below))
        ran = box.doctor(*args, **how)
        assert ran.code == 0, ran.said
        assert value(ran.out, "this folder") == "~/work/cs-agents/agent/tools"
        found = value(ran.out, "poisson.toml")
        assert found.startswith("found") and found.endswith(" · system cs-agents")
        assert "2 folders above" in found
        assert ran.lines[-1] == READY
        assert ran.said.count(str(box.root)) == 0, "a path of this machine is printed"
        assert unbuilt(ran.said) == []
        assert box.facts(*args, **how) == {**top, "folder": "~/work/cs-agents/agent/tools"}
    assert box.picture() == before


def test_f2b_4_one_folder_above(box: Box) -> None:
    box.setup()
    below = box.project / "agent"
    below.mkdir()
    assert value(box.doctor(cwd=below).out, "poisson.toml") == "found 1 folder above · system cs-agents"
    assert value(box.doctor().out, "poisson.toml") == "found · system cs-agents"


def test_f2b_4_a_broken_setup_file_above_is_said_the_same_way(box: Box) -> None:
    box.setup("[system\n")
    below = box.project / "agent"
    below.mkdir()
    screen = not_ready(box, "poisson.toml", cwd=below)
    assert value(screen, "poisson.toml") == "found 1 folder above, could not be read as TOML"


def test_f2b_4_the_nearest_setup_file_is_the_one(box: Box) -> None:
    box.setup()
    below = box.project / "services" / "pricing"
    below.mkdir(parents=True)
    (below.parent / "poisson.toml").write_text(SETUP.replace('name = "cs-agents"', 'name = "nearer"'), encoding="utf-8")
    assert box.facts(cwd=below)["system"] == "nearer"
    assert box.facts(cwd=below.parent)["system"] == "nearer"
    assert box.facts()["system"] == "cs-agents"


def test_f2b_4_it_does_not_look_above_the_checkouts_top(box: Box) -> None:
    # The downstream tool itself stops looking at the checkout's top: doctor must not call ready
    # a folder the tool will answer "no setup file" in.
    (box.project.parent / "poisson.toml").write_text(SETUP, encoding="utf-8")
    below = box.project / "agent"
    below.mkdir()
    for cwd in (box.project, below):
        assert box.facts(cwd=cwd)["poisson_toml"] == "not_found"


def test_f2b_4_in_no_checkout_only_the_folder_itself_is_looked_in(box: Box) -> None:
    loose = box.outside / "loose"
    (loose / "sub").mkdir(parents=True)
    (loose / "poisson.toml").write_text(SETUP, encoding="utf-8")
    assert box.facts(cwd=loose)["poisson_toml"] == "found"
    assert box.facts(cwd=loose / "sub")["poisson_toml"] == "not_found"


def test_f2b_4_with_and_without_f7_the_same_file_is_found(box: Box) -> None:
    SCENES["installed"][0](box)
    below = box.project / "agent" / "tools"
    below.mkdir(parents=True)
    with_f7 = box.facts(cwd=below)
    box.world(downstream=False)
    without = box.facts(cwd=below)
    assert without == {**with_f7, "downstream": False, "ready": False}


# --- F2b.5: a setup file or a coding agent's config that is not usable ----------------------------

NO_NAME = {
    "no [system] table": '[depends.a]\nkind = "agent"\n',
    "a [system] table with no name": f'[system]\nid = "{MARK}-id"\n',
    "an empty name": '[system]\nname = ""\n',
    "a name of spaces": '[system]\nname = "   "\n',
    "a name that is a number": "[system]\nname = 7\n",
    "a name that is a table": f'[system.name]\nfirst = "{MARK}"\n',
    "system is not a table": f'system = "{MARK}"\n',
    "a name holding a colour code": '[system]\nname = "\\u001b[31mred"\n',
    "an empty file": "",
}


@pytest.mark.parametrize("why", list(NO_NAME))
def test_f2b_5_a_setup_file_with_no_system_name_is_not_ready(box: Box, why: str) -> None:
    box.setup(NO_NAME[why])
    screen = not_ready(box, "poisson.toml", "[system].name")
    assert value(screen, "poisson.toml") == "found · no [system].name"
    assert "\x1b" not in screen
    doc = box.facts()
    assert (doc["poisson_toml"], doc["system"]) == ("found", None)


BROKEN_CONFIG = {
    "claude-code": ['{"mcpServers": {"poisson": ', f'["{MARK}"]', '{"mcpServers": "' + MARK + '"}', "\xff\xfe"],
    "cursor": ["{", f"{MARK} not json", '{"mcpServers": 3}', ""],
    "codex": ["[mcp_servers.poisson\n", f'{MARK} = \n', f'mcp_servers = "{MARK}"\n'],
}


@pytest.mark.parametrize("client", list(CLIENTS))
def test_f2b_5_a_coding_agents_config_that_cannot_be_parsed_is_not_ready(box: Box, client: str) -> None:
    name = CLIENTS[client][0]
    others = [c for c in CLIENTS if c != client]
    for text in BROKEN_CONFIG[client]:
        box.setup()
        for other in others:
            box.client(other)
        file = box.project / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode("latin-1") if text == "\xff\xfe" else text.encode("utf-8"))
        before = box.picture()
        screen = not_ready(box, name)
        agents = value(screen, "coding agents")
        assert f"{client}: could not be read ({name})" in agents
        for other in others:
            assert f"{other}: poisson added ({CLIENTS[other][0]})" in agents
        assert box.facts()["coding_agents"] == {client: False, **{other: True for other in others}}
        assert box.picture() == before


def test_f2b_5_a_config_that_is_a_folder_is_not_ready(box: Box) -> None:
    box.setup()
    (box.project / ".mcp.json").mkdir()
    not_ready(box, ".mcp.json")


def test_f2b_5_a_config_with_no_servers_at_all_is_just_not_installed(box: Box) -> None:
    box.setup()
    (box.project / ".mcp.json").write_text("{}\n", encoding="utf-8")
    (box.project / ".codex").mkdir()
    (box.project / ".codex" / "config.toml").write_text('model = "x"\n', encoding="utf-8")
    ran = box.doctor()
    assert ran.lines[-1] == READY
    assert box.facts()["coding_agents"] == {client: False for client in CLIENTS}


def test_f2b_5_one_line_names_the_first_thing_to_put_right(box: Box) -> None:
    box.setup("[system]\n")
    (box.project / ".mcp.json").write_text("{", encoding="utf-8")
    screen = not_ready(box, "poisson.toml")
    assert ".mcp.json" not in last_line(screen)
    assert "claude-code: could not be read (.mcp.json)" in value(screen, "coding agents")


# --- F2b.6: the words for four states -------------------------------------------------------------


def test_f2b_6_accepted_and_changed_since(box: Box) -> None:
    box.setup()
    box.register(accepted="changed")
    assert value(box.doctor().out, "accepted") == (
        "2026-11-20 15:04 UTC · poisson.toml has changed since · poisson mcp install --accept"
    )


def test_f2b_6_a_runs_file_present(box: Box) -> None:
    box.setup()
    box.runs()
    assert value(box.doctor().out, "recorded runs") == "found (.poisson/upstream/layer.json)"


@pytest.mark.parametrize("mcp,said", [(None, "not installed · poisson-labs needs version 2"), ("3.0.0", "3.0.0 · poisson-labs needs version 2"), ("1.27.0", "1.27.0 · poisson-labs needs version 2")])
def test_f2b_6_the_sdk_missing_or_of_another_major_version(box: Box, mcp: str | None, said: str) -> None:
    box.setup()
    box.world(mcp=mcp)
    ran = box.doctor()
    assert ran.code == 1 and value(ran.out, "mcp sdk") == said
    assert last_line(ran.out) == 'not ready  the mcp sdk at version 2 is needed. run: pip install "mcp>=2.3,<3"'


def test_f2b_6_the_not_ready_lines(box: Box) -> None:
    box.world(upstream=None)
    assert last_line(box.doctor().out) == (
        "not ready  poisson-graph with its downstream package is needed. "
        "run: pip install --upgrade poisson-graph"
    )
    box.world(downstream=False)
    assert "poisson-graph with its downstream package is needed" in last_line(box.doctor().out)
    box.world()
    assert last_line(box.doctor().out) == (
        "not ready  no poisson.toml here. run poisson look --demo to see the lab on a recorded demo, or poisson init to set this "
        f'repo up. the README\'s section "{README_SECTION}" says what it is'
    )
    box.setup("[system\n")
    assert last_line(box.doctor().out) == (
        "not ready  poisson.toml could not be read as TOML. put it right, then run poisson doctor again"
    )
    box.setup("[system]\n")
    assert last_line(box.doctor().out) == (
        "not ready  poisson.toml has no [system].name. add one, then run poisson doctor again"
    )
    box.setup()
    (box.project / ".mcp.json").write_text("{", encoding="utf-8")
    assert last_line(box.doctor().out) == (
        "not ready  .mcp.json could not be read. put it right, then run poisson doctor again"
    )


def test_f2b_6_a_missing_package_comes_before_the_folder(box: Box) -> None:
    box.world(upstream=None, mcp=None)
    ran = box.doctor()
    assert ran.code == 1 and "poisson-graph" in last_line(ran.out)


# --- F2b.7: the lab's record ----------------------------------------------------------------------

DAMAGED = {
    "not JSON": f"{MARK} is not JSON",
    "a list": "[]",
    "no schema": '{"here": "cs-agents", "repos": {}, "setup_sha256": null, "accepted_at": null}',
    "a here that is a number": '{"schema": "poisson.lab.registration/1", "here": 7, "repos": {}, "setup_sha256": null, "accepted_at": null}',
    "empty": "",
}


def damage(box: Box, text: str) -> None:
    box.setup()
    box.register()
    box.record_file.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("f7", ["through F7 as built", "with F7 not importable"])
@pytest.mark.parametrize("why", list(DAMAGED))
def test_f2b_7_a_record_that_cannot_be_read_is_not_ready_and_is_left_as_it_is(box: Box, why: str, f7: str) -> None:
    damage(box, DAMAGED[why])
    if f7 == "through F7 as built":
        box.as_built()
    else:
        box.world(downstream=False)
    before = box.picture()
    ran = box.doctor()
    assert ran.code == (0 if f7 == "through F7 as built" else 1), ran.said
    assert "Traceback" not in ran.err and MARK not in ran.said
    assert value(ran.out, "this checkout") == "the record could not be read (.poisson/lab/registration.json)"
    assert value(ran.out, "accepted") == "not known"
    if f7 == "through F7 as built":
        assert last_line(ran.out) == (
            "not ready  the record of this checkout could not be read. run: poisson mcp install --accept"
        )
    doc, _ = one_document(box.doctor("--json").out)
    assert doc["ready"] is False
    assert (doc["here"], doc["repos"], doc["accepted_at"], doc["changed_since"]) == (None, [], None, None)
    assert box.picture() == before


@pytest.mark.parametrize("f7", ["through F7 as built", "with F7 not importable"])
def test_f2b_7_a_record_of_a_newer_version_is_not_ready(box: Box, f7: str) -> None:
    damage(box, '{"schema": "poisson.lab.registration/2", "here": "cs-agents"}')
    if f7 == "through F7 as built":
        box.as_built()
    else:
        box.world(downstream=False)
    ran = box.doctor()
    assert value(ran.out, "this checkout") == "the record was written by a newer poisson-labs"
    if f7 == "through F7 as built":
        assert ran.code == 0, ran.said
        assert last_line(ran.out) == (
            "not ready  the record of this checkout was written by a newer poisson-labs. "
            f"run: pip install --upgrade{' --pre' if Version(lab_version()).is_prerelease else ''} poisson-labs"
        )
    assert one_document(box.doctor("--json").out)[0]["ready"] is False


def test_f2b_7_with_f7_not_importable_doctor_still_reads_the_record(box: Box) -> None:
    SCENES["installed"][0](box)
    whole = box.facts()
    box.world(downstream=False)
    ran = box.doctor()
    assert ran.code == 1 and "Traceback" not in ran.err
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service, pricing-service"
    assert box.facts() == {**whole, "downstream": False, "ready": False}
    box.world(upstream=None, mcp=None)
    assert box.facts() == {**whole, "poisson_graph": None, "downstream": False, "mcp": None, "ready": False}


def test_f2b_7_as_built_doctor_reads_the_record_through_f7(box: Box) -> None:
    """The real F7 and the real packages: the same facts as with the stand-in."""
    SCENES["installed"][0](box)
    made_up = box.facts()
    box.as_built()
    ran = box.doctor()
    assert ran.code == 0, ran.said
    assert ran.lines[-1] == READY
    real = box.facts()
    assert real["accepted_at"] == ACCEPTED_AT and real["downstream"] is True
    for key in ("poisson_graph", "mcp"):
        assert real.pop(key) is not None and made_up.pop(key)
    assert real == made_up
    assert "poisson_labs.downstream" in box.modules()


def test_f2b_7_the_checkouts_own_name_is_not_among_the_other_repos(box: Box) -> None:
    box.setup()
    box.register(repos={"cs-agents": box.project, "booking-service": box.repo("booking-service")})
    ran = box.doctor()
    assert value(ran.out, "this checkout") == "cs-agents · other repos here: booking-service"


# --- F2b.8: the rest ------------------------------------------------------------------------------


def test_f2b_8_with_no_setup_file_the_lines_about_it_are_left_out(box: Box) -> None:
    box.client("claude-code")
    screen = box.doctor().out
    labels = [line.split("  ")[0] for line in screen.splitlines() if line and not line.startswith(NOT_READY)]
    assert labels == ["poisson labs", "python", "poisson-graph", "mcp sdk", "git", "local server", "this folder", "poisson.toml", "coding agents"]
    assert "claude-code: poisson added (.mcp.json)" in value(screen, "coding agents")


def test_f2b_8_from_a_subfolder_the_coding_agents_config_is_the_checkouts(box: Box) -> None:
    box.client("cursor")
    below = box.project / "agent"
    below.mkdir()
    assert box.facts(cwd=below)["coding_agents"] == {"claude-code": False, "cursor": True, "codex": False}


def test_f2b_8_dir_may_be_written_with_an_equals_sign(box: Box) -> None:
    box.setup()
    here = box.doctor()
    there = box.doctor(f"--dir={box.project}", cwd=box.outside)
    assert (there.code, there.out, there.err) == (here.code, here.out, here.err)


@pytest.mark.parametrize(
    "line",
    [("doctor", "--dir", ".", "--dir", "."), ("doctor", "--dir="), ("doctor", "--json=1"), ("version", "--json=1"), ("--version", "--json")],
    ids=line_id,
)
def test_f2b_8_more_wrong_command_lines(box: Box, line: tuple[str, ...]) -> None:
    ran = box.run(*line)
    assert (ran.code, ran.out) == (2, "")
    assert len(ran.err.splitlines()) == 1 and ran.err.startswith("poisson")


def test_f2b_8_the_line_for_a_wrong_command_line_gives_the_usage(box: Box) -> None:
    assert box.run("doctor", "--bogus").err == (
        "poisson doctor: an argument was given that poisson doctor does not take. "
        "usage: poisson doctor [--json] [--dir FOLDER]\n"
    )
    assert box.run("version", "extra").err == (
        "poisson version: an argument was given that poisson version does not take. "
        "usage: poisson version [--json]\n"
    )


def test_f2b_8_a_git_that_prints_something_else_is_not_found(box: Box) -> None:
    box.setup()
    box.git(None, line="fatal: something else")
    ran = box.doctor()
    assert ran.code == 0 and value(ran.out, "git").startswith("not found")
    assert box.facts()["git"] is None


def test_f2b_8_into_a_terminal_that_is_not_utf_8_doctor_still_answers(box: Box) -> None:
    SCENES["installed"][0](box)
    ran = box.doctor(env={"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "LC_ALL": "C"})
    assert ran.code == 0, ran.said
    assert ran.lines[-1] == READY and "found ? system cs-agents" in ran.out
    alone_ran = box.run(env={"PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "LC_ALL": "C"})
    assert alone_ran.code == 0 and alone_ran.out.splitlines() == alone()


def test_f2b_8_an_empty_no_color_is_not_set(box: Box) -> None:
    ran = box.run(terminal=True, env={"NO_COLOR": ""})
    assert plain(ran.out.splitlines()[0]) == BARS


def test_f2b_8_the_bars_are_cobalt(box: Box) -> None:
    assert box.run(terminal=True).out.splitlines()[0] == f"\x1b[38;2;42;77;208m{BARS}\x1b[0m"
