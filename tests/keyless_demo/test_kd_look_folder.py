"""`poisson look` on a folder inside a larger repo: it reads the folder it is given, as `poisson
init --dir` does, and nothing of the rest of the repo.

The sample repo holds its own agent at its top, and a second one in `services/desk`. What is
downstream of the last change is the downstream layer's own answer, for the edits and the last
commit of the folder alone.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

import kd_look as lk
import kd_repo
import kd_support as s
from test_kd_look import before_and_after, f7_words, held_look, in_order, looked, same_repo, sentence_lines

samples, lookers = lk.make_fixtures()

DESK = "services/desk"
APP = '''"""The desk's agent. Made up."""
from openai import OpenAI

client = OpenAI()


def reply_at_the_desk(question):
    """Answer one question at the desk."""
    done = client.chat.completions.create(model="gpt-4.1", messages=[{"role": "user", "content": question}])
    return {"status": "resolved", "text": done.choices[0].message.content}
'''


def with_a_desk(sample: Any, *, agent: bool = True) -> Path:
    """The sample with a second folder in it, committed, and an edit of that folder after."""
    if agent:
        sample.write(f"{DESK}/bot/__init__.py", "")
        sample.write(f"{DESK}/bot/app.py", APP)
        sample.write(f"{DESK}/scenarios/cases.jsonl", '{"id": "desk-hours", "input": "When does the desk open?"}\n')
    sample.write(f"{DESK}/README.md", "# The desk\n\nMade up.\n")
    kd_repo.git(sample.folder, "add", DESK)
    kd_repo.git(sample.folder, "commit", "-q", "-m", "a desk", "--", DESK)
    sample.write(f"{DESK}/notes.md", "A note nobody has added. Made up.\n")
    sample.write(f"{DESK}/local.key", kd_repo.KEY_FILE_MARKER + "\n")
    return sample.folder / DESK


def entry_of(folder: Path) -> dict[str, Any]:
    """The entry `poisson init --dir` proposes for a folder."""
    blocks = s.lab("poisson_labs.setup").propose(str(folder))["blocks"]
    return next(f for b in blocks if b["block"] == "system" for f in b["findings"] if f["what"] == "entry")


@pytest.mark.server
@pytest.mark.parametrize("by", ["named", "cwd"])
def test_the_map_is_of_the_folder_and_agrees_with_init_on_the_entry(samples: Any, lookers: Any, by: str) -> None:
    sample = samples()
    desk = with_a_desk(sample)
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run(DESK, cwd=sample.folder) if by == "named" else looker.run(cwd=desk)
    assert done.code == 0, done.text[-1500:]
    parts = looked(done.out)
    entry = entry_of(desk)
    assert entry["value"].endswith(":reply_at_the_desk")
    rows = sentence_lines(parts["system map"])
    line = entry["cited"][0].rpartition(":")[2]
    assert any(row.endswith(f"{DESK}/bot/app.py:{line}") for row in rows), f"{entry} is not on the map:\n{rows}"
    assert any("desk-hours" in row for row in rows)
    for other in ("lookup_order", "issue_refund", *kd_repo.SCENARIOS):
        assert other not in done.out, f"{other} is in the rest of the repo"
    assert f"  folder    {os.path.realpath(desk)}" in done.out.splitlines()
    same_repo(sample, before)


@pytest.mark.server
def test_the_copy_and_its_commits_hold_the_folder_and_nothing_else_of_the_repo(samples: Any, lookers: Any) -> None:
    sample = samples()
    with_a_desk(sample)
    looker = lookers(home=sample.home)
    machine = lk.machine(looker)
    child, work = held_look(looker, sample, DESK)
    try:
        copy = work / "copy"
        there = {p.relative_to(copy).as_posix() for p in copy.rglob("*") if p.is_file() and ".git" not in p.parts and ".poisson" not in p.parts}
        committed = kd_repo.git(copy, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
        before = kd_repo.git(copy, "ls-tree", "-r", "--name-only", "HEAD~1").splitlines()
    finally:
        looker.release()
    assert looker.finish(child).code == 0
    held = {f"{DESK}/{name}" for name in ("bot/__init__.py", "bot/app.py", "scenarios/cases.jsonl", "README.md")}
    assert there == held | {f"{DESK}/notes.md", f"{DESK}/poisson.toml"}
    assert (set(committed), before) == (held, []), "the folder is new in the last commit"
    assert {e["verb"] for e in lk.git_on(sample.folder, looker.git_log())} <= set(lk.SOURCE_VERBS)
    assert lk.left_behind(looker, machine, work) == []


def by_hand(sample: Any, where: Path, since: str) -> tuple[list[str], list[str]]:
    """The downstream layer's own answer for the folder, in a copy of the whole repo in which only
    the folder has changed since `since`, with setup's proposal in it."""
    hand = where / kd_repo.NAME
    kd_repo.git(where.parent, "clone", "-q", "--no-hardlinks", str(sample.folder), str(hand))
    for name in ("bot/app.py", "notes.md"):
        (hand / DESK / name).write_bytes((sample.folder / DESK / name).read_bytes()) if (sample.folder / DESK / name).is_file() else None
    with open(hand / ".git" / "info" / "exclude", "a", encoding="utf-8") as handle:
        handle.write(f"\n/{DESK}/poisson.toml\n")
    (hand / DESK / "poisson.toml").write_text(s.lab("poisson_labs.setup").propose(str(hand / DESK))["text"], encoding="utf-8")
    return f7_words(hand / DESK, since)


@pytest.mark.server
def test_with_edits_the_answer_is_for_the_folders_own_edits(samples: Any, lookers: Any, tmp_path: Path) -> None:
    """The rest of the sample is edited too: none of that is counted, or named."""
    sample = samples()
    with_a_desk(sample)
    sample.write(f"{DESK}/bot/app.py", APP + "# An edit nobody has committed yet.\n")
    looker = lookers(home=sample.home)
    done = looker.run(DESK, cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    part = sentence_lines(looked(done.out)["downstream of your last change"])
    assert part[0] == lk.EDITS.format(n=2), part
    wanted, names = by_hand(sample, tmp_path / "hand", "HEAD")
    assert len(wanted) > 1 and in_order(wanted, part), f"{wanted}\n{part}"
    assert all(any(name in line for line in part) for name in names), names
    assert not [rel for rel in sample.edits if any(rel in line and DESK not in line for line in part)], part


@pytest.mark.server
def test_with_no_edits_the_answer_is_for_what_the_last_commit_changed_in_the_folder(samples: Any, lookers: Any, tmp_path: Path) -> None:
    sample = samples()
    desk = with_a_desk(sample)
    (desk / "notes.md").unlink()
    looker = lookers(home=sample.home)
    done = looker.run(DESK, cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    part = sentence_lines(looked(done.out)["downstream of your last change"])
    assert part[0] == lk.LAST_COMMIT.format(n=4), part
    wanted, _ = by_hand(sample, tmp_path / "hand", "HEAD~1")
    assert len(wanted) > 1 and in_order(wanted, part), f"{wanted}\n{part}"


@pytest.mark.server
def test_a_last_commit_that_changed_nothing_in_the_folder_is_said_to_have(samples: Any, lookers: Any) -> None:
    sample = samples()
    desk = with_a_desk(sample)
    (desk / "notes.md").unlink()
    kd_repo.git(sample.folder, "commit", "-q", "-a", "-m", "the rest")
    looker = lookers(home=sample.home)
    done = looker.run(DESK, cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert sentence_lines(looked(done.out)["downstream of your last change"]) == [
        "The last commit changed nothing in this folder and nothing in it is edited since, so there is no last change to follow."]


@pytest.mark.server
def test_a_folder_with_no_agent_is_said_to_have_none_and_not_given_another_folders(samples: Any, lookers: Any) -> None:
    sample = samples()
    with_a_desk(sample, agent=False)
    looker = lookers(home=sample.home)
    done = looker.run(DESK, cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert lk.NOT_FOUND in done.out.splitlines()
    assert not [name for name in lk.PARTS if name in sentence_lines(done.out)]


@pytest.mark.git
def test_a_work_folder_in_the_rest_of_the_repo_is_refused_all_the_same(samples: Any, lookers: Any) -> None:
    sample = samples()
    with_a_desk(sample)
    looker = lookers(home=sample.home)
    before = before_and_after(sample)
    done = looker.run("--work", str(sample.folder / "work"), DESK, cwd=sample.folder)
    assert done.code == 1, done.text[-800:]
    same_repo(sample, before)


@pytest.mark.git
def test_a_folder_of_a_repo_with_no_commit_is_read_too(samples: Any, lookers: Any) -> None:
    sample = samples(commits=0, edits=False)
    sample.write(f"{DESK}/bot/app.py", APP)
    looker = lookers(home=sample.home)
    done = looker.run(DESK, cwd=sample.folder)
    assert done.code == 0, done.text[-1500:]
    assert "commit    none" in done.out and any(row.endswith(f"{DESK}/bot/app.py:7") for row in sentence_lines(looked(done.out)["system map"]))
