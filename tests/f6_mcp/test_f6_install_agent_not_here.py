"""`poisson mcp install --skill` for a coding agent that is not on this machine writes no file."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILLS = {"claude-code": ".claude/skills/poisson-setup/SKILL.md", "codex": ".agents/skills/poisson-setup/SKILL.md",
          "cursor": ".cursor/skills/poisson-setup/SKILL.md"}


@pytest.mark.parametrize("theirs", [False, True], ids=["none-there", "one-there"])
@pytest.mark.parametrize("client", sorted(SKILLS))
def test_no_file_is_written_the_skill_included_and_its_place_is_said(tmp_path: Path, client: str, theirs: bool) -> None:
    home, project, tools = tmp_path / "home", tmp_path / "project", tmp_path / "bin"
    for one in (home, project / ".git", tools):
        one.mkdir(parents=True)
    if theirs:
        (project / SKILLS[client]).parent.mkdir(parents=True)
        (project / SKILLS[client]).write_text("theirs\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    env = {**os.environ, "HOME": str(home), "PATH": str(tools)}
    done = subprocess.run([sys.executable, "-m", "poisson_labs", "mcp", "install", "--for", client, "--skill"],
                          cwd=project, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    first = done.stdout.splitlines()[0]
    assert "was not found on this machine, so no file was written." in first
    assert first.endswith(f"in this repo, as below. the setup skill would go to {SKILLS[client]}.")
    assert "wrote the setup skill" not in done.stdout
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
