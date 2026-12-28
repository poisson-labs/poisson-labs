"""F1.15 to F1.19: what every later release is held to. These tests stay as they are from one
release to the next.

These read the built wheel whatever its version is. The records under `records/0.1.0a1/` are
what 0.1.0a1 writes: a later release is run against them unchanged.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

import f1_support as s
from f1_support import Lab

ASK = {"ask": "node", "node": "billing"}
RECORDS = s.records("0.1.0a1")


# --- F1.15 ----------------------------------------------------------------------------------------


def test_f1_15_the_requirements_hold_every_name_of_every_release_before(lab: Lab) -> None:
    built = lab.wheel
    for release in s.releases()["releases"]:
        if Version(release["version"]) <= Version(built.version):
            missing = s.canonical(release["requires"]) - built.requirement_names
            assert not missing, f"{release['version']} required {sorted(missing)}; {built.version} does not"


def test_f1_15_poisson_graph_is_always_among_them(lab: Lab) -> None:
    """The change library's distribution is `poisson-graph`, and it is the one always among the
    requirements."""
    assert s.UPSTREAM == "poisson-graph"
    assert s.UPSTREAM in lab.wheel.requirement_names


def test_f1_15_the_requirements_hold_stage_1s(lab: Lab) -> None:
    assert s.STAGE_1 <= lab.wheel.requirement_names


def test_f1_15_this_release_has_its_row_in_the_list_of_releases(lab: Lab) -> None:
    rows = {row["version"]: s.canonical(row["requires"]) for row in s.releases()["releases"]}
    assert lab.wheel.version in rows, "add this release's row to f1_releases.json"
    # `next` is what the source has gained since that release: the next release's row holds the
    # names and empties the list.
    gained = s.canonical(s.releases()["next"])
    assert not gained & rows[lab.wheel.version], "a name of `next` is in this release's row already: empty the list"
    assert rows[lab.wheel.version] | gained == lab.wheel.requirement_names


def test_f1_15_the_list_of_releases_only_grows() -> None:
    rows = s.releases()["releases"]
    # 0.1.0a1 was never uploaded, so its row is this release's: the release that is uploaded
    # first requires these twelve, `poisson-graph`, the demo's wheel and the four tools among them.
    assert rows[0] == {"version": "0.1.0a1", "requires": [
        "httpx", "mcp", "openai", "opentelemetry-api", "opentelemetry-sdk", "poisson-break", "poisson-graph", "poisson-labs-demo",
        "poisson-prove", "poisson-tasks", "poisson-trace", "requests",
    ]}  # fmt: skip
    versions = [Version(row["version"]) for row in rows]
    assert versions == sorted(set(versions))
    for before, after in zip(rows, rows[1:]):
        assert s.canonical(before["requires"]) <= s.canonical(after["requires"]), after["version"]


# --- F1.16 ----------------------------------------------------------------------------------------


def test_f1_16_no_requirement_carries_an_upper_bound_but_those_on_the_list(lab: Lab) -> None:
    capped = [str(one) for one in lab.wheel.requires
              if s.has_upper_bound(one) and canonicalize_name(one.name) not in s.CAPPED | s.PINNED]  # fmt: skip
    assert capped == []
    pinned = [one for one in lab.wheel.requires if canonicalize_name(one.name) in s.PINNED]
    assert [[spec.operator for spec in one.specifier] for one in pinned] == [["=="]], [str(one) for one in pinned]


def test_f1_16_the_list_at_stage_1_is_mcp() -> None:
    assert s.CAPPED == {"mcp"}
    assert s.canonical(s.releases()["capped"]) == s.CAPPED


def test_f1_16_the_reading_sees_every_kind_of_upper_bound() -> None:
    # The check can fail.
    bounded = ["a<2", "a<=2", "a==1.0", "a~=1.4", "a===1.0", "a>=1,<2", "a @ https://example.invalid/a.whl"]
    free = ["a", "a>=1", "a>1", "a!=1.5", "a>=1,!=1.5"]
    assert all(s.has_upper_bound(Requirement(one)) for one in bounded)
    assert not any(s.has_upper_bound(Requirement(one)) for one in free)


# --- F1.17 ----------------------------------------------------------------------------------------


def test_f1_17_the_console_scripts_are_exactly_poisson(lab: Lab) -> None:
    assert list(lab.wheel.entry_points.get("console_scripts", {})) == [s.SCRIPT]
    assert "gui_scripts" not in lab.wheel.entry_points


def test_f1_17_poisson_keeps_its_entry_point(lab: Lab) -> None:
    assert lab.wheel.entry_points["console_scripts"][s.SCRIPT] == s.ENTRY_POINT


# --- F1.18: the upgrade ---------------------------------------------------------------------------


def test_f1_18_installed_over_the_previous_release_pip_check_is_clean(lab: Lab) -> None:
    env = lab.upgraded()
    assert env.versions()[s.NAME] == lab.wheel.version
    ran = env.pip("check")
    assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


def test_f1_18_after_the_upgrade_poisson_version_runs(lab: Lab) -> None:
    ran = lab.upgraded().poisson("version")
    assert (ran.code, ran.out, ran.err) == (0, f"{s.NAME} {lab.wheel.version}\n", ""), str(ran)


def test_f1_18_after_the_upgrade_poisson_doctor_runs(lab: Lab, tmp_path: Path) -> None:
    env = lab.upgraded()
    ran = env.poisson("doctor", cwd=tmp_path)
    assert ran.code == 0 and ran.out.strip() and "Traceback" not in ran.out + ran.err, str(ran)
    told = env.poisson("doctor", "--json", cwd=tmp_path)
    assert told.code == 0, str(told)
    document = json.loads(told.out)
    assert document["poisson_labs"] == lab.wheel.version
    assert document["poisson_graph"] is not None and document["mcp"] is not None


# --- F1.18: what 0.1.0a1 wrote --------------------------------------------------------------------


def _project(tmp_path: Path, case: str, *, setup: bool = True) -> tuple[Path, Path, Path]:
    top, elsewhere = tmp_path / "project", tmp_path / "elsewhere"
    elsewhere.mkdir()
    return top, elsewhere, s.lay_project(top, case, setup=setup)


def _ask(lab: Lab, case: str, top: Path, elsewhere: Path, config: Path) -> dict[str, Any]:
    cwd, more = s.started_as(case, top, elsewhere)
    return lab.serve(lab.upgraded(), config, top=top, cwd=cwd, ask=ASK, more=more)


def test_f1_18_the_fixtures_are_the_entries_stage_1_wrote() -> None:
    # Entry for entry: the plain word `poisson`, and `mcp`, `--dir`, `--setup`.
    below = ["--setup", "agent/poisson.toml"]
    wanted = {
        "claude-code": ["mcp"],
        "cursor": ["mcp", "--dir", "${workspaceFolder}"],
        "codex": ["mcp"],
        "claude-code, setup below the top": ["mcp", *below],
        "cursor, setup below the top": ["mcp", "--dir", "${workspaceFolder}", *below],
        "codex, setup below the top": ["mcp", *below],
    }
    assert set(wanted) == set(s.CONFIGS)
    for case, args in wanted.items():
        assert s.entry_of(RECORDS / s.CONFIGS[case][0]) == {"command": "poisson", "args": args}, case
    record = json.loads((RECORDS / "registration.json").read_text(encoding="utf-8"))
    assert list(record) == ["schema", "here", "repos", "setup_sha256", "accepted_at", "written_by"]
    assert record["schema"] == "poisson.lab.registration/1"
    assert record["written_by"] == "poisson-labs 0.1.0a1"
    assert (RECORDS / "lab.gitignore").read_bytes() == b"*\n"
    assert record["setup_sha256"] == hashlib.sha256((RECORDS / "poisson.toml").read_bytes()).hexdigest()


@pytest.mark.parametrize("case", list(s.CONFIGS))
def test_f1_18_poisson_mcp_starts_with_the_arguments_of_a_config_written_by_0_1_0a1(
    lab: Lab, tmp_path: Path, case: str
) -> None:
    top, elsewhere, config = _project(tmp_path, case)
    told = _ask(lab, case, top, elsewhere, config)
    assert told["name"] == "poisson"
    assert told["version"] == lab.wheel.version
    assert "downstream" in told["tools"]


@pytest.mark.parametrize("case", list(s.CONFIGS))
def test_f1_18_started_from_that_config_the_server_answers_for_that_project(
    lab: Lab, tmp_path: Path, case: str
) -> None:
    # `--dir` and `--setup` keep their meaning: the question is answered from the project's own
    # setup file, wherever the server was started.
    top, elsewhere, config = _project(tmp_path, case)
    told = _ask(lab, case, top, elsewhere, config)
    assert told["is_error"] is False
    assert told["structured"]["result"] == "answered", told["structured"]


@pytest.mark.parametrize("case", [case for case in s.CONFIGS if "below" not in case])
def test_f1_18_started_from_that_config_where_there_is_no_setup_file_it_says_so(
    lab: Lab, tmp_path: Path, case: str
) -> None:
    # The other half of the same meaning: the answer above came from the project, not from
    # somewhere the server happened to look.
    top, elsewhere, config = _project(tmp_path, case, setup=False)
    told = _ask(lab, case, top, elsewhere, config)
    assert told["structured"]["result"] == "not_here", told["structured"]
    assert told["structured"]["refusal"]["reason"] == "no_setup"


@pytest.mark.parametrize("case", [case for case in s.CONFIGS if "below" in case])
def test_f1_18_without_the_configs_setup_argument_that_setup_file_is_not_found(
    lab: Lab, tmp_path: Path, case: str
) -> None:
    top, elsewhere, config = _project(tmp_path, case)
    plain = top / "plain" / config.name
    plain.parent.mkdir()
    plain.write_bytes((RECORDS / s.CONFIGS[case.split(",")[0]][0]).read_bytes())
    cwd, more = s.started_as(case, top, elsewhere)
    told = lab.serve(lab.upgraded(), plain, top=top, cwd=cwd, ask=ASK, more=more)
    assert told["structured"]["result"] == "not_here", told["structured"]


def _read_back(lab: Lab, setup: Path) -> dict[str, Any] | None:
    ran = lab.upgraded().py(s.CHILDREN / "f1_read_record.py", setup)
    assert ran.code == 0, str(ran)
    read = json.loads(ran.out)
    assert read is None or isinstance(read, dict)
    return read


@pytest.mark.parametrize("case", ["claude-code", "claude-code, setup below the top"])
def test_f1_18_the_registration_written_by_0_1_0a1_is_read_back(lab: Lab, tmp_path: Path, case: str) -> None:
    top, _, _ = _project(tmp_path, case)
    read = _read_back(lab, top / s.CONFIGS[case][2])
    assert read is not None, "the record was not read"
    assert read["here"] == s.RECORD_HERE
    assert read["repos"] == s.RECORD_REPOS
    assert read["utc_offset_seconds"] == 0
    assert datetime.fromisoformat(read["accepted_at"]) == datetime(2026, 11, 20, 15, 4, tzinfo=timezone.utc)
    assert datetime.fromisoformat(read["accepted_at"]).utcoffset() == timedelta(0)
    assert read["setup_sha256"] == json.loads((RECORDS / "registration.json").read_text())["setup_sha256"]


def test_f1_18_poisson_doctor_reads_the_registration_back(lab: Lab, tmp_path: Path) -> None:
    top, _, _ = _project(tmp_path, "claude-code")
    ran = lab.upgraded().poisson("doctor", "--json", "--dir", str(top), cwd=tmp_path)
    assert ran.code == 0, str(ran)
    document = json.loads(ran.out)
    assert document["poisson_toml"] == "found" and document["system"] == s.RECORD_SYSTEM
    assert document["here"] == s.RECORD_HERE
    assert document["repos"] == [{"name": name, "folder_missing": True} for name in s.RECORD_REPOS]
    assert document["accepted_at"] == s.RECORD_ACCEPTED
    assert document["changed_since"] is False
    assert document["coding_agents"]["claude-code"] is True


def test_f1_18_reading_what_0_1_0a1_wrote_changes_none_of_it(lab: Lab, tmp_path: Path) -> None:
    # A later format is written only beside a reader for the old one: a release that reads
    # 0.1.0a1's files does not rewrite them.
    case = "cursor"
    top, elsewhere, config = _project(tmp_path, case)
    before = s.snapshot(top)
    _ask(lab, case, top, elsewhere, config)
    _read_back(lab, top / "poisson.toml")
    lab.upgraded().poisson("doctor", "--dir", str(top), cwd=tmp_path)
    assert s.snapshot(top) == before


# --- F1.18: the fixtures are what 0.1.0a1 writes --------------------------------------------------


def _install(lab: Lab, tmp_path: Path, client: str, *, below: bool) -> tuple[Path, Path, Any]:
    """Run 0.1.0a1's own `poisson mcp install` in a new project, as the fixtures' project is."""
    env = lab.pip_env()
    top = tmp_path / "project"
    setup = top / ("agent/poisson.toml" if below else "poisson.toml")
    setup.parent.mkdir(parents=True)
    (top / ".git").mkdir()
    setup.write_bytes((RECORDS / "poisson.toml").read_bytes())
    tools = tmp_path / "helpdesk-tools"
    tools.mkdir()
    for folder in (".claude", ".cursor", ".codex"):
        (env.home / folder).mkdir(exist_ok=True)
    ran = env.poisson("mcp", "install", "--for", client, "--here", s.RECORD_HERE,
                      "--repo", f"helpdesk-tools={tools}", cwd=setup.parent)  # fmt: skip
    assert ran.code == 0, str(ran)
    return top, setup, tools


CLIENTS = [(client, below) for client in ("claude-code", "cursor", "codex") for below in (False, True)]


@pytest.mark.parametrize(("client", "below"), CLIENTS)
def test_f1_18_0_1_0a1_writes_each_config_as_the_fixture_holds_it(
    lab: Lab, tmp_path: Path, client: str, below: bool
) -> None:
    if lab.wheel.version != "0.1.0a1":
        return  # a later release is held to reading the fixtures, above, not to writing them
    case = f"{client}, setup below the top" if below else client
    fixture, where, _ = s.CONFIGS[case]
    top, _, _ = _install(lab, tmp_path, client, below=below)
    written, frozen = top / where, RECORDS / fixture
    assert written.is_file(), f"install wrote no {where}"
    if client == "codex":
        assert tomllib.loads(written.read_text(encoding="utf-8")) == tomllib.loads(frozen.read_text(encoding="utf-8"))
    else:
        assert written.read_bytes() == frozen.read_bytes()


def test_f1_18_0_1_0a1_writes_the_registration_as_the_fixture_holds_it(lab: Lab, tmp_path: Path) -> None:
    if lab.wheel.version != "0.1.0a1":
        return
    top, setup, tools = _install(lab, tmp_path, "claude-code", below=False)
    lab_folder = top / ".poisson" / "lab"
    frozen = json.loads((RECORDS / "registration.json").read_text(encoding="utf-8"))
    written = json.loads((lab_folder / "registration.json").read_text(encoding="utf-8"))
    assert list(written) == list(frozen)
    assert {key: type(value) for key, value in written.items()} == {key: type(value) for key, value in frozen.items()}
    assert (written["schema"], written["here"], written["written_by"]) == (
        frozen["schema"], frozen["here"], frozen["written_by"])  # fmt: skip
    assert written["repos"] == {"helpdesk-tools": str(tools.resolve())}
    assert written["setup_sha256"] == frozen["setup_sha256"]
    at = datetime.fromisoformat(written["accepted_at"].replace("Z", "+00:00"))
    assert at.utcoffset() == timedelta(0)
    assert (lab_folder / ".gitignore").read_bytes() in (b"*", b"*\n")
    assert sorted(path.name for path in lab_folder.iterdir()) == [".gitignore", "registration.json"]


# --- F1.19 ----------------------------------------------------------------------------------------


def _added(lab: Lab) -> list[str]:
    return sorted(lab.wheel.requirement_names - s.STAGE_1)


def test_f1_19_every_requirement_resolves_at_the_versions_in_the_tested_with_table(lab: Lab) -> None:
    table = s.tested_with(lab.wheel.readme)
    pins = [f"{name}=={table[name]}" for name in sorted(lab.wheel.requirement_names)]
    env = s.venv(lab.folder("pinned"))
    ran = lab.install(env, lab.wheel.path, *pins)
    assert ran.code == 0, str(ran)
    held = env.versions()
    assert {name: Version(held[name]) for name in lab.wheel.requirement_names} == {
        name: Version(table[name]) for name in lab.wheel.requirement_names
    }
    check = env.pip("check")
    assert check.code == 0 and "No broken requirements found." in check.out, str(check)


def test_f1_19_a_requirement_added_after_stage_1_is_a_final_release(lab: Lab) -> None:
    held = lab.pip_env().versions()
    assert [f"{name} {held[name]}" for name in _added(lab) if not s.is_final(held[name])] == []


def test_f1_19_a_requirement_added_after_stage_1_supports_python_3_11_to_3_13(lab: Lab) -> None:
    env = lab.pip_env()
    assert [name for name in _added(lab) if not s.admits_every_python(env.requires_python(name))] == []


def test_f1_19_a_requirement_added_after_stage_1_is_required_whatever_the_python(lab: Lab) -> None:
    # But Tasks, with the one marker: it supports Python 3.11 to 3.13.
    conditional = [str(one) for one in lab.wheel.requires
                   if canonicalize_name(one.name) not in s.STAGE_1 and one.marker is not None
                   and not s.for_an_extra(one)
                   and not (canonicalize_name(one.name) in s.MARKED and str(one.marker) == s.MARKER)]  # fmt: skip
    assert conditional == []


def test_f1_19_the_reading_sees_a_pre_release_and_a_python_left_out() -> None:
    # The check can fail.
    assert s.is_final("1.0") and s.is_final("2.3.0.post1")
    assert not s.is_final("1.0rc1") and not s.is_final("1.0.dev3") and not s.is_final("0.1.0a1")
    assert s.admits_every_python(">=3.9") and s.admits_every_python(None) and s.admits_every_python(">=3.11")
    assert not s.admits_every_python(">=3.12") and not s.admits_every_python(">=3.9,<3.13")
