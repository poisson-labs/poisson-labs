"""The README's section on the pull request check, and what it says alike with setup."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import f10_support as s
import f10_text as t

README = s.REPO / "README.md"
FLOOR = re.compile(r"git (2\.\d+) or later")


def section(title: str) -> str:
    """One `##` section of the README, on one line."""
    parts = re.split(r"^## ", README.read_text(encoding="utf-8"), flags=re.M)
    found = [part for part in parts if part.splitlines()[0] == title]
    assert len(found) == 1, f"the README has {len(found)} sections named {title!r}"
    return " ".join(found[0].split())


@pytest.mark.unit
def test_the_readme_has_a_section_on_the_pull_request_check() -> None:
    held = section("Checking a pull request")
    for must in ("poisson github setup", "`poisson github run`", "poisson open", t.WORKFLOW_PATH, "self-hosted", "PATH", t.BASELINE_COMMAND,
                 "branch rule", "poisson / ", "Require approval for all external contributors"):
        assert must in held, f"the section does not name {must!r}"


@pytest.mark.workflow
def test_the_readme_and_setup_give_one_git_floor(tmp_path: Path) -> None:
    """The written workflow makes a full clone, which needs git 2.24. A partial clone needs 2.44."""
    setup = " ".join(s.setup(s.checkout_for_setup(tmp_path)).out.split(t.WRITE_IT)[-1].split())
    needs = section("What it needs")
    for said in (setup, needs):
        assert FLOOR.findall(said) == ["2.24", "2.44"], said
        assert re.search(r"git 2\.44 or later[^.]{0,40}partial clone", said), said
    assert "pull request check" in needs


@pytest.mark.unit
def test_removing_the_lab_names_the_entry_in_the_coding_agents_config() -> None:
    held = section("Removing it")
    from poisson_labs import mcp_install

    assert f"`{mcp_install.SERVER}` entry" in held
    for client in mcp_install.CLIENTS.values():
        assert f"`{client.shown}`" in held, f"the README does not say where {client.name}'s entry is"
