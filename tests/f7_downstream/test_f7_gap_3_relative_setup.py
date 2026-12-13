"""Gap 3: a relative setup path.

A relative setup path resolves against the folder the command runs in, and from there on it is
absolute: what `find_setup` returns, what DWN1 is given, what the `ran` line holds, and where
the record and the runs file are kept.

`answer` and `find_setup` are told the folder the command runs in: it is their `project`, and
the process's own current folder is never read for it (F7.3's rule for a file). The writers and
`read_registration` are given no project, so for them it is the process's current folder.

These tests sit beside the frozen tests. No frozen test is changed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

import f7_cases as cases
import f7_support as s
import f7_words as words
from f7_world import ACCEPTED, NOW, World, wide_world


def below(root: Path) -> tuple[World, Path]:
    """The wide system with its setup file at `config/poisson.toml`, registered and accepted."""
    world, others = wide_world(root)
    setup = world.home / "config" / "poisson.toml"
    setup.parent.mkdir()
    world.setup.rename(setup)
    written = s.lab().write_registration(str(setup), here="helpdesk", repos={k: str(v) for k, v in others.items()}, accept=True, now=ACCEPTED)
    assert isinstance(written, s.lab().Registration)
    return world, setup


# --- find_setup and answer: against the project folder ----------------------------------------------


@pytest.mark.parametrize("given", ["config/poisson.toml", "./config/poisson.toml", "agent/../config/poisson.toml"])
def test_f7_gap_3_find_setup_resolves_a_relative_path_against_the_project_folder(
    given: str, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, setup = below(root)
    for folder in (root, world.folder("billing-service")):
        monkeypatch.chdir(folder)
        found = s.lab().find_setup(project=str(world.home), setup=given)
        assert isinstance(found, Path)
        assert found == setup and found.is_absolute()
        assert ".." not in found.parts and "." not in found.parts


def test_f7_gap_3_a_relative_path_is_resolved_whether_or_not_it_names_a_file(root: Path) -> None:
    world, _ = wide_world(root)
    found = s.lab().find_setup(project=str(world.home), setup="nowhere/poisson.toml")
    assert found == world.home / "nowhere" / "poisson.toml"


def test_f7_gap_3_an_absolute_path_is_still_returned_as_given(root: Path) -> None:
    world, setup = below(root)
    assert s.lab().find_setup(project=str(root), setup=str(setup)) == setup
    assert s.lab().find_setup(project=str(root), setup=setup) == setup


def test_f7_gap_3_dwn1_and_the_ran_line_are_given_the_absolute_path(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, setup = below(root)
    lab = s.lab()
    absolute = s.answered(lab.answer(project=str(world.home), setup=str(setup), question=s.node("billing"), now=NOW))
    for folder in (root, world.folder("billing-service"), world.home / "config"):
        monkeypatch.chdir(folder)
        s.SPY.reset()
        relative = s.answered(lab.answer(project=str(world.home), setup="config/poisson.toml", question=s.node("billing"), now=NOW))
        (call,) = s.SPY.calls
        assert os.fspath(call["setup"]) == str(setup)
        assert call["home"] == "helpdesk" and call["as_of"] == ACCEPTED, "the record beside the setup file was not read"
        assert (relative.envelope, relative.ran) == (absolute.envelope, absolute.ran)
        assert s.options(relative.ran)["--setup"] == [str(setup)]
    assert s.run_ran(relative.ran, root) == (0, relative.envelope + "\n")


def test_f7_gap_3_the_runs_file_beside_a_relative_setup_path_is_the_one_passed(root: Path) -> None:
    world, setup = below(root)
    lab = s.lab()
    lab.write_runs(str(setup), core_changed_at=None, runs=s.run_facts("refund_request", 2, ["quote_refund"]))
    s.SPY.reset()
    s.answered(lab.answer(project=str(world.home), setup="config/poisson.toml", question=s.node("billing"), now=NOW))
    layer = setup.parent / ".poisson" / "upstream" / "layer.json"
    assert os.fspath(s.SPY.calls[-1]["layer"]) == str(layer)
    assert all(os.path.isabs(os.fspath(call["setup"])) for call in s.SPY.calls)


def test_f7_gap_3_a_project_folder_below_the_top_is_the_folder_it_resolves_against(root: Path) -> None:
    world, setup = below(root)
    lab = s.lab()
    assert lab.find_setup(project=str(world.home / "agent"), setup="../config/poisson.toml") == setup
    s.answered(lab.answer(project=str(world.home / "agent"), setup="../config/poisson.toml", question=s.node("billing"), now=NOW))
    assert os.fspath(s.SPY.calls[-1]["setup"]) == str(setup)


def test_f7_gap_3_a_relative_path_that_names_no_file_is_still_dwn1s_refusal(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A setup path that names no file is DWN1's `not_found` for a relative path too, and the
    path DWN1 is given is absolute."""
    world, _ = cases.registered(root)
    monkeypatch.chdir(world.folder("billing-service"))
    result = s.refused(s.lab().answer(project=str(world.home), setup="config/poisson.toml", question=s.node("billing"), now=NOW))
    assert (result.error, result.reason) == ("refused", "not_found")
    assert (result.sentence, result.next) == words.REFUSALS[("SetupError", "not_found")]
    assert os.fspath(s.SPY.calls[-1]["setup"]) == str(world.home / "config" / "poisson.toml")
    assert s.run_ran(result.ran, root) == (s.ran_code(3), "")


