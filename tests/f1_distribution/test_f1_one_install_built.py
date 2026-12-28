"""F1.21 to F1.24 and F1.30 to F1.32: the one install's wheel and sdist, read as data (lane U).

What is fixed without a version is held here outright. What needs one of the letters in
`f1_versions.json` waits until that letter is filled in, and fails until then, saying which
letter.
"""

from __future__ import annotations

import ast
import json
import re
import sys

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

import f1_one_install as s5
import f1_support as s
from f1_support import Lab

LETTERS = "the letters in f1_versions.json, each filled in once that release is final on PyPI"

pytest_plugins = ("f1_one_install_start",)

# --- F1.21 ----------------------------------------------------------------------------------------


def test_f1_21_the_plain_install_requires_exactly_the_thirteen(lab: Lab) -> None:
    assert sorted(s5.plain_lines(lab.wheel)) == sorted(s5.THIRTEEN)
    assert len([one for one in lab.wheel.requires if not s.for_an_extra(one)]) == 13 == len(set(s5.THIRTEEN))


@pytest.mark.parametrize("name", list(s5.HARNESS))
def test_f1_21_each_harness_requirement_is_its_floor_and_nothing_else(lab: Lab, name: str) -> None:
    required = s5.plain_lines(lab.wheel)[name]
    assert s5.same_line(required, f"{name}{s5.HARNESS[name]}"), str(required)
    assert required.marker is None and not required.extras and required.url is None, str(required)


def test_f1_21_the_sdist_requires_the_same(lab: Lab) -> None:
    held = sorted(str(Requirement(line)) for line in lab.sdist.metadata.get_all("Requires-Dist") or [])
    assert held == sorted(str(one) for one in lab.wheel.requires)


@pytest.mark.parametrize("name", [s5.UPSTREAM, s5.PROVE, s5.TRACE, s5.TASKS, s5.BREAK])
def test_f1_21_each_tool_has_one_floor_and_nothing_else(lab: Lab, name: str) -> None:
    required = s5.plain_lines(lab.wheel)[name]
    assert [one.operator for one in required.specifier] == [">="], str(required)
    assert not required.extras and required.url is None, str(required)
    floor = next(iter(required.specifier)).version
    assert s.is_final(floor), f"{name}'s floor is not a final release: {floor}"


def test_f1_21_plain_tasks_and_plain_prove_never_an_extra_of_either(lab: Lab) -> None:
    # Each tool is asked for plain. An extra would bring that tool's own optional pins into every
    # install of the lab: Prove's `[agent]` pins openai (`>=2.20,<4` as released), and the lab pins
    # openai for itself.
    for required in lab.wheel.requires:
        assert not required.extras, f"an extra of a requirement is asked for: {required}"


def test_f1_21_mcp_keeps_its_bound(lab: Lab) -> None:
    assert s5.same_line(s5.plain_lines(lab.wheel)[s5.SDK], "mcp>=2.3,<3")


def test_f1_21_the_demo_is_one_exact_version(lab: Lab) -> None:
    required = s5.plain_lines(lab.wheel)[s5.DEMO]
    assert [one.operator for one in required.specifier] == ["=="], str(required)
    version = next(iter(required.specifier)).version
    assert "*" not in version and s.is_final(version), version
    assert required.marker is None and not required.extras and required.url is None


def test_f1_21_tasks_carries_the_marker_and_trace_does_not(lab: Lab) -> None:
    lines = s5.plain_lines(lab.wheel)
    for name in s5.MARKED:
        assert lines[name].marker is not None, f"{name} has no marker"
        assert str(lines[name].marker) == s5.MARKER, str(lines[name])
    assert s5.MARKED == (s5.TASKS,) and lines[s5.TRACE].marker is None, str(lines[s5.TRACE])


