"""Print the README's tested-with table as requirement lines, one exact version each.

    python .github/lanes/tested_with.py > tested-with.txt          the table, as constraints
    python .github/lanes/tested_with.py --team > team-wheels.txt   the team image's folder of wheels
    python .github/lanes/tested_with.py --floors > floors.txt      each requirement at its floor

CI installs the lab's requirements at these versions, so a pull request is tested against the
versions the lab was last tested with, and a tool's new release does not turn every open pull
request red for a change none of them made.

With --team, a tool whose wheel team/image/make_image.py copies into the image from its folder of
wheels (poisson-graph, in a build with the tools stood in) is given at team/pins.toml's version
instead: make_image.py holds the lab's requirements to the versions it finds in that folder, and
the image installs that tool at its pin.

With --floors, each of the lab's requirements is given at the lowest version pyproject.toml
allows instead, with its environment marker: the floors lane installs the lab that way, so a
floor that is too low shows before a release. A requirement with no lower bound is left out.
A requirement whose floor has no build for Python 3.14 is held there to its oldest release that
has one (`FLOOR_ON_3_14`): the distribution tests install the lab into Python 3.14 too.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROW = re.compile(r"^\|\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*\|\s*([0-9][^|\s]*)\s*\|\s*$")
#: The oldest release that runs on Python 3.14, where the floor itself does not.
FLOOR_ON_3_14 = {"poisson-trace": "0.5.1"}


def tested_with() -> dict[str, str]:
    found: dict[str, str] = {}
    for line in (REPO / "README.md").read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m and m.group(1) != "Python":
            found[m.group(1)] = m.group(2)
    if not found:
        sys.exit("tested_with: the README has no tested-with table")
    return found


def floors() -> list[str]:
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    out = []
    for line in project["dependencies"]:
        spec, _, marker = line.partition(";")
        name = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec.strip()).group(0)
        lowest = re.search(r"(?:>=|==)\s*([0-9][^,\s]*)", spec)
        if lowest and name in FLOOR_ON_3_14:
            out.append(f'{name}=={lowest.group(1)}; python_version < "3.14"')
            out.append(f'{name}=={FLOOR_ON_3_14[name]}; python_version >= "3.14"')
        elif lowest:
            out.append(f"{name}=={lowest.group(1)}" + (f";{marker}" if marker else ""))
    return out


def main(argv: list[str]) -> int:
    if argv == ["--floors"]:
        print("\n".join(floors()))
        return 0
    versions = tested_with()
    if argv == ["--team"]:
        pins = tomllib.loads((REPO / "team" / "pins.toml").read_text(encoding="utf-8"))
        for pin in pins["pin"]:
            if pin.get("tool") and pin["name"] == "poisson-graph":
                versions[pin["name"]] = pin["version"]
    elif argv:
        sys.exit("usage: tested_with.py [--team | --floors]")
    for name, version in versions.items():
        print(f"{name}=={version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
