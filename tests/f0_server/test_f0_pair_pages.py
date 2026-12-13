"""O44's pages answer quickly. A comparison's pairs are read from its two runs' rows; the lab
knows which Prove runs those are from its own jobs, so no page asks Prove for its list of runs,
and a finished comparison's pairs are kept between pages for as long as neither run's folder in
the store changes. What the pages answer is unchanged: F0.49 and the shared tests hold that."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import pytest

from f0_support import Lab, q


def pages(lab: Lab, name: str) -> list[dict]:
    return lab.api.items(f"/comparisons/{q(name)}/rows", query={"limit": "3"})


def runs_asked(lab: Lab) -> int:
    return sum(1 for c in lab.ran("poisson-prove") if "runs" in c)


def counted_reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from poisson_labs.server import _tools as tools

    real, seen = tools.rows, []

    def rows(folder: Any, run_id: str) -> Any:
        seen.append(run_id)
        return real(folder, run_id)

    monkeypatch.setattr(tools, "rows", rows)
    return seen


def test_no_page_asks_prove_for_its_list_of_runs(lab: Lab) -> None:
    before = runs_asked(lab)
    items = pages(lab, lab.swap["name"])
    assert len(items) > 3, "the comparison fits on one page; the test needs several"
    assert runs_asked(lab) == before, "a page of O44 ran `poisson-prove runs`"


def test_a_later_page_reads_no_row_again(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = counted_reads(monkeypatch)
    first = lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows", query={"limit": "3"}).must_be(200).json
    read_first = len(seen)
    assert 0 < read_first <= 2, seen
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows", query={"limit": "3", "cursor": first["next_cursor"]}).must_be(200)
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows", query={"limit": "3"}).must_be(200)
    assert len(seen) == read_first, f"later pages read the runs' rows again: {seen}"


def test_a_run_folder_that_changes_is_read_again(lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    from poisson_labs.server import _tools as tools

    seen = counted_reads(monkeypatch)
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows").must_be(200)
    read_first = len(seen)
    run_id = lab.api.get(f"/runs/{q(lab.swap['after'])}").must_be(200).json["prove"]["run_id"]
    folder = Path(tools.store_of(lab.folder)) / run_id
    assert folder.is_dir(), folder
    later = time.time() + 5
    for path in [folder, *folder.iterdir()]:
        os.utime(path, (later, later))
    lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows").must_be(200)
    assert len(seen) > read_first, "a run whose folder changed was not read again"


def test_the_pages_answer_what_one_page_does(lab: Lab) -> None:
    """Paged three at a time or all on one page, the same pairs in the same order."""
    whole = lab.api.get(f"/comparisons/{q(lab.swap['name'])}/rows", query={"limit": "200"}).must_be(200).json["items"]
    assert pages(lab, lab.swap["name"]) == whole
