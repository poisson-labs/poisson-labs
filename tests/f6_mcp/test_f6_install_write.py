"""How `poisson mcp install` writes a client's file beside other programs that write there too.

A file that is made while the install runs is left alone, no file of another program's is
removed, and a number that JSON's reader cannot give back as it was written is never written
again.
"""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
from typing import Any

import pytest
from f6_support import JSON_CLIENTS, Box, entry

THEIRS = '{"mcpServers": {"theirs": {"command": "theirs"}}}\n'


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with Claude Code on the machine, for an install run in this process."""
    top, home = tmp_path / "project", tmp_path / "home"
    (top / ".git").mkdir(parents=True)
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(top)
    return top


def before_the_write(monkeypatch: pytest.MonkeyPatch, act: Any) -> None:
    """Have `act` run after the install has decided what to write and before it writes."""
    from poisson_labs import mcp_install

    write = mcp_install._write

    def later(plan: Any) -> None:
        act(plan)
        write(plan)

    monkeypatch.setattr(mcp_install, "_write", later)


def no_such_rename(monkeypatch: pytest.MonkeyPatch) -> None:
    """A disk, or a system, that has no rename which fails where a file is."""
    from poisson_labs import mcp_install

    def refused(source: str, target: str) -> None:
        raise OSError(errno.ENOTSUP, "not supported")

    monkeypatch.setattr(mcp_install, "_rename_new", refused)


@pytest.mark.parametrize("disk", ["renames", "cannot"])
@pytest.mark.parametrize("what", ["a file", "a link to nothing"])
def test_a_file_that_appears_while_install_runs_is_left_as_it_is(project: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 capsys: pytest.CaptureFixture[str], what: str, disk: str) -> None:
    from poisson_labs import mcp_install

    file = project / ".mcp.json"
    before_the_write(monkeypatch, lambda plan: file.write_text(THEIRS) if what == "a file" else file.symlink_to("nowhere.json"))
    if disk == "cannot":
        no_such_rename(monkeypatch)
    assert mcp_install.main(["--for", "claude-code"]) == 1
    said = capsys.readouterr()
    assert said.out == "" and said.err.startswith("no  .mcp.json appeared while this ran, so it was left as it is.")
    if what == "a file":
        assert file.read_text(encoding="utf-8") == THEIRS
    else:
        assert os.readlink(file) == "nowhere.json" and not (project / "nowhere.json").exists()
    assert {one.name for one in project.iterdir()} == {".git", ".mcp.json"}


def test_a_new_file_is_whole_where_the_disk_has_no_such_rename(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs import mcp_install

    no_such_rename(monkeypatch)
    assert mcp_install.main(["--for", "claude-code"]) == 0
    assert json.loads((project / ".mcp.json").read_text(encoding="utf-8")) == {"mcpServers": {"poisson": entry("claude-code")}}
    assert {one.name for one in project.iterdir()} == {".git", ".mcp.json"}


@pytest.mark.parametrize("there", [False, True], ids=["a_new_file", "a_file_that_is_there"])
def test_a_temporary_file_install_did_not_make_is_not_removed(project: Path, monkeypatch: pytest.MonkeyPatch,
                                                              capsys: pytest.CaptureFixture[str], there: bool) -> None:
    from poisson_labs import mcp_install

    file, other = project / ".mcp.json", project / f"..mcp.json.{os.getpid()}.tmp"
    if there:
        file.write_text(THEIRS, encoding="utf-8")
    other.write_text("another program's", encoding="utf-8")
    assert mcp_install.main(["--for", "claude-code"]) == 1
    assert capsys.readouterr().err == "no  .mcp.json could not be written. it is as it was.\n"
    assert other.read_text(encoding="utf-8") == "another program's"
    assert (file.read_text(encoding="utf-8") == THEIRS) if there else not file.exists()


@pytest.mark.parametrize("client", JSON_CLIENTS)
@pytest.mark.parametrize("number", ["0.1234567890123456789", "12345678901234567.5", "1e-400", "1e99999999999999999999"])
def test_a_number_that_cannot_be_written_back_as_it_was_is_refused_with_the_entry(box: Box, client: str, number: str) -> None:
    box.setup()
    box.client(client)
    config = box.config(client)
    config.parent.mkdir(parents=True, exist_ok=True)
    held = f'{{"limit": [{number}], "mcpServers": {{}}}}'
    config.write_text(held, encoding="utf-8")
    ran = box.install("--for", client)
    assert ran.code == 1 and config.read_text(encoding="utf-8") == held
    assert number not in ran.said
    shown = ran.said[ran.said.index("{"):]
    assert json.loads(shown) == {"mcpServers": {"poisson": entry(client)}}


@pytest.mark.parametrize("number", ["0.1", "1.50", "1e5", "-0.0", "123456789012345678901234567890", "2.5E-3"])
def test_a_number_that_can_be_is_kept_and_the_server_added(box: Box, number: str) -> None:
    from decimal import Decimal

    box.setup()
    box.client("claude-code")
    config = box.config("claude-code")
    config.write_text(f'{{"limit": {number}}}', encoding="utf-8")
    ran = box.install("--for", "claude-code")
    assert ran.code == 0, ran.said
    now = json.loads(config.read_text(encoding="utf-8"), parse_float=Decimal, parse_int=Decimal)
    assert now["limit"] == Decimal(number) and now["mcpServers"] == {"poisson": entry("claude-code")}
