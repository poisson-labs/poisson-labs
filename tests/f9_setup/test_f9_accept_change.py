"""Accepting one proposed change (O14) into a setup file a person has accepted.

An accept of one change stamps the file it writes as accepted. So the file before the change
has to be the one the lab's home holds as accepted: a file no person accepted on this machine,
or one edited since it was accepted, is refused with 409 `setup_unaccepted`, nothing is written,
and the file is accepted whole first (`poisson approve`), where a person is shown all of it.

An accept may also name the file the change was shown against (`setup_sha256`, the digest of
its bytes). A file that has changed since is refused with 409 `setup_changed`, as the setup PUT
refuses it. `poisson setup` sends the digest, and says the refusal and the command it names.
On an accepted file, an accept still writes its hunk and nothing else (F9.18).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

import f9_repos as repos
import f9_support as s

NAME = repos.SYSTEM
UNSEEN = "\n# a line nobody was shown\n"
KEYS = "a accept · e edit · s skip · A accept all remaining"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _file(repo: repos.Repo) -> Path:
    return repo.folder / "poisson.toml"


def _text(repo: repos.Repo) -> str:
    return _file(repo).read_text(encoding="utf-8")


def _accepted(lab: Any, tmp_path: Path) -> repos.Repo:
    """A repo whose setup file a person accepted through the server."""
    repo = repos.chat(tmp_path / NAME)
    lab.up(repo.folder)
    held = lab.setup_of(NAME)
    assert held["accepted_at"] and held["accepted_sha256"] == held["sha256"] == _digest(_text(repo))
    return repo


def _never_accepted(lab: Any, tmp_path: Path) -> repos.Repo:
    """A repo that arrives with a setup file and is registered here: no person on this machine
    accepted the file."""
    repo = repos.chat(tmp_path / NAME)
    _file(repo).write_text(s.accepted_text(s.propose(repo.folder)), encoding="utf-8")
    lab.register(repo.folder)
    held = lab.setup_of(NAME)
    assert held["accepted_at"] is None and held["accepted_sha256"] is None, held
    return repo


def _one_more_scenario(lab: Any, repo: repos.Repo) -> dict:
    """The repo gains a scenario, and the one change that proposes it."""
    repo.write("scenarios/cases.jsonl", repo.read("scenarios/cases.jsonl") + repos.scenario_lines(("late-parcel",)))
    items = [c for c in lab.changes(NAME)["items"] if c["hunk"] and "late-parcel" in c["hunk"]]
    assert len(items) == 1, lab.changes(NAME)
    return items[0]


def _accept(lab: Any, change: dict, **body: Any) -> Any:
    path = f"/systems/{NAME}/setup/changes/{change['id']}/accept"
    return lab.api.post(path, body) if body else lab.api.post(path)


def _plan_reason(lab: Any) -> tuple[dict, str | None]:
    plan = lab.plan(NAME).must_be(201).json
    return plan, (plan.get("not_ready") or {}).get("reason")


def _refused_unaccepted(lab: Any, repo: repos.Repo, reply: Any, before: str) -> None:
    reply.must_be_error(409, "refused", "setup_unaccepted")
    assert "poisson approve" in reply.json["sentence"], reply.json
    assert _text(repo) == before, "a refused accept wrote the file"
    held = lab.setup_of(NAME)
    assert held["accepted_sha256"] != held["sha256"], "a refused accept left the file accepted as it stands"
    assert _plan_reason(lab)[1] == "setup_unaccepted"


@pytest.mark.parametrize("names_the_file", [False, True])
def test_one_change_is_not_accepted_into_a_file_no_person_accepted(served, tmp_path: Path, names_the_file: bool) -> None:
    """A file registered and never accepted on this machine: O14 answers 409
    `setup_unaccepted`, with or without the file's digest, the file is not written, it stays
    unaccepted and the next plan is still `setup_unaccepted`."""
    lab = served()
    repo = _never_accepted(lab, tmp_path)
    assert _plan_reason(lab)[1] == "setup_unaccepted"
    change = _one_more_scenario(lab, repo)
    before = _text(repo)
    reply = _accept(lab, change, **({"setup_sha256": _digest(before)} if names_the_file else {}))
    _refused_unaccepted(lab, repo, reply, before)
    assert lab.setup_of(NAME)["accepted_at"] is None
    assert [c["id"] for c in lab.changes(NAME)["items"]] == [change["id"]], "the refused change is no longer pending"


def test_one_change_is_not_accepted_into_a_file_edited_since_it_was_accepted(served, tmp_path: Path) -> None:
    """A file a person accepted and that was edited by hand afterwards: O14 answers 409
    `setup_unaccepted`, the file keeps the edit and gains nothing, and the digest the home holds
    as accepted is still the old file's."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    was = lab.setup_of(NAME)
    _file(repo).write_text(_text(repo) + UNSEEN, encoding="utf-8")
    change = _one_more_scenario(lab, repo)
    before = _text(repo)
    assert UNSEEN in before
    _refused_unaccepted(lab, repo, _accept(lab, change), before)
    held = lab.setup_of(NAME)
    assert (held["accepted_sha256"], held["accepted_at"]) == (was["accepted_sha256"], was["accepted_at"]), held