# --- the writers and read_registration: against the current folder ----------------------------------


def test_f7_gap_3_the_record_is_kept_beside_the_file_a_relative_path_names_from_the_current_folder(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, others = wide_world(root)
    lab = s.lab()
    monkeypatch.chdir(world.home)
    written = lab.write_registration("poisson.toml", here="helpdesk", repos={}, accept=True, now=ACCEPTED)
    assert isinstance(written, lab.Registration)
    assert world.record.is_file()
    assert written.setup_sha256 == s.sha256(world.setup)
    read = lab.read_registration("poisson.toml")
    assert isinstance(read, lab.Registration) and read.here == "helpdesk"
    monkeypatch.chdir(world.machine)
    assert lab.read_registration("poisson.toml") is None
    read = lab.read_registration("helpdesk/poisson.toml")
    assert isinstance(read, lab.Registration) and read.accepted_at == ACCEPTED
    assert not (world.machine / ".poisson").exists()


def test_f7_gap_3_the_runs_file_is_kept_beside_the_file_a_relative_path_names(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world, _ = wide_world(root)
    monkeypatch.chdir(world.machine)
    written = s.lab().write_runs("helpdesk/poisson.toml", core_changed_at=None, runs=s.run_facts("refund_request", 2, ["quote_refund"]))
    assert isinstance(written, str)
    assert world.runs_file.is_file()
    assert os.fspath(s.SPY.writes[-1]["path"]) == str(world.runs_file)
    assert not (world.machine / ".poisson").exists()


def test_f7_gap_3_a_relative_repo_folder_is_stored_absolute(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The sandbox's own first step: `--repo pricing-service=../pricing-service`."""
    world, others = wide_world(root)
    lab = s.lab()
    monkeypatch.chdir(world.home)
    written = lab.write_registration(
        "poisson.toml", here="helpdesk", repos={"billing-service": "../billing-service", "platform": Path("..") / "platform"}, accept=True, now=ACCEPTED
    )
    assert isinstance(written, lab.Registration)
    held = json.loads(world.record.read_text(encoding="utf-8"))["repos"]
    for name in ("billing-service", "platform"):
        assert os.path.isabs(held[name]) and held[name] == str(others[name])
        assert written.repos[name] == held[name]
    monkeypatch.chdir(root)
    s.answered(s.ask(world, s.working_tree()))
    assert {name: os.fspath(folder) for name, folder in s.SPY.calls[-1]["repos"].items()} == {
        "billing-service": str(others["billing-service"]),
        "platform": str(others["platform"]),
    }


def test_f7_gap_3_a_relative_repo_folder_that_is_not_there_from_the_current_folder_is_refused(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world, _ = wide_world(root)
    monkeypatch.chdir(root)
    result = s.refused(
        s.lab().write_registration(str(world.setup), here="helpdesk", repos={"billing-service": "../billing-service"}, accept=True, now=ACCEPTED)
    )
    assert (result.error, result.reason) == ("bad_request", "bad_value")
    assert result.sentence == words.fill(words.BAD_REQUEST["bad_value"], key="repos")
    assert not world.lab_folder.exists()


def test_f7_gap_3_no_function_takes_the_current_folder_for_a_project(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """F7.7 stands: a project folder that is not absolute is the caller's mistake, whatever the
    setup path is."""
    world, _ = cases.registered(root)
    monkeypatch.chdir(world.machine)
    for setup in (None, "poisson.toml", str(world.setup)):
        with pytest.raises((ValueError, TypeError)):
            s.lab().find_setup(project="helpdesk", setup=setup)
        with pytest.raises((ValueError, TypeError)):
            s.lab().answer(project="helpdesk", setup=setup, question=s.node("billing"), now=NOW)
    assert s.SPY.calls == []
