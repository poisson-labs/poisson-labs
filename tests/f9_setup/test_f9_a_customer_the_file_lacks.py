"""A customer of the repo that the setup file does not hold.

Accepting the file by hand, for another line of it, says nothing of a customer that came into the
repo since the file was last accepted: `poisson setup` still offers it, until it is taken or
skipped. A customer that was there when the file was last accepted, and is not in the file, is one
a person left out, and it does not come back.

The two are told apart by the digest kept of the scenarios at the last accept: it is the digest of
what the repo holds now without the customers that are new. Where no such set of customers gives
it, nobody is taken for new.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s
from test_f9_must_be_refused import WANTS, gym, records

FIRST, SECOND, THIRD = WANTS
NEW, NEWER = "free-month", "gift-card"


def put(lab: Any, text: str) -> None:
    lab.accept("gym-desk", text).must_be(200)


def start(served: Any, tmp_path: Path) -> tuple[Any, repos.Repo, str]:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = s.accepted_text(s.propose(repo.folder))
    lab.register(repo.folder)
    put(lab, text)
    assert lab.changes("gym-desk")["items"] == []
    return lab, repo, text


def another_line(text: str, horizon: int = 11) -> str:
    """The file with the turn limit changed by hand, and nothing else of the customers."""
    lines = [f"horizon = {horizon}" if line.startswith("horizon = ") else line for line in text.splitlines()]
    assert "\n".join(lines) + "\n" != text
    return "\n".join(lines) + "\n"


def without(text: str, *ids: str) -> str:
    """The file with these customers taken out by hand, as a person would: their rows and their
    names on the axis."""
    parts = [part for part in text.split("\n\n") if not any(part.startswith("[[scenarios]]") and f'id = "{one}"' in part for one in ids)]
    out = "\n\n".join(parts)
    for one in ids:
        out = out.replace(f'"{one}", ', "").replace(f', "{one}"', "")
        assert one not in out
    return out


def added(text: str, one: str) -> str:
    """The file with this customer put in by hand."""
    row = json.loads(records(one))
    rows = "[[scenarios]]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in row.items())
    at = text.index("[axes.scenario]")
    return text[:at] + rows + "\n" + text[at:].replace("values = [", f'values = ["{one}", ', 1)


def offered(lab: Any) -> list[str]:
    """What the one pending change says, or nothing."""
    return [item["evidence"][0]["value"] for item in lab.changes("gym-desk")["items"]]


def test_a_customer_added_before_the_file_is_accepted_by_hand_is_still_offered(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(*WANTS, NEW))
    put(lab, another_line(text))
    assert offered(lab) == [f"scenario `{NEW}` is in scenarios/desk.jsonl:4 and is not in poisson.toml."]
    # It waits through another accept of the same kind, and is done with once it is taken.
    put(lab, another_line(text, 12))
    (item,) = lab.changes("gym-desk")["items"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/accept").must_be(200)
    assert [row["id"] for row in s.toml(repo.read("poisson.toml"))["scenarios"]] == [*WANTS, NEW]
    assert offered(lab) == []


def test_poisson_setup_offers_it(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(*WANTS, NEW))
    put(lab, another_line(text))
    done = s.poisson("setup", "--dir", str(repo.folder), env=lab.environ(), cwd=repo.folder)
    assert NEW in done.stdout and "up to date" not in done.stdout, done.stdout + done.stderr


def test_one_that_is_skipped_stays_skipped(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(*WANTS, NEW))
    put(lab, another_line(text))
    (item,) = lab.changes("gym-desk")["items"]
    lab.api.post(f"/systems/gym-desk/setup/changes/{item['id']}/skip").must_be(200)
    assert offered(lab) == []
    put(lab, another_line(text, 12))
    assert offered(lab) == []


def test_a_customer_a_person_took_out_does_not_come_back(served, tmp_path: Path) -> None:
    lab, _, text = start(served, tmp_path)
    fewer = without(text, SECOND)
    put(lab, fewer)
    assert offered(lab) == [] and offered(lab) == []
    put(lab, another_line(fewer))
    assert offered(lab) == [], "another line of the file, accepted by hand, brought it back"


def test_a_customer_left_out_of_the_first_file_accepted_does_not_come_back(served, tmp_path: Path) -> None:
    lab, repo = served(), gym(tmp_path / "gym-desk")
    text = without(s.accepted_text(s.propose(repo.folder)), THIRD)
    lab.register(repo.folder)
    put(lab, text)
    assert offered(lab) == []
    put(lab, another_line(text))
    assert offered(lab) == []


def test_one_taken_out_beside_one_put_in_by_hand_does_not_come_back(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(*WANTS, NEW))
    put(lab, added(without(text, FIRST), NEW))
    assert offered(lab) == []


def test_of_two_new_ones_the_one_not_put_in_by_hand_is_offered(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(NEWER, *WANTS, NEW))
    put(lab, added(text, NEW))
    assert offered(lab) == [f"scenario `{NEWER}` is in scenarios/desk.jsonl:1 and is not in poisson.toml."]


def test_it_is_offered_where_another_customers_words_changed_in_the_same_while(served, tmp_path: Path) -> None:
    lab, repo, text = start(served, tmp_path)
    repo.write("scenarios/desk.jsonl", records(*WANTS, NEW).replace("About freeze.", "About a freeze."))
    put(lab, another_line(text))
    assert offered(lab) == [f"scenario `{NEW}` is in scenarios/desk.jsonl:4 and is not in poisson.toml."]


def test_one_a_person_took_out_does_not_come_back_when_anothers_words_change(served, tmp_path: Path) -> None:
    """The new words are in the repo and, by hand, in the file: no digest says what was there, and
    nobody is taken for new."""
    lab, repo, text = start(served, tmp_path)
    fewer = without(text, FIRST)
    put(lab, fewer)
    repo.write("scenarios/desk.jsonl", records(*WANTS).replace("About freeze.", "About a freeze."))
    put(lab, fewer.replace("About freeze.", "About a freeze."))
    assert offered(lab) == []


@pytest.mark.parametrize("many", [60, 400])
def test_a_repo_of_many_customers_is_read_at_once(served, tmp_path: Path, many: int) -> None:
    import time

    lab, repo = served(), gym(tmp_path / "gym-desk")
    ids = [f"customer-{n}" for n in range(many)]
    repo.write("scenarios/desk.jsonl", records(*ids))
    text = s.accepted_text(s.propose(repo.folder))
    lab.register(repo.folder)
    put(lab, text)
    repo.write("scenarios/desk.jsonl", records(*ids, NEW, NEWER))
    put(lab, another_line(text))
    assert offered(lab)[0].startswith(f"scenario `{NEW}`")
    # And where no set of them gives the digest, the looking ends.
    repo.write("scenarios/desk.jsonl", records(*ids[1:], "another").replace("About customer-7.", "About number 7."))
    began = time.monotonic()
    s.lab().digests(repo.folder)
    assert time.monotonic() - began < 10