def test_the_refusal_names_the_approve_of_the_plan_that_waits_on_the_file(served, tmp_path: Path) -> None:
    """With no plan waiting on the file the refusal's `next` is `null`; once a plan is held
    back for `setup_unaccepted`, `next` is that plan's own approve command."""
    lab = served()
    repo = _never_accepted(lab, tmp_path)
    change = _one_more_scenario(lab, repo)
    first = _accept(lab, change)
    first.must_be_error(409, "refused", "setup_unaccepted")
    assert first.json["next"] is None, first.json
    plan, reason = _plan_reason(lab)
    assert reason == "setup_unaccepted"
    again = _accept(lab, change)
    again.must_be_error(409, "refused", "setup_unaccepted")
    assert again.json["next"] == plan["approve_with"]["command"] == f"poisson approve {plan['name']}", again.json


def test_an_accepted_file_takes_one_change_and_only_its_hunk(served, tmp_path: Path) -> None:
    """F9.18 on an accepted file, named by its digest: O14 answers 200, every byte outside the
    hunk is the same, and the file as written is the accepted one."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    was = lab.setup_of(NAME)
    change = _one_more_scenario(lab, repo)
    before = _text(repo)
    found = [c for c in s.pending(repo.folder, was["accepted_sha256"]) if c["key"] == "scenarios"]
    assert len(found) == 1, found
    _accept(lab, change, setup_sha256=_digest(before)).must_be(200)
    after = _text(repo)
    assert after == before.replace(found[0]["hunk"]["old"], found[0]["hunk"]["new"], 1) != before, "O14 wrote other than its hunk"
    held = lab.setup_of(NAME)
    assert held["accepted_sha256"] == held["sha256"] == _digest(after) and held["accepted_at"], held
    assert lab.changes(NAME)["items"] == []


def test_a_change_shown_against_another_file_is_refused_as_changed(served, tmp_path: Path) -> None:
    """Two changes shown against one file. Once the first is accepted the file is another, so an
    accept of the second that still names the file shown answers 409 `setup_changed` and writes
    nothing; naming the file that stands, it is taken."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    repo.write("agent/app.py", repo.read("agent/app.py").replace(f'model="{repos.MODEL}"', 'model="gpt-4.1-mini"'))
    scenario = _one_more_scenario(lab, repo)
    model = next(c for c in lab.changes(NAME)["items"] if c["hunk"] and "gpt-4.1-mini" in c["hunk"])
    shown = _digest(_text(repo))
    _accept(lab, scenario, setup_sha256=shown).must_be(200)
    before = _text(repo)
    reply = _accept(lab, model, setup_sha256=shown)
    reply.must_be_error(409, "refused", "setup_changed")
    assert "pending changes" in reply.json["sentence"] and "plan" not in reply.json["sentence"].lower(), reply.json
    assert _text(repo) == before and "gpt-4.1-mini" not in before
    again = next(c for c in lab.changes(NAME)["items"] if c["hunk"] and "gpt-4.1-mini" in c["hunk"])
    _accept(lab, again, setup_sha256=_digest(before)).must_be(200)
    assert "late-parcel" in _text(repo) and "gpt-4.1-mini" in _text(repo)
    held = lab.setup_of(NAME)
    assert held["accepted_sha256"] == held["sha256"] == _digest(_text(repo))


