"""F1.8, F1.9 and F1.11, the pre-release rule, and the half of F1.12 that needs an install:
the built wheel installed into fresh environments of the running Python (lane I).

Run once under each of Python 3.11, 3.12 and 3.13. Requirements come from the index of
`POISSON_LABS_INDEX` and from nowhere else.
"""

from __future__ import annotations

import json
import sys

import pytest
from packaging.utils import canonicalize_name
from packaging.version import Version

import f1_support as s
from f1_support import Env, Lab

VERSION_LINE = f"{s.NAME} {s.VERSION}\n"


def _version_of(env: Env, name: str = s.NAME) -> str | None:
    return env.versions().get(canonicalize_name(name))


# --- F1.8 -----------------------------------------------------------------------------------------


def test_f1_8_the_running_python_is_3_11_3_12_or_3_13() -> None:
    assert f"{sys.version_info.major}.{sys.version_info.minor}" in s.PYTHONS


def test_f1_8_the_wheel_installs_into_a_fresh_environment(lab: Lab) -> None:
    env = lab.pip_env()
    assert _version_of(env) == s.VERSION
    ran = env.py("-c", "import sys; print(sys.version_info[:2] == tuple(map(int, sys.argv[1].split('.'))))",
                 f"{sys.version_info.major}.{sys.version_info.minor}")  # fmt: skip
    assert ran.out.strip() == "True", "the environment is not the running Python's"


def test_f1_8_poisson_graph_and_mcp_come_from_the_index(lab: Lab) -> None:
    held = lab.pip_env().versions()
    assert s.UPSTREAM in held and s.SDK in held
    assert s.wheel_requirement(lab.wheel, s.UPSTREAM).specifier.contains(held[s.UPSTREAM], prereleases=True)
    assert s.wheel_requirement(lab.wheel, s.SDK).specifier.contains(held[s.SDK], prereleases=True)
    assert Version(held[s.SDK]).major == 2
    assert Version(held[s.UPSTREAM]) >= Version("0.1.0")


def test_f1_8_nothing_is_built_at_install(lab: Lab) -> None:
    # The install was made with every sdist refused, and it went through.
    (install,) = [ran for ran in lab.pip_env().log if "install" in ran.args]
    assert ":all:" in install.args and install.code == 0
    said = install.out + install.err
    assert "Building wheel" not in said and "setup.py" not in said and "Preparing metadata" not in said


def test_f1_8_pip_check_reports_nothing_broken(lab: Lab) -> None:
    ran = lab.pip_env().pip("check")
    assert ran.code == 0, str(ran)
    assert "No broken requirements found." in ran.out


def test_f1_8_the_install_is_one_script_and_the_packages_own_files(lab: Lab) -> None:
    code = (
        "import importlib.metadata as m, json;"
        "d = m.distribution('poisson-labs');"
        "print(json.dumps([str(f) for f in d.files]))"
    )
    ran = lab.pip_env().py("-c", code)
    assert ran.code == 0, str(ran)
    files = json.loads(ran.out)
    outside = [name for name in files if not name.startswith((f"{s.PACKAGE}/", f"{lab.wheel.dist_info}/"))]
    assert [name.split("/")[-1] for name in outside] == [s.SCRIPT], outside


# --- F1.9 -----------------------------------------------------------------------------------------


def test_f1_9_poisson_version_prints_the_version(lab: Lab) -> None:
    ran = lab.pip_env().poisson("version")
    assert (ran.code, ran.out, ran.err) == (0, VERSION_LINE, ""), str(ran)


@pytest.mark.parametrize("other", s.OTHER_TOOLS)
def test_f1_9_the_environment_holds_no_other_tool(lab: Lab, other: str) -> None:
    assert canonicalize_name(other) not in lab.pip_env().versions()


def test_f1_9_the_only_poisson_distributions_are_the_lab_and_poisson_graph(lab: Lab) -> None:
    held = lab.pip_env().versions()
    # Sorted on both sides: the list was written in alphabetical order, which `poisson-labs`,
    # `poisson-upstream` was and `poisson-labs`, `poisson-graph` is not.
    # A one-install release holds the lab, the five tools and the demo.
    assert sorted(name for name in held if "poisson" in name) == sorted([s.NAME, s.UPSTREAM, *s.ONE_INSTALL])


def test_f1_9_the_environment_holds_no_script_but_poisson_and_its_requirements_own(lab: Lab) -> None:
    env = lab.pip_env()
    assert env.script.is_file()
    assert not (env.bin / "poisson-labs").exists() and not (env.bin / "poisson-local").exists()


# --- F1.11 ----------------------------------------------------------------------------------------


def test_f1_11_installed_with_pip_the_script_runs(lab: Lab) -> None:
    ran = lab.pip_env().poisson("version")
    assert (ran.code, ran.out) == (0, VERSION_LINE), str(ran)


