"""F1 for the dashboard, beside the other files of F1's tests: the wheel holds the lab's local
dashboard.

The dashboard is plain files inside the package: `poisson_labs/dashboard/index.html`, the one
document; its scripts and its style; the two fonts, Geist and Geist Mono; and their licence,
`OFL.txt`. The local server serves them from the installed package, so a wheel without one of
them is a dashboard that does not load.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import f1_support as s
from f1_support import Lab

DASHBOARD = f"{s.PACKAGE}/dashboard/"
#: The suffixes a dashboard file may have: the document, scripts, styles, fonts, the licence.
SUFFIXES = {".html", ".js", ".css", ".woff2", ".txt"}


def held(names: list[str]) -> list[str]:
    return sorted(name for name in names if name.startswith(DASHBOARD))


def test_f1_s3_the_wheel_holds_the_dashboard(lab: Lab) -> None:
    files = held(list(lab.wheel.files))
    assert f"{DASHBOARD}index.html" in files, files
    assert [n for n in files if n.endswith(".js")] and [n for n in files if n.endswith(".css")], files
    fonts = [n for n in files if n.endswith(".woff2")]
    assert len(fonts) >= 2 and any("mono" in n.lower() for n in fonts) and any("mono" not in n.lower() for n in fonts), fonts
    assert f"{DASHBOARD}fonts/OFL.txt" in files or f"{DASHBOARD}OFL.txt" in files, files


def test_f1_s3_the_dashboard_holds_no_code_but_its_own_plain_files(lab: Lab) -> None:
    files = held(list(lab.wheel.files))
    assert [n for n in files if PurePosixPath(n).suffix.lower() not in SUFFIXES] == []
    assert {n: why for n in files if (why := s.not_packaged(n))} == {}


def test_f1_s3_every_file_the_document_loads_is_in_the_wheel(lab: Lab) -> None:
    import re

    files = lab.wheel.files
    document = files[f"{DASHBOARD}index.html"].decode("utf-8")
    named = re.findall(r'(?:src|href)="/_dashboard/([^"]+)"', document)
    assert named, "the document names no file of its own"
    for path in named:
        assert f"{DASHBOARD}{path}" in files, path
        if path.endswith(".css"):
            for url in re.findall(r'url\(\s*["\']?([^)"\']+)', files[f"{DASHBOARD}{path}"].decode("utf-8")):
                font = str(PurePosixPath(DASHBOARD + path).parent / url)
                assert font in files, font


def test_f1_s3_the_sdist_holds_the_same_dashboard_files(lab: Lab) -> None:
    in_wheel = {name: raw for name, raw in lab.wheel.files.items() if name.startswith(DASHBOARD)}
    inside = lab.sdist.inside()
    in_sdist = {name[name.index(DASHBOARD):]: raw for name, raw in inside.items() if DASHBOARD in name}
    assert sorted(in_sdist) == sorted(in_wheel)
    assert [name for name in in_wheel if in_sdist[name] != in_wheel[name]] == []
