"""F1.25 to F1.29 and F1.33: the one install's wheel installed into fresh environments from the
index (lane I).

Run once under each of Python 3.11, 3.12 and 3.13. F1.27 installs into a real Python 3.14 as
well, whichever Python runs the tests. Requirements come from `POISSON_LABS_INDEX` and from
nowhere else.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

import f1_one_install as s5
import f1_support as s
from f1_support import Env, Lab

INSTALLS = ("pip", "uv pip", "uv tool")


def the_env(lab: Lab, how: str) -> Env:
    return {"pip": lab.pip_env, "uv pip": lab.uv_env, "uv tool": lab.uv_tool}[how]()


def inside(lab: Lab, how: str) -> Env:
    """The environment the packages are in. For a uv tool that is the tool's own, not the folder
    its command is linked into."""
    env = the_env(lab, how)
    if how != "uv tool":
        return env
    tools = env.folder.parent / "tools" / s.NAME
    assert (tools / "bin" / "python").exists(), f"uv made no environment for the tool under {tools.parent}"
    return Env(tools, env.home)


pytest_plugins = ("f1_one_install_start",)

# --- F1.25 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_one_install_brings_all_thirteen(lab: Lab, how: str) -> None:
    held = inside(lab, how).versions()
    assert [name for name in s5.THIRTEEN if name not in held] == []
    assert held[s.NAME] == lab.wheel.version


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_each_is_at_a_version_its_bound_admits(lab: Lab, how: str) -> None:
    held = inside(lab, how).versions()
    for name, required in s5.plain_lines(lab.wheel).items():
        assert required.specifier.contains(held[name]), f"{name} {held[name]} does not meet {required}"


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_nothing_is_built_at_install(lab: Lab, how: str) -> None:
    env = the_env(lab, how)
    install = [ran for ran in env.log if "install" in ran.args][-1]
    said = install.out + install.err
    assert install.code == 0
    assert "Building wheel" not in said and "setup.py" not in said and "Preparing metadata" not in said and "Building " not in said


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_pip_check_is_clean(lab: Lab, how: str) -> None:
    env = inside(lab, how)
    if how == "pip":
        ran = env.pip("check")
    else:
        ran = s.run([s.uv(), "pip", "check", "--python", env.python], env=env.environ(path_first=False))
    assert ran.code == 0, str(ran)


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_each_tools_own_script_is_in_the_environment(lab: Lab, how: str) -> None:
    env = inside(lab, how)
    for script in s5.SCRIPTS.values():
        assert (env.bin / script).is_file(), f"{script} is not in the environment's script folder"


def test_f1_25_as_a_uv_tool_the_one_command_on_path_is_still_poisson(lab: Lab) -> None:
    assert sorted(path.name for path in lab.uv_tool().bin.iterdir()) == [s.SCRIPT]


@pytest.mark.parametrize("how", INSTALLS)
def test_f1_25_the_installed_versions_equal_the_tested_with_table(lab: Lab, how: str) -> None:
    # The versions installed equal `TESTED` and the README's table.
    held = inside(lab, how).versions()
    table = s5.tested(lab.wheel)
    assert {name: held[name] for name in s5.THIRTEEN} == {name: table[name] for name in s5.THIRTEEN}


# --- F1.26 ----------------------------------------------------------------------------------------


def test_f1_26_there_is_one_prove_and_one_trace(lab: Lab) -> None:
    env = lab.pip_env()
    code = ("import importlib.metadata as m, json;"
            "print(json.dumps(sorted(d.metadata['Name'].lower().replace('_', '-') for d in m.distributions())))")  # fmt: skip
    names = json.loads(env.py("-c", code).out)
    assert names.count(s5.PROVE) == 1 and names.count(s5.TRACE) == 1


@pytest.mark.parametrize("tool", s5.TOOLS)
def test_f1_26_each_tools_own_requirements_on_prove_and_trace_are_met(lab: Lab, tool: str) -> None:
    env = lab.pip_env()
    held = env.versions()
    for line in s5.requires_of(env, tool):
        required = Requirement(line)
        name = canonicalize_name(required.name)
        if name not in (s5.PROVE, s5.TRACE) or s.for_an_extra(required):
            continue
        if required.marker is not None and not required.marker.evaluate({"python_version": s5.running(), "extra": ""}):
            continue
        assert required.specifier.contains(held[name], prereleases=True), f"{tool} needs {line}; {held[name]} is installed"


# --- F1.27 ----------------------------------------------------------------------------------------


def on_3_14(lab: Lab, how: str) -> Env:
    """The lab installed by name, with `--pre`, into a real Python 3.14, from an index that also
    holds the release before this one."""

    def make() -> Env:
        python = s5.python_3_14()
        args = s5.with_the_lab(lab)
        folder = lab.folder(f"py314-{how.replace(' ', '-')}")
        if how == "pip":
            env = s5.venv_of(python, folder)
            done = env.pip("install", *args, "--only-binary", ":all:", "--pre", s.NAME)
        else:
            env = Env(folder / "env", s.new_home(folder))
            made = s.run([s.uv(), "venv", "--python", python, env.folder], env=env.environ(path_first=False))
            assert made.code == 0, str(made)
            done = s.run([s.uv(), "pip", "install", "--python", env.python, *args, "--only-binary", ":all:",
                          "--prerelease", "allow", s.NAME], env=env.environ(path_first=False))  # fmt: skip
        env.log.append(done)
        assert done.code == 0, f"the lab did not install on Python 3.14 with {how}\n{done}"
        return env

    return lab.once(f"py314-{how}", make)


@pytest.mark.parametrize("how", ["pip", "uv pip"])
def test_f1_27_on_3_14_it_is_this_release_that_installs(lab: Lab, how: str) -> None:
    held = on_3_14(lab, how).versions()
    assert held.get(s.NAME) == lab.wheel.version, f"on 3.14 the install went to {held.get(s.NAME)}"


@pytest.mark.parametrize("how", ["pip", "uv pip"])
def test_f1_27_on_3_14_tasks_is_left_out_and_the_rest_is_there(lab: Lab, how: str) -> None:
    held = on_3_14(lab, how).versions()
    assert [name for name in s5.MARKED if name in held] == []
    assert [name for name in s5.THIRTEEN if name not in s5.MARKED and name not in held] == []


def test_f1_27_the_index_holds_an_older_release_to_fall_back_to(lab: Lab) -> None:
    # Without one the test above could not fail the way an installer fails on 3.14: by falling
    # back to an older release. The older release installs on 3.14: its requirement on
    # Tasks does not apply there (the placeholder has none; every release since marks it).
    before = s.Wheel(lab.previous())
    assert Version(before.version) < Version(lab.wheel.version)
    on_3_14 = {"python_version": "3.14", "python_full_version": "3.14.0", "extra": ""}
    applies = [str(one) for one in before.requires
               if canonicalize_name(one.name) in s5.MARKED and (one.marker is None or one.marker.evaluate(on_3_14))]
    assert applies == []


def test_f1_27_the_environment_is_a_real_python_3_14(lab: Lab) -> None:
    ran = on_3_14(lab, "pip").py("-c", "import sys; print(sys.version_info[:2])")
    assert ran.out.strip() == "(3, 14)"


# --- F1.28 ----------------------------------------------------------------------------------------


def with_both_extras(lab: Lab) -> Env:
    def make() -> Env:
        wheel = lab.wheel.path
        env = s.venv(lab.folder("both-extras"))
        done = lab.install(env, f"{wheel}[anthropic,openai]")
        assert done.code == 0, f"the wheel did not install with both extras\n{done}"
        return env

    return lab.once("both-extras", make)


def test_f1_28_with_both_extras_the_two_packages_install_beside_the_thirteen(lab: Lab) -> None:
    held = with_both_extras(lab).versions()
    assert [name for name in (*s5.THIRTEEN, "anthropic", "openai") if name not in held] == []
    for extra in ("anthropic", "openai"):
        package, bound = s5.EXTRAS[extra]
        assert Requirement(f"{package}{bound}").specifier.contains(held[package]), f"{package} {held[package]}"


def test_f1_28_with_both_extras_pip_check_is_clean(lab: Lab) -> None:
    ran = with_both_extras(lab).pip("check")
    assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


def with_one_extra(lab: Lab, extra: str) -> Env:
    def make() -> Env:
        env = s.venv(lab.folder(f"extra-{extra}"))
        done = lab.install(env, f"{lab.wheel.path}[{extra}]")
        assert done.code == 0, f"the wheel did not install with [{extra}]\n{done}"
        return env

    return lab.once(f"extra-{extra}", make)


@pytest.mark.parametrize("extra", ["deepeval", "ragas"])
def test_f1_28_each_scorer_extra_installs_its_package_beside_the_thirteen(lab: Lab, extra: str) -> None:
    held = with_one_extra(lab, extra).versions()
    package, bound = s5.EXTRAS[extra]
    assert [name for name in (*s5.THIRTEEN, package) if name not in held] == []
    assert Requirement(f"{package}{bound}").specifier.contains(held[package]), f"{package} {held[package]}"
    other = "ragas" if extra == "deepeval" else "deepeval"
    assert other not in held and "anthropic" not in held, "an extra that was not asked for came too"


@pytest.mark.parametrize("extra", ["deepeval", "ragas"])
def test_f1_28_with_each_scorer_extra_pip_check_is_clean(lab: Lab, extra: str) -> None:
    ran = with_one_extra(lab, extra).pip("check")
    assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


# --- F1.29 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", s5.THIRTEEN)
def test_f1_29_each_of_the_thirteen_resolves_to_a_final_release(lab: Lab, name: str) -> None:
    held = lab.pip_env().versions()
    assert s5.final(held[name]), f"{name} resolved to {held[name]}"


@pytest.mark.parametrize("name", s5.THIRTEEN)
def test_f1_29_each_of_the_thirteen_supports_python_3_11_to_3_13(lab: Lab, name: str) -> None:
    assert s.admits_every_python(lab.pip_env().requires_python(name)), name


def chosen_from_the_index(lab: Lab, name: str) -> str:
    """The version the installer takes for a bare name from the index, pre-releases not asked
    for. An installer takes a pre-release then only when the name has no final release there."""

    def make() -> str:
        into = lab.folder(f"chosen-{name}")
        done = lab.bare().pip("download", *s.index_args(), "--only-binary", ":all:", "--no-deps", "--dest", into, name)
        assert done.code == 0, f"the index gave nothing for {name}\n{done}"
        (got,) = sorted(into.glob("*.whl"))
        return got.name.split("-")[1]

    return lab.once(f"chosen-{name}", make)


def test_f1_29_a_pre_release_is_installed_only_where_the_index_holds_no_final_release(lab: Lab) -> None:
    # Which names may be a pre-release is read from the index and never from a list of names, so
    # a name that gains a final release is held to it from then on.
    held = lab.pip_env().versions()
    early = sorted(name for name, version in held.items() if not s.is_final(version) and name != s.NAME)
    wrong = [f"{name} {held[name]}: the index holds the final release {chosen}"
             for name in early if s.is_final(chosen := chosen_from_the_index(lab, name))]  # fmt: skip
    assert wrong == []


def test_f1_29_no_pre_release_is_one_of_the_thirteen(lab: Lab) -> None:
    held = lab.pip_env().versions()
    assert sorted(f"{name} {held[name]}" for name in s5.THIRTEEN if not s.is_final(held[name])) == []


def test_f1_29_the_reading_of_the_index_sees_a_name_with_a_final_release(lab: Lab) -> None:
    # The check can fail: for a name that has final releases the index answers with one.
    assert s.is_final(chosen_from_the_index(lab, s5.SDK))


def test_f1_29_the_running_python_is_3_11_3_12_or_3_13() -> None:
    assert s5.running() in s.PYTHONS, sys.version


# --- F1.33 ----------------------------------------------------------------------------------------


#: The release before each release, in the order of release.
BEFORE = {"0.1.0a1": "0.0.1", "0.1.0": "0.1.0a1", "0.1.1": "0.1.0", "0.1.2": "0.1.1", "0.1.3": "0.1.2", "0.1.4": "0.1.3", "0.1.5": "0.1.4", "0.1.6": "0.1.5"}
ONE_INSTALL = (*s5.TOOLS, s5.DEMO)


def test_f1_33_the_previous_release_is_the_one_before_this_in_the_order_of_release(lab: Lab) -> None:
    before = s.Wheel(lab.previous())
    assert lab.wheel.version in BEFORE, f"{lab.wheel.version} has no place in the order of release"
    assert before.version == BEFORE[lab.wheel.version], f"the previous release given is {before.version}"
    named = {canonicalize_name(one.name) for one in before.requires}
    if before.version == "0.0.1":
        # The placeholder: no command and no tool, so this install adds them.
        assert not named & set(ONE_INSTALL) and not before.entry_points.get("console_scripts")
    else:
        # 0.1.0a1 already brought them, so this install keeps them.
        assert set(ONE_INSTALL) <= named


def test_f1_33_over_the_previous_release_the_five_tools_and_the_demo_are_there(lab: Lab) -> None:
    # Added over the placeholder; kept, at or above their floors, over 0.1.0a1.
    held = lab.upgraded().versions()
    assert held[s.NAME] == lab.wheel.version
    assert [name for name in s5.THIRTEEN if name not in held] == []
    for name, required in s5.plain_lines(lab.wheel).items():
        assert required.specifier.contains(held[name]), f"{name} {held[name]} does not meet {required}"


def test_f1_33_over_the_previous_release_pip_check_is_clean(lab: Lab) -> None:
    ran = lab.upgraded().pip("check")
    assert ran.code == 0 and "No broken requirements found." in ran.out, str(ran)


def test_f1_33_after_the_upgrade_version_and_doctor_show_every_tool(lab: Lab, tmp_path_factory: pytest.TempPathFactory) -> None:
    env = lab.upgraded()
    empty = tmp_path_factory.mktemp("f1-33")
    told = env.poisson("version", "--json")
    assert told.code == 0, str(told)
    assert None not in json.loads(told.out).values()
    ran = env.poisson("doctor", "--json", cwd=empty)
    assert ran.code == 0, str(ran)
    document = json.loads(ran.out)
    # Tasks' tokenizer is fetched by its own command and by no install, so after an install its
    # entry says so. It is no failure, and every other tool is `ok`.
    states = {name: held["state"] for name, held in document["tools"].items()}
    assert states == {name: "not_set_up" if name == s5.TASKS else "ok" for name in s5.TOOLS}
    assert {name: held["ready"] for name, held in document["tools"].items()} == {name: name != s5.TASKS for name in s5.TOOLS}
    assert document["tools"][s5.TASKS]["next"] == "poisson tasks doctor --fix --yes"
    assert document["demo"]["state"] == "ok"
    assert ran.err == ""


RECORDS = s.records("0.1.0a1")
ASK = {"ask": "node", "node": "billing"}


@pytest.mark.parametrize("case", list(s.CONFIGS))
def test_f1_33_after_the_upgrade_poisson_mcp_answers_from_a_config_0_1_0a1_wrote(lab: Lab, tmp_path: Path, case: str) -> None:
    top, elsewhere = tmp_path / "project", tmp_path / "elsewhere"
    elsewhere.mkdir()
    config = s.lay_project(top, case)
    cwd, more = s.started_as(case, top, elsewhere)
    told = lab.serve(lab.upgraded(), config, top=top, cwd=cwd, ask=ASK, more=more)
    assert (told["name"], told["version"]) == ("poisson", lab.wheel.version)
    assert "downstream" in told["tools"]
    assert told["is_error"] is False and told["structured"]["result"] == "answered", told["structured"]


def test_f1_33_after_the_upgrade_the_registration_0_1_0a1_wrote_is_read_back(lab: Lab, tmp_path: Path) -> None:
    top = tmp_path / "project"
    s.lay_project(top, "claude-code")
    before = s.snapshot(top)
    ran = lab.upgraded().py(s.CHILDREN / "f1_read_record.py", top / s.CONFIGS["claude-code"][2])
    assert ran.code == 0, str(ran)
    read = json.loads(ran.out)
    wrote = json.loads((RECORDS / "registration.json").read_text(encoding="utf-8"))
    assert read is not None, "the record was not read"
    assert (read["here"], read["repos"], read["setup_sha256"]) == (s.RECORD_HERE, s.RECORD_REPOS, wrote["setup_sha256"])
    told = lab.upgraded().poisson("doctor", "--json", "--dir", str(top), cwd=tmp_path)
    assert told.code == 0, str(told)
    document = json.loads(told.out)
    assert (document["here"], document["accepted_at"], document["changed_since"]) == (s.RECORD_HERE, s.RECORD_ACCEPTED, False)
    assert s.snapshot(top) == before, "reading the records changed them"