@pytest.mark.parametrize("digest", ["", "abc", "0" * 63, "G" * 64, 7, ["0" * 64]])
def test_a_digest_that_is_no_digest_is_a_bad_request(served, tmp_path: Path, digest: Any) -> None:
    """`setup_sha256` is 64 lower-case hex digits or absent: anything else is 400 and nothing
    is written."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    change = _one_more_scenario(lab, repo)
    before = _text(repo)
    reply = _accept(lab, change, setup_sha256=digest)
    assert reply.status == 400 and reply.json["error"] == "bad_request", reply.text
    assert _text(repo) == before


# ---------------------------------------------------------------- poisson setup


def _setup_at_a_terminal(lab: Any, repo: repos.Repo) -> s.Term:
    term = s.Term(["setup", "--dir", str(repo.folder)], env=lab.environ(), cwd=repo.folder)
    term.wait_for(KEYS)
    return term


def test_poisson_setup_sends_the_digest_of_the_file_it_showed(served, tmp_path: Path) -> None:
    """`poisson setup`, `a` on a change to an accepted file: the accept carries the digest of
    the file as it stood, and the change is written."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    _one_more_scenario(lab, repo)
    before = _text(repo)
    mark = lab.mark()
    term = _setup_at_a_terminal(lab, repo)
    term.key("a")
    term.wait_for("accepted · wrote poisson.toml")
    assert term.end() == 0, s.plain(term.out)
    sent = [c for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O14"]
    assert len(sent) == 1 and json.loads(sent[0]["body"] or "{}").get("setup_sha256") == _digest(before), sent
    assert "late-parcel" in _text(repo)


def test_poisson_setup_names_poisson_approve_for_a_file_no_person_accepted(served, tmp_path: Path) -> None:
    """`poisson setup`, `a` on a change to a file no person accepted: nothing is written, the
    refusal is said with `poisson approve`, the waiting plan's command is the next step, and the
    command ends without asking about another change."""
    lab = served()
    repo = _never_accepted(lab, tmp_path)
    plan, reason = _plan_reason(lab)
    assert reason == "setup_unaccepted"
    _one_more_scenario(lab, repo)
    before = _text(repo)
    term = _setup_at_a_terminal(lab, repo)
    term.key("a")
    term.wait_for("nothing more was written.")
    code = term.end()
    said = s.plain(term.out)
    assert "has not been accepted by a person as it stands" in said and "poisson approve" in said, said
    assert f"next  poisson approve {plan['name']}" in said, said
    assert "accepted · wrote" not in said and code == 1, (code, said)
    assert _text(repo) == before


def test_poisson_setup_accepts_all_remaining_one_after_another(served, tmp_path: Path) -> None:
    """`poisson setup`, `A` with two changes waiting: each accept names the file as the one
    before it left it, and both are written."""
    lab = served()
    repo = _accepted(lab, tmp_path)
    repo.write("agent/app.py", repo.read("agent/app.py").replace(f'model="{repos.MODEL}"', 'model="gpt-4.1-mini"'))
    _one_more_scenario(lab, repo)
    assert len(lab.changes(NAME)["items"]) == 2
    before = _text(repo)
    mark = lab.mark()
    term = _setup_at_a_terminal(lab, repo)
    term.key("A")
    assert term.end() == 0, s.plain(term.out)
    said = s.plain(term.out)
    assert said.count("accepted · wrote poisson.toml") == 2 and "nothing more was written" not in said, said
    sent = [json.loads(c["body"] or "{}").get("setup_sha256") for c in lab.proxy.seen[mark:] if s.call_id(c["method"], c["path"]) == "O14"]
    assert len(sent) == 2 and sent[0] == _digest(before) and sent[1] not in (None, sent[0]), sent
    after = _text(repo)
    assert "late-parcel" in after and "gpt-4.1-mini" in after
    held = lab.setup_of(NAME)
    assert held["accepted_sha256"] == held["sha256"] == _digest(after)