def test_f1_21_the_extras_are_exactly_anthropic_openai_deepeval_and_ragas(lab: Lab) -> None:
    for held in (lab.wheel.metadata, lab.sdist.metadata):
        assert sorted(held.get_all("Provides-Extra") or []) == ["anthropic", "deepeval", "openai", "ragas"]
    extra_lines = [one for one in lab.wheel.requires if s.for_an_extra(one)]
    assert len(extra_lines) == 4
    assert s5.EXTRAS == {"anthropic": ("anthropic", ">=2.14.0"), "openai": ("openai", ">=3.59.0"),
                         "deepeval": ("deepeval", ">=4.3"), "ragas": ("ragas", ">=0.4")}  # fmt: skip
    for extra, (package, bound) in s5.EXTRAS.items():
        found = [one for one in extra_lines if one.marker is not None and one.marker.evaluate({"extra": extra})]
        assert len(found) == 1 and s5.same_line(found[0], f'{package}{bound}; extra == "{extra}"'), [str(one) for one in found]


def test_f1_21_the_floors_the_spec_already_fixes(lab: Lab) -> None:
    # U is at least 0.1.0 and P at least 0.5.0.
    lines = s5.plain_lines(lab.wheel)
    for letter, least in s5.at_least().items():
        name = next(name for name, held in s5.LETTER_OF.items() if held == letter)
        floor = next(iter(lines[name].specifier)).version
        assert Version(floor) >= Version(least), f"{name}>={floor} is below {least}"


@pytest.mark.waits(LETTERS)
def test_f1_21_requires_dist_is_the_seventeen_lines_at_the_ruled_letters(lab: Lab) -> None:
    wanted = s5.wanted_lines()
    held = lab.wheel.requires
    assert len(wanted) == 17
    assert len(held) == 17, [str(one) for one in held]
    for line in wanted:
        assert any(s5.same_line(one, line) for one in held), f"the wheel does not require {line}"


@pytest.mark.waits(LETTERS)
def test_f1_21_the_version_is_the_ruled_letter(lab: Lab) -> None:
    assert lab.wheel.version == s5.letter("L")


# --- F1.22 ----------------------------------------------------------------------------------------


def test_f1_22_no_requirement_but_mcp_and_the_demo_has_an_upper_bound_or_a_pin(lab: Lab) -> None:
    bounded = sorted(canonicalize_name(one.name) for one in lab.wheel.requires if s.has_upper_bound(one))
    assert bounded == sorted([s5.SDK, s5.DEMO])
    assert [one.operator for one in s5.plain_lines(lab.wheel)[s5.DEMO].specifier] == ["=="]
    assert sorted(one.operator for one in s5.plain_lines(lab.wheel)[s5.SDK].specifier) == ["<", ">="]


def test_f1_22_no_marker_but_the_one_on_tasks(lab: Lab) -> None:
    marked = sorted(canonicalize_name(one.name) for one in lab.wheel.requires if one.marker is not None and not s.for_an_extra(one))
    assert marked == sorted(s5.MARKED)
    for one in lab.wheel.requires:
        if s.for_an_extra(one):
            assert re.fullmatch(r'extra == "(anthropic|openai|deepeval|ragas)"', str(one.marker)), str(one)


def test_f1_22_requires_python_and_the_classifiers_are_stage_1s(lab: Lab) -> None:
    # 3.14 is not claimed.
    assert SpecifierSet(lab.wheel.metadata["Requires-Python"]) == SpecifierSet(">=3.11")
    assert sorted(lab.wheel.metadata.get_all("Classifier") or []) == sorted(s.CLASSIFIERS)


# --- F1.23 ----------------------------------------------------------------------------------------

_NAMES = r"poisson[-_.](?:prove|trace|tasks|break|graph|labs[-_.]demo)"
#: A requirement written out: a tool's or the demo's name, an operator, a number.
_WRITTEN = re.compile(rf"({_NAMES})\s*(?:\[[^\]]*\])?\s*(>=|==|~=|<=|!=|<|>)\s*v?\d", re.IGNORECASE)


