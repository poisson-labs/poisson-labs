"""Result files opened within one second are still in the order they were opened.

An import's `at` is told to the second. Two imports in one second were the same age, and which
was the older was decided by their folders' digests: the ten newest kept, and the one served for
a name several imports share, could be the wrong ones. The server keeps a sequence beside the
stamp: a later import is newer than an earlier one, whatever the clock says.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f10_support as s
from f0_support import q
from test_f10_file import crafted, imports, key_of, manifest_digest, opened, plain, result_of

pytestmark = pytest.mark.server


def open_numbered(world: Any, folder: Path, tmp_path: Path, numbers: range, at: dict[int, str] | None = None) -> dict[int, str]:
    """Open one result for each pull request number, one after another. Gives each one's folder
    under `imports/`, and puts the `at` each was noted with, read as it was opened, in `at`."""
    kept: dict[int, str] = {}
    for number in numbers:
        def renumber(manifest: dict, files: dict[str, bytes], number: int = number) -> None:
            manifest["pr"]["number"] = number

        file = crafted(folder, tmp_path / f"n{number}" / "poisson-result.zip", renumber)
        kept[number] = manifest_digest(file)
        job, line = opened(world, file)
        assert job["status"] == "done", line
        if at is not None:
            at[number] = notes(world)[kept[number]]["at"]
    return kept


def notes(world: Any) -> dict[str, dict]:
    return {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in (world.lab.home / "imports").glob("*/import.json")}


TRIES = 6


def in_one_second(worlds: Any, folder: Path, tmp_path: Path, numbers: range, together: tuple[int, ...]) -> tuple[Any, dict[int, str]]:
    """A world in which those results were opened in that order and the ones named in `together`
    carry the same `at`. The loader's clock runs, so a try that straddles a second is made again
    in a fresh world; a few tries always give one."""
    for attempt in range(TRIES):
        world, at = worlds(runner=False), {}
        kept = open_numbered(world, folder, tmp_path / f"try{attempt}-{numbers[0]}", numbers, at)
        if len({at[n] for n in together}) == 1:
            return world, kept
    raise AssertionError(f"no try of {TRIES} opened {list(together)} within one second")


def test_of_two_imports_in_one_second_the_later_is_the_newer(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """Both carry the same `at`. The one opened second is the one served for the name they share,
    whichever way round their digests sort."""
    folder, done = result_of(scene)
    for order in (range(1, 3), range(2, 0, -1)):
        world, _ = in_one_second(worlds, folder, tmp_path, order, (1, 2))
        served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
        assert served["imported"]["pr"]["number"] == order[-1], f"opened {list(order)}, served {served['imported']['pr']['number']}"


def test_of_eleven_imports_the_first_is_the_one_removed_though_others_share_its_second(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """Eleven results opened one after another, the first two within one second: the first opened
    is the one removed, and the last opened is the one served."""
    folder, done = result_of(scene)
    world, kept = in_one_second(worlds, folder, tmp_path, range(1, 12), (1, 2))
    assert imports(world) == sorted(kept[n] for n in range(2, 12)), "the ten kept are not the ten opened last"
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert served["imported"]["pr"]["number"] == 11


def test_an_import_kept_before_the_sequence_is_older_than_one_made_in_its_second(scene: s.Scene, worlds: Any, tmp_path: Path) -> None:
    """A note written before the server kept a sequence has none. It is read as older than any
    import of the same second that has one, and no import is lost for it."""
    folder, done = result_of(scene)
    world = worlds(runner=False)
    kept = open_numbered(world, folder, tmp_path, range(1, 2))
    note = world.lab.home / "imports" / kept[1] / "import.json"
    held = json.loads(note.read_text(encoding="utf-8"))
    held.pop("sequence")
    note.write_text(json.dumps(held), encoding="utf-8")
    kept.update(open_numbered(world, folder, tmp_path / "more", range(2, 3)))
    assert len(imports(world)) == 2
    served = plain(world.api.get(f"/comparisons/{q(key_of(done))}").must_be(200))
    assert served["imported"]["pr"]["number"] == 2
