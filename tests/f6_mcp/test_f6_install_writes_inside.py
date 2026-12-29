"""`poisson mcp install` writes only inside the project: the setup skill and the record of the
checkout as much as the coding agent's own file. Where one of them would not be inside it, install
is refused before anything is written, and says which part of the path it is about.
"""

from __future__ import annotations

import importlib
import importlib.resources
import os
from pathlib import Path

import pytest
from f6_support import CLIENTS, Box

SKILLS = {
    "claude-code": (".claude", "skills", "poisson-setup", "SKILL.md"),
    "codex": (".agents", "skills", "poisson-setup", "SKILL.md"),
    "cursor": (".cursor", "skills", "poisson-setup", "SKILL.md"),
}
RECORD = (".poisson", "lab")


def _skill() -> bytes:
    return (importlib.resources.files("poisson_labs.setup_skill") / "SKILL.md").read_bytes()


def _elsewhere(box: Box, parts: tuple[str, ...], held: bytes = b"another file\n") -> str:
    """The last of `parts` in the project is what stands outside it; the ones above are folders."""
    here = box.project.joinpath(*parts)
    here.parent.mkdir(parents=True, exist_ok=True)
    there = box.outside / "theirs"
    if parts[-1] == "SKILL.md":
        there.write_bytes(held)
    else:
        there.mkdir()
    os.symlink(there, here)
    return "/".join(parts)


@pytest.mark.parametrize("client", sorted(SKILLS))
@pytest.mark.parametrize("depth", [1, 2, 3, 4], ids=["first", "second", "third", "file"])
@pytest.mark.parametrize("more", [(), ("--repair",)], ids=["plain", "repair"])
def test_install_with_the_skill_writes_only_inside_the_project(
    box: Box, client: str, depth: int, more: tuple[str, ...]
) -> None:
    box.setup()
    box.client(client)
    shown = _elsewhere(box, SKILLS[client][:depth])
    before = box.picture()
    ran = box.install("--for", client, "--skill", *more)
    assert box.picture() == before, "something was written"
    assert ran.code == 1, ran.said
    assert ran.err.splitlines() == [f"no  {shown} leads out of this project, so nothing was written."]
    assert ran.out == ""
    assert box.calls("write_registration") == []


@pytest.mark.parametrize("client", sorted(SKILLS))
def test_the_skill_as_install_writes_it_counts_as_installed_only_inside_the_project(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    shown = _elsewhere(box, SKILLS[client], _skill())
    before = box.picture()
    ran = box.install("--for", client, "--skill")
    assert (ran.code, box.picture()) == (1, before), ran.said
    assert f"no  {shown} leads out of this project, so nothing was written." in ran.err


@pytest.mark.parametrize("client", sorted(SKILLS))
def test_an_agent_that_is_not_on_this_machine_changes_nothing_about_it(box: Box, client: str) -> None:
    box.setup()
    _elsewhere(box, SKILLS[client][:2])
    before = box.picture()
    ran = box.install("--for", client, "--skill")
    assert (ran.code, box.picture()) == (1, before), ran.said


@pytest.mark.parametrize("client", sorted(SKILLS))
def test_a_skills_folder_kept_elsewhere_in_the_same_project_is_written_to(box: Box, client: str) -> None:
    box.setup()
    box.client(client)
    shared = box.project / "shared" / "skills"
    shared.mkdir(parents=True)
    held = box.project.joinpath(*SKILLS[client][:2])
    held.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(shared, held)
    ran = box.install("--for", client, "--skill")
    assert ran.code == 0, ran.said
    assert (shared / "poisson-setup" / "SKILL.md").read_bytes() == _skill()
    assert box.config(client).is_file()


@pytest.mark.parametrize("client", sorted(SKILLS))
def test_the_skills_writer_itself_writes_only_inside_the_project(box: Box, client: str) -> None:
    skill = importlib.import_module("poisson_labs.setup_skill")
    _elsewhere(box, SKILLS[client][:3])
    before = box.picture()
    with pytest.raises(OSError):
        skill.write(box.project, client)
    assert box.picture() == before


@pytest.mark.parametrize("options", [("--for", "claude-code"), ("--for", "cursor"), ("--accept",), ("--here", "cs-agents")],
                         ids=["claude-code", "cursor", "accept", "here"])
@pytest.mark.parametrize("depth", [1, 2], ids=["first", "second"])
def test_the_checkouts_record_is_written_only_inside_the_project(box: Box, depth: int, options: tuple[str, ...]) -> None:
    box.setup()
    for client in CLIENTS:
        box.client(client)
    shown = _elsewhere(box, RECORD[:depth])
    before = box.picture()
    ran = box.install(*options, fake=False)
    assert box.picture() == before, "something was written"
    assert ran.code == 1, ran.said
    assert ran.err.splitlines() == [f"no  {shown} leads out of this project, so nothing was written."]


def test_a_project_named_by_another_path_to_it_is_installed_into(box: Box) -> None:
    """`--dir` may name the project by a path that is not its own: what is written is inside it."""
    box.setup()
    box.client("claude-code")
    other = box.tmp / "by-another-name"
    os.symlink(box.project, other)
    ran = box.install("--for", "claude-code", "--skill", "--dir", str(other), cwd=box.root, fake=False)
    assert ran.code == 0, ran.said
    assert Path(box.project, *SKILLS["claude-code"]).read_bytes() == _skill()
    assert (box.project / ".poisson" / "lab" / "registration.json").is_file()
