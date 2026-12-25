"""The scripts CI's team image jobs lean on (`.github/lanes`): which changed paths start those
jobs on a pull request, and the bounded retry around an install from a package archive.

Nothing here needs Docker, a browser or the network.
"""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import f14_support as s
import pytest
from packaging.requirements import Requirement

LANES = s.REPO / ".github" / "lanes"
PATHS = LANES / "team_image_paths.py"
RETRY = LANES / "retry.sh"


def asked(*changed: str) -> list[str]:
    done = subprocess.run([sys.executable, str(PATHS)], input="".join(path + "\n" for path in changed), capture_output=True, text=True,
                          check=True, timeout=60)
    return done.stdout.splitlines()


@pytest.mark.parametrize("path", [
    "team/Dockerfile", "team/pins.toml", "team/src/poisson_team/gate.py", "team/image/make_image.py",
    "src/poisson_labs/__init__.py", "src/poisson_labs/server/_http.py", "src/poisson_labs/dashboard/core.js",
    "tests/f14_team/test_f14_image.py", "tests/contract/local_server.py", "tests/contract/standins/prove_cli.py",
    "contract-tests/src/poisson_contract_tests/fixture/__init__.py", "examples/team-sandbox/make_sandbox.py",
    "examples/downstream-sandbox/make_sandbox.py", ".github/workflows/ci.yml", ".github/lanes/tested_with.py",
    "pyproject.toml", "README.md", "LICENSE", "NOTICE",
])
def test_a_change_to_what_the_image_holds_or_its_lane_reads_starts_the_image_jobs(path: str) -> None:
    assert asked("CHANGELOG.md", path) == ["team image: yes", path]


@pytest.mark.parametrize("path", [
    "CHANGELOG.md", "CONTRIBUTING.md", "docs/for-agents.md", "tests/f9_setup/test_f9_read.py", "tests/f0_server/conftest.py",
    "tests/README.md", "team.md", "srcs/x.py", "docs/README.md", "tests/f14_team_notes/x.py", ".github/workflows/release.yml",
])
def test_a_change_to_anything_else_does_not(path: str) -> None:
    assert asked(path) == ["team image: no"]


def test_no_change_at_all_does_not() -> None:
    assert asked() == ["team image: no"]


def test_every_file_the_image_build_and_the_lane_read_is_one_that_starts_the_jobs() -> None:
    """The paths the image's builder and this folder's support name in the checkout: a new one
    must be added to the list, or a pull request that changes it would not run the image jobs."""
    read = [s.TEAM_ROOT, s.SRC, s.CONTRACT, s.HERE, s.REPO / "pyproject.toml", s.REPO / "README.md", s.REPO / "LICENSE",
            s.REPO / "NOTICE", s.REPO / "contract-tests" / "src" / "poisson_contract_tests" / "fixture",
            s.REPO / "examples" / "team-sandbox" / "make_sandbox.py", s.REPO / "examples" / "downstream-sandbox" / "make_sandbox.py",
            PATHS, RETRY, LANES / "tested_with.py", s.REPO / ".github" / "workflows" / "ci.yml"]
    files = []
    for path in read:
        assert path.exists(), f"{path} is named here and is not in the checkout"
        files += [p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts] if path.is_dir() else [path]
    names = [p.relative_to(s.REPO).as_posix() for p in files]
    assert asked(*names) == ["team image: yes", *names]


def retry(*words: str, wait: str = "0") -> subprocess.CompletedProcess[str]:
    return subprocess.run(["sh", str(RETRY), *words], capture_output=True, text=True, timeout=60, env={"PATH": "/usr/bin:/bin", "RETRY_WAIT_SECONDS": wait})


def test_a_command_that_passes_runs_once_and_nothing_is_said(tmp_path: Path) -> None:
    done = retry("3", "sh", "-c", f'echo ran >> "{tmp_path}/runs"')
    assert (done.returncode, done.stderr) == (0, "")
    assert (tmp_path / "runs").read_text().splitlines() == ["ran"]


def test_a_command_that_fails_twice_and_then_passes_is_run_three_times_and_each_failure_is_said(tmp_path: Path) -> None:
    script = f'echo ran >> "{tmp_path}/runs"; [ "$(wc -l < "{tmp_path}/runs")" -ge 3 ] || exit 100'
    done = retry("3", "sh", "-c", script)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "runs").read_text().splitlines() == ["ran"] * 3
    said = done.stderr.splitlines()
    assert len(said) == 2 and said[0].startswith("retry: attempt 1 of 3 failed with exit code 100; waiting 0 seconds, then again: sh -c ")
    assert said[1].startswith("retry: attempt 2 of 3 failed with exit code 100; ")


def test_a_command_that_never_passes_is_run_the_bounded_number_of_times_and_its_exit_code_is_kept(tmp_path: Path) -> None:
    done = retry("3", "sh", "-c", f'echo ran >> "{tmp_path}/runs"; exit 7')
    assert done.returncode == 7
    assert (tmp_path / "runs").read_text().splitlines() == ["ran"] * 3, "it ran more or fewer times than its bound"
    assert done.stderr.splitlines()[-1].startswith("retry: attempt 3 of 3 failed with exit code 7; no attempt is left: ")


def test_the_wait_grows_with_each_attempt(tmp_path: Path) -> None:
    done = retry("3", "sh", "-c", "exit 1", wait="1")
    assert [line.split("; ")[1] for line in done.stderr.splitlines()] == ["waiting 1 seconds, then again: sh -c exit 1", "waiting 2 seconds, then again: sh -c exit 1",
                                                                         "no attempt is left: sh -c exit 1"]


# ---------------------------------------------------------------- the floors lane's versions

@pytest.mark.parametrize("python", ["3.11", "3.12", "3.13", "3.14"])
def test_the_floors_lane_holds_each_requirement_to_one_version_on_each_python(python: str) -> None:
    """The distribution tests' folder is downloaded for the job's Python and for 3.14. A floor
    with no build for 3.14 would leave that folder with nothing to download, and the job with no
    test run: such a requirement is held there to a release at or above its floor."""
    done = subprocess.run([sys.executable, str(LANES / "tested_with.py"), "--floors"], capture_output=True, text=True, check=True)
    at = {"python_version": python, "python_full_version": f"{python}.0"}
    lines = [Requirement(line) for line in done.stdout.splitlines()]
    here = [one for one in lines if one.marker is None or one.marker.evaluate(at)]
    names = [one.name for one in here]
    assert len(names) == len(set(names)), names
    project = tomllib.loads((s.REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    wanted = {one.name: one for one in map(Requirement, project["dependencies"]) if one.marker is None or one.marker.evaluate(at)}
    assert set(names) == set(wanted)
    for one in here:
        (held,) = one.specifier
        assert held.operator == "==" and wanted[one.name].specifier.contains(held.version), (python, str(one))
    trace = next(one for one in here if one.name == "poisson-trace")
    assert str(trace.specifier) == ("==0.5.1" if python == "3.14" else "==0.4.0")
