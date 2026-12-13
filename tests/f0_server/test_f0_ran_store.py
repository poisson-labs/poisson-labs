"""Every `ran` a read gives runs as printed: a person pastes it in the system's folder (the folder
holding poisson.toml) and gets the same document. So it names the store the server read:
`--store` with the store's path from that folder when the store is inside it, its whole path when
it is not. Nothing else in the line changes: it is the command the server ran, with that one
value written as the folder sees it.

The reads: a run's `where` (Trace), a comparison's `where` with and without a hazard ratio
(Trace's `where` per side and its `compare`), and a comparison (Prove's `diff`).
"""

from __future__ import annotations

import os
import shlex
from pathlib import Path

from f0_support import Lab, q

ONE = "refund-simple"
SWAP = "cs-agents-compare-12"


def _store_of(printed: str) -> str:
    words = shlex.split(printed)
    assert words.count("--store") == 1, printed
    return words[words.index("--store") + 1]


def _as_printed(command: list[str], tool: str, folder: Path) -> str:
    """The command the server ran, its store written as a command typed in `folder` names it."""
    words = list(command)
    at = words.index("--store") + 1
    held = os.path.realpath(words[at])
    top = os.path.realpath(folder)
    words[at] = os.path.relpath(held, top) if held.startswith(top + os.sep) else held
    return shlex.join([tool, *words])


def _resolves_to(printed: str, folder: Path, store: Path) -> bool:
    named = Path(_store_of(printed))
    return os.path.realpath(named if named.is_absolute() else folder / named) == os.path.realpath(store)


def test_a_runs_where_names_the_store_it_read(lab: Lab) -> None:
    run = lab.captured
    for query in ({}, {"scenario": ONE}):
        one = lab.api.get(f"/runs/{q(run)}/where", query=query or None).must_be(200).json
        command = [c for c in lab.ran("poisson-trace") if c[0] == "where"][-1]
        assert one["ran"] == _as_printed(command, "poisson-trace", lab.folder)
        assert _resolves_to(one["ran"], lab.folder, lab.tools.store)


def test_a_comparisons_where_and_compare_name_the_store_they_read(lab: Lab) -> None:
    both = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE, "max_mde_hr": "0.8"}).must_be(200).json
    (compare,) = [c for c in lab.ran("poisson-trace") if c[0] == "compare"]
    assert both["ran"] == _as_printed(compare, "poisson-trace", lab.folder)
    assert _resolves_to(both["ran"], lab.folder, lab.tools.store)
    plain = lab.api.get(f"/comparisons/{SWAP}/where", query={"scenario": ONE}).must_be(200).json
    if plain["ran"] is not None:
        assert _resolves_to(plain["ran"], lab.folder, lab.tools.store)


def test_a_comparisons_diff_names_the_store_it_read(lab: Lab) -> None:
    held = lab.api.get(f"/comparisons/{SWAP}").must_be(200).json
    words = shlex.split(held["ran"])
    assert words[:2] == ["poisson-prove", "diff"] and "--json" in words
    assert _resolves_to(held["ran"], lab.folder, lab.tools.store)


def test_a_store_outside_the_folder_is_named_whole(lab: Lab) -> None:
    store = os.path.realpath(lab.tools.store)
    assert not store.startswith(os.path.realpath(lab.folder) + os.sep), "the fixture's store is outside the system's folder"
    one = lab.api.get(f"/runs/{q(lab.captured)}/where").must_be(200).json
    assert _store_of(one["ran"]) == store


def test_a_store_inside_the_folder_is_named_from_it(tmp_path: Path) -> None:
    from poisson_labs.server import _tools as tools

    folder = (tmp_path / "agent").resolve()
    (folder / "prove-runs").mkdir(parents=True)
    (tmp_path / "elsewhere").mkdir()
    args = ["where", "r-1", "--json", "--store", str(folder / "prove-runs")]
    assert tools.shown(tools.TRACE, args, folder) == "poisson-trace where r-1 --json --store prove-runs"
    assert tools.shown(tools.TRACE, ["where", "r-1", f"--store={folder / 'prove-runs' / 'x'}"], folder) == \
        "poisson-trace where r-1 --store prove-runs/x"
    outside = str((tmp_path / "elsewhere").resolve())
    assert tools.shown(tools.PROVE, ["diff", "a", "b", "--store", outside], folder) == f"poisson-prove diff a b --store {shlex.quote(outside)}"
    assert tools.shown(tools.TRACE, args) == "poisson-trace where r-1 --json", "without the folder, the store is left out"


def test_nothing_else_in_the_line_changes(lab: Lab) -> None:
    one = lab.api.get(f"/runs/{q(lab.captured)}/where", query={"scenario": ONE}).must_be(200).json
    command = [c for c in lab.ran("poisson-trace") if c[0] == "where"][-1]
    printed = shlex.split(one["ran"])
    at = command.index("--store")
    assert printed[0] == "poisson-trace"
    assert printed[1:] == [*command[: at + 1], _store_of(one["ran"]), *command[at + 2 :]]
