"""The oldest Break and the oldest Prove the lab installs with, wherever the repository names them.

A hunt's run has an agent version from Break 0.3.9 on, and Break 0.3.9 needs Prove 0.7.1. The floor
of each is written in the lab's requirements, in the team image's pins, and in the one install's
letters; the two tables of tested versions are at the floors or above, and agree with each other.
The check is tried first on made-up files, where one place at a time is left behind.
"""

from __future__ import annotations

import ast
import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
FLOORS = {"poisson-break": "0.3.9", "poisson-prove": "0.7.1"}
LETTERS = {"poisson-break": "B", "poisson-prove": "P"}
REQUIREMENT = re.compile(r"(?P<name>poisson-(?:break|prove))>=(?P<floor>[0-9.]+)")
TABLE_ROW = re.compile(r"^\| (?P<name>[A-Za-z0-9-]+) \| (?P<version>[0-9][0-9., ]*) \|$", re.M)
PLACES = ("pyproject.toml", "team/pins.toml", "tests/f1_distribution/f1_versions.json")
TABLES = ("README.md", "src/poisson_labs/_tested.py")


def number(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def named(root: Path) -> dict[str, dict[str, str | None]]:
    """What each file of a checkout says of the two tools, by the file."""
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    required = {found.group("name"): found.group("floor") for line in project["dependencies"] if (found := REQUIREMENT.fullmatch(line))}
    pins = {pin["name"]: pin["version"] for pin in tomllib.loads((root / "team" / "pins.toml").read_text(encoding="utf-8"))["pin"]}
    letters = json.loads((root / "tests" / "f1_distribution" / "f1_versions.json").read_text(encoding="utf-8"))["letters"]
    readme = {found.group("name"): found.group("version") for found in TABLE_ROW.finditer((root / "README.md").read_text(encoding="utf-8"))}
    tested: dict[str, Any] = {}
    for node in ast.parse((root / "src" / "poisson_labs" / "_tested.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and [getattr(target, "id", None) for target in node.targets] == ["TESTED"]:
            tested = ast.literal_eval(node.value)
    return {
        "pyproject.toml": {name: required.get(name) for name in FLOORS},
        "team/pins.toml": {name: pins.get(name) for name in FLOORS},
        "tests/f1_distribution/f1_versions.json": {name: letters.get(LETTERS[name]) for name in FLOORS},
        "README.md": {name: readme.get(name) for name in FLOORS},
        "src/poisson_labs/_tested.py": {name: tested.get(name) for name in FLOORS},
    }


def behind(said: dict[str, dict[str, str | None]]) -> list[str]:
    """Each place that is not at the floor, or below it where a tested version stands, and each
    tool the two tables do not agree on."""
    out = [f"{place}: {name} is {said[place][name]}, and the floor is {floor}" for place in PLACES for name, floor in FLOORS.items()
           if said[place][name] != floor]
    out += [f"{place}: {name} is {said[place][name]}, below the floor {floor}" for place in TABLES for name, floor in FLOORS.items()
            if said[place][name] is None or number(str(said[place][name])) < number(floor)]
    out += [f"the two tables of tested versions differ on {name}: {said[TABLES[0]][name]} and {said[TABLES[1]][name]}" for name in FLOORS
            if said[TABLES[0]][name] != said[TABLES[1]][name]]
    return out


def test_hr_32_both_floors_are_where_the_repository_names_them() -> None:
    said = named(ROOT)
    assert not [line for line in behind(said) if line.startswith(PLACES)], said


def test_hr_32_the_two_tables_of_tested_versions_agree_and_are_at_the_floors_or_above() -> None:
    said = named(ROOT)
    assert not [line for line in behind(said) if not line.startswith(PLACES)], said
    # Row for row, not for the two tools alone.
    readme = dict(TABLE_ROW.findall((ROOT / "README.md").read_text(encoding="utf-8")))
    from poisson_labs._tested import TESTED

    assert {name: version for name, version in readme.items() if name != "Python"} == {name: version for name, version in TESTED.items() if name != "python"}


def test_hr_32_the_installed_lab_requires_the_floors() -> None:
    """The lab reads its floors back from its own installed metadata."""
    from importlib.metadata import requires

    required = {found.group("name"): found.group("floor") for line in requires("poisson-labs") or [] if (found := REQUIREMENT.fullmatch(line.partition(";")[0].strip()))}
    assert required == FLOORS


# ---- the check itself, on made-up files


def lay(root: Path, *, floors: dict[str, str], pins: dict[str, str], letters: dict[str, str], readme: dict[str, str], tested: dict[str, str]) -> Path:
    """A checkout's five files, each saying what it is given."""
    files = {
        "pyproject.toml": "[project]\nname = \"poisson-labs\"\ndependencies = [\n    \"mcp>=2.3,<3\",\n"
                          + "".join(f"    \"{name}>={version}\",\n" for name, version in floors.items()) + "]\n",
        "team/pins.toml": "schema = \"poisson.team.pins/1\"\n" + "".join(f"\n[[pin]]\nname = \"{name}\"\nversion = \"{version}\"\n" for name, version in pins.items()),
        "tests/f1_distribution/f1_versions.json": json.dumps({"letters": {LETTERS[name]: version for name, version in letters.items()}}),
        "README.md": "## Tested with\n\n| Package | Version |\n|---|---|\n" + "".join(f"| {name} | {version} |\n" for name, version in readme.items()) + "| Python | 3.11, 3.12 |\n",
        "src/poisson_labs/_tested.py": "TESTED = " + repr({**tested, "python": ("3.11", "3.12")}) + "\n",
    }
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    return root


OLD = {"poisson-break": "0.3.1", "poisson-prove": "0.6.0"}
OLD_TESTED = {"poisson-break": "0.3.7", "poisson-prove": "0.7.4"}
NEW_TESTED = {"poisson-break": "0.3.10", "poisson-prove": "0.7.5"}
RIGHT = {"floors": FLOORS, "pins": FLOORS, "letters": FLOORS, "readme": NEW_TESTED, "tested": NEW_TESTED}
#: One place left behind at a time, and what is then said. The first is the whole of it done in one place only.
LEFT_BEHIND = {
    "only-the-readme-moves": ({"floors": OLD, "pins": OLD, "letters": OLD, "tested": OLD_TESTED}, [
        *[f"{place}: {name}" for place in PLACES for name in ("poisson-break", "poisson-prove")],
        "src/poisson_labs/_tested.py: poisson-break", "the two tables: poisson-break", "the two tables: poisson-prove"]),
    "the-requirements": ({"floors": OLD}, ["pyproject.toml: poisson-break", "pyproject.toml: poisson-prove"]),
    "one-requirement": ({"floors": {**FLOORS, "poisson-prove": "0.6.0"}}, ["pyproject.toml: poisson-prove"]),
    "the-pins": ({"pins": OLD}, ["team/pins.toml: poisson-break", "team/pins.toml: poisson-prove"]),
    "the-letters": ({"letters": OLD}, ["tests/f1_distribution/f1_versions.json: poisson-break", "tests/f1_distribution/f1_versions.json: poisson-prove"]),
    "the-readme": ({"readme": OLD_TESTED}, ["README.md: poisson-break", "the two tables: poisson-break", "the two tables: poisson-prove"]),
    "the-other-table": ({"tested": OLD_TESTED}, ["src/poisson_labs/_tested.py: poisson-break", "the two tables: poisson-break", "the two tables: poisson-prove"]),
    "a-tested-version-below-its-floor": ({"readme": {**NEW_TESTED, "poisson-prove": "0.7.0"}, "tested": {**NEW_TESTED, "poisson-prove": "0.7.0"}},
                                         ["README.md: poisson-prove", "src/poisson_labs/_tested.py: poisson-prove"]),
    "a-floor-that-is-another": ({"floors": {**FLOORS, "poisson-break": "0.3.10"}}, ["pyproject.toml: poisson-break"]),
}


def place_and_tool(line: str) -> str:
    """Which place a line faults, and for which tool."""
    if line.startswith("the two tables of tested versions differ on "):
        return "the two tables: " + line.removeprefix("the two tables of tested versions differ on ").partition(":")[0]
    return line.partition(" is ")[0]


def test_hr_32_files_that_agree_are_not_faulted(tmp_path: Path) -> None:
    assert behind(named(lay(tmp_path, **RIGHT))) == []
    assert behind(named(lay(tmp_path / "at-the-floors", **{**RIGHT, "readme": FLOORS, "tested": FLOORS}))) == []
    # 0.3.10 is above 0.3.9: a version is compared number by number.
    assert number("0.3.10") > number("0.3.9") > number("0.3.7")


@pytest.mark.parametrize("left", list(LEFT_BEHIND))
def test_hr_32_one_place_left_behind_is_said(tmp_path: Path, left: str) -> None:
    change, places = LEFT_BEHIND[left]
    found = behind(named(lay(tmp_path, **{**RIGHT, **change})))
    assert sorted(place_and_tool(line) for line in found) == sorted(places), found
