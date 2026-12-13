"""`poisson login` inside a team container, beside
`tests/f14_team/test_f14_needs.py::test_tc53_…`.

With `POISSON_TEAM` set the word `login` answers one fixed line and exit 2, whatever follows it,
and stores nothing. With it unset or empty the command line is as it was.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src"
LINE = "The team container is never signed in to Poisson Cloud."


def poisson(tmp: Path, *args: str, team: str | None) -> subprocess.CompletedProcess[str]:
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "POISSON_TEAM"}
    env.update({"HOME": str(home), "POISSON_LAB_HOME": str(tmp / "lab-home"), "XDG_STATE_HOME": str(tmp / "state"),
                "PYTHONPATH": os.pathsep.join([str(SRC), env.get("PYTHONPATH", "")]), "PYTHONDONTWRITEBYTECODE": "1"})
    if team is not None:
        env["POISSON_TEAM"] = team
    return subprocess.run([sys.executable, "-m", "poisson_labs", *args], env=env, cwd=str(tmp), capture_output=True, text=True,
                          timeout=60, stdin=subprocess.DEVNULL)


def files_under(tmp: Path) -> list[str]:
    return sorted(str(p.relative_to(tmp)) for p in tmp.rglob("*") if p.is_file())


@pytest.mark.parametrize("rest", [(), ("--help",), ("-h",), ("--token", "made-up"), ("status",), ("--json",)],
                         ids=["alone", "help", "h", "an-option", "a-word", "json"])
def test_n3_login_under_poisson_team_says_the_one_line_and_exits_2(tmp_path: Path, rest: tuple[str, ...]) -> None:
    done = poisson(tmp_path, "login", *rest, team="example-team")
    assert done.returncode == 2
    assert done.stderr == LINE + "\n", "the one line, on standard error, and nothing else"
    assert done.stdout == ""
    assert files_under(tmp_path) == [], "nothing is stored: no token, no state, no home folder"


@pytest.mark.parametrize("team", [None, ""], ids=["unset", "empty"])
def test_n3_login_with_no_team_is_as_it_was(tmp_path: Path, team: str | None) -> None:
    done = poisson(tmp_path, "login", team=team)
    assert done.returncode == 2
    assert done.stderr.startswith('poisson: no command "login" in this version.'), done.stderr
    assert LINE not in done.stderr + done.stdout


def test_n3_under_poisson_team_only_login_is_refused(tmp_path: Path) -> None:
    done = poisson(tmp_path, "version", team="example-team")
    assert done.returncode == 0 and LINE not in done.stdout + done.stderr
    done = poisson(tmp_path, "logout", team="example-team")
    assert done.stderr.startswith('poisson: no command "logout" in this version.')