def _bounds(lab: Lab) -> dict[str, str]:
    """Each tool's floor and the demo's version, as the wheel's own metadata gives them."""
    return {name: next(iter(one.specifier)).version for name, one in s5.plain_lines(lab.wheel).items()
            if name != s5.SDK and name not in s5.HARNESS}


def _texts(lab: Lab) -> dict[str, str]:
    """Every file of the package that is text, and the README without its table."""
    texts = {}
    for name, raw in lab.wheel.files.items():
        if name.startswith(f"{s.PACKAGE}/") and name != f"{s.PACKAGE}/_tested.py":
            try:
                texts[name] = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
    texts["README"] = "\n".join(line for line in lab.wheel.readme.splitlines() if "|" not in line)
    texts["Summary"] = lab.wheel.summary
    return texts


def written_floors(texts: dict[str, str], bounds: dict[str, str]) -> list[str]:
    """Where a floor or the demo's version is written a second time: a requirement written out,
    or, in a Python file, a text that is exactly one of the bounds."""
    found = []
    values = set(bounds.values())
    for name, text in sorted(texts.items()):
        for hit in _WRITTEN.finditer(text):
            found.append(f"{name}: {hit.group(0)}")
        if not name.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.strip() in values:
                if name == f"{s.PACKAGE}/__init__.py":
                    continue  # the lab's own version
                found.append(f"{name}:{node.lineno}: the text {node.value!r}")
    return found


def test_f1_23_no_floor_is_written_a_second_time(lab: Lab) -> None:
    assert written_floors(_texts(lab), _bounds(lab)) == []


def test_f1_23_the_reading_sees_a_planted_floor() -> None:
    # The check can fail: a constant, a message and the README beyond its table.
    bounds = {s5.PROVE: "0.5.0", s5.DEMO: "0.1.0"}
    planted = {
        "poisson_labs/cli.py": 'PROVE_FLOOR = "0.5.0"\nNEXT = "run: pip install \\"poisson-prove>=0.6.0\\""\nOTHER = "1.0"\n',
        "poisson_labs/doctor.py": 'def f():\n    return "poisson-labs-demo==0.1.0"\n',
        "README": "Install it, then `pip install 'poisson_trace >= 0.1.0'`.",
        "poisson_labs/ok.py": 'A = "poisson-prove"\nB = "needs 0.5.0 or later"\nC = "mcp>=2.3,<3"\n',
    }
    found = written_floors(planted, bounds)
    assert [line.split(":")[0] for line in found] == ["README", "poisson_labs/cli.py", "poisson_labs/cli.py", "poisson_labs/doctor.py"]


def test_f1_23_the_floors_are_in_the_project_file(lab: Lab) -> None:
    import tomllib

    project = tomllib.loads(lab.sdist.inside()["pyproject.toml"].decode("utf-8"))["project"]
    assert "dependencies" not in project.get("dynamic", []), "the requirements are computed at the build"
    written = sorted(str(Requirement(line)) for line in project["dependencies"])
    assert written == sorted(str(one) for one in lab.wheel.requires if not s.for_an_extra(one))


# --- F1.24 ----------------------------------------------------------------------------------------


def test_f1_24_tested_holds_exactly_the_thirteen_anthropic_and_python(lab: Lab) -> None:
    table = s5.tested(lab.wheel)
    assert sorted(table) == sorted([*s5.ROWS, "python"])
    assert len(s5.ROWS) == 14 and "deepeval" not in table and "ragas" not in table


def test_f1_24_each_is_one_exact_version_and_python_is_the_three(lab: Lab) -> None:
    table = s5.tested(lab.wheel)
    for name in s5.ROWS:
        assert isinstance(table[name], str), name
        try:
            version = Version(table[name])
        except InvalidVersion:
            pytest.fail(f"TESTED[{name!r}] is not one exact version: {table[name]!r}")
        assert str(version) == table[name] and s5.final(table[name]), f"{name}: {table[name]}"
    assert tuple(table["python"]) == s.PYTHONS and isinstance(table["python"], tuple)


