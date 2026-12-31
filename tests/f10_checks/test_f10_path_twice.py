"""A result file that holds one path twice is refused.

A zip can hold two files under one path. A program that unpacks it may keep the first or the
last, so two people could read two results from one file. The reader takes neither.
"""

from __future__ import annotations

import warnings
import zipfile
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
import f10_text as t
from f0_support import q
from test_f10_file import crafted, imports, key_of, opened, result_of

pytestmark = pytest.mark.server
TWICE = "This file holds one path twice, so it was not read."


def again(z: zipfile.ZipFile, name: str, data: str | bytes) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")              # zipfile warns of a name it has written before
        z.writestr(name, data)


def twice(folder: Path, dest: Path, name: str, first: str | bytes, *, nested: bool = False) -> Path:
    """A good result file with one more entry before the others, under the path of one of them. The
    copy its list names is the last, which a reader that keeps the last takes."""
    good = crafted(folder, dest.with_name("good.zip"))
    with zipfile.ZipFile(good) as held, zipfile.ZipFile(dest, "w") as z:
        z.writestr(name, first)
        for one in held.namelist():
            again(z, one, held.read(one))
    if not nested:
        return dest
    outer = dest.with_name("outer.zip")
    with zipfile.ZipFile(outer, "w") as z:
        z.write(dest, "poisson-result.zip")
    return outer


PLANTED = {"a result's file": ("cs-agents/comparison.json", "{}"), "the manifest": ("cs-agents/manifest.json", "{}"),
           "a file and a folder": ("cs-agents/comparison.json/", "")}


@pytest.mark.parametrize("nested", [False, True], ids=["in the file", "in a zip within it"])
@pytest.mark.parametrize("what", sorted(PLANTED))
def test_a_file_that_holds_one_path_twice_is_refused(scene: s.Scene, tmp_path: Path, what: str, nested: bool) -> None:
    from poisson_labs import result_file

    file = twice(result_of(scene)[0], tmp_path / "poisson-result.zip", *PLANTED[what], nested=nested)
    with pytest.raises(result_file.Refused) as refused:
        result_file.read_result(file)
    assert refused.value.line == TWICE


def test_the_same_bytes_twice_are_refused_too(scene: s.Scene, tmp_path: Path) -> None:
    from poisson_labs import result_file

    folder, done = result_of(scene)
    file = twice(folder, tmp_path / "poisson-result.zip", "cs-agents/comparison.json", done.files()["comparison.json"])
    with pytest.raises(result_file.Refused) as refused:
        result_file.read_result(file)
    assert refused.value.line == TWICE


def test_two_zips_under_one_path_are_refused(scene: s.Scene, tmp_path: Path) -> None:
    from poisson_labs import result_file

    data = crafted(result_of(scene)[0], tmp_path / "good.zip").read_bytes()
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as z:
        again(z, "poisson-result.zip", data)
        again(z, "poisson-result.zip", data)
    with pytest.raises(result_file.Refused) as refused:
        result_file.read_result(outer)
    assert refused.value.line == TWICE


def test_the_server_says_so_and_makes_no_record(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    folder, done = result_of(scene)
    file = twice(folder, tmp_path / "poisson-result.zip", *PLANTED["a result's file"])
    world = worlds(runner=False)
    job, line = opened(world, file)
    assert (job["status"], line) == ("failed", TWICE)
    assert imports(world) == [] and world.api.get(f"/comparisons/{q(key_of(done))}").status == 404


def test_a_path_that_leads_out_is_still_said_first(scene: s.Scene, tmp_path: Path) -> None:
    from poisson_labs import result_file

    folder, _ = result_of(scene)
    out = "cs-agents/../../out.txt"
    file = crafted(folder, tmp_path / "poisson-result.zip", raw=lambda z: (again(z, out, "x"), again(z, out, "x")))
    with pytest.raises(result_file.Refused) as refused:
        result_file.read_result(file)
    assert refused.value.line == t.READER["outside"]