def test_f1_11_installed_with_uv_the_script_runs(lab: Lab) -> None:
    env = lab.uv_env()
    assert _version_of(env) == s.VERSION
    ran = env.poisson("version")
    assert (ran.code, ran.out) == (0, VERSION_LINE), str(ran)


def test_f1_11_installed_as_a_uv_tool_the_script_runs(lab: Lab) -> None:
    tool = lab.uv_tool()
    assert tool.script.exists(), f"uv put no `poisson` in its tools' folder\n{tool.log[-1]}"
    ran = tool.poisson("version")
    assert (ran.code, ran.out) == (0, VERSION_LINE), str(ran)


def test_f1_11_as_a_uv_tool_poisson_is_found_on_path_with_no_environment_active(lab: Lab) -> None:
    # How a coding agent finds it.
    tool = lab.uv_tool()
    environ = tool.environ()
    assert "VIRTUAL_ENV" not in environ
    ran = s.run(["/bin/sh", "-c", "command -v poisson && poisson version"], env=environ, cwd=tool.home)
    assert ran.code == 0, str(ran)
    assert ran.out.splitlines() == [str(tool.script), VERSION_LINE.strip()]


def test_f1_11_as_a_uv_tool_the_one_command_is_poisson(lab: Lab) -> None:
    tool = lab.uv_tool()
    assert sorted(path.name for path in tool.bin.iterdir()) == [s.SCRIPT]


def test_f1_11_the_three_installs_are_of_the_same_wheel(lab: Lab) -> None:
    wheel = str(lab.wheel.path)
    for env in (lab.pip_env(), lab.uv_env(), lab.uv_tool()):
        assert any(wheel in ran.args for ran in env.log)


# --- the pre-release rule: F1.1's "a pre-release" -------------------------------------------------
#
# Every resolve here is asked of a local folder holding two files, a stand-in for the 0.0.1
# placeholder and the built wheel. Nothing asks PyPI. A pre-release is installed only when it is
# asked for; a final release is what a plain install takes.


def test_f1_1_a_plain_install_does_not_choose_the_pre_release_over_a_final_release(lab: Lab) -> None:
    plain = s.VERSION if s.is_final(lab.wheel.version) else s.PLACEHOLDER_VERSION
    assert lab.would_install(s.NAME) == plain


def test_f1_1_an_install_with_pre_chooses_the_pre_release(lab: Lab) -> None:
    assert lab.would_install("--pre", s.NAME) == s.VERSION


def test_f1_1_an_install_of_the_exact_version_chooses_the_pre_release(lab: Lab) -> None:
    assert lab.would_install(f"{s.NAME}=={s.VERSION}") == s.VERSION


def test_f1_1_a_plain_install_gives_the_placeholder_with_no_poisson_command(lab: Lab) -> None:
    env = s.venv(lab.folder("plain-install"))
    final = s.is_final(lab.wheel.version)
    # The folder holds the two files alone, so a final release's own requirements are not in it:
    # what is asked is which version the plain install takes, and whether `poisson` comes with it.
    ran = env.pip("install", "--no-index", "--find-links", lab.two_versions(), *(["--no-deps"] if final else []), s.NAME)
    assert ran.code == 0, str(ran)
    if final:
        # A final release: the plain install takes it, with its `poisson` command.
        assert _version_of(env) == s.VERSION
        assert env.script.exists()
        return
    assert _version_of(env) == s.PLACEHOLDER_VERSION
    assert not env.script.exists()


def test_f1_1_a_plain_uv_install_does_not_choose_the_pre_release_either(lab: Lab) -> None:
    tool, links = s.uv(), lab.two_versions()
    folder = lab.folder("plain-uv")
    env = Env(folder / "env", s.new_home(folder))
    made = s.run([tool, "venv", "--python", sys.executable, env.folder], env=env.environ(path_first=False))
    assert made.code == 0, str(made)
    final = s.is_final(lab.wheel.version)
    ran = s.run([tool, "pip", "install", "--python", env.python, "--no-index", "--find-links", links,
                 *(["--no-deps"] if final else []), s.NAME], env=env.environ(path_first=False))  # fmt: skip
    assert ran.code == 0, str(ran)
    if final:
        assert _version_of(env) == s.VERSION
        assert env.script.exists()
        return
    assert _version_of(env) == s.PLACEHOLDER_VERSION
    assert not env.script.exists()


# --- F1.12, the half that needs the install --------------------------------------------------------


def test_f1_12_the_tables_rows_equal_the_versions_the_install_test_ran_against(lab: Lab) -> None:
    table = s.tested_with(lab.wheel.readme)
    held = lab.pip_env().versions()
    for name in sorted(lab.wheel.requirement_names):
        assert name in table, f"the tested-with table has no row for {name}"
        assert Version(table[name]) == Version(held[name]), f"{name}: the table says {table[name]}, the install had {held[name]}"
    assert f"{sys.version_info.major}.{sys.version_info.minor}" in s.python_versions(table["Python"])