def test_f1_24_tested_is_plain_text_with_no_import(lab: Lab) -> None:
    source = lab.wheel.files[f"{s.PACKAGE}/_tested.py"].decode("utf-8")
    tree = ast.parse(source)
    assert not [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom, ast.Call))]
    assert lab.sdist.inside().get(f"src/{s.PACKAGE}/_tested.py", lab.sdist.inside().get(f"{s.PACKAGE}/_tested.py")) == source.encode()


def test_f1_24_every_tested_version_meets_its_bound(lab: Lab) -> None:
    table = s5.tested(lab.wheel)
    for one in lab.wheel.requires:
        name = canonicalize_name(one.name)
        if name in ("deepeval", "ragas"):
            continue  # the two scorer extras have no row
        assert one.specifier.contains(table[name], prereleases=True), f"TESTED[{name!r}] = {table[name]} does not meet {one}"
    demo = next(iter(s5.plain_lines(lab.wheel)[s5.DEMO].specifier)).version
    assert Version(table[s5.DEMO]) == Version(demo)


def test_f1_24_the_readmes_table_equals_tested_row_for_row(lab: Lab) -> None:
    table = s5.tested(lab.wheel)
    rows = s.table_rows(s.tested_section(lab.wheel.readme))
    assert [canonicalize_name(cells[0]) for cells in rows[:-1]] == list(s5.ROWS), "the rows are not the fourteen, in order"
    assert rows[-1][0].lower() == "python" and len(rows) == 15
    readme = s.tested_with(lab.wheel.readme)
    assert {name: readme[name] for name in s5.ROWS} == {name: table[name] for name in s5.ROWS}
    assert s.python_versions(readme["Python"]) == list(table["python"])


# --- F1.30 ----------------------------------------------------------------------------------------


def test_f1_30_importing_the_tested_table_loads_nothing_else(lab: Lab) -> None:
    env = {"PATH": "/usr/bin:/bin", "HOME": str(s.new_home(lab.folder("probe-tested")))}
    done = s.run([sys.executable, "-I", "-S", "-B", "-X", "utf8", s.CHILDREN / "f1_probe_tested.py", lab.unpacked()],
                 env=env, cwd=lab.folder("probe-tested"), timeout=120)  # fmt: skip
    assert done.code == 0, str(done)
    told = json.loads(done.out)
    assert told["loaded"] == [f"{s.PACKAGE}._tested"]
    assert (told["opened"], told["connections"], told["environment"]) == ([], [], [])
    assert set(told["tested"]) == {*s5.ROWS, "python"}


def test_f1_30_importing_the_package_does_not_import_the_tested_table(lab: Lab) -> None:
    assert [name for name in lab.the_import()["loaded"] if "tested" in name] == []
    assert lab.the_import()["outside"] == [] and lab.the_import()["opened"] == []


# --- F1.31 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["wheel", "sdist"])
def test_f1_31_no_tools_code_and_no_tape_is_in_the_labs_own_files(lab: Lab, which: str) -> None:
    names = lab.wheel.names if which == "wheel" else sorted(lab.sdist.inside())
    for name in names:
        parts = name.split("/")
        assert not set(parts) & set(s5.TOOL_PACKAGES), f"{name}: a tool's or the demo's package"
        assert "tapes" not in parts and parts[-1] != "demo.json", f"{name}: the demo's"
        assert "_vendor" not in parts and "vendor" not in parts and "vendored" not in parts, name
    if which == "wheel":
        outside = [name for name in names if not name.startswith((f"{s.PACKAGE}/", f"{lab.wheel.dist_info}/"))]
        assert outside == []


def test_f1_31_the_one_console_script_is_still_poisson(lab: Lab) -> None:
    # The tools' scripts are each tool's own wheel's.
    assert lab.wheel.entry_points.get("console_scripts") == {s.SCRIPT: s.ENTRY_POINT}


