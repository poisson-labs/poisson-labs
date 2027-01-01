"""An accept of one change that is refused leaves everything as it was.

The accept writes the setup file, stamps it as accepted and keeps a copy of the accepted text.
Each value of the request is read before the first of those writes, so a caller told 400 finds the
file, its registration and the accepted copy byte for byte as they were, and the change still waits.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import f9_support as s
from test_f9_must_be_refused import WANTS, gym, held, records, set_up


def kept(lab: Any, repo: Any) -> dict[str, bytes]:
    """The setup file and every file the lab keeps of its acceptance, in the checkout and in its home."""
    folder = {name: data for name, data in s.snapshot(repo.folder).items() if name == "poisson.toml" or name.startswith(".poisson/")}
    home = Path(lab.environ()["POISSON_LAB_HOME"])
    return folder | {f"home/{name}": data for name, data in s.snapshot(home).items() if "setup" in name or "systems" in name}


@pytest.fixture
def waiting(served: Any, tmp_path: Path) -> tuple[Any, Any, str]:
    """An accepted conversation setup, and one change that waits: a customer added since."""
    lab, repo = served(), gym(tmp_path / "gym-desk")
    set_up(lab, repo, "refund-unused")
    repo.write("scenarios/desk.jsonl", records(*WANTS, "free-month"))
    (item,) = lab.changes("gym-desk")["items"]
    return lab, repo, f"/systems/gym-desk/setup/changes/{item['id']}/accept"


@pytest.mark.parametrize("body", [
    {"by": 42, "must_be_refused": ["free-month"]}, {"by": 42}, {"by": ["Sam"]}, {"by": {"name": "Sam"}, "must_be_refused": []},
    {"must_be_refused": None}, {"must_be_refused": "free-month"}, {"must_be_refused": ["nobody"]}, {"must_be_refused": [None]}],
    ids=["a number for the name", "that alone", "a list for the name", "a table for the name",
         "null for the customers", "a text for them", "one the file does not have", "null in the list"])
def test_a_value_the_accept_cannot_use_is_refused_before_anything_is_written(waiting: Any, body: dict[str, Any]) -> None:
    lab, repo, accept = waiting
    before, digest = kept(lab, repo), lab.setup_of("gym-desk")
    assert {"poisson.toml", ".poisson/lab/registration.json"} <= set(before) and any("accepted" in name for name in before), sorted(before)
    lab.api.post(accept, body).must_be_error(400, "bad_request", "bad_value")
    assert kept(lab, repo) == before
    now = lab.setup_of("gym-desk")
    assert (now["sha256"], now["accepted_sha256"], now["accepted_at"]) == (digest["sha256"], digest["accepted_sha256"], digest["accepted_at"])
    assert len(lab.changes("gym-desk")["items"]) == 1, "the change that was refused no longer waits"


@pytest.mark.parametrize("body", [{}, {"by": None}, {"by": "Sam"}, {"by": "Sam", "must_be_refused": []}], ids=["nothing", "no name", "a name", "nobody"])
def test_what_may_be_left_out_still_may(waiting: Any, body: dict[str, Any]) -> None:
    lab, repo, accept = waiting
    assert lab.api.post(accept, body).must_be(200).json["by"]["name"] == body.get("by")
    assert [one["id"] for one in held(repo)["scenarios"]] == [*WANTS, "free-month"] and lab.changes("gym-desk")["items"] == []