def test_f1_31_the_tested_table_is_in_the_wheel(lab: Lab) -> None:
    assert f"{s.PACKAGE}/_tested.py" in lab.wheel.files


# --- F1.32 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("word", ["Prove", "Trace", "Tasks", "Break", "Graph", "demo"])
def test_f1_32_the_readme_names_the_five_tools_and_the_demo(lab: Lab, word: str) -> None:
    assert s.word_pattern(word).search(lab.wheel.readme), f"the README does not name {word}"


def test_f1_32_the_readme_says_one_install_brings_them(lab: Lab) -> None:
    flat = " ".join(lab.wheel.readme.split())
    if s.is_final(lab.wheel.version):
        # A final release is installed by the plain line, and `--pre` is on no line.
        assert re.search(r"pip install poisson-labs(?![\w=\[-])", flat) and "--pre" not in flat
    else:
        assert re.search(r"pip install --pre poisson-labs(?![\w-])", flat)
    for script in ("poisson prove", "poisson trace", "poisson tasks", "poisson break", "poisson graph"):
        assert script in flat, f"the README does not show `{script}`"


def test_f1_32_the_readme_holds_the_tested_with_table(lab: Lab) -> None:
    assert set(s.tested_with(lab.wheel.readme)) == {*s5.ROWS, "Python"}


@pytest.mark.parametrize("word", s5.UNBUILT)
def test_f1_32_the_readme_and_the_summary_still_name_nothing_that_does_not_work(lab: Lab, word: str) -> None:
    for text in (lab.wheel.readme, lab.wheel.summary):
        found = s.word_pattern(word).search(text)
        assert found is None or not s.still_unbuilt(word, lab.wheel.version), f"it says {found.group(0)!r}"


def removing_section(readme: str) -> str:
    """The README's section on removing the lab: from its heading to the next heading of the
    same depth or less."""
    lines = readme.splitlines()
    starts = [at for at, line in enumerate(lines) if re.match(r"#{1,6}\s", line) and re.search(r"remov|uninstall", line, re.IGNORECASE)]
    assert len(starts) == 1, f"the README has {len(starts)} headings on removing the lab"
    depth = len(lines[starts[0]]) - len(lines[starts[0]].lstrip("#"))
    rest = lines[starts[0] + 1 :]
    stop = next((at for at, line in enumerate(rest) if re.match(rf"#{{1,{depth}}}\s", line)), len(rest))
    return "\n".join(rest[:stop])


def test_f1_32_the_readme_says_how_to_remove_the_lab_and_names_both_folders(lab: Lab) -> None:
    section = " ".join(removing_section(lab.wheel.readme).split())
    for said in ("pip uninstall poisson-labs", "uv tool uninstall poisson-labs", "~/.poisson/lab",
                 "~/.local/state/poisson-labs", "$XDG_STATE_HOME"):  # fmt: skip
        assert said in section, f"the section on removing the lab does not say {said}"
    # What each of the two holds, and the folders the tools the lab runs keep beside them.
    for said in ("`~/.poisson/lab` holds", "`~/.local/state/poisson-labs` holds", "~/.cache/poisson-prove",
                 "~/.cache/poisson-trace", "`.poisson/`", "`prove-runs/`"):  # fmt: skip
        assert said in section, f"the section on removing the lab does not say {said}"
    # A demo folder the person laid down is theirs to delete, and the section says so.
    assert s.word_pattern("demo").search(section), "the section does not speak of a demo folder"


def test_f1_32_the_reading_of_the_removing_section_stops_at_the_next_heading() -> None:
    readme = "# a\n\n## Removing it\n\nrm ~/.poisson/lab\n\n### more\n\nstill here\n\n## Licence\n\n~/.local/state/poisson-labs\n"
    assert removing_section(readme).split() == ["rm", "~/.poisson/lab", "###", "more", "still", "here"]
